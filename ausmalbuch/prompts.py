"""Alle Prompts an einem Ort. Reine Funktionen, keine Netzwerkaufrufe."""
import json
import random

from .config import SCENES

STYLE = (
    "Children's coloring book page. Clean black outline drawing on a pure white background. "
    "Thick, uniform, smooth black lines, closed shapes, no shading, no hatching, no gray fills, no color. "
    "Large simple shapes with few details, so a 5-year-old can color it in. Friendly, rounded, cute style. "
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
         "a different facial expression and a different outfit or accessory", "a very different silhouette with new proportions"]


def variation_hint() -> str:
    return (f"\n\nIMPORTANT: This is a new design attempt. Draw the same kind of character, but a clearly DIFFERENT look than a typical first attempt: "
            f"{random.choice(LOOKS)}; add {random.choice(QUIRKS)}; pose: {random.choice(POSES)}.")


STORY_SYSTEM = """Du bist Autor von Ausmalbüchern für Kinder von 5 bis 8 Jahren und baust die Geschichte Stück für Stück.
Regeln:
- Übernimm die Wahl der Kinder (Figuren, Thema, Orte, Dinge, Artefakte) treu. Erfinde nur Verbindendes dazu.
- Text: Hochdeutsch in Schweizer Rechtschreibung (kein ß, immer ss), 1-2 kurze Sätze pro Szene, einfache Wörter, gut vorlesbar. Figuren mit ihren Namen nennen.
- Märchenhaft ist erlaubt, aber kein Blut, keine Gewalt. Das Ende ist gut oder tröstlich.
- "bild_en": englisch, ein einziger konkreter Moment, höchstens 40 Wörter: Vordergrund, Hintergrund, Pose und Gesichtsausdruck. Hauptfiguren nennst du "the main characters" oder bei einer Figur "the main character". Nebenfiguren und Gegenstände beschreibst du in jeder Szene gleich wie in den Listen.
- "objekte" pro Szene: die Namen (exakt wie in "nebenfiguren" und "gegenstaende") derer, die in genau diesem Bild zu sehen sein sollen. Nur was im Bild vorkommt, sonst leer.
- "figuren.beschreibung_en": englisch, sehr konkret und sichtbar (Körperform, Gliedmassen, Gesicht, Merkmale). Keine Farben. Höchstens 50 Wörter. Gib jeder Figur einen eigenständigen, leicht ungewöhnlichen Look.
- "optionen": genau 3 Artefakte für die nächste Szene. Jede Option ist etwas, das ein Kind von 5 Jahren sofort versteht und das man gut zeichnen kann: ein konkreter Gegenstand, ein Tier oder ein Ereignis (höchstens 4 Wörter, einfache Alltagswörter, keine abstrakten oder erwachsenen Ideen wie «Erinnerung», «Plan», «Geheimnis»). Sie passen klar zu Thema, Ort und Figuren der bisherigen Geschichte, sind lustig oder spannend, untereinander deutlich verschieden (z. B. ein Gegenstand, ein Tier, ein Ereignis) und führen die Geschichte voran. Je ein passendes Emoji.
Antworte ausschliesslich mit JSON:
{"figuren":[{"name":str,"beschreibung_en":str}],"szenen":[{"text":str,"bild_en":str,"objekte":[str]}],"optionen":[{"emoji":str,"text":str}],
 "nebenfiguren":[{"name":str,"beschreibung_en":str}],"gegenstaende":[{"name":str,"beschreibung_en":str}],"titel":str}
"figuren" nur in Stufe 0. "optionen" nur wenn verlangt. "titel" nur in der letzten Stufe. "nebenfiguren" und "gegenstaende" immer vollständig (alles Wiederkehrende, auch Begleiter, Lieblingsgegenstand, Artefakte)."""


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
        p += f" Erfinde zuerst für jede Hauptfigur ein Aussehen. Variationsimpuls für Vielfalt: {', '.join(random.sample(QUIRKS, 3))}."
    p += (f" Schlage danach 3 Optionen für das Artefakt von Szene {NEXT_OPT[s]} vor." if NEXT_OPT[s]
          else " Das ist die letzte Stufe: gib auch den Buchtitel an.")
    return p


def figure_prompt(story: dict, i: int, style: str = STYLE, variation: str | None = None) -> str:
    return (f"{style}\n\nCharacter sheet: one main character, full body, friendly neutral pose, centered, nothing else in the picture.\n"
            f"Character: {story['figuren'][i]['beschreibung_en']}" + (variation or ""))


def _in_scene(items: list[dict], scene: dict) -> list[dict]:
    """Nur Nebenfiguren/Gegenstände, die in dieser Szene im Bild vorkommen. Sonst malt die KI auch Dinge aus anderen Szenen mit."""
    if "objekte" in scene:
        wanted = {str(x).strip().lower() for x in scene["objekte"]}
        return [x for x in items if x["name"].strip().lower() in wanted]
    hay = (scene.get("text", "") + " " + scene.get("bild_en", "")).lower()      # ältere Bücher ohne Angabe
    return [x for x in items if x["name"].strip().lower() in hay]


def page_prompt(story: dict, i: int, style: str = STYLE) -> str:
    n = len(story["figuren"])
    plural = n > 1
    sc = story["szenen"][i]
    others = "\n".join(f"- {x['name']}: {x['beschreibung_en']}" for x in _in_scene(story.get("nebenfiguren", []), sc))
    objs = "\n".join(f"- {x['name']}: {x['beschreibung_en']}" for x in _in_scene(story.get("gegenstaende", []), sc))
    return (f"{style}\n\nThe attached image{'s are' if plural else ' is'} the character sheet{'s' if plural else ''} of the main character{'s' if plural else ''}. "
            f"Draw exactly {'these characters' if plural else 'this character'} (same face, body shape and features) in this scene.\n"
            f"Scene {i + 1} of {SCENES}: {story['szenen'][i]['bild_en']}"
            + (f"\nOther characters in this scene:\n{others}" if others else "") + (f"\nObjects in this scene:\n{objs}" if objs else "")
            + "\nDraw only what is named in this scene. Do not add any other characters or objects.")
