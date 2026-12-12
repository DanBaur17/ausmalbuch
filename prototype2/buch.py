#!/usr/bin/env python3
"""PROTOTYP 2 (Wegwerfcode): Kinder wählen Kacheln -> Gemini baut die Geschichte Stück für Stück -> Bilder -> PDF.

  python buch.py serve            Kinder-Oberfläche auf http://localhost:8000
  python buch.py demo             Demo ohne Oberfläche (wählt immer die erste Option)
  python buch.py models           verfügbare Gemini-Modelle auflisten
  Zusatz: --fake  Platzhalterbilder und Textschablonen, kein Key, keine Kosten (auch automatisch ohne Key)

Config per Umgebungsvariable: GEMINI_API_KEY, TEXT_MODEL, IMAGE_MODEL, MAX_IMAGE_CALLS
Ergebnis pro Buch: out/<id>/{storyboard.json, prompts.md, figur_N.png, seite_N.png, buch.pdf}
"""
import base64, datetime, io, json, os, random, re, sys, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageOps
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

HERE = Path(__file__).parent
OUT = HERE / "out"
KEY = os.environ.get("GEMINI_API_KEY", "")
TEXT_MODEL = os.environ.get("TEXT_MODEL", "gemini-2.5-flash")
IMAGE_MODEL = os.environ.get("IMAGE_MODEL", "gemini-2.5-flash-image")
MAX_IMAGE_CALLS = int(os.environ.get("MAX_IMAGE_CALLS", "12"))
FAKE = "--fake" in sys.argv or not KEY
SCENES = 8

# ---------------------------------------------------------------- Katalog (Kacheln: emoji, text)
def T(*pairs): return [{"e": e, "t": t} for e, t in pairs]
CATALOG = {
    "darsteller": T(("🦊", "Fuchs"), ("🐰", "Hase"), ("🐻", "Bär"), ("🐱", "Katze"), ("🐶", "Hund"), ("🐿️", "Eichhörnchen"),
                    ("🦉", "Eule"), ("🐸", "Frosch"), ("🐲", "Drache"), ("🐘", "Elefant"), ("🐧", "Pinguin"), ("🐭", "Maus"),
                    ("👧", "Mädchen"), ("👦", "Junge"), ("🛡️", "Ritter"), ("🧙", "Zauberer")),
    "merkmal": T(("🎩", "einen Hut"), ("🧣", "einen Schal"), ("👓", "eine Brille"), ("🦋", "Flügel"), ("👑", "eine Krone"), ("🎒", "einen Rucksack")),
    "thema": T(("🔍", "etwas suchen und finden"), ("🗺️", "eine grosse Reise"), ("🤝", "einen Freund finden"),
               ("🏁", "ein Wettrennen"), ("✨", "etwas Magisches erleben"), ("🆘", "jemanden retten")),
    "ort": T(("🌲", "im Wald"), ("🌊", "am Meer"), ("⛰️", "in den Bergen"), ("🚜", "auf dem Bauernhof"),
             ("🚀", "im Weltall"), ("🏰", "im Schloss"), ("🌴", "im Dschungel"), ("🏙️", "in der Stadt")),
    "wetter": T(("☀️", "sonniger Morgen"), ("🌧️", "Regen"), ("❄️", "Schnee"), ("🌙", "Mondnacht"), ("🌅", "Sonnenuntergang")),
    "begleiter": T(("🦋", "ein Schmetterling"), ("🐞", "ein Marienkäfer"), ("🐟", "ein Fisch"), ("🐥", "ein Küken"), ("➖", "kein Begleiter")),
    "fort": T(("🥾", "zu Fuss"), ("⛵", "mit dem Boot"), ("🎈", "mit dem Ballon"), ("🚲", "mit dem Fahrrad"), ("🚂", "mit dem Zug")),
    "lieb": T(("🏮", "eine Laterne"), ("🔭", "ein Fernrohr"), ("🍰", "ein Kuchen"), ("⚽", "ein Ball"), ("🪄", "ein Zauberstab")),
}

