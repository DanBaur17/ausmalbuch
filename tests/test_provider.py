import pytest

from ausmalbuch import provider as prov
from ausmalbuch.config import Config
from ausmalbuch.errors import DomainError

FREE_TIER = ('{"error":{"code":429,"message":"You exceeded your current quota. * Quota exceeded for metric: '
             'generativelanguage.googleapis.com/generate_content_free_tier_input_token_count, limit: 0"}}')
MINUTE_LIMIT = '{"error":{"code":429,"message":"Resource exhausted. Please retry in 2s"}}'


class Resp:
    def __init__(self, status, text, js=None):
        self.status_code, self.text, self._js = status, text, js

    def json(self):
        return self._js


def provider_with(monkeypatch, responses):
    calls = []

    def fake_post(url, **kw):
        calls.append(url)
        return responses.pop(0)
    monkeypatch.setattr(prov.requests, "post", fake_post)
    monkeypatch.setattr(prov.time, "sleep", lambda s: None)
    return prov.GeminiProvider(Config(gemini_key="k", fake=False)), calls


def test_free_tier_quota_is_not_retried_and_explained(monkeypatch):
    p, calls = provider_with(monkeypatch, [Resp(429, FREE_TIER)])
    with pytest.raises(DomainError, match="Abrechnung"):
        p.paint("x", [], "Seite 1")
    assert len(calls) == 1


def test_short_rate_limit_is_retried(monkeypatch):
    ok = {"candidates": [{"content": {"parts": [{"inlineData": {"data": "aGk="}}]}}]}
    p, calls = provider_with(monkeypatch, [Resp(429, MINUTE_LIMIT), Resp(200, "", ok)])
    assert p.paint("x", [], "Seite 1") == b"hi" and len(calls) == 2


def test_missing_image_in_answer_is_reported(monkeypatch):
    p, _ = provider_with(monkeypatch, [Resp(200, "", {"candidates": [{"content": {"parts": [{"text": "Entschuldigung"}]}}]})])
    with pytest.raises(DomainError, match="kein Bild"):
        p.paint("x", [], "Seite 1")


def test_invalid_json_from_text_model_is_reported(monkeypatch):
    p, _ = provider_with(monkeypatch, [Resp(200, "", {"candidates": [{"content": {"parts": [{"text": "kein json"}]}}]})])
    with pytest.raises(DomainError, match="JSON"):
        p.write_stage({"setup": {"figuren": [{"art": "a", "name": "n", "merkmal": "m"}], "thema": "t", "ort1": "o", "ort2": "o", "wetter": "w",
                                 "begleiter": "b", "fort": "f", "lieb": "l"}, "artefakte": [], "szenen": [], "figuren": []})


def test_each_reference_image_is_preceded_by_its_name(monkeypatch):
    p, _ = provider_with(monkeypatch, [])
    sent = {}
    monkeypatch.setattr(p, "_call", lambda model, parts, *a: sent.update(parts=parts) or {"candidates": [{"content": {"parts": [{"inlineData": {"data": "aGk="}}]}}]})
    p.paint("x", [("Image 1 = Foxy", b"a"), ("Image 2 = Bruno", b"b")], "Seite 1")
    assert [x.get("text", "IMG") for x in sent["parts"]] == ["x", "Image 1 = Foxy:", "IMG", "Image 2 = Bruno:", "IMG"]


def test_story_call_uses_the_age_of_the_book(monkeypatch):
    p, _ = provider_with(monkeypatch, [])
    seen = {}
    monkeypatch.setattr(p, "_call", lambda m, parts, cfg, system: seen.update(s=system) or {"candidates": [{"content": {"parts": [{"text": "{}"}]}}]})
    p.write_stage({"setup": {"alter": 8, "figuren": [], "thema": "t", "ort1": "o", "ort2": "o", "wetter": "w", "begleiter": "b", "fort": "f", "lieb": "l"},
                   "artefakte": [], "szenen": [], "figuren": []})
    assert "Kind von 8 Jahren" in seen["s"]
