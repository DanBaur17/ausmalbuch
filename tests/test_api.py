import time

import pytest
from fastapi.testclient import TestClient

from ausmalbuch.config import Config
from ausmalbuch.fake import FakeProvider
from ausmalbuch.server import create_app
from .conftest import SETUP


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(Config(books_dir=tmp_path / "b"), FakeProvider(), background=False))


def run_story(c):
    st = {"setup": SETUP, "artefakte": [], "szenen": [], "figuren": [], "nebenfiguren": [], "gegenstaende": []}
    while True:
        r = c.post("/api/step", json=st).json()
        st = r["state"]
        if r["fertig"]:
            return st
        st["artefakte"].append(r["optionen"][0]["text"])


def test_config_and_index(client):
    cfg = client.get("/api/config").json()
    assert cfg["fake"] and len(cfg["catalog"]["darsteller"]) == 16 and cfg["maxCalls"] == 16
    assert client.get("/").status_code == 200


def test_whole_book_over_http(client):
    story = run_story(client)
    bid = client.post("/api/books", json={"kids": ["Lena", "Ben"], "story": story}).json()["id"]
    for i in range(2):
        assert client.post(f"/api/books/{bid}/figuren/{i}/malen").status_code == 200
    assert client.post(f"/api/books/{bid}/figuren/freigeben").json()["status"] == "seiten"
    assert client.post(f"/api/books/{bid}/seiten/malen").status_code == 200
    assert client.post(f"/api/books/{bid}/seiten/0/neu").status_code == 200
    r = client.post(f"/api/books/{bid}/seiten/0/neu")
    assert r.status_code == 409 and "schon" in r.json()["error"]
    v = client.post(f"/api/books/{bid}/pdf").json()
    assert v["pdf"] == "buch.pdf" and v["limits"]["calls"] == 11
    pdf = client.get(f"/files/{bid}/buch.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert client.get(f"/files/{bid}/{v['pages'][0]['file']}").headers["content-type"] == "image/png"
    assert client.get("/api/books").status_code in (404, 405)       # keine Liste: fremde Bücher bleiben unsichtbar


def test_rule_violation_is_409_with_message(client):
    story = run_story(client)
    bid = client.post("/api/books", json={"kids": ["a", "b"], "story": story}).json()["id"]
    r = client.post(f"/api/books/{bid}/seiten/malen")
    assert r.status_code == 409 and "Figuren" in r.json()["error"]


def test_files_cannot_escape_book_dir(client):
    story = run_story(client)
    bid = client.post("/api/books", json={"kids": ["a", "b"], "story": story}).json()["id"]
    assert client.get(f"/files/{bid}/..%2F..%2Fx").status_code in (404, 409)
    assert client.get(f"/files/{bid}/book.json").status_code == 200   # eigene Datei ist ok
    assert client.get("/files/..%2F/book.json").status_code in (404, 409)


def test_background_painting_can_be_polled(tmp_path):
    c = TestClient(create_app(Config(books_dir=tmp_path / "b"), FakeProvider(), background=True))
    story = run_story(c)
    bid = c.post("/api/books", json={"kids": ["a", "b"], "story": story}).json()["id"]
    for i in range(2):
        c.post(f"/api/books/{bid}/figuren/{i}/malen")
        for _ in range(100):
            if not c.get(f"/api/books/{bid}").json()["busy"]:
                break
            time.sleep(0.05)
    c.post(f"/api/books/{bid}/figuren/freigeben")
    assert c.post(f"/api/books/{bid}/seiten/malen").status_code == 200
    for _ in range(200):
        v = c.get(f"/api/books/{bid}").json()
        if not v["busy"]:
            break
        time.sleep(0.05)
    assert all(p["file"] for p in v["pages"]) and v["error"] is None


def test_index_is_never_cached(client):
    assert client.get("/").headers["cache-control"] == "no-store"


def test_step_reports_usage_and_config_has_donate_hint(client):
    cfgj = client.get("/api/config").json()
    assert "Kaffee" in cfgj["donateText"] and cfgj["donateUrl"] == ""


def test_daily_limits_stop_books_and_steps(tmp_path, story):
    c = TestClient(create_app(Config(books_dir=tmp_path / "b", max_books_per_day=1, max_steps_per_day=2), FakeProvider(), background=False))
    assert c.post("/api/books", json={"kids": ["a", "b"], "story": story}).status_code == 200
    r = c.post("/api/books", json={"kids": ["a", "b"], "story": story})
    assert r.status_code == 409 and "Morgen" in r.json()["error"]
    from tests.conftest import SETUP
    from ausmalbuch.story import new_state
    body = new_state(SETUP)
    assert c.post("/api/step", json=body).status_code == 200 and c.post("/api/step", json=body).status_code == 200
    assert c.post("/api/step", json=body).status_code == 409


def test_limits_survive_restart_and_zero_means_unlimited(tmp_path, story):
    cfg = Config(books_dir=tmp_path / "b", max_books_per_day=1)
    TestClient(create_app(cfg, FakeProvider(), background=False)).post("/api/books", json={"kids": ["a", "b"], "story": story})
    again = TestClient(create_app(cfg, FakeProvider(), background=False))
    assert again.post("/api/books", json={"kids": ["a", "b"], "story": story}).status_code == 409
    free = TestClient(create_app(Config(books_dir=tmp_path / "c", max_books_per_day=0), FakeProvider(), background=False))
    assert all(free.post("/api/books", json={"kids": ["a", "b"], "story": story}).status_code == 200 for _ in range(3))


def test_figure_description_can_be_edited_over_http(client):
    bid = client.post("/api/books", json={"kids": ["a", "b"], "story": run_story(client)}).json()["id"]
    v = client.post(f"/api/books/{bid}/figuren/1/malen", json={"beschreibung": "An owl with big glasses", "exakt": True}).json()
    assert v["story"]["figuren"][1]["beschreibung_en"] == "An owl with big glasses"
    assert "Nora. An owl with big glasses" in v["prompts"]["figur_2"]
    assert client.post(f"/api/books/{bid}/figuren/1/malen", json={"beschreibung": ""}).status_code == 409
