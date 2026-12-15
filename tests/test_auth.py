import base64

import pytest
from fastapi.testclient import TestClient

from ausmalbuch.config import Config
from ausmalbuch.fake import FakeProvider
from ausmalbuch.server import create_app


def basic(pw, user="irgendwer"):
    return {"Authorization": "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()}


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(Config(books_dir=tmp_path / "b", app_password="geheim"), FakeProvider(), background=False))


def test_without_password_everything_is_blocked(client):
    for path in ("/", "/api/config", "/api/books/x", "/files/x/book.json"):
        r = client.get(path)
        assert r.status_code == 401 and "Basic" in r.headers["www-authenticate"]
    assert client.post("/api/step", json={}).status_code == 401


def test_wrong_password_is_blocked(client):
    assert client.get("/api/config", headers=basic("falsch")).status_code == 401
    assert client.get("/api/config", headers={"Authorization": "Basic !!!"}).status_code == 401


def test_right_password_passes_with_any_username(client):
    assert client.get("/api/config", headers=basic("geheim")).status_code == 200
    assert client.get("/", headers=basic("geheim", user="")).status_code == 200


def test_no_password_configured_means_open(tmp_path):
    c = TestClient(create_app(Config(books_dir=tmp_path / "b"), FakeProvider(), background=False))
    assert c.get("/api/config").status_code == 200
