from fastapi import FastAPI

from app.core.database import Base, engine
from app.core.errors import AllocraError, allocra_exception_handler
from app.api import routes_ai, routes_allocation, routes_auth, routes_collaboration, routes_projects, routes_vouchers, routes_workspaces

app = FastAPI(
    title="Allocra Backend (Engineering-Ready Subset)",
    description=(
        "Four subsystems built to spec depth: RBAC (§2.2), Allocation "
        "Engine (§5), Transactional Outbox (§3.2), Agentic AI Tool Layer "
        "(§4.2-4.4). Everything else is explicitly out of scope -- see README."
    ),
    version="0.1.0",
)

app.add_exception_handler(AllocraError, allocra_exception_handler)

app.include_router(routes_workspaces.router)
app.include_router(routes_projects.router)
app.include_router(routes_allocation.router)
app.include_router(routes_ai.router)
app.include_router(routes_vouchers.router)
app.include_router(routes_auth.router)
app.include_router(routes_collaboration.router)


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)


@app.get("/health")
def health():
    return {"status": "ok"}
