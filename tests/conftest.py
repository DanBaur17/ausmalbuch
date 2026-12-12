import pytest

from ausmalbuch.books import BookService
from ausmalbuch.config import Config
from ausmalbuch.fake import FakeProvider
from ausmalbuch.story import new_state, story_step

SETUP = {"figuren": [{"art": "Drache", "name": "Fridolin", "merkmal": "einen Schal"}, {"art": "Eule", "name": "Nora", "merkmal": "eine Brille"}],
         "thema": "etwas suchen und finden", "ort1": "am Meer", "ort2": "in den Bergen", "wetter": "sonniger Morgen",
         "begleiter": "ein Schmetterling", "fort": "mit dem Ballon", "lieb": "eine Laterne"}


def full_story(provider=None, setup=None):
    provider = provider or FakeProvider()
    st = new_state(setup or SETUP)
    while True:
        r = story_step(provider, st)
        st = r["state"]
        if r["fertig"]:
            return st
        st["artefakte"] = st["artefakte"] + [r["optionen"][0]["text"]]


@pytest.fixture
def story():
    return full_story()


@pytest.fixture
def make_service(tmp_path):
    def make(provider=None, **cfg_kw):
        cfg = Config(books_dir=tmp_path / "books", fake=True, **cfg_kw)
        return BookService(cfg, provider or FakeProvider(), background=False), cfg
    return make
