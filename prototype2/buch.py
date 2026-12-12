#!/usr/bin/env python3
"""PROTOTYP 2 (Wegwerfcode): Kinder erzählen -> Gemini schreibt/malt -> PDF.

  python buch.py serve            Kinder-Oberfläche auf http://localhost:8000
  python buch.py demo             Demo-Geschichte ohne Oberfläche durchrechnen
  python buch.py models           verfügbare Gemini-Modelle auflisten
  Zusatz: --fake  Platzhalterbilder, kein Key, keine Kosten (auch automatisch ohne Key)

Config per Umgebungsvariable: GEMINI_API_KEY, TEXT_MODEL, IMAGE_MODEL, MAX_IMAGE_CALLS
Ergebnis pro Buch: out/<id>/{storyboard.json, prompts.md, figur.png, seite_N.png, buch.pdf}
"""
import base64, datetime, io, json, os, re, sys, threading, time, uuid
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

QUESTIONS = [
    "Wer ist die Hauptfigur? Was für ein Wesen ist es?",
    "Wie heisst die Figur?",
    "Wo wohnt sie?",
    "Was kann sie besonders gut?",
    "Was ist das Problem?",
    "Wer hilft ihr?",
    "Was geht beim ersten Versuch schief?",
    "Was ist der Trick, der das Problem löst?",
    "Wie feiern sie?",
    "Wie endet der Tag?",
]
DEMO = ["ein kleiner Drache mit Flügeln", "Fridolin", "in einer Höhle am Meer", "Feuer in allen Farben spucken",
        "die Sonne ist verschwunden", "eine Eule namens Nora", "die Leiter bricht auseinander",
        "sie bauen zusammen eine Wolkenbrücke", "mit Kuchen und Musik", "Fridolin schläft glücklich ein"]

# ---------------------------------------------------------------- Prompts
STYLE = (
    "Children's coloring book page. Clean black outline drawing on a pure white background. "
    "Thick, uniform, smooth black lines, closed shapes, no shading, no hatching, no gray fills, no color. "
    "Large simple shapes with few details, so a 5-year-old can color it in. Friendly, rounded, cute style. "
    "No text, no letters, no numbers, no watermark, no border. Landscape 4:3, subject centered with white margin."
)
STORY_SYSTEM = """Du bist Autor von Ausmalbüchern für Kinder von 5 bis 8 Jahren.
Zwei Kinder haben eine Geschichte erzählt. Mache daraus ein Bilderbuch mit genau 8 Szenen.
Regeln:
- Übernimm die Ideen der Kinder wörtlich und treu (auch Unsinn). Erfinde nur Verbindendes dazu.
- Text: Hochdeutsch in Schweizer Rechtschreibung (kein ß, immer ss), 1-2 kurze Sätze pro Szene, einfache Wörter, gut vorlesbar.
- Märchenhaft ist erlaubt (Monster, Gefahr), aber kein Blut, keine Gewalt. Das Ende ist gut oder offen und tröstlich.
- Szene 1 stellt die Figur vor, Szene 8 ist das Ende.
- "bild_en": englisch, ein einziger konkreter Moment pro Szene, höchstens 40 Wörter. Sage, was im Vordergrund und Hintergrund zu sehen ist, Pose und Gesichtsausdruck der Hauptfigur. Verwende "the main character". Jede Nebenfigur beschreibst du in jeder Szene, in der sie vorkommt, wörtlich gleich wie in "nebenfiguren".
- "figur.beschreibung_en": englisch, sehr konkret und sichtbar (Körperform, Gliedmassen, Gesicht, Merkmale wie Flügel oder Hörner). Keine Farben, keine Kleidung ausser sie ist wichtig. Höchstens 50 Wörter.
Antworte ausschliesslich mit JSON dieser Form:
{"titel": str, "figur": {"name": str, "beschreibung_en": str},
 "nebenfiguren": [{"name": str, "beschreibung_en": str}],
 "szenen": [{"text": str, "bild_en": str}]}"""


def story_user_prompt(kids, answers):
    lines = [f"- {QUESTIONS[i]} ({kids[i % len(kids)]}): {a}" for i, a in enumerate(answers)]
    return "Das haben die Kinder erzählt:\n" + "\n".join(lines)


def figure_prompt(story):
    return (f"{STYLE}\n\nCharacter sheet: the main character, full body, friendly neutral pose, "
            f"centered, nothing else in the picture.\nCharacter: {story['figur']['beschreibung_en']}")


def page_prompt(story, i):
    s = story["szenen"][i]
    others = "\n".join(f"- {n['name']}: {n['beschreibung_en']}" for n in story.get("nebenfiguren", []))
    return (f"{STYLE}\n\nThe attached image is the character sheet of the main character. Draw exactly this character "
            f"(same face, body shape and features) in this scene.\n"
            f"Scene {i + 1} of {SCENES}: {s['bild_en']}"
            + (f"\nOther recurring characters:\n{others}" if others else ""))


