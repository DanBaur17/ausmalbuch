import pytest

from ausmalbuch.errors import DomainError
from ausmalbuch.fake import FakeProvider
from ausmalbuch.prompts import figure_prompt, page_prompt, step_prompt, story_system, style_for
from ausmalbuch.story import new_state, story_step
from .conftest import SETUP, full_story


def test_story_has_eight_scenes_and_title(story):
    assert len(story["szenen"]) == 8
    assert story["titel"]
    assert [f["name"] for f in story["figuren"]] == ["Fridolin", "Nora"]
    assert len(story["artefakte"]) == 4


def test_stage_one_only_after_stage_zero():
    st = new_state(SETUP)
    st["artefakte"] = ["ein Schlüssel"]          # Stufe 1 ohne Stufe 0 überspringen
    with pytest.raises(DomainError):
        story_step(FakeProvider(), st)


def test_too_many_artefacts_rejected(story):
    story["artefakte"] = story["artefakte"] + ["noch eins"]
    with pytest.raises(DomainError):
        story_step(FakeProvider(), story)


def test_wrong_scene_count_from_model_is_rejected():
    class Broken(FakeProvider):
        def write_stage(self, state):
            r = super().write_stage(state)
            r["szenen"] = r["szenen"][:1]
            return r
    with pytest.raises(DomainError):
        story_step(Broken(), new_state(SETUP))


def test_step_prompt_contains_choices_and_written_scenes(story):
    st = dict(story)
    st["artefakte"] = story["artefakte"][:2]
    st["szenen"] = story["szenen"][:4]
    p = step_prompt(st)
    assert "Fridolin" in p and story["artefakte"][0] in p and "Stufe 2" in p and "Schreibe genau die Szenen 5 bis 5" in p
    assert story["szenen"][0]["text"] in p


def test_page_prompt_has_style_scene_and_references(story):
    p = page_prompt(story, 2)
    assert p.startswith(style_for(5)) and "Scene 3 of 8" in p and "these characters" in p
    assert "Objects in this scene" in p


def test_single_figure_prompt_wording():
    s = full_story(setup={**SETUP, "figuren": SETUP["figuren"][:1]})
    assert "this character" in page_prompt(s, 0)
    assert "no color" in figure_prompt(s, 0)


def test_custom_style_is_used(story):
    assert page_prompt(story, 0, style="MEIN STIL").startswith("MEIN STIL")


def test_rejected_options_are_passed_on_and_not_kept():
    from ausmalbuch.fake import FakeProvider
    from ausmalbuch.prompts import step_prompt
    from ausmalbuch.story import new_state, story_step
    su = {"figuren": [{"art": "Fuchs", "name": "Fuchsli", "merkmal": "einen Schal"}], "thema": "t", "ort1": "o1", "ort2": "o2",
          "wetter": "w", "begleiter": "b", "fort": "f", "lieb": "l"}
    st = new_state(su)
    assert "GEFALLEN DEN KINDERN NICHT" not in step_prompt(st)
    st["abgelehnt"] = ["ein Schlüssel", "eine Karte"]
    assert "ein Schlüssel, eine Karte" in step_prompt(st)
    assert "abgelehnt" not in story_step(FakeProvider(), st)["state"]


def test_page_prompt_lists_only_objects_of_the_scene():
    from ausmalbuch.prompts import page_prompt
    story = {"figuren": [{"name": "Fuchsli", "beschreibung_en": "fox"}],
             "nebenfiguren": [{"name": "Hund", "beschreibung_en": "dog"}],
             "gegenstaende": [{"name": "Ballon", "beschreibung_en": "balloon"}, {"name": "Spieluhr", "beschreibung_en": "music box"}],
             "szenen": [{"text": "a", "bild_en": "b", "objekte": ["Ballon"]}, {"text": "Am Hof", "bild_en": "farm", "objekte": []},
                        {"text": "Die Spieluhr klingt.", "bild_en": "a music box plays"}]}
    p0, p1, p2 = (page_prompt(story, i) for i in range(3))
    assert "balloon" in p0 and "music box" not in p0 and "dog" not in p0
    assert "balloon" not in p1 and "Objects in this scene" not in p1
    assert "music box" in p2 and "balloon" not in p2        # Rückfall: Namenssuche im Szenentext


def test_rejected_options_tolerate_garbage():
    from ausmalbuch.prompts import step_prompt
    from ausmalbuch.story import new_state
    st = new_state({"figuren": [{"art": "Fuchs", "name": "F", "merkmal": "m"}], "thema": "t", "ort1": "a", "ort2": "b",
                    "wetter": "w", "begleiter": "b", "fort": "f", "lieb": "l"})
    st["abgelehnt"] = [None, "ein Ball"]
    assert "ein Ball" in step_prompt(st) and "None" not in step_prompt(st)