# ---------------------------------------------------------------- Prompts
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
STAGES = [(1, 2), (3, 4), (5, 5), (6, 6), (7, 8)]   # Szenen (1-basiert), die in Stufe s geschrieben werden
NEXT_OPT = [3, 5, 6, 7, None]                        # Szene, für die am Ende der Stufe ein Artefakt gewählt wird
QUIRKS = ["a tuft of hair on the head", "a spotted pattern", "very big ears", "a curly tail", "round cheeks", "a patch over one eye",
          "a zigzag pattern on the body", "tiny feet", "a long neck", "fluffy fur", "a crooked smile", "freckles"]

STORY_SYSTEM = """Du bist Autor von Ausmalbüchern für Kinder von 5 bis 8 Jahren und baust die Geschichte Stück für Stück.
Regeln:
- Übernimm die Wahl der Kinder (Figuren, Thema, Orte, Dinge, Artefakte) treu. Erfinde nur Verbindendes dazu.
- Text: Hochdeutsch in Schweizer Rechtschreibung (kein ß, immer ss), 1-2 kurze Sätze pro Szene, einfache Wörter, gut vorlesbar. Figuren mit ihren Namen nennen.
- Märchenhaft ist erlaubt, aber kein Blut, keine Gewalt. Das Ende ist gut oder tröstlich.
- "bild_en": englisch, ein einziger konkreter Moment, höchstens 40 Wörter: Vordergrund, Hintergrund, Pose und Gesichtsausdruck. Hauptfiguren nennst du "the main characters" oder bei einer Figur "the main character". Nebenfiguren und Gegenstände beschreibst du in jeder Szene gleich wie in den Listen.
- "figuren.beschreibung_en": englisch, sehr konkret und sichtbar (Körperform, Gliedmassen, Gesicht, Merkmale). Keine Farben. Höchstens 50 Wörter. Gib jeder Figur einen eigenständigen, leicht ungewöhnlichen Look.
- "optionen": genau 3 Artefakte für die nächste Szene. Konkrete sichtbare Dinge oder kurze Ideen (höchstens 4 Wörter), passend zur bisherigen Geschichte, überraschend, untereinander verschieden, kindgerecht. Je ein passendes Emoji.
Antworte ausschliesslich mit JSON:
{"figuren":[{"name":str,"beschreibung_en":str}],"szenen":[{"text":str,"bild_en":str}],"optionen":[{"emoji":str,"text":str}],
 "nebenfiguren":[{"name":str,"beschreibung_en":str}],"gegenstaende":[{"name":str,"beschreibung_en":str}],"titel":str}
"figuren" nur in Stufe 0. "optionen" nur wenn verlangt. "titel" nur in der letzten Stufe. "nebenfiguren" und "gegenstaende" immer vollständig (alles Wiederkehrende, auch Begleiter, Lieblingsgegenstand, Artefakte)."""


def setup_text(su):
    figs = "; ".join(f"{f['name']} ({f['art']}, trägt/hat {f['merkmal']})" for f in su["figuren"])
    return (f"Hauptfiguren: {figs}\nThema: {su['thema']}\nErster Ort: {su['ort1']}\nZweiter Ort: {su['ort2']}\nWetter/Tageszeit: {su['wetter']}\n"
            f"Begleiter: {su['begleiter']}\nFortbewegung: {su['fort']}\nLieblingsgegenstand: {su['lieb']}")


