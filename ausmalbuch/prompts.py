"""Alle Prompts an einem Ort. Reine Funktionen, keine Netzwerkaufrufe."""
import json
import random

from .config import DEFAULT_AGE, MAX_AGE, MIN_AGE, SCENES

# Je Altersstufe (bis und mit diesem Alter): Linien, Detailgrad, Hintergrund der Seiten, Textlänge pro Szene
AGE_LEVELS = [
    (4, "Extra thick, uniform, smooth black lines", "Very few, very large simple shapes, almost no details", "empty or minimal",
     "genau 1 kurzer Satz pro Szene, ganz einfache Wörter"),
    (6, "Thick, uniform, smooth black lines", "Large simple shapes with few details", "simple", "1-2 kurze Sätze pro Szene, einfache Wörter"),
    (8, "Medium-thick, uniform, smooth black lines", "Clear shapes with a moderate amount of detail and simple patterns", "a full scene",
     "2 Sätze pro Szene, einfache Wörter"),
    (MAX_AGE, "Medium-thin, uniform, smooth black lines", "Rich detail with patterns, textures drawn as outlines and smaller areas", "a detailed scene",
     "2-3 Sätze pro Szene, abwechslungsreiche Wörter"),
]


def clean_age(x) -> int:
    """Alter aus Browser oder altem Buch: fehlend oder ungültig = Standard, sonst auf den erlaubten Bereich begrenzt."""
    try:
        return min(MAX_AGE, max(MIN_AGE, int(x)))
    except (TypeError, ValueError, OverflowError):
        return DEFAULT_AGE


def story_age(story: dict) -> int:
    return clean_age((story.get("setup") or {}).get("alter"))


def _level(age: int) -> tuple:
    return next(x for x in AGE_LEVELS if age <= x[0])


def style_for(age: int) -> str:
    _, lines, detail, _, _ = _level(age)
    return (
        "Children's coloring book page. Clean black outline drawing on a pure white background. "
        f"{lines}, closed shapes, no shading, no hatching, no gray fills, no color. "
        f"{detail}, so a {age}-year-old can color it in. Friendly, rounded, cute style. "
        "No text, no letters, no numbers, no watermark, no border. Landscape 4:3, subject centered with white margin."
    )


GERUEST = [
    "Die Hauptfiguren werden am ersten Ort vorgestellt. Wetter und Tageszeit sind sichtbar.",
    "Alltag und ein Wunsch passend zum Thema. Begleiter und Lieblingsgegenstand kommen vor.",
    "Der Auslöser: das Artefakt 1 bringt das Thema in Gang.",
    "Der Aufbruch mit dem gewählten Fortbewegungsmittel zum zweiten Ort.",
    "Ein Hindernis oder eine Überraschung: Artefakt 2.",
    "Die Wendung: Artefakt 3.",
    "Die Lösung, bei der alles zusammenkommt: Artefakt 4.",
    "Das gute Ende, Heimkehr oder Feier, tröstlich.",
]
STAGES = [(1, 2), (3, 4), (5, 5), (6, 6), (7, 8)]   # Szenen (1-basiert), die je Stufe geschrieben werden
NEXT_OPT = [3, 5, 6, 7, None]                        # Szene, für die am Stufenende ein Artefakt gewählt wird
ARTEFACT_SCENES = [3, 5, 6, 7]
QUIRKS = ["a tuft of hair on the head", "a spotted pattern", "very big ears", "a curly tail", "round cheeks", "a patch over one eye",
          "a zigzag pattern on the body", "tiny feet", "a long neck", "fluffy fur", "a crooked smile", "freckles"]

POSES = ["sitting down", "standing on tiptoes", "waving with one paw or hand", "leaning to the side", "jumping happily", "sitting and looking up"]
LOOKS = ["a clearly different body shape (rounder or slimmer than a typical one)", "a different head shape and different ears",
         "a different facial expression and different eyes", "a very different silhouette with new proportions"]


def variation_hint() -> str:
    return (f"\n\nIMPORTANT: This is a new design attempt. Draw the same kind of character, but a clearly DIFFERENT look than a typical first attempt: "
            f"{random.choice(LOOKS)}; add {random.choice(QUIRKS)} (skip this if it does not suit this kind of character); pose: {random.choice(POSES)}. "
            "Keep everything stated in the character description, above all the species, clothing and accessories. Do not add other clothing or accessories.")


