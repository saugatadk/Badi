"""Authentication is checked before anything touches the database, so these need none."""

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from backend import config
from backend.main import app
from backend.security import require_operator
from tests.conftest import TEST_TOKEN

WRITES = [
    "/api/observations",
    "/api/agent/query",
    "/api/demo/trigger-landslide",
    "/api/demo/reset",
    "/api/graph/wipe",
    "/api/graph/import-json",
]


@pytest.fixture
def client():
    return TestClient(app)


@pytest.mark.parametrize("path", WRITES)
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": "Basic abc"}])
def test_writes_need_the_operator_token(client, path, headers):
    assert client.post(path, headers=headers).status_code == 401


def test_every_post_route_is_protected():
    """Catches a new write endpoint that forgets the token."""
    posts = [route for route in app.routes if isinstance(route, APIRoute) and "POST" in route.methods]
    assert {route.path for route in posts} == set(WRITES)
    for route in posts:
        assert require_operator in [dependency.call for dependency in route.dependant.dependencies]


def test_writes_are_disabled_when_no_token_is_configured(client, monkeypatch):
    monkeypatch.setattr(config, "OPERATOR_TOKEN", "")
    response = client.post("/api/graph/wipe", headers={"Authorization": "Bearer "})
    assert response.status_code == 403
    assert "BADI_OPERATOR_TOKEN" in response.json()["detail"]


def test_token_check(client):
    assert client.get("/api/auth/check").status_code == 401
    assert client.get("/api/auth/check", headers={"Authorization": f"Bearer {TEST_TOKEN}"}).status_code == 204


def test_other_origins_get_no_cors_access(client):
    headers = {"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
    assert "access-control-allow-origin" not in client.options("/api/graph/wipe", headers=headers).headers


def test_security_headers(client):
    headers = client.get("/api/graph/sample-download").headers
    assert "script-src 'self'" in headers["content-security-policy"]
    assert headers["x-content-type-options"] == "nosniff"