def step_prompt(st):
    s = len(st["artefakte"]); a, b = STAGES[s]
    p = "SETUP DER KINDER\n" + setup_text(st["setup"]) + "\n\nGERÜST (8 Szenen)\n" + "\n".join(f"{i + 1}. {g}" for i, g in enumerate(GERUEST))
    if st["artefakte"]:
        p += "\n\nGEWÄHLTE ARTEFAKTE\n" + "\n".join(f"Artefakt {i + 1} (Szene {NEXT_OPT[i]}): {x}" for i, x in enumerate(st["artefakte"]))
    if st["szenen"]:
        p += "\n\nBISHER GESCHRIEBEN (unveränderlich)\n" + "\n".join(f"{i + 1}. {x['text']}" for i, x in enumerate(st["szenen"]))
        p += "\n\nBisherige Figuren (unverändert übernehmen): " + json.dumps(st["figuren"], ensure_ascii=False)
    p += f"\n\nAUFGABE (Stufe {s}): Schreibe genau die Szenen {a} bis {b}."
    if s == 0:
        p += f" Erfinde zuerst für jede Hauptfigur ein Aussehen. Variationsimpuls für Vielfalt: {', '.join(random.sample(QUIRKS, 3))}."
    p += (f" Schlage danach 3 Optionen für das Artefakt von Szene {NEXT_OPT[s]} vor." if NEXT_OPT[s]
          else " Das ist die letzte Stufe: gib auch den Buchtitel an.")
    return p


def figure_prompt(story, i):
    return (f"{STYLE}\n\nCharacter sheet: one main character, full body, friendly neutral pose, centered, nothing else in the picture.\n"
            f"Character: {story['figuren'][i]['beschreibung_en']}")


def page_prompt(story, i):
    s, n = story["szenen"][i], len(story["figuren"])
    others = "\n".join(f"- {x['name']}: {x['beschreibung_en']}" for x in story.get("nebenfiguren", []))
    objs = "\n".join(f"- {x['name']}: {x['beschreibung_en']}" for x in story.get("gegenstaende", []))
    return (f"{STYLE}\n\nThe attached image{'s are' if n > 1 else ' is'} the character sheet{'s' if n > 1 else ''} of the main character{'s' if n > 1 else ''}. "
            f"Draw exactly {'these characters' if n > 1 else 'this character'} (same face, body shape and features) in this scene.\n"
            f"Scene {i + 1} of {SCENES}: {s['bild_en']}"
            + (f"\nOther recurring characters:\n{others}" if others else "") + (f"\nRecurring objects:\n{objs}" if objs else ""))


# ---------------------------------------------------------------- Gemini
def gemini(model, parts, cfg=None, system=None):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {"contents": [{"role": "user", "parts": parts}]}
    if system: body["systemInstruction"] = {"parts": [{"text": system}]}
    if cfg: body["generationConfig"] = cfg
    for attempt in range(3):
        r = requests.post(url, headers={"x-goog-api-key": KEY}, json=body, timeout=180)
        if r.status_code in (429, 500, 503) and attempt < 2:
            time.sleep(5 * (attempt + 1)); continue
        if r.status_code != 200: raise RuntimeError(f"Gemini {r.status_code}: {r.text[:500]}")
        return r.json()


class Budget:
    def __init__(self, n): self.n, self.used = n, 0
    def spend(self):
        if self.used >= self.n: raise RuntimeError(f"Bild-Limit erreicht ({self.n} Aufrufe)")
        self.used += 1


def real_image(prompt, refs, budget):
    budget.spend()
    parts = [{"text": prompt}] + [{"inlineData": {"mimeType": "image/png", "data": base64.b64encode(r).decode()}} for r in refs]
    try:
        data = gemini(IMAGE_MODEL, parts, {"responseModalities": ["TEXT", "IMAGE"], "imageConfig": {"aspectRatio": "4:3"}})
    except RuntimeError as e:
        if "400" not in str(e): raise
        data = gemini(IMAGE_MODEL, parts, {"responseModalities": ["TEXT", "IMAGE"]})
    cand = (data.get("candidates") or [{}])[0]
    for p in (cand.get("content") or {}).get("parts", []):
        d = p.get("inlineData") or p.get("inline_data")
        if d: return base64.b64decode(d["data"])
    raise RuntimeError("Gemini lieferte kein Bild: " + json.dumps(cand)[:400])


# ---------------------------------------------------------------- Geschichte in Stufen
FAKE_OPTS = [[("🗝️", "ein goldener Schlüssel"), ("🗺️", "eine alte Karte"), ("📜", "ein geheimer Brief")],
             [("🌉", "eine wackelige Brücke"), ("🌫️", "dichter Nebel"), ("🕳️", "ein tiefes Loch")],
             [("🪁", "ein bunter Drache"), ("🔔", "eine Zauberglocke"), ("🌈", "ein Regenbogen")],
             [("🎶", "ein Lied"), ("🧺", "ein Korb voller Beeren"), ("💡", "eine grosse Idee")]]


