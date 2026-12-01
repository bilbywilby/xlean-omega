import os
import tempfile

import pytest

os.environ["MASTER_DASHBOARD_TOKEN"] = "testtoken"
os.environ["MASTER_STORAGE"] = tempfile.mkdtemp(prefix="termux_master_")

from lib.ultra.dashboard import app  # noqa: E402


@pytest.fixture()
def client():
    app.config["TESTING"] = True
    return app.test_client()


def test_401_without_token(client):
    assert client.get("/api/dags").status_code == 401


def test_200_with_bearer_token(client):
    r = client.get("/api/dags", headers={"Authorization": "Bearer testtoken"})
    assert r.status_code == 200


def test_health_endpoint(client):
    r = client.get("/api/health", headers={"Authorization": "Bearer testtoken"})
    assert r.status_code == 200
    body = r.get_json()
    assert body["status"] in ("ok", "degraded")
    assert "storage" in body
    assert isinstance(body["writable"], bool)


def test_wrong_token_rejected(client):
    r = client.get("/api/dags", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401


def test_query_string_token_no_longer_works(client):
    r = client.get("/api/dags?token=testtoken")
    assert r.status_code == 401


def test_path_traversal_blocked(client):
    r = client.post(
        "/api/run",
        headers={"Authorization": "Bearer testtoken"},
        json={"dag": "../../etc/passwd"},
    )
    assert r.status_code == 400


def test_unknown_dag_404(client):
    r = client.post(
        "/api/run",
        headers={"Authorization": "Bearer testtoken"},
        json={"dag": "nonexistent.py"},
    )
    assert r.status_code == 404
