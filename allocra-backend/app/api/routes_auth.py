from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
import secrets

from fastapi import APIRouter, Depends, Header, Request, Response
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
import jwt
from sqlalchemy.orm import Session

from app.api.deps import get_principal
from app.core.database import get_db, set_rls_context
from app.core.errors import (
    AuthConfigurationError,
    AuthRequired,
    Conflict,
    Forbidden,
    SessionRefreshRequired,
)
from app.core.security import Principal
from app.models.models import AuthSession, RefreshToken, User

router = APIRouter(prefix="/auth", tags=["auth"])

ACCESS_COOKIE = "allocra_access"
REFRESH_COOKIE = "allocra_refresh"
CSRF_COOKIE = "allocra_csrf"
ACCESS_TTL_SECONDS = 60 * 60
REFRESH_TTL = timedelta(days=7)
SESSION_ISSUER = "allocra"
SESSION_AUDIENCE = "allocra-api"


def _session_secret() -> str:
    secret = os.getenv("ALLOCRA_SESSION_SECRET")
    if not secret or len(secret.encode("utf-8")) < 32:
        raise AuthConfigurationError(
            "Session signing must be configured with a secret of at least 32 bytes."
        )
    return secret


def _identity_project_id() -> str:
    project_id = os.getenv("IDENTITY_PLATFORM_PROJECT_ID")
    if not project_id:
        raise AuthConfigurationError("Identity Platform project is not configured.")
    return project_id


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _secure_cookies() -> bool:
    return os.getenv("ENVIRONMENT", "dev").lower() in {"prod", "production"}


def _cookie_samesite() -> str:
    return "none" if _secure_cookies() else "lax"


def _csrf_token(request: Request) -> str:
    cookie_token = request.cookies.get(CSRF_COOKIE)
    header_token = request.headers.get("X-CSRF-Token")
    if (
        not cookie_token
        or not header_token
        or not hmac.compare_digest(cookie_token, header_token)
    ):
        raise Forbidden("CSRF validation failed.")
    return cookie_token


def _set_session_cookies(
    response: Response,
    access_token: str,
    refresh_token: str,
    csrf_token: str,
) -> None:
    secure = _secure_cookies()
    response.set_cookie(
        ACCESS_COOKIE,
        access_token,
        max_age=ACCESS_TTL_SECONDS,
        httponly=True,
        secure=secure,
        samesite=_cookie_samesite(),
        path="/",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh_token,
        max_age=int(REFRESH_TTL.total_seconds()),
        httponly=True,
        secure=secure,
        samesite=_cookie_samesite(),
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token,
        max_age=int(REFRESH_TTL.total_seconds()),
        httponly=False,
        secure=secure,
        samesite=_cookie_samesite(),
        path="/",
    )


def _clear_session_cookies(response: Response) -> None:
    secure = _secure_cookies()
    for name in (ACCESS_COOKIE, REFRESH_COOKIE, CSRF_COOKIE):
        response.delete_cookie(
            name,
            path="/",
            secure=secure,
            httponly=name != CSRF_COOKIE,
            samesite=_cookie_samesite(),
        )


def _create_access_token(user_id: str, session_id: str, now: datetime) -> str:
    return jwt.encode(
        {
            "sub": user_id,
            "sid": session_id,
            "platform_role": "USER",
            "iat": now,
            "exp": now + timedelta(seconds=ACCESS_TTL_SECONDS),
            "type": "access",
            "iss": SESSION_ISSUER,
            "aud": SESSION_AUDIENCE,
        },
        _session_secret(),
        algorithm="HS256",
    )


def _create_refresh_token(user_id: str, session_id: str, now: datetime) -> str:
    return jwt.encode(
        {
            "sub": user_id,
            "sid": session_id,
            "jti": secrets.token_urlsafe(32),
            "iat": now,
            "exp": now + REFRESH_TTL,
            "type": "refresh",
            "iss": SESSION_ISSUER,
            "aud": SESSION_AUDIENCE,
        },
        _session_secret(),
        algorithm="HS256",
    )