def fake_step(st):
    su, s, art = st["setup"], len(st["artefakte"]), st["artefakte"]
    names = " und ".join(f["name"] for f in su["figuren"])
    sc = [f"{names} leben {su['ort1']}. Es ist {su['wetter']}.", f"{names} haben {su['begleiter']} und {su['lieb']} dabei. Sie wollen {su['thema']}.",
          f"Da finden sie: {art[0] if art else ''}.", f"Sie reisen {su['fort']} zu einem neuen Ort: {su['ort2']}.",
          f"Aber dann: {art[1] if len(art) > 1 else ''}.", f"Die Wendung: {art[2] if len(art) > 2 else ''}.",
          f"Die Lösung: {art[3] if len(art) > 3 else ''}.", "Am Ende sind alle glücklich und müde."]
    a, b = STAGES[s]
    out = {"szenen": [{"text": sc[i - 1], "bild_en": sc[i - 1]} for i in range(a, b + 1)],
           "nebenfiguren": [{"name": su["begleiter"], "beschreibung_en": su["begleiter"]}], "gegenstaende": [{"name": x, "beschreibung_en": x} for x in art]}
    if s == 0: out["figuren"] = [{"name": f["name"], "beschreibung_en": f"{f['art']}, {f['merkmal']}, friendly"} for f in su["figuren"]]
    if NEXT_OPT[s]: out["optionen"] = [{"emoji": e, "text": t} for e, t in FAKE_OPTS[s]]
    else: out["titel"] = f"{names} und das grosse Abenteuer"
    return out


def story_step(st):
    """st = {setup, artefakte, szenen, figuren, nebenfiguren, gegenstaende}. Gibt neuen st + optionen + fertig zurück."""
    s = len(st["artefakte"])
    if s >= len(STAGES): raise RuntimeError("Zu viele Artefakte")
    if FAKE: r = fake_step(st)
    else:
        data = gemini(TEXT_MODEL, [{"text": step_prompt(st)}], {"responseMimeType": "application/json"}, STORY_SYSTEM)
        r = json.loads(re.sub(r"^```(?:json)?|```$", "", data["candidates"][0]["content"]["parts"][0]["text"].strip()).strip())
    a, b = STAGES[s]
    if len(r.get("szenen", [])) != b - a + 1: raise RuntimeError(f"Stufe {s}: {len(r.get('szenen', []))} statt {b - a + 1} Szenen")
    new = dict(st); new["szenen"] = st["szenen"] + r["szenen"]
    new["figuren"] = r.get("figuren") or st["figuren"]
    for k in ("nebenfiguren", "gegenstaende"): new[k] = r.get(k, st.get(k, []))
    if r.get("titel"): new["titel"] = r["titel"]
    return {"state": new, "optionen": r.get("optionen", [])[:3], "fertig": NEXT_OPT[s] is None}


# ---------------------------------------------------------------- Bilder und PDF
def fake_image(seed, label):
    W, H = 1600, 1200
    im = Image.new("L", (W, H), 255); d = ImageDraw.Draw(im); k = seed * 7 % 5; w = 10
    d.ellipse((1180, 80 + k * 10, 1340, 240 + k * 10), outline=0, width=w); d.arc((0, 850, 1600, 1500), 180, 360, fill=0, width=w)
    d.line((0, 1000, 1600, 1000), fill=0, width=w); d.ellipse((560, 640, 1040, 960), outline=0, width=w); d.ellipse((620, 340, 980, 700), outline=0, width=w)
    d.ellipse((720, 470, 760, 510), fill=0); d.ellipse((840, 470, 880, 510), fill=0); d.arc((720, 520, 880, 620), 20, 160, fill=0, width=w)
    d.polygon([(640, 380), (660, 260), (740, 340)], outline=0, width=w); d.polygon([(860, 340), (940, 260), (960, 380)], outline=0, width=w)
    d.text((20, 1170), label, fill=150); b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()


