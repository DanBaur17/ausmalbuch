import re

import pytest

from ausmalbuch.errors import DomainError
from ausmalbuch.fake import FakeProvider
from ausmalbuch.books import BookService


def pages_in_pdf(path):
    return len(re.findall(rb"/Type\s*/Page(?!s)", path.read_bytes()))


def paint_all_figures(svc, bid, n=2):
    for i in range(n):
        svc.paint_figure(bid, i)


def test_create_validates(make_service, story):
    svc, _ = make_service()
    bad = dict(story, szenen=story["szenen"][:5])
    with pytest.raises(DomainError):
        svc.create(["Lena", "Ben"], bad)
    with pytest.raises(DomainError):
        svc.create(["Lena", "Ben"], dict(story, titel=" "))
    with pytest.raises(DomainError):
        svc.create(["Lena", "Ben"], dict(story, figuren=[]))


def test_limit_too_small_for_book_rejected(make_service, story):
    svc, _ = make_service(max_calls=9)          # 2 Figuren + 8 Seiten = 10
    with pytest.raises(DomainError):
        svc.create(["a", "b"], story)


def test_full_flow_and_pdf(make_service, story):
    svc, cfg = make_service()
    bid = svc.create(["Lena", "Ben"], story)["id"]
    paint_all_figures(svc, bid)
    assert svc.view(bid)["status"] == "figuren"
    svc.approve_figures(bid)
    svc.paint_pages(bid)
    v = svc.view(bid)
    assert all(p["file"] for p in v["pages"]) and v["limits"]["calls"] == 10
    svc.make_pdf(bid)
    pdf = cfg.books_dir / bid / "buch.pdf"
    assert pages_in_pdf(pdf) == 10                       # Titel + 8 Seiten + Ende
    assert "seite_3" in svc.view(bid)["prompts"]


def test_pages_need_approved_figures(make_service, story):
    svc, _ = make_service()
    bid = svc.create(["a", "b"], story)["id"]
    with pytest.raises(DomainError):
        svc.paint_pages(bid)
    svc.paint_figure(bid, 0)
    with pytest.raises(DomainError, match="fehlt noch"):
        svc.approve_figures(bid)                         # Figur 2 fehlt


def test_figure_rerolls_keep_room_for_pages(make_service, story):
    svc, _ = make_service()                              # Limit 16, 8 Seiten reserviert
    bid = svc.create(["a", "b"], story)["id"]
    for _ in range(8):
        svc.paint_figure(bid, 0)
    assert svc.view(bid)["limits"]["calls"] == 8
    assert not svc.view(bid)["figures"][0]["canPaint"]
    with pytest.raises(DomainError, match="übrig bleiben"):
        svc.paint_figure(bid, 0)


def test_figures_locked_after_approval(make_service, story):
    svc, _ = make_service()
    bid = svc.create(["a", "b"], story)["id"]
    paint_all_figures(svc, bid)
    svc.approve_figures(bid)
    with pytest.raises(DomainError, match="freigegeben"):
        svc.paint_figure(bid, 0)


def test_page_reroll_once_only(make_service, story):
    svc, _ = make_service()
    bid = svc.create(["a", "b"], story)["id"]
    paint_all_figures(svc, bid); svc.approve_figures(bid); svc.paint_pages(bid)
    old = svc.view(bid)["pages"][2]["file"]
    svc.reroll_page(bid, 2)
    v = svc.view(bid)
    assert v["pages"][2]["file"] != old and v["pages"][2]["rerolls"] == 1 and not v["pages"][2]["canReroll"]
    with pytest.raises(DomainError, match="schon 1× neu"):
        svc.reroll_page(bid, 2)


def test_reroll_before_painting_rejected(make_service, story):
    svc, _ = make_service()
    bid = svc.create(["a", "b"], story)["id"]
    paint_all_figures(svc, bid); svc.approve_figures(bid)
    with pytest.raises(DomainError, match="noch nicht gemalt"):
        svc.reroll_page(bid, 0)


