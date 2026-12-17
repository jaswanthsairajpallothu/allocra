import pytest
from fastapi import Response
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.api.deps import get_principal
from app.core.database import get_db
from app.main import app
from app.api.routes_auth import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    REFRESH_COOKIE,
    create_session,
    get_csrf_token,
    logout,
    refresh_session,
)
from app.core.errors import AuthRequired, Conflict, Forbidden, SessionRefreshRequired
from app.models.models import (
    AllocationRun,
    AuthSession,
    Project,
    ProjectMembership,
    RefreshToken,
    Task,
    User,
    Workspace,
    WorkspaceMembership,
)


def _request(
    cookies: dict[str, str],
    csrf_header: str | None = None,
    path: str = "/auth/refresh",
    path_params: dict[str, str] | None = None,
) -> Request:
    cookie_header = "; ".join(f"{key}={value}" for key, value in cookies.items())
    headers = [(b"cookie", cookie_header.encode("ascii"))]
    if csrf_header:
        headers.append((b"x-csrf-token", csrf_header.encode("ascii")))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": headers,
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
        "path_params": path_params or {},
    }
    return Request(scope)


def _cookie_value(response: Response, name: str) -> str:
    prefix = f"{name}="
    for header in response.headers.getlist("set-cookie"):
        if header.startswith(prefix):
            return header[len(prefix):].split(";", 1)[0]
    raise AssertionError(f"{name} cookie was not set")


def _create_test_session(monkeypatch, db_session):
    monkeypatch.setenv("ENVIRONMENT", "prod")
    monkeypatch.setenv("IDENTITY_PLATFORM_PROJECT_ID", "test-project")
    monkeypatch.setenv("ALLOCRA_SESSION_SECRET", "test-session-secret-" * 3)
    monkeypatch.setattr(
        "app.api.routes_auth.id_token.verify_firebase_token",
        lambda token, request, audience: {
            "sub": "identity-user-1",
            "email": "user@example.com",
            "email_verified": True,
            "name": "Test User",
        },
    )
    response = Response()
    result = create_session(
        response=response,
        authorization="Bearer identity-platform-token",
        db=db_session,
    )
    return response, result


def test_identity_exchange_sets_secure_http_only_cookies(monkeypatch, db_session):
    response, result = _create_test_session(monkeypatch, db_session)
    cookies = response.headers.getlist("set-cookie")
    access_cookie = next(value for value in cookies if value.startswith(f"{ACCESS_COOKIE}="))
    refresh_cookie = next(value for value in cookies if value.startswith(f"{REFRESH_COOKIE}="))
    csrf_cookie = next(value for value in cookies if value.startswith(f"{CSRF_COOKIE}="))

    assert result["authenticated"] is True
    assert result["expires_in"] == 3600
    assert result["csrf_token"] == csrf_cookie.split("=", 1)[1].split(";", 1)[0]
    assert "HttpOnly" in access_cookie and "Secure" in access_cookie
    assert "HttpOnly" in refresh_cookie and "Secure" in refresh_cookie
    assert "HttpOnly" not in csrf_cookie and "Secure" in csrf_cookie
    assert "samesite=none" in access_cookie.lower()
    assert "identity-platform-token" not in str(result)

    access_token = access_cookie.split("=", 1)[1].split(";", 1)[0]
    principal = get_principal(
        request=_request({}),
        authorization=None,
        access_cookie=access_token,
        x_demo_user_id=None,
        x_project_id=None,
        x_workspace_id=None,
        db=db_session,
    )
    user = db_session.query(User).one()
    assert principal.user_id == user.id
    assert user.id == "identity-user-1"
    with pytest.raises(AuthRequired, match="Invalid session token"):
        get_principal(
            request=_request({}),
            authorization="Bearer identity-platform-token",
            access_cookie=None,
            x_demo_user_id=None,
            x_project_id=None,
            x_workspace_id=None,
            db=db_session,
        )


def test_identity_exchange_rejects_email_already_owned_by_another_subject(
    monkeypatch, db_session
):
    db_session.add(
        User(id="existing-identity", email="user@example.com", name="Existing User")
    )
    db_session.flush()

    with pytest.raises(Conflict, match="account already exists"):
        _create_test_session(monkeypatch, db_session)

    assert db_session.query(AuthSession).count() == 0