def lineart(png):
    """Erzwingt reine Schwarz-Weiss-Linien, damit nichts Graues den Drucker füllt."""
    im = ImageOps.autocontrast(Image.open(io.BytesIO(png)).convert("L")).point(lambda p: 255 if p > 170 else 0)
    if im.width > 1800: im = im.resize((1800, round(im.height * 1800 / im.width)), Image.LANCZOS)
    b = io.BytesIO(); im.convert("L").save(b, "PNG"); return b.getvalue()


def paint(story, kids, outdir, log=print, on_image=lambda *a: None):
    outdir.mkdir(parents=True, exist_ok=True)
    budget, prompts = Budget(MAX_IMAGE_CALLS), []
    (outdir / "storyboard.json").write_text(json.dumps(story, ensure_ascii=False, indent=2))

    def img(prompt, refs, seed, label, fname):
        log(f"Male: {label} …")
        raw = fake_image(seed, label) if FAKE else real_image(prompt, refs, budget)
        png = lineart(raw); (outdir / fname).write_bytes(png)
        prompts.append(f"## {label}\n\n```\n{prompt}\n```\n")
        (outdir / "prompts.md").write_text(f"# Prompts (Text: {TEXT_MODEL}, Bild: {IMAGE_MODEL}, fake={FAKE})\n\n## System-Prompt Geschichte\n\n```\n{STORY_SYSTEM}\n```\n\n" + "\n".join(prompts))
        on_image(label, fname, prompt); return png

    figs = [img(figure_prompt(story, i), [], i, f"Figurenkarte {story['figuren'][i]['name']}", f"figur_{i + 1}.png") for i in range(len(story["figuren"]))]
    for i in range(SCENES): img(page_prompt(story, i), figs, i + 3, f"Seite {i + 1}", f"seite_{i + 1}.png")
    build_pdf(story, kids, outdir, len(figs)); log(f"Fertig. Bildaufrufe: {budget.used}/{budget.n}")