_STORY_SYSTEM = """Du bist Autor von Ausmalbüchern für ein Kind von @ALTER@ Jahren und baust die Geschichte Stück für Stück.
Regeln:
- Übernimm die Wahl der Kinder (Figuren, Thema, Orte, Dinge, Artefakte) treu. Erfinde nur Verbindendes dazu.
- Text: Hochdeutsch in Schweizer Rechtschreibung (kein ß, immer ss), @TEXT@, gut vorlesbar. Figuren mit ihren Namen nennen.
- Märchenhaft ist erlaubt, aber kein Blut, keine Gewalt. Das Ende ist gut oder tröstlich.
- "bild_en": englisch, ein einziger konkreter Moment, höchstens 40 Wörter: Vordergrund, Hintergrund, Pose und Gesichtsausdruck. Nenne jede sichtbare Figur mit ihrem Namen, exakt geschrieben wie in den Listen, nie nur "the main characters", "the fox" oder "his friend". Bei jeder Handlung und jedem gehaltenen Gegenstand muss klar sein, welche Figur gemeint ist. Aussehen, Kleidung und Merkmale der Hauptfiguren beschreibst du hier nicht, die stehen in "figuren".
- "objekte" pro Szene: die Namen (exakt wie in "nebenfiguren" und "gegenstaende") derer, die in genau diesem Bild zu sehen sein sollen. Nur was im Bild vorkommt, sonst leer.
- "figuren": genau die Hauptfiguren der Kinder, gleiche Namen, gleiche Reihenfolge, keine weiteren.
- "figuren.beschreibung_en": englisch, sehr konkret und sichtbar. Beginne mit der Art ("A fox ..."), nenne dann das von den Kindern gewählte Merkmal dieser Figur (z. B. den Hut), dann Körperform, Gliedmassen und Gesicht. Das Merkmal einer Figur darf nie bei einer anderen stehen. Keine weiteren Kleider oder Accessoires erfinden, nichts, was nicht zur Art passt. Keine Farben. Höchstens 50 Wörter. Gib jeder Figur einen eigenständigen Look.
- "nebenfiguren": Bekommt eine Nebenfigur in der Geschichte einen Namen, dann ist "name" genau dieser Name. "beschreibung_en" beginnt immer mit der Art ("A chick ..."). Hauptfiguren gehören nicht in diese Liste.
- "gegenstaende": Merkmale und Kleider der Hauptfiguren gehören nicht in diese Liste.
- "optionen": genau 3 Artefakte für die nächste Szene. Jede Option ist etwas, das ein Kind von @ALTER@ Jahren sofort versteht und das man gut zeichnen kann: ein konkreter Gegenstand, ein Tier oder ein Ereignis (höchstens 4 Wörter, einfache Alltagswörter, keine abstrakten oder erwachsenen Ideen wie «Erinnerung», «Plan», «Geheimnis»). Sie passen klar zu Thema, Ort und Figuren der bisherigen Geschichte, sind lustig oder spannend, untereinander deutlich verschieden (z. B. ein Gegenstand, ein Tier, ein Ereignis) und führen die Geschichte voran. Je ein passendes Emoji.
Antworte ausschliesslich mit JSON:
{"figuren":[{"name":str,"beschreibung_en":str}],"szenen":[{"text":str,"bild_en":str,"objekte":[str]}],"optionen":[{"emoji":str,"text":str}],
 "nebenfiguren":[{"name":str,"beschreibung_en":str}],"gegenstaende":[{"name":str,"beschreibung_en":str}],"titel":str}
"figuren" nur in Stufe 0. "optionen" nur wenn verlangt. "titel" nur in der letzten Stufe. "nebenfiguren" und "gegenstaende" immer vollständig (alles Wiederkehrende, auch Begleiter, Lieblingsgegenstand, Artefakte)."""


def story_system(age: int) -> str:
    return _STORY_SYSTEM.replace("@ALTER@", str(age)).replace("@TEXT@", _level(age)[4])


def setup_text(su: dict) -> str:
    figs = "; ".join(f"{f['name']} ({f['art']}, trägt/hat {f['merkmal']})" for f in su["figuren"])
    return (f"Hauptfiguren: {figs}\nThema: {su['thema']}\nErster Ort: {su['ort1']}\nZweiter Ort: {su['ort2']}\n"
            f"Wetter/Tageszeit: {su['wetter']}\nBegleiter: {su['begleiter']}\nFortbewegung: {su['fort']}\nLieblingsgegenstand: {su['lieb']}")