def test_reroll_invalidates_pdf(make_service, story):
    svc, _ = make_service()
    bid = svc.create(["a", "b"], story)["id"]
    paint_all_figures(svc, bid); svc.approve_figures(bid); svc.paint_pages(bid)
    assert svc.make_pdf(bid)["pdf"] == "buch.pdf"
    assert svc.reroll_page(bid, 0)["pdf"] is None


def test_pdf_needs_all_pages(make_service, story):
    svc, _ = make_service()
    bid = svc.create(["a", "b"], story)["id"]
    paint_all_figures(svc, bid); svc.approve_figures(bid)
    with pytest.raises(DomainError):
        svc.make_pdf(bid)


def test_auto_retry_once_for_shaded_image(make_service, story):
    svc, _ = make_service(FakeProvider(bad_first=1))
    bid = svc.create(["a", "b"], story)["id"]
    v = svc.paint_figure(bid, 0)
    assert v["limits"]["calls"] == 2 and v["figures"][0]["warnung"] is None


def test_auto_retry_only_once_then_warning(make_service, story):
    svc, _ = make_service(FakeProvider(bad_first=5))
    bid = svc.create(["a", "b"], story)["id"]
    v = svc.paint_figure(bid, 0)
    assert v["limits"]["calls"] == 2 and "Grau" in v["figures"][0]["warnung"]


def test_retry_never_steals_budget_from_pages(make_service, story):
    svc, _ = make_service(FakeProvider(bad_first=100), max_calls=10)   # alles schlecht, 1 Figur + 8 Seiten = 9, 1 Reserve
    one = dict(story, figuren=story["figuren"][:1])
    bid = svc.create(["a", "b"], one)["id"]
    svc.paint_figure(bid, 0)
    svc.approve_figures(bid)
    svc.paint_pages(bid)
    v = svc.view(bid)
    assert all(p["file"] for p in v["pages"]), "jede Seite muss gemalt sein"
    assert v["limits"]["calls"] <= 10


def test_provider_error_is_reported_not_raised_in_background(make_service, story):
    class Boom(FakeProvider):
        def paint(self, *a, **k):
            raise DomainError("Gemini 500: kaputt")
    svc, _ = make_service(Boom())
    bid = svc.create(["a", "b"], story)["id"]
    v = svc.paint_figure(bid, 0)
    assert "kaputt" in v["error"] and v["busy"] is None
    assert v["limits"]["calls"] == 0, "ein fehlgeschlagener Aufruf darf das Limit nicht verbrauchen"


def test_busy_book_rejects_second_task(make_service, story):
    svc, _ = make_service()
    bid = svc.create(["a", "b"], story)["id"]
    svc._busy[bid] = "Figur 1 malen"
    with pytest.raises(DomainError, match="gerade gemalt"):
        svc.paint_figure(bid, 1)


def test_books_survive_restart(make_service, story):
    svc, cfg = make_service()
    bid = svc.create(["Lena", "Ben"], story)["id"]
    paint_all_figures(svc, bid)
    again = BookService(cfg, FakeProvider(), background=False)
    assert again.view(bid)["figures"][1]["file"]
    assert [b["id"] for b in again.list_books()] == [bid]
    again.approve_figures(bid)
    assert again.view(bid)["status"] == "seiten"


def test_unknown_or_unsafe_book_id(make_service):
    svc, _ = make_service()
    for bad in ("gibtsnicht", "../etc"):
        with pytest.raises(DomainError):
            svc.view(bad)


def test_second_pdf_is_landscape_images_only(make_service, story):
    svc, cfg = make_service()
    bid = svc.create(["a", "b"], story)["id"]
    paint_all_figures(svc, bid); svc.approve_figures(bid); svc.paint_pages(bid)
    v = svc.make_pdf(bid)
    assert v["pdf"] == "buch.pdf" and v["pdf_bilder"] == "bilder.pdf"
    p = cfg.books_dir / bid / "bilder.pdf"
    assert pages_in_pdf(p) == 8                          # nur die 8 Bilder, kein Titel, kein Ende
    box = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)", p.read_bytes())
    assert float(box.group(1)) > float(box.group(2))     # quer
    assert svc.reroll_page(bid, 0)["pdf_bilder"] is None