def _decode_refresh_token(raw_token: str, verify_exp: bool = True) -> dict:
    try:
        claims = jwt.decode(
            raw_token,
            _session_secret(),
            algorithms=["HS256"],
            issuer=SESSION_ISSUER,
            audience=SESSION_AUDIENCE,
            options={"verify_exp": verify_exp},
        )
    except jwt.PyJWTError as error:
        raise AuthRequired("Refresh session is invalid or expired.") from error
    if (
        claims.get("type") != "refresh"
        or not isinstance(claims.get("sub"), str)
        or not isinstance(claims.get("sid"), str)
        or not isinstance(claims.get("jti"), str)
    ):
        raise AuthRequired("Refresh session is invalid or expired.")
    return claims


def _find_or_create_user(db: Session, claims: dict) -> User:
    subject = claims.get("sub")
    email = claims.get("email")
    if not isinstance(subject, str) or not subject:
        raise AuthRequired("Identity Platform token has no subject.")
    if not isinstance(email, str) or not email.strip():
        raise AuthRequired("An email address is required for this account.")
    if claims.get("email_verified") is not True:
        raise AuthRequired("Verify the email address before creating an account.")

    set_rls_context(db, subject)
    normalized_email = email.strip().lower()
    user = db.get(User, subject)
    if not user:
        existing_email = db.query(User.id).filter_by(email=normalized_email).first()
        if existing_email:
            raise Conflict("An account already exists for this email address.")
        name = claims.get("name")
        user = User(
            id=subject,
            email=normalized_email,
            name=name.strip() if isinstance(name, str) and name.strip() else normalized_email,
        )
        db.add(user)
        db.flush()
    elif user.email != normalized_email:
        user.email = normalized_email
    return user


def _revoke_session(db: Session, session: AuthSession, now: datetime) -> None:
    session.revoked_at = now
    db.query(RefreshToken).filter_by(session_id=session.id).update(
        {RefreshToken.revoked_at: now},
        synchronize_session=False,
    )