def step_prompt(state: dict) -> str:
    s = len(state["artefakte"])
    a, b = STAGES[s]
    p = "SETUP DER KINDER\n" + setup_text(state["setup"]) + "\n\nGERÜST (8 Szenen)\n" + "\n".join(f"{i + 1}. {g}" for i, g in enumerate(GERUEST))
    if state["artefakte"]:
        p += "\n\nGEWÄHLTE ARTEFAKTE\n" + "\n".join(f"Artefakt {i + 1} (Szene {NEXT_OPT[i]}): {x}" for i, x in enumerate(state["artefakte"]))
    if state["szenen"]:
        p += "\n\nBISHER GESCHRIEBEN (unveränderlich)\n" + "\n".join(f"{i + 1}. {x['text']}" for i, x in enumerate(state["szenen"]))
        p += "\n\nBisherige Figuren (unverändert übernehmen): " + json.dumps(state["figuren"], ensure_ascii=False)
    rejected = [str(x) for x in state.get("abgelehnt") or [] if x]
    if rejected:
        p += "\n\nDIESE OPTIONEN GEFALLEN DEN KINDERN NICHT, schlage völlig andere vor: " + ", ".join(rejected)
    p += f"\n\nAUFGABE (Stufe {s}): Schreibe genau die Szenen {a} bis {b}."
    if s == 0:
        p += f" Erfinde zuerst für jede Hauptfigur ein Aussehen. Ideen für Vielfalt (höchstens eine pro Figur, nur wenn sie zur Art passt): {', '.join(random.sample(QUIRKS, 3))}."
    p += (f" Schlage danach 3 Optionen für das Artefakt von Szene {NEXT_OPT[s]} vor." if NEXT_OPT[s]
          else " Das ist die letzte Stufe: gib auch den Buchtitel an.")
    return p


def figure_prompt(story: dict, i: int, style: str | None = None, variation: str | None = None) -> str:
    style = style or style_for(story_age(story))
    f = story["figuren"][i]
    return (f"{style}\n\nCharacter sheet: one main character, full body, friendly neutral pose, centered, nothing else in the picture.\n"
            f"Character: {f['name']}. {f['beschreibung_en']}\n"
            "The name is only for reference, do not write it in the picture." + (variation or ""))


def _in_scene(items: list[dict], scene: dict) -> list[dict]:
    """Nur Nebenfiguren/Gegenstände, die in dieser Szene im Bild vorkommen. Sonst malt die KI auch Dinge aus anderen Szenen mit."""
    if "objekte" in scene:
        wanted = {str(x).strip().lower() for x in scene["objekte"]}
        return [x for x in items if x["name"].strip().lower() in wanted]
    hay = (scene.get("text", "") + " " + scene.get("bild_en", "")).lower()      # ältere Bücher ohne Angabe
    return [x for x in items if x["name"].strip().lower() in hay]


def page_prompt(story: dict, i: int, style: str | None = None) -> str:
    style = style or style_for(story_age(story))
    figs = story["figuren"]
    sc = story["szenen"][i]
    main = {f["name"].strip().lower() for f in figs}       # Hauptfiguren nie zusätzlich als Nebenfigur aufführen
    side = [x for x in _in_scene(story.get("nebenfiguren", []), sc) if x["name"].strip().lower() not in main]
    others = "\n".join(f"- {x['name']}: {x['beschreibung_en']}" for x in side)
    objs = "\n".join(f"- {x['name']}: {x['beschreibung_en']}" for x in _in_scene(story.get("gegenstaende", []), sc))
    roster = "\n".join(f"- {ref_label(story, k)}: {f['beschreibung_en']}" for k, f in enumerate(figs))
    names = " and ".join(f["name"] for f in figs)
    if len(figs) > 1:
        intro = "Main characters, each with its own attached character sheet"
        rule = (f'"The main characters" means {names}. Draw exactly these characters (same face, body shape and features as on their sheets). '
                "Clothing, accessories and special features belong only to the character they are listed with: never swap, share or copy them between characters.")
    else:
        intro = "Main character, with the attached character sheet"
        rule = f'"The main character" means {names}. Draw exactly this character (same face, body shape and features as on the sheet).'
    return (f"{style}\n\n{intro}:\n{roster}\n{rule} If a text and a sheet differ, the sheet decides.\n\n"
            f"Scene {i + 1} of {SCENES}: {sc['bild_en']}\nBackground: {_level(story_age(story))[3]}."
            + (f"\nOther characters in this scene:\n{others}" if others else "") + (f"\nObjects in this scene:\n{objs}" if objs else "")
            + "\nDraw only what is named in this scene. Do not add any other characters or objects. Names are only for reference, do not write them in the picture.")


def ref_label(story: dict, i: int) -> str:
    """Gleiche Bezeichnung im Prompt und direkt vor dem Referenzbild, damit Name und Bild sicher zusammengehören."""
    return f"Image {i + 1} = {story['figuren'][i]['name']}"
