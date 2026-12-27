"""Bücher: Ablauf Figuren -> Freigabe -> Seiten -> PDF, mit Bildlimit, Neuwürfeln und Speicherung als Ordner."""
import copy
import datetime
import json
import threading
import uuid
from pathlib import Path
from typing import Callable

from .config import MAX_DESC, MAX_FIGURES, SCENES, Config
from .errors import DomainError
from .images import check_lineart, to_lineart
from .pdf import build_images_pdf, build_pdf
from .prompts import figure_prompt, page_prompt, ref_label, variation_hint
from .provider import Provider


def _num(x) -> int:
    try:
        return max(0, int(x))
    except (TypeError, ValueError):
        return 0


def _clean_desc(x) -> str:
    x = x.strip() if isinstance(x, str) else ""
    if not x:
        raise DomainError("Die Beschreibung der Figur ist leer.")
    if len(x) > MAX_DESC:
        raise DomainError(f"Die Beschreibung der Figur ist zu lang (höchstens {MAX_DESC} Zeichen).")
    return x


class BookService:
    def __init__(self, cfg: Config, provider: Provider, background: bool = True):
        self.cfg, self.provider, self.background = cfg, provider, background
        cfg.books_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._cache: dict[str, dict] = {}
        self._busy: dict[str, str] = {}

    # ---------- Speicher ----------
    def _dir(self, bid: str) -> Path:
        d = (self.cfg.books_dir / bid).resolve()
        if self.cfg.books_dir.resolve() not in d.parents:
            raise DomainError("Ungültige Buch-ID.")
        return d

    def _get(self, bid: str) -> dict:
        with self._lock:
            if bid not in self._cache:
                f = self._dir(bid) / "book.json"
                if not f.is_file():
                    raise DomainError("Buch nicht gefunden.")
                self._cache[bid] = json.loads(f.read_text("utf-8"))
            return self._cache[bid]

    def _save(self, b: dict) -> None:
        f = self._dir(b["id"]) / "book.json"
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(b, ensure_ascii=False, indent=1), "utf-8")
        tmp.replace(f)

    # ---------- Ansicht ----------
    def view(self, bid: str) -> dict:
        with self._lock:
            b = copy.deepcopy(self._get(bid))
            b.setdefault("pdf_bilder", None)
            busy = self._busy.get(bid)
        mx, calls = self.cfg.max_calls, b["calls"]
        miss_pages = sum(1 for p in b["pages"] if not p["file"])
        for i, f in enumerate(b["figures"]):
            f["canPaint"] = b["status"] == "figuren" and not busy and calls + 1 + SCENES <= mx
        for p in b["pages"]:
            p["canReroll"] = bool(b["status"] == "seiten" and not busy and p["file"] and p["rerolls"] < self.cfg.reroll_per_page and calls + 1 <= mx)
        b["busy"] = busy
        u = b.setdefault("usage", {"in": 0, "out": 0})
        t = b.setdefault("usage_text", {"in": 0, "out": 0})
        pin, pout = self.cfg.image_prices()
        tin, tout = self.cfg.text_prices()
        usd_img = (u["in"] * pin + u["out"] * pout) / 1e6
        usd_txt = (t["in"] * tin + t["out"] * tout) / 1e6
        b["cost"] = {"tokensIn": u["in"], "tokensOut": u["out"], "textTokensIn": t["in"], "textTokensOut": t["out"],
                     "usdImages": round(usd_img, 4), "usdText": round(usd_txt, 4), "usd": round(usd_img + usd_txt, 4), "estimate": True}
        b["limits"] = {"calls": calls, "max": mx, "rerollPerPage": self.cfg.reroll_per_page, "missingPages": miss_pages}
        return b

    def list_books(self) -> "list[dict]":
        out = []
        for f in sorted(self.cfg.books_dir.glob("*/book.json"), reverse=True):
            b = json.loads(f.read_text("utf-8"))
            out.append({"id": b["id"], "titel": b["story"]["titel"], "status": b["status"], "pdf": bool(b.get("pdf")), "created": b["created"]})
        return out

    # ---------- Anlegen ----------
    def create(self, kids: list[str], story: dict, text_usage: dict | None = None) -> dict:
        if len(story.get("szenen", [])) != SCENES:
            raise DomainError(f"Die Geschichte braucht genau {SCENES} Szenen.")
        if not 1 <= len(story.get("figuren", [])) <= MAX_FIGURES:
            raise DomainError(f"Es braucht 1 bis {MAX_FIGURES} Hauptfiguren.")
        story = {**story, "figuren": [{**f, "beschreibung_en": _clean_desc(f.get("beschreibung_en"))} for f in story["figuren"]]}
        if not story.get("titel", "").strip():
            raise DomainError("Der Titel fehlt.")
        if self.cfg.max_calls < len(story["figuren"]) + SCENES:
            raise DomainError("Das Bildlimit reicht nicht für Figuren und alle Seiten.")
        bid = datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:16]     # nicht erratbar: ohne Liste kommt man nur mit der ID an ein Buch
        self._dir(bid).mkdir(parents=True)
        b = {"id": bid, "created": datetime.datetime.now().isoformat(timespec="seconds"), "kids": kids, "story": story, "status": "figuren", "calls": 0,
             "figures": [{"file": None, "version": 0, "warnung": None} for _ in story["figuren"]],
             "pages": [{"file": None, "version": 0, "rerolls": 0, "warnung": None} for _ in range(SCENES)],
             "prompts": {}, "usage": {"in": 0, "out": 0},
             "usage_text": {"in": _num((text_usage or {}).get("in")), "out": _num((text_usage or {}).get("out"))}, "pdf": None, "pdf_bilder": None, "error": None}
        with self._lock:
            self._cache[bid] = b
            self._save(b)
        return self.view(bid)

    # ---------- Aktionen ----------
    def paint_figure(self, bid: str, i: int, desc: str | None = None, exact: bool = False) -> dict:
        """desc: von Hand geänderte Beschreibung. exact: genau nach Text malen, ohne zufällige Variation."""
        if desc is not None:
            desc = _clean_desc(desc)
        b = self._get(bid)
        if b["status"] != "figuren":
            raise DomainError("Die Figuren sind schon freigegeben.")
        if not 0 <= i < len(b["figures"]):
            raise DomainError("Diese Figur gibt es nicht.")
        if b["calls"] + 1 + SCENES > self.cfg.max_calls:
            raise DomainError(f"Limit erreicht: Für die {SCENES} Seiten müssen {SCENES} Bildaufrufe übrig bleiben.")
        return self._start(bid, f"Figur {i + 1} malen", lambda: self._paint_one(bid, "figur", i, desc=desc, exact=exact))

    def approve_figures(self, bid: str) -> dict:
        with self._lock:
            b = self._get(bid)
            if b["status"] != "figuren":
                raise DomainError("Die Figuren sind schon freigegeben.")
            if self._busy.get(bid):
                raise DomainError("Es wird gerade gemalt.")
            if any(not f["file"] for f in b["figures"]):
                raise DomainError("Es fehlt noch ein Bild einer Figur.")
            b["status"], b["pdf"], b["pdf_bilder"] = "seiten", None, None
            self._save(b)
        return self.view(bid)

    def paint_pages(self, bid: str) -> dict:
        b = self._get(bid)
        if b["status"] != "seiten":
            raise DomainError("Zuerst die Figuren freigeben.")
        missing = [i for i, p in enumerate(b["pages"]) if not p["file"]]
        if not missing:
            raise DomainError("Alle Seiten sind schon gemalt.")
        if b["calls"] + len(missing) > self.cfg.max_calls:
            raise DomainError("Das Bildlimit reicht nicht für die fehlenden Seiten.")

        def run():
            for i in missing:
                self._paint_one(bid, "seite", i)
        return self._start(bid, "Seiten malen", run)

    def reroll_page(self, bid: str, i: int) -> dict:
        b = self._get(bid)
        if b["status"] != "seiten":
            raise DomainError("Zuerst die Figuren freigeben.")
        if not 0 <= i < SCENES or not b["pages"][i]["file"]:
            raise DomainError("Diese Seite ist noch nicht gemalt.")
        if b["pages"][i]["rerolls"] >= self.cfg.reroll_per_page:
            raise DomainError(f"Seite {i + 1} wurde schon {self.cfg.reroll_per_page}× neu gewürfelt.")
        if b["calls"] + 1 > self.cfg.max_calls:
            raise DomainError("Bildlimit erreicht.")
        return self._start(bid, f"Seite {i + 1} neu würfeln", lambda: self._paint_one(bid, "seite", i, reroll=True))

    def make_pdf(self, bid: str) -> dict:
        with self._lock:
            b = self._get(bid)
            if self._busy.get(bid):
                raise DomainError("Es wird gerade gemalt.")
            if b["status"] != "seiten" or any(not p["file"] for p in b["pages"]):
                raise DomainError("Das PDF gibt es erst, wenn alle Seiten gemalt sind.")
            d = self._dir(bid)
            build_pdf(d / "buch.pdf", b["story"]["titel"], b["kids"], [s["text"] for s in b["story"]["szenen"]],
                      [d / f["file"] for f in b["figures"]], [d / p["file"] for p in b["pages"]])
            build_images_pdf(d / "bilder.pdf", b["story"]["titel"], [d / p["file"] for p in b["pages"]])
            b["pdf"], b["pdf_bilder"] = "buch.pdf", "bilder.pdf"
            self._save(b)
        return self.view(bid)

    # ---------- intern ----------
    def _start(self, bid: str, label: str, fn: Callable[[], None]) -> dict:
        with self._lock:
            if self._busy.get(bid):
                raise DomainError("Es wird gerade gemalt. Bitte kurz warten.")
            self._busy[bid] = label
            self._get(bid)["error"] = None

        def run():
            try:
                fn()
            except Exception as e:  # Fehler für die Oberfläche festhalten
                with self._lock:
                    b = self._get(bid)
                    b["error"] = str(e)
                    self._save(b)
            finally:
                with self._lock:
                    self._busy.pop(bid, None)
        if self.background:
            threading.Thread(target=run, daemon=True).start()
        else:
            run()
        return self.view(bid)

    def _spend(self, bid: str) -> None:
        with self._lock:
            b = self._get(bid)
            if b["calls"] >= self.cfg.max_calls:
                raise DomainError(f"Bildlimit erreicht ({self.cfg.max_calls} Aufrufe).")
            b["calls"] += 1
            self._save(b)

    def _refund(self, bid: str) -> None:
        with self._lock:
            b = self._get(bid)
            b["calls"] = max(0, b["calls"] - 1)
            self._save(b)

    def _paint_one(self, bid: str, kind: str, i: int, reroll: bool = False, desc: str | None = None, exact: bool = False) -> None:
        with self._lock:
            b = copy.deepcopy(self._get(bid))
        d = self._dir(bid)
        story = b["story"]
        if kind == "figur":
            # Beim Neuwürfeln eine echte Variation verlangen, sonst malt die KI fast dasselbe Tier nochmal
            again = b["figures"][i]["version"] > 0 and not exact
            if desc is not None:
                story["figuren"][i]["beschreibung_en"] = desc
            prompt, refs, label = figure_prompt(story, i, variation=variation_hint() if again else None), [], f"Figur {i + 1}"
            reserve = SCENES + sum(1 for k, f in enumerate(b["figures"]) if k != i and not f["file"])
        else:
            prompt, refs, label = page_prompt(story, i), [(ref_label(story, k), (d / f["file"]).read_bytes()) for k, f in enumerate(b["figures"])], f"Seite {i + 1}"
            reserve = sum(1 for k, p in enumerate(b["pages"]) if k != i and not p["file"])
        png, warn, tries = b"", None, 0
        while True:
            self._spend(bid)
            try:
                raw = self.provider.paint(prompt, refs, label)
            except Exception:
                self._refund(bid)       # ohne Bild keine Kosten: der Aufruf zählt nicht gegen das Limit
                raise
            used = getattr(self.provider, "pop_usage", lambda: None)()
            if used:
                with self._lock:
                    u = self._get(bid).setdefault("usage", {"in": 0, "out": 0})
                    u["in"] += used["in"]
                    u["out"] += used["out"]
            ok, why = check_lineart(raw)
            png, warn = to_lineart(raw), (None if ok else why)
            with self._lock:
                calls = self._get(bid)["calls"]
            if ok or tries >= 1 or calls + 1 + reserve > self.cfg.max_calls:
                break
            tries += 1          # einmal automatisch wiederholen, wenn das Bild nicht ausmalbar ist und das Limit Platz lässt
        with self._lock:
            b = self._get(bid)
            entry = b["figures" if kind == "figur" else "pages"][i]
            entry["version"] += 1
            entry["file"] = f"{'figur' if kind == 'figur' else 'seite'}_{i + 1}_v{entry['version']}.png"
            entry["warnung"] = warn
            if desc is not None:        # erst nach Erfolg speichern, damit Text und Bild immer zusammenpassen
                b["story"]["figuren"][i]["beschreibung_en"] = desc
            (d / entry["file"]).write_bytes(png)
            if reroll:
                entry["rerolls"] += 1
            b["prompts"][f"{kind}_{i + 1}"] = prompt
            b["pdf"], b["pdf_bilder"] = None, None
            self._save(b)