@pytest.mark.parametrize(
    ("path", "path_params"),
    [
        ("/workspaces/workspace-1/projects", {"workspace_id": "workspace-1"}),
        ("/projects/project-1/tasks", {"project_id": "project-1"}),
        ("/tasks/task-1", {"task_id": "task-1"}),
        ("/allocation-runs/run-1/approve", {"run_id": "run-1"}),
    ],
)
def test_principal_derives_tenant_context_from_route_resource(
    monkeypatch, db_session, path, path_params
):
    monkeypatch.setenv("ENVIRONMENT", "dev")
    monkeypatch.setenv("ALLOCRA_ALLOW_DEMO_AUTH", "true")
    db_session.add(User(id="route-user", email="route@example.com", name="Route User"))
    workspace = Workspace(
        id="workspace-1",
        name="Workspace",
        monitoring_mode="UNMONITORED",
        owner_user_id="route-user",
    )
    db_session.add(workspace)
    db_session.add(
        WorkspaceMembership(
            id="workspace-membership-1",
            workspace_id=workspace.id,
            user_id="route-user",
            role="OWNER",
        )
    )
    project = Project(id="project-1", workspace_id=workspace.id, name="Project")
    db_session.add(project)
    db_session.add(
        ProjectMembership(
            id="project-membership-1",
            project_id=project.id,
            user_id="route-user",
            role="PROJECT_MANAGER",
        )
    )
    db_session.add(
        Task(id="task-1", project_id=project.id, title="Task")
    )
    db_session.add(AllocationRun(id="run-1", project_id=project.id, requested_by="route-user"))
    db_session.flush()

    principal = get_principal(
        request=_request({}, path=path, path_params=path_params),
        authorization=None,
        access_cookie=None,
        x_demo_user_id="route-user",
        x_project_id=None,
        x_workspace_id=None,
        db=db_session,
    )

    assert principal.workspace_role == "OWNER"
    if "workspace_id" not in path_params:
        assert principal.project_role == "PROJECT_MANAGER"


def test_refresh_rotates_token_and_replay_revokes_session(monkeypatch, db_session):
    session_response, _ = _create_test_session(monkeypatch, db_session)
    old_refresh = _cookie_value(session_response, REFRESH_COOKIE)
    csrf = _cookie_value(session_response, CSRF_COOKIE)

    rotated_response = Response()
    refresh_session(
        _request({REFRESH_COOKIE: old_refresh, CSRF_COOKIE: csrf}, csrf),
        rotated_response,
        db_session,
    )
    new_refresh = _cookie_value(rotated_response, REFRESH_COOKIE)
    assert new_refresh != old_refresh

    old_token_record = (
        db_session.query(RefreshToken)
        .filter(RefreshToken.used_at.is_not(None))
        .one()
    )
    assert old_token_record.replaced_by

    with pytest.raises(AuthRequired, match="reuse detected"):
        refresh_session(
            _request({REFRESH_COOKIE: old_refresh, CSRF_COOKIE: csrf}, csrf),
            Response(),
            db_session,
        )

    session = db_session.query(AuthSession).one()
    assert session.revoked_at is not None
    assert all(
        token.revoked_at is not None
        for token in db_session.query(RefreshToken).filter_by(session_id=session.id)
    )
    with pytest.raises(AuthRequired, match="invalid or expired"):
        refresh_session(
            _request({REFRESH_COOKIE: new_refresh, CSRF_COOKIE: csrf}, csrf),
            Response(),
            db_session,
        )


def test_refresh_rejects_missing_or_invalid_csrf_without_rotation(monkeypatch, db_session):
    session_response, _ = _create_test_session(monkeypatch, db_session)
    refresh = _cookie_value(session_response, REFRESH_COOKIE)
    csrf = _cookie_value(session_response, CSRF_COOKIE)

    with pytest.raises(Forbidden, match="CSRF"):
        refresh_session(
            _request({REFRESH_COOKIE: refresh, CSRF_COOKIE: csrf}, "wrong-token"),
            Response(),
            db_session,
        )

    token = db_session.query(RefreshToken).one()
    assert token.used_at is None
    assert db_session.query(AuthSession).one().revoked_at is None


def test_refresh_without_cookie_requests_identity_exchange(db_session):
    with pytest.raises(SessionRefreshRequired):
        refresh_session(_request({}), Response(), db_session)