def pick_font():
    for r, b in [(HERE / "fonts/Andika-Regular.ttf", HERE / "fonts/Andika-Bold.ttf"),
                 ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
                 ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")]:
        if Path(r).exists() and Path(b).exists():
            pdfmetrics.registerFont(TTFont("F", str(r))); pdfmetrics.registerFont(TTFont("FB", str(b))); return "F", "FB"
    return "Helvetica", "Helvetica-Bold"


def build_pdf(story, kids, outdir, nfig):
    F, FB = pick_font(); W, H = 210 * mm, 297 * mm; M = 15 * mm
    c = canvas.Canvas(str(outdir / "buch.pdf"), pagesize=(W, H)); c.setTitle(story["titel"])

    def image(fname, y_top, max_h):
        im = ImageReader(str(outdir / fname)); iw, ih = im.getSize(); w = W - 2 * M; h = w * ih / iw
        if h > max_h: h = max_h; w = h * iw / ih
        c.drawImage(im, (W - w) / 2, y_top - h, w, h); return y_top - h

    c.setFont(FB, 34)
    for k, line in enumerate(simpleSplit(story["titel"], FB, 34, W - 2 * M)): c.drawCentredString(W / 2, H - 45 * mm - k * 14 * mm, line)
    y = H - 85 * mm
    for i in range(nfig): y = image(f"figur_{i + 1}.png", y, 150 * mm / nfig) - 5 * mm
    c.setFont(F, 18); c.drawCentredString(W / 2, 40 * mm, "Ein Buch von " + " und ".join(k for k in kids if k))
    c.setFont(F, 12); c.drawCentredString(W / 2, 30 * mm, datetime.date.today().strftime("%d.%m.%Y")); c.showPage()
    for i, s in enumerate(story["szenen"]):
        y = image(f"seite_{i + 1}.png", H - M, 190 * mm) - 12 * mm; c.setFont(F, 22)
        for line in simpleSplit(s["text"], F, 22, W - 2 * M - 10 * mm): c.drawString(M + 5 * mm, y, line); y -= 11 * mm
        c.setFont(F, 10); c.drawRightString(W - M, M - 5 * mm, str(i + 1)); c.showPage()
    c.setFont(FB, 40); c.drawCentredString(W / 2, H / 2, "Ende"); c.showPage(); c.save()


# ---------------------------------------------------------------- Server
JOBS = {}


def start_job(story, kids):
    jid = datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
    job = JOBS[jid] = {"state": "läuft", "log": [], "images": [], "pdf": None, "error": None, "total": len(story["figuren"]) + SCENES}

    def run():
        try:
            paint(story, kids, OUT / jid, log=lambda m: job["log"].append(m),
                  on_image=lambda label, f, p: job["images"].append({"label": label, "url": f"/out/{jid}/{f}", "prompt": p}))
            job["pdf"] = f"/out/{jid}/buch.pdf"; job["state"] = "fertig"
        except Exception as e:
            job["state"] = "fehler"; job["error"] = str(e)
    threading.Thread(target=run, daemon=True).start(); return jid


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, code, body, ctype="application/json"):
        if not isinstance(body, bytes): body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/": return self.send(200, (HERE / "ui.html").read_bytes(), "text/html; charset=utf-8")
        if p == "/api/config": return self.send(200, {"fake": FAKE, "catalog": CATALOG, "textModel": TEXT_MODEL, "imageModel": IMAGE_MODEL})
        if p.startswith("/api/job/"):
            j = JOBS.get(p.rsplit("/", 1)[1]); return self.send(200 if j else 404, j or {"error": "unbekannt"})
        if p.startswith("/out/"):
            f = (OUT / p[5:]).resolve()
            if OUT.resolve() in f.parents and f.is_file(): return self.send(200, f.read_bytes(), "application/pdf" if f.suffix == ".pdf" else "image/png")
        self.send(404, {"error": "nicht gefunden"})

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        try:
            if self.path == "/api/step": return self.send(200, story_step(data))
            if self.path == "/api/paint": return self.send(200, {"job": start_job(data["story"], data["kids"])})
        except Exception as e:
            return self.send(500, {"error": str(e)})
        self.send(404, {"error": "nicht gefunden"})


DEMO_SETUP = {"figuren": [{"art": "Drache", "name": "Fridolin", "merkmal": "einen Schal"}, {"art": "Eule", "name": "Nora", "merkmal": "eine Brille"}],
              "thema": "etwas suchen und finden", "ort1": "am Meer", "ort2": "in den Bergen", "wetter": "sonniger Morgen",
              "begleiter": "ein Schmetterling", "fort": "mit dem Ballon", "lieb": "eine Laterne"}


def main():
    cmd = next((a for a in sys.argv[1:] if not a.startswith("--")), "serve")
    if cmd == "models":
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", headers={"x-goog-api-key": KEY}, timeout=60)
        for m in r.json().get("models", []):
            if "generateContent" in m.get("supportedGenerationMethods", []): print(m["name"].replace("models/", ""))
    elif cmd == "demo":
        st = {"setup": DEMO_SETUP, "artefakte": [], "szenen": [], "figuren": [], "nebenfiguren": [], "gegenstaende": []}
        while True:
            r = story_step(st); st = r["state"]; print(f"Stufe {len(st['artefakte'])}: {len(st['szenen'])} Szenen, Optionen: {[o['text'] for o in r['optionen']]}")
            if r["fertig"]: break
            st["artefakte"] = st["artefakte"] + [r["optionen"][0]["text"]]
        d = OUT / ("demo-" + datetime.datetime.now().strftime("%H%M%S")); paint(st, ["Lena", "Ben"], d); print("PDF:", d / "buch.pdf", "\nPrompts:", d / "prompts.md")
    else:
        print(f"Läuft auf http://localhost:8000  ({'FAKE-Modus, keine Kosten' if FAKE else 'ECHT: ' + TEXT_MODEL + ' / ' + IMAGE_MODEL})")
        ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()


if __name__ == "__main__":
    main()
