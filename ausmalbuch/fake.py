"""Kostenloser Ersatz für die KI: Textschablonen und gezeichnete Platzhalterbilder."""
import io

from PIL import Image, ImageDraw

from .prompts import NEXT_OPT, STAGES

FAKE_OPTS = [[("🗝️", "ein goldener Schlüssel"), ("🗺️", "eine alte Karte"), ("📜", "ein geheimer Brief")],
             [("🌉", "eine wackelige Brücke"), ("🌫️", "dichter Nebel"), ("🕳️", "ein tiefes Loch")],
             [("🪁", "ein bunter Drachen"), ("🔔", "eine Zauberglocke"), ("🌈", "ein Regenbogen")],
             [("🎶", "ein Lied"), ("🧺", "ein Korb voller Beeren"), ("💡", "eine grosse Idee")]]


class FakeProvider:
    """bad_first: die ersten n Bilder sind absichtlich schattiert (zum Testen der Qualitätsprüfung)."""

    def __init__(self, bad_first: int = 0):
        self.bad_left = bad_first
        self.paint_calls = 0
        self._usage = None

    def pop_usage(self):
        u, self._usage = self._usage, None
        return u

    def write_stage(self, state: dict) -> dict:
        self._usage = {"in": 800, "out": 500, "total": 1300}
        su, s, art = state["setup"], len(state["artefakte"]), state["artefakte"]
        names = " und ".join(f["name"] for f in su["figuren"])
        sc = [f"{names} leben {su['ort1']}. Es ist {su['wetter']}.",
              f"{names} haben {su['begleiter']} und {su['lieb']} dabei. Sie wollen {su['thema']}.",
              f"Da finden sie: {art[0] if art else ''}.", f"Sie reisen {su['fort']} weiter. Das neue Ziel: {su['ort2']}.",
              f"Aber dann: {art[1] if len(art) > 1 else ''}.", f"Die Wendung: {art[2] if len(art) > 2 else ''}.",
              f"Die Lösung: {art[3] if len(art) > 3 else ''}.", "Am Ende sind alle glücklich und müde."]
        a, b = STAGES[s]
        out: dict = {"szenen": [{"text": sc[i - 1], "bild_en": sc[i - 1]} for i in range(a, b + 1)],
                     "nebenfiguren": [{"name": su["begleiter"], "beschreibung_en": su["begleiter"]}],
                     "gegenstaende": [{"name": x, "beschreibung_en": x} for x in art]}
        if s == 0:
            out["figuren"] = [{"name": f["name"], "beschreibung_en": f"{f['art']}, {f['merkmal']}, friendly"} for f in su["figuren"]]
        if NEXT_OPT[s]:
            out["optionen"] = [{"emoji": e, "text": t} for e, t in FAKE_OPTS[s]]
        else:
            out["titel"] = f"{names} und das grosse Abenteuer"
        return out

    def paint(self, prompt: str, refs: list[tuple[str, bytes]], label: str) -> bytes:
        self.paint_calls += 1
        self._usage = {"in": 300, "out": 1290, "total": 1590}
        seed = self.paint_calls
        W, H, w = 1600, 1200, 10
        im = Image.new("L", (W, H), 255)
        d = ImageDraw.Draw(im)
        k = seed * 7 % 5
        d.ellipse((1180, 80 + k * 10, 1340, 240 + k * 10), outline=0, width=w)
        d.arc((0, 850, 1600, 1500), 180, 360, fill=0, width=w)
        d.line((0, 1000, 1600, 1000), fill=0, width=w)
        d.ellipse((560, 640, 1040, 960), outline=0, width=w)
        d.ellipse((620, 340, 980, 700), outline=0, width=w)
        d.ellipse((720, 470, 760, 510), fill=0)
        d.ellipse((840, 470, 880, 510), fill=0)
        d.arc((720, 520, 880, 620), 20, 160, fill=0, width=w)
        d.polygon([(640, 380), (660, 260), (740, 340)], outline=0, width=w)
        d.polygon([(860, 340), (940, 260), (960, 380)], outline=0, width=w)
        if self.bad_left > 0:
            self.bad_left -= 1
            d.rectangle((0, 0, W, H // 2), fill=140)    # grosse graue Fläche = Schattierung
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return buf.getvalue()