# ---------------------------------------------------------------- Gemini
def gemini(model, parts, cfg=None, system=None):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {"contents": [{"role": "user", "parts": parts}]}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if cfg:
        body["generationConfig"] = cfg
    for attempt in range(3):
        r = requests.post(url, headers={"x-goog-api-key": KEY}, json=body, timeout=180)
        if r.status_code in (429, 500, 503) and attempt < 2:
            time.sleep(5 * (attempt + 1)); continue
        if r.status_code != 200:
            raise RuntimeError(f"Gemini {r.status_code}: {r.text[:500]}")
        return r.json()


class Budget:
    def __init__(self, n): self.n, self.used = n, 0
    def spend(self):
        if self.used >= self.n: raise RuntimeError(f"Bild-Limit erreicht ({self.n} Aufrufe)")
        self.used += 1


def real_image(prompt, ref_png, budget):
    budget.spend()
    parts = [{"text": prompt}]
    if ref_png:
        parts.append({"inlineData": {"mimeType": "image/png", "data": base64.b64encode(ref_png).decode()}})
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


def real_storyboard(kids, answers):
    data = gemini(TEXT_MODEL, [{"text": story_user_prompt(kids, answers)}], {"responseMimeType": "application/json"}, STORY_SYSTEM)
    txt = data["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(re.sub(r"^```(?:json)?|```$", "", txt.strip()).strip())


# ---------------------------------------------------------------- Fake-Modus
def fake_storyboard(answers):
    a = answers; n = a[1]
    t = [f"Das ist {n}, {a[0]}. {n} lebt {a[2]}.", f"{n} kann besonders gut: {a[3]}.", f"Aber dann: {a[4]}.",
         f"Zum Glück hilft: {a[5]}.", f"Doch leider: {a[6]}.", f"Da hatten sie eine Idee: {a[7]}.",
         f"Zum Schluss feiern alle {a[8]}.", f"Und am Ende: {a[9]}."]
    return {"titel": f"{n} und das grosse Abenteuer",
            "figur": {"name": n, "beschreibung_en": f"{a[0]}, round body, big friendly eyes"},
            "nebenfiguren": [{"name": a[5], "beschreibung_en": a[5]}],
            "szenen": [{"text": x, "bild_en": f"The main character in scene {i + 1}: {x}"} for i, x in enumerate(t)]}


def fake_image(seed, label):
    W, H = 1600, 1200
    im = Image.new("L", (W, H), 255); d = ImageDraw.Draw(im)
    k = seed * 7 % 5; w = 10
    d.ellipse((1180, 80 + k * 10, 1340, 240 + k * 10), outline=0, width=w)
    d.arc((0, 850, 1600, 1500), 180, 360, fill=0, width=w)
    d.line((0, 1000, 1600, 1000), fill=0, width=w)
    d.ellipse((560, 640, 1040, 960), outline=0, width=w)
    d.ellipse((620, 340, 980, 700), outline=0, width=w)
    d.ellipse((720, 470, 760, 510), fill=0); d.ellipse((840, 470, 880, 510), fill=0)
    d.arc((720, 520, 880, 620), 20, 160, fill=0, width=w)
    d.polygon([(640, 380), (660, 260), (740, 340)], outline=0, width=w); d.polygon([(860, 340), (940, 260), (960, 380)], outline=0, width=w)
    d.text((20, 1170), label, fill=150)
    b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()


# ---------------------------------------------------------------- Pipeline
def lineart(png):
    """Erzwingt reine Schwarz-Weiss-Linien, damit nichts Graues den Drucker füllt."""
    im = ImageOps.autocontrast(Image.open(io.BytesIO(png)).convert("L"))
    im = im.point(lambda p: 255 if p > 170 else 0)
    if im.width > 1800: im = im.resize((1800, round(im.height * 1800 / im.width)), Image.LANCZOS)
    b = io.BytesIO(); im.convert("L").save(b, "PNG"); return b.getvalue()


def make_storyboard(kids, answers):
    story = fake_storyboard(answers) if FAKE else real_storyboard(kids, answers)
    if len(story.get("szenen", [])) != SCENES: raise RuntimeError(f"Storyboard hat {len(story.get('szenen', []))} statt {SCENES} Szenen")
    return story


def paint(story, kids, outdir, log=print, on_image=lambda *a: None):
    outdir.mkdir(parents=True, exist_ok=True)
    budget, prompts = Budget(MAX_IMAGE_CALLS), []
    (outdir / "storyboard.json").write_text(json.dumps(story, ensure_ascii=False, indent=2))

    def img(prompt, ref, seed, label, fname):
        log(f"Male: {label} …")
        raw = fake_image(seed, label) if FAKE else real_image(prompt, ref, budget)
        png = lineart(raw); (outdir / fname).write_bytes(png)
        prompts.append(f"## {label}\n\n```\n{prompt}\n```\n")
        (outdir / "prompts.md").write_text(f"# Prompts (Textmodell: {TEXT_MODEL}, Bildmodell: {IMAGE_MODEL}, fake={FAKE})\n\n"
                                           f"## Storyboard-System-Prompt\n\n```\n{STORY_SYSTEM}\n```\n\n" + "\n".join(prompts))
        on_image(label, fname, prompt); return png

    fig = img(figure_prompt(story), None, 0, "Figurenkarte", "figur.png")
    for i in range(SCENES):
        img(page_prompt(story, i), fig, i + 1, f"Seite {i + 1}", f"seite_{i + 1}.png")
    build_pdf(story, kids, outdir); log(f"Fertig. Bildaufrufe: {budget.used}/{budget.n}")


def pick_font():
    for r, b in [(HERE / "fonts/Andika-Regular.ttf", HERE / "fonts/Andika-Bold.ttf"),
                 ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
                 ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")]:
        if Path(r).exists() and Path(b).exists():
            pdfmetrics.registerFont(TTFont("F", str(r))); pdfmetrics.registerFont(TTFont("FB", str(b))); return "F", "FB"
    return "Helvetica", "Helvetica-Bold"


def build_pdf(story, kids, outdir):
    F, FB = pick_font(); W, H = 210 * mm, 297 * mm; M = 15 * mm
    c = canvas.Canvas(str(outdir / "buch.pdf"), pagesize=(W, H)); c.setTitle(story["titel"])

    def image(fname, y_top, max_h):
        im = ImageReader(str(outdir / fname)); iw, ih = im.getSize()
        w = W - 2 * M; h = w * ih / iw
        if h > max_h: h = max_h; w = h * iw / ih
        c.drawImage(im, (W - w) / 2, y_top - h, w, h); return y_top - h

    # Titelseite
    c.setFont(FB, 34)
    for k, line in enumerate(simpleSplit(story["titel"], FB, 34, W - 2 * M)):
        c.drawCentredString(W / 2, H - 45 * mm - k * 14 * mm, line)
    image("figur.png", H - 95 * mm, 150 * mm)
    c.setFont(F, 18); c.drawCentredString(W / 2, 40 * mm, "Ein Buch von " + " und ".join(k for k in kids if k))
    c.setFont(F, 12); c.drawCentredString(W / 2, 30 * mm, datetime.date.today().strftime("%d.%m.%Y")); c.showPage()
    # Szenen
    for i, s in enumerate(story["szenen"]):
        y = image(f"seite_{i + 1}.png", H - M, 190 * mm) - 12 * mm
        c.setFont(F, 22)
        for line in simpleSplit(s["text"], F, 22, W - 2 * M - 10 * mm):
            c.drawString(M + 5 * mm, y, line); y -= 11 * mm
        c.setFont(F, 10); c.drawRightString(W - M, M - 5 * mm, str(i + 1)); c.showPage()
    c.setFont(FB, 40); c.drawCentredString(W / 2, H / 2, "Ende"); c.showPage(); c.save()


# ---------------------------------------------------------------- Server
JOBS = {}


def start_job(story, kids):
    jid = datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
    job = JOBS[jid] = {"state": "läuft", "log": [], "images": [], "pdf": None, "error": None}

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
        if p == "/api/config": return self.send(200, {"fake": FAKE, "questions": QUESTIONS, "textModel": TEXT_MODEL, "imageModel": IMAGE_MODEL, "maxCalls": MAX_IMAGE_CALLS})
        if p.startswith("/api/job/"):
            j = JOBS.get(p.rsplit("/", 1)[1]); return self.send(200 if j else 404, j or {"error": "unbekannt"})
        if p.startswith("/out/"):
            f = (OUT / p[5:]).resolve()
            if OUT.resolve() in f.parents and f.is_file():
                return self.send(200, f.read_bytes(), "application/pdf" if f.suffix == ".pdf" else "image/png")
        self.send(404, {"error": "nicht gefunden"})

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        try:
            if self.path == "/api/storyboard": return self.send(200, make_storyboard(data["kids"], data["answers"]))
            if self.path == "/api/paint": return self.send(200, {"job": start_job(data["story"], data["kids"])})
        except Exception as e:
            return self.send(500, {"error": str(e)})
        self.send(404, {"error": "nicht gefunden"})


def main():
    cmd = next((a for a in sys.argv[1:] if not a.startswith("--")), "serve")
    if cmd == "models":
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", headers={"x-goog-api-key": KEY}, timeout=60)
        for m in r.json().get("models", []):
            if "generateContent" in m.get("supportedGenerationMethods", []): print(m["name"].replace("models/", ""))
    elif cmd == "demo":
        kids = ["Lena", "Ben"]; story = make_storyboard(kids, DEMO); d = OUT / ("demo-" + datetime.datetime.now().strftime("%H%M%S"))
        paint(story, kids, d); print("PDF:", d / "buch.pdf"); print("Prompts:", d / "prompts.md")
    else:
        print(f"Läuft auf http://localhost:8000  ({'FAKE-Modus, keine Kosten' if FAKE else 'ECHT: ' + TEXT_MODEL + ' / ' + IMAGE_MODEL})")
        ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()


if __name__ == "__main__":
    main()