def test_new_options_at_every_stage():
    """Bei jeder der vier Artefakt-Stufen: mehrfach «Andere Vorschläge» (wie die Oberfläche: Zustand vor dem Schritt + abgelehnte Optionen), dann wählen."""
    from ausmalbuch.fake import FakeProvider
    from ausmalbuch.story import new_state, story_step
    from tests.conftest import SETUP
    fp, st, stages = FakeProvider(), new_state(SETUP), 0
    while True:
        prev = {**st}
        r = story_step(fp, st)
        for _ in range(3):
            shown = [o["text"] for o in r["optionen"]]
            if not shown:
                break
            again = {**prev, "abgelehnt": [*prev.get("abgelehnt", []), *shown]}
            r = story_step(fp, again)
            assert "abgelehnt" not in r["state"] and len(r["optionen"]) == 3
            prev = again
        st = r["state"]
        if r["fertig"]:
            break
        st["artefakte"] = st["artefakte"] + [r["optionen"][0]["text"]]
        stages += 1
    assert stages == 4


def test_page_prompt_ties_name_description_and_image_together(story):
    p = page_prompt(story, 0)
    for k, f in enumerate(story["figuren"]):
        assert f"- Image {k + 1} = {f['name']}: {f['beschreibung_en']}" in p
    assert '"The main characters" means Fridolin and Nora' in p and "never swap" in p


def test_main_character_is_not_listed_again_as_side_character(story):
    story["nebenfiguren"] = [{"name": "nora", "beschreibung_en": "WRONG OWL"}, {"name": "Piep", "beschreibung_en": "A chick"}]
    story["szenen"][0]["objekte"] = ["Nora", "Piep"]
    p = page_prompt(story, 0)
    assert "WRONG OWL" not in p and "- Piep: A chick" in p


def test_figure_prompt_has_name_and_variation_keeps_accessories(story):
    from ausmalbuch.prompts import LOOKS, variation_hint
    assert "Character: Nora. " in figure_prompt(story, 1)
    assert "species, clothing and accessories" in variation_hint() and not any("accessor" in x or "outfit" in x for x in LOOKS)


class Figures(FakeProvider):
    def __init__(self, figs):
        super().__init__()
        self.figs = figs

    def write_stage(self, state):
        return {**super().write_stage(state), "figuren": self.figs}


def test_swapped_figures_are_sorted_by_name():
    figs = [{"name": "nora", "beschreibung_en": "owl"}, {"name": "Fridolin", "beschreibung_en": "dragon"}, {"name": "Piep", "beschreibung_en": "chick"}]
    got = story_step(Figures(figs), new_state(SETUP))["state"]["figuren"]
    assert [(f["name"], f["beschreibung_en"]) for f in got] == [("Fridolin", "dragon"), ("Nora", "owl")]


def test_misspelled_figure_name_is_matched_without_stealing():
    figs = [{"name": "Nora", "beschreibung_en": "owl"}, {"name": "Frido", "beschreibung_en": "dragon"}]
    got = story_step(Figures(figs), new_state(SETUP))["state"]["figuren"]
    assert [f["beschreibung_en"] for f in got] == ["dragon", "owl"]


def test_missing_figure_is_reported_by_name():
    with pytest.raises(DomainError, match="Nora"):
        story_step(Figures([{"name": "Fridolin", "beschreibung_en": "dragon"}]), new_state(SETUP))


def test_later_stages_cannot_change_figures():
    st = story_step(FakeProvider(), new_state(SETUP))["state"]
    st["artefakte"] = ["ein Schlüssel"]
    assert story_step(Figures([{"name": "Nora", "beschreibung_en": "changed"}]), st)["state"]["figuren"] == st["figuren"]


def test_age_reaches_figure_page_and_story_prompts():
    young, old = (full_story(setup={**SETUP, "alter": n}) for n in (3, 9))
    for make in (figure_prompt, page_prompt):
        assert "3-year-old" in make(young, 0) and "Extra thick" in make(young, 0)
        assert "9-year-old" in make(old, 0) and "Rich detail" in make(old, 0)
    assert "Kind von 9 Jahren" in story_system(9) and "2-3 Sätze" in story_system(9) and "@" not in story_system(9)


@pytest.mark.parametrize("given,used", [(None, 5), ("7", 7), ("x", 5), (1, 3), (99, 10), ([], 5), (float("inf"), 5)])
def test_age_is_cleaned(given, used):
    from ausmalbuch.prompts import clean_age
    assert clean_age(given) == used


def test_every_age_has_a_style():
    assert len({style_for(n) for n in range(3, 11)}) == 8


def test_background_is_only_asked_for_on_pages():
    s = full_story(setup={**SETUP, "alter": 9})
    assert "Background: a detailed scene." in page_prompt(s, 0) and "ackground scene" not in figure_prompt(s, 0) and "Background:" not in figure_prompt(s, 0)
