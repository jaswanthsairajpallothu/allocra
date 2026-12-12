from datetime import datetime, timedelta, timezone
import os

from fastapi import APIRouter, Header
from google.auth.transport import requests
from google.oauth2 import id_token
import jwt

from app.core.errors import AuthRequired

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/session")
def create_session(authorization: str = Header(...)):
    if not authorization.startswith("Bearer "):
        raise AuthRequired("Identity Platform ID token is required.")

    raw_token = authorization.split(" ", 1)[1]
    audience = os.getenv("VITE_FIREBASE_PROJECT_ID")
    try:
        claims = id_token.verify_firebase_token(raw_token, requests.Request(), audience=audience)
    except Exception:
        raise AuthRequired("Identity Platform token could not be verified.")

    secret = os.getenv("ALLOCRA_SESSION_SECRET")
    if not secret:
        raise AuthRequired("Session signing is not configured.")

    now = datetime.now(timezone.utc)
    access = jwt.encode({
        "sub": claims["sub"],
        "platform_role": "USER",
        "iat": now,
        "exp": now + timedelta(minutes=60),
        "type": "access",
    }, secret, algorithm="HS256")
    refresh = jwt.encode({
        "sub": claims["sub"],
        "iat": now,
        "exp": now + timedelta(days=7),
        "type": "refresh",
    }, secret, algorithm="HS256")
    return {"access_token": access, "refresh_token": refresh, "token_type": "Bearer",
            "expires_in": 3600}
