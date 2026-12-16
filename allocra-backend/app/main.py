import hmac
import os
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse, Response

from app.api import (
    routes_ai,
    routes_allocation,
    routes_auth,
    routes_collaboration,
    routes_projects,
    routes_vouchers,
    routes_workspaces,
)
from app.core.database import Base, engine
from app.core.db_readiness import verify_migration_head, verify_postgres_rls
from app.core.errors import AllocraError, allocra_exception_handler

environment = os.getenv("ENVIRONMENT", "dev").lower()
configured_origins = os.getenv("CORS_ORIGINS")
if environment in {"prod", "production"} and not configured_origins:
    raise RuntimeError("CORS_ORIGINS must be configured in production.")

allowed_origins = [
    origin.strip()
    for origin in (configured_origins or "http://localhost:5173").split(",")
    if origin.strip()
]
if "*" in allowed_origins:
    raise RuntimeError("CORS_ORIGINS must list explicit origins when credentials are enabled.")

app = FastAPI(
    title="Allocra Backend (Engineering-Ready Subset)",
    description=(
        "Four subsystems built to spec depth: RBAC (§2.2), Allocation "
        "Engine (§5), Transactional Outbox (§3.2), Agentic AI Tool Layer "
        "(§4.2-4.4). Everything else is explicitly out of scope -- see README."
    ),
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_exception_handler(AllocraError, allocra_exception_handler)

app.include_router(routes_workspaces.router)
app.include_router(routes_projects.router)
app.include_router(routes_allocation.router)
app.include_router(routes_ai.router)
app.include_router(routes_vouchers.router)
app.include_router(routes_auth.router)
app.include_router(routes_collaboration.router)


@app.middleware("http")
async def require_csrf_for_cookie_mutations(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    if request.method not in {"GET", "HEAD", "OPTIONS"} and request.url.path != "/auth/session":
        has_session_cookie = bool(
            request.cookies.get(routes_auth.ACCESS_COOKIE)
            or request.cookies.get(routes_auth.REFRESH_COOKIE)
        )
        if has_session_cookie:
            csrf_cookie = request.cookies.get(routes_auth.CSRF_COOKIE)
            csrf_header = request.headers.get("X-CSRF-Token")
            if (
                not csrf_cookie
                or not csrf_header
                or not hmac.compare_digest(csrf_cookie, csrf_header)
            ):
                error_response = JSONResponse(
                    status_code=403,
                    content={
                        "error": "CSRF_REQUIRED",
                        "message": "CSRF validation failed.",
                    },
                )
                error_response.headers["Cache-Control"] = "no-store"
                error_response.headers["Pragma"] = "no-cache"
                return error_response
    response = await call_next(request)
    if request.url.path.startswith("/auth/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
    return response


@app.on_event("startup")
def on_startup():
    if environment in {"prod", "production"}:
        secret = os.getenv("ALLOCRA_SESSION_SECRET", "")
        if len(secret.encode("utf-8")) < 32:
            raise RuntimeError(
                "ALLOCRA_SESSION_SECRET must be at least 32 bytes in production."
            )
        if not os.getenv("IDENTITY_PLATFORM_PROJECT_ID"):
            raise RuntimeError("IDENTITY_PLATFORM_PROJECT_ID is required in production.")
        verify_migration_head(engine)
        verify_postgres_rls(engine)
    else:
        Base.metadata.create_all(bind=engine)


@app.get("/health")
def health():
    return {"status": "ok"}