def test_csrf_bootstrap_returns_cookie_token(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "prod")
    response = Response()
    result = get_csrf_token(_request({}), response)

    assert result["csrf_token"]
    assert _cookie_value(response, CSRF_COOKIE) == result["csrf_token"]
    set_cookie = response.headers.getlist("set-cookie")[0]
    assert "Secure" in set_cookie
    assert "HttpOnly" not in set_cookie


def test_logout_revokes_session_and_clears_cookies(monkeypatch, db_session):
    session_response, _ = _create_test_session(monkeypatch, db_session)
    access = _cookie_value(session_response, ACCESS_COOKIE)
    refresh = _cookie_value(session_response, REFRESH_COOKIE)
    csrf = _cookie_value(session_response, CSRF_COOKIE)
    logout_response = Response()

    result = logout(
        _request(
            {
                ACCESS_COOKIE: access,
                REFRESH_COOKIE: refresh,
                CSRF_COOKIE: csrf,
            },
            csrf,
        ),
        logout_response,
        db_session,
    )

    assert result.status_code == 204
    assert len(logout_response.headers.getlist("set-cookie")) == 3
    assert db_session.query(AuthSession).one().revoked_at is not None
    with pytest.raises(AuthRequired, match="invalid or expired"):
        get_principal(
            request=_request({}),
            authorization=None,
            access_cookie=access,
            x_demo_user_id=None,
            x_project_id=None,
            x_workspace_id=None,
            db=db_session,
        )


def test_session_exchange_rejects_invalid_identity_token(monkeypatch, db_session):
    monkeypatch.setenv("IDENTITY_PLATFORM_PROJECT_ID", "test-project")
    monkeypatch.setenv("ALLOCRA_SESSION_SECRET", "test-session-secret-" * 3)

    def reject_identity_token(*_args, **_kwargs):
        raise ValueError("invalid token")

    monkeypatch.setattr("app.api.routes_auth.id_token.verify_firebase_token", reject_identity_token)

    with pytest.raises(AuthRequired, match="could not be verified"):
        create_session(
            response=Response(),
            authorization="Bearer invalid",
            db=db_session,
        )

    assert db_session.query(User).count() == 0
    assert db_session.query(AuthSession).count() == 0


def test_demo_identity_is_rejected_in_production(monkeypatch, db_session):
    monkeypatch.setenv("ENVIRONMENT", "prod")
    monkeypatch.setenv("ALLOCRA_ALLOW_DEMO_AUTH", "true")

    with pytest.raises(AuthRequired, match="Authorization is required"):
        get_principal(
            request=_request({}),
            authorization=None,
            access_cookie=None,
            x_demo_user_id="demo-user",
            x_project_id=None,
            x_workspace_id=None,
            db=db_session,
        )


def test_http_session_flow_enforces_csrf_and_revokes_logout(monkeypatch, db_session):
    monkeypatch.setenv("ENVIRONMENT", "prod")
    monkeypatch.setenv("IDENTITY_PLATFORM_PROJECT_ID", "test-project")
    monkeypatch.setenv("ALLOCRA_SESSION_SECRET", "test-session-secret-" * 3)
    monkeypatch.setattr(
        "app.api.routes_auth.id_token.verify_firebase_token",
        lambda *_args, **_kwargs: {
            "sub": "http-user-1",
            "email": "http-user@example.com",
            "email_verified": True,
            "name": "HTTP User",
        },
    )

    original_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        client = TestClient(app, base_url="https://testserver")
        csrf_response = client.get(
            "/auth/csrf",
            headers={"Origin": "http://localhost:5173"},
        )
        csrf = csrf_response.json()["csrf_token"]
        session_response = client.post(
            "/auth/session",
            headers={
                "Authorization": "Bearer identity-platform-token",
                "Origin": "http://localhost:5173",
            },
        )
        assert session_response.status_code == 200
        csrf = session_response.json()["csrf_token"]
        assert session_response.headers["access-control-allow-credentials"] == "true"
        assert session_response.headers["access-control-allow-origin"] == "http://localhost:5173"
        assert client.get("/auth/me").status_code == 200

        assert client.post("/auth/refresh").status_code == 403
        refreshed = client.post(
            "/auth/refresh",
            headers={"X-CSRF-Token": csrf},
        )
        assert refreshed.status_code == 200
        csrf = refreshed.json()["csrf_token"]

        logout_response = client.post(
            "/auth/logout",
            headers={"X-CSRF-Token": csrf},
        )
        assert logout_response.status_code == 204
        assert client.get("/auth/me").status_code == 401
    finally:
        app.dependency_overrides = original_overrides