@router.post("/session")
def create_session(
    response: Response,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    if not authorization or not authorization.startswith("Bearer "):
        raise AuthRequired("Identity Platform ID token is required.")

    _session_secret()
    project_id = _identity_project_id()
    raw_token = authorization.removeprefix("Bearer ").strip()
    if not raw_token:
        raise AuthRequired("Identity Platform ID token is required.")

    try:
        claims = id_token.verify_firebase_token(
            raw_token,
            GoogleRequest(),
            audience=project_id,
        )
    except (GoogleAuthError, ValueError) as error:
        raise AuthRequired("Identity Platform token could not be verified.") from error
    if not isinstance(claims, dict):
        raise AuthRequired("Identity Platform token could not be verified.")

    now = datetime.now(timezone.utc)
    user = _find_or_create_user(db, claims)
    session = AuthSession(
        user_id=user.id,
        created_at=now.replace(tzinfo=None),
        expires_at=(now + REFRESH_TTL).replace(tzinfo=None),
    )
    db.add(session)
    db.flush()

    raw_refresh_token = _create_refresh_token(user.id, session.id, now)
    refresh_claims = _decode_refresh_token(raw_refresh_token)
    db.add(
        RefreshToken(
            id=refresh_claims["jti"],
            session_id=session.id,
            token_hash=_token_hash(raw_refresh_token),
            created_at=now.replace(tzinfo=None),
            expires_at=(now + REFRESH_TTL).replace(tzinfo=None),
        )
    )
    db.commit()

    csrf_token = secrets.token_urlsafe(32)
    _set_session_cookies(
        response,
        _create_access_token(user.id, session.id, now),
        raw_refresh_token,
        csrf_token,
    )
    return {
        "authenticated": True,
        "expires_in": ACCESS_TTL_SECONDS,
        "csrf_token": csrf_token,
    }


@router.get("/csrf")
def get_csrf_token(
    request: Request,
    response: Response,
):
    csrf_token = request.cookies.get(CSRF_COOKIE)
    if not csrf_token:
        csrf_token = secrets.token_urlsafe(32)
        response.set_cookie(
            CSRF_COOKIE,
            csrf_token,
            max_age=int(REFRESH_TTL.total_seconds()),
            httponly=False,
            secure=_secure_cookies(),
            samesite=_cookie_samesite(),
            path="/",
        )
    return {"csrf_token": csrf_token}


@router.post("/refresh")
def refresh_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    raw_token = request.cookies.get(REFRESH_COOKIE)
    if not raw_token:
        raise SessionRefreshRequired("A refresh session is required.")
    csrf_token = _csrf_token(request)

    claims = _decode_refresh_token(raw_token)
    user_id = claims["sub"]
    session_id = claims["sid"]
    set_rls_context(db, user_id)
    now = _utcnow_naive()
    token = db.get(RefreshToken, claims["jti"], with_for_update=True)
    if (
        not token
        or token.session_id != session_id
        or not hmac.compare_digest(token.token_hash, _token_hash(raw_token))
    ):
        raise AuthRequired("Refresh session is invalid or expired.")

    session = db.get(AuthSession, token.session_id)
    if token.used_at or token.replaced_by:
        if session and not session.revoked_at:
            _revoke_session(db, session, now)
            db.commit()
        raise AuthRequired("Refresh token reuse detected; sign in again.")

    if (
        not session
        or token.revoked_at
        or session.revoked_at
        or token.expires_at <= now
        or session.expires_at <= now
    ):
        if session and not session.revoked_at:
            _revoke_session(db, session, now)
            db.commit()
        raise AuthRequired("Refresh session is invalid or expired.")

    next_raw_token = _create_refresh_token(
        user_id,
        session.id,
        now.replace(tzinfo=timezone.utc),
    )
    next_claims = _decode_refresh_token(next_raw_token)
    next_token_id = next_claims["jti"]
    next_token = RefreshToken(
        id=next_token_id,
        session_id=session.id,
        token_hash=_token_hash(next_raw_token),
        created_at=now,
        expires_at=now + REFRESH_TTL,
    )
    token.used_at = now
    token.replaced_by = next_token_id
    session.expires_at = now + REFRESH_TTL
    db.add(next_token)
    db.commit()

    access_token = _create_access_token(session.user_id, session.id, now.replace(tzinfo=timezone.utc))
    _set_session_cookies(response, access_token, next_raw_token, csrf_token)
    return {
        "authenticated": True,
        "expires_in": ACCESS_TTL_SECONDS,
        "csrf_token": csrf_token,
    }


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    raw_refresh_token = request.cookies.get(REFRESH_COOKIE)
    raw_access_token = request.cookies.get(ACCESS_COOKIE)
    claims = None
    if raw_refresh_token:
        claims = _decode_refresh_token(raw_refresh_token, verify_exp=False)
    elif raw_access_token:
        try:
            claims = jwt.decode(
                raw_access_token,
                _session_secret(),
                algorithms=["HS256"],
                issuer=SESSION_ISSUER,
                audience=SESSION_AUDIENCE,
                options={"verify_exp": False},
            )
        except jwt.PyJWTError:
            claims = None
        if claims and (
            claims.get("type") != "access"
            or not isinstance(claims.get("sub"), str)
            or not isinstance(claims.get("sid"), str)
        ):
            claims = None

    if raw_refresh_token or raw_access_token:
        _csrf_token(request)

    if claims and isinstance(claims.get("sub"), str):
        set_rls_context(db, claims["sub"])

    now = _utcnow_naive()
    session = None
    if raw_refresh_token:
        token = db.get(RefreshToken, claims["jti"]) if claims else None
        if token and not hmac.compare_digest(
            token.token_hash,
            _token_hash(raw_refresh_token),
        ):
            token = None
        if token and claims and token.session_id != claims["sid"]:
            token = None
        if token:
            session = db.get(AuthSession, token.session_id)
    if not session and claims:
        session_id = claims.get("sid")
        if isinstance(session_id, str):
            session = db.get(AuthSession, session_id)

    if session and not session.revoked_at:
        _revoke_session(db, session, now)
        db.commit()

    _clear_session_cookies(response)
    response.status_code = 204
    return response


@router.get("/me")
def get_me(
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    user = db.get(User, principal.user_id)
    if not user:
        raise AuthRequired("Authenticated user profile is unavailable.")
    return {"id": user.id, "email": user.email, "name": user.name}