def test_figure_reroll_asks_for_a_different_look(make_service, story):
    svc, _ = make_service()
    bid = svc.create(["a", "b"], story)["id"]
    svc.paint_figure(bid, 0)
    first = svc.view(bid)["prompts"]["figur_1"]
    svc.paint_figure(bid, 0)
    second = svc.view(bid)["prompts"]["figur_1"]
    assert "DIFFERENT" not in first and "DIFFERENT" in second


def test_token_usage_and_cost_are_tracked(make_service, story):
    svc, cfg = make_service()
    bid = svc.create(["a", "b"], story)["id"]
    paint_all_figures(svc, bid); svc.approve_figures(bid); svc.paint_pages(bid)
    c = svc.view(bid)["cost"]
    assert c["tokensOut"] == 10 * 1290 and c["tokensIn"] == 10 * 300       # 2 Figuren + 8 Seiten
    pin, pout = cfg.image_prices()
    assert c["usdImages"] == round((c["tokensIn"] * pin + c["tokensOut"] * pout) / 1e6, 4)
    assert c["usd"] == c["usdImages"] and c["textTokensIn"] == 0           # ohne Textverbrauch nur Bilder


def test_price_override():
    from ausmalbuch.config import Config
    assert Config(image_model="gemini-3.1-flash-image").image_prices()[1] == 60.0
    assert Config(image_model="x", price_out=1.0).image_prices()[1] == 1.0


def test_text_usage_is_part_of_the_book_cost(make_service, story):
    svc, cfg = make_service()
    bid = svc.create(["a", "b"], story, {"in": 4000, "out": 2000})["id"]
    c = svc.view(bid)["cost"]
    tin, tout = cfg.text_prices()
    assert (c["textTokensIn"], c["textTokensOut"]) == (4000, 2000)
    assert c["usdText"] == round((4000 * tin + 2000 * tout) / 1e6, 4) and c["usd"] == c["usdText"]


def test_text_usage_garbage_is_ignored(make_service, story):
    svc, _ = make_service()
    c = svc.view(svc.create(["a", "b"], story, {"in": "x", "out": -5})["id"])["cost"]
    assert c["textTokensIn"] == 0 and c["textTokensOut"] == 0


class Recorder(FakeProvider):
    def paint(self, prompt, refs, label):
        self.last = (prompt, refs)
        return super().paint(prompt, refs, label)


def test_edited_description_is_painted_exactly_and_used_on_pages(make_service, story):
    fp = Recorder()
    svc, _ = make_service(fp)
    bid = svc.create(["a", "b"], story)["id"]
    paint_all_figures(svc, bid)
    v = svc.paint_figure(bid, 0, desc="  A dragon with a tall hat ", exact=True)
    assert v["story"]["figuren"][0]["beschreibung_en"] == "A dragon with a tall hat"
    assert "A dragon with a tall hat" in fp.last[0] and "DIFFERENT" not in fp.last[0]
    svc.approve_figures(bid); svc.paint_pages(bid)
    assert "Image 1 = Fridolin: A dragon with a tall hat" in fp.last[0]
    assert [name for name, _ in fp.last[1]] == ["Image 1 = Fridolin", "Image 2 = Nora"]


@pytest.mark.parametrize("bad", ["  ", 5, "x" * 1001])
def test_bad_description_is_rejected_without_cost(make_service, story, bad):
    svc, _ = make_service()
    bid = svc.create(["a", "b"], story)["id"]
    with pytest.raises(DomainError, match="Beschreibung"):
        svc.paint_figure(bid, 0, desc=bad)
    assert svc.view(bid)["limits"]["calls"] == 0
    with pytest.raises(DomainError, match="Beschreibung"):
        svc.create(["a", "b"], dict(story, figuren=[{"name": "F", "beschreibung_en": bad}]))


def test_failed_painting_keeps_the_old_description(make_service, story):
    class Boom(FakeProvider):
        def paint(self, *a, **k):
            raise DomainError("kaputt")
    svc, _ = make_service(Boom())
    bid = svc.create(["a", "b"], story)["id"]
    v = svc.paint_figure(bid, 0, desc="new text", exact=True)
    assert v["error"] and v["story"]["figuren"][0] == story["figuren"][0]
