"""Schnittstelle zur KI. Echte Umsetzung: GeminiProvider. Für Tests und Kostenlos-Modus: FakeProvider."""
import base64
import json
import re
import threading
import time
from typing import Protocol

import requests

from .config import Config
from .errors import DomainError
from .prompts import step_prompt, story_age, story_system


QUOTA_MESSAGE = ("Gemini lehnt ab: Das Kontingent ist erschöpft oder für dieses Modell nicht freigeschaltet (kostenloses Kontingent). "
                 "Bildmodelle brauchen ein Google-Konto mit aktivierter Abrechnung: https://aistudio.google.com/apikey")


def is_quota_problem(body: str) -> bool:
    """429 wegen Free-Tier oder Limit 0 hilft kein Warten. Kurzes Minutenlimit dagegen schon."""
    b = body.lower()
    return "free_tier" in b or "limit: 0" in b or "billing" in b


class Provider(Protocol):
    def write_stage(self, state: dict) -> dict: ...
    def paint(self, prompt: str, refs: list[tuple[str, bytes]], label: str) -> bytes: ...    # refs: (Bezeichnung, PNG)


class GeminiProvider:
    BASE = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self._local = threading.local()

    def pop_usage(self) -> dict | None:
        """Token-Verbrauch des letzten Aufrufs in diesem Thread (einmal abholbar)."""
        u, self._local.usage = getattr(self._local, "usage", None), None
        return u

    def _call(self, model: str, parts: list, gen_cfg: dict | None = None, system: str | None = None) -> dict:
        body: dict = {"contents": [{"role": "user", "parts": parts}]}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        if gen_cfg:
            body["generationConfig"] = gen_cfg
        for attempt in range(3):
            r = requests.post(f"{self.BASE}/models/{model}:generateContent", headers={"x-goog-api-key": self.cfg.gemini_key}, json=body, timeout=180)
            if r.status_code == 429 and is_quota_problem(r.text):
                raise DomainError(QUOTA_MESSAGE)
            if r.status_code in (429, 500, 503) and attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code != 200:
                raise DomainError(f"Gemini {r.status_code}: {r.text[:400]}")
            data = r.json()
            m = data.get("usageMetadata") or {}
            self._local.usage = {"in": int(m.get("promptTokenCount", 0)), "out": int(m.get("candidatesTokenCount", 0)), "total": int(m.get("totalTokenCount", 0))}
            return data
        raise DomainError("Gemini antwortet nicht")

    def write_stage(self, state: dict) -> dict:
        data = self._call(self.cfg.text_model, [{"text": step_prompt(state)}], {"responseMimeType": "application/json"}, story_system(story_age(state)))
        txt = data["candidates"][0]["content"]["parts"][0]["text"]
        try:
            return json.loads(re.sub(r"^```(?:json)?|```$", "", txt.strip()).strip())
        except json.JSONDecodeError as e:
            raise DomainError(f"Textmodell lieferte kein gültiges JSON: {e}") from e

    def paint(self, prompt: str, refs: list[tuple[str, bytes]], label: str) -> bytes:
        parts: list = [{"text": prompt}]
        for name, png in refs:
            parts += [{"text": f"{name}:"}, {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(png).decode()}}]
        try:
            data = self._call(self.cfg.image_model, parts, {"responseModalities": ["TEXT", "IMAGE"], "imageConfig": {"aspectRatio": "4:3"}})
        except DomainError as e:
            if "400" not in str(e):
                raise
            data = self._call(self.cfg.image_model, parts, {"responseModalities": ["TEXT", "IMAGE"]})
        cand = (data.get("candidates") or [{}])[0]
        for p in (cand.get("content") or {}).get("parts", []):
            d = p.get("inlineData") or p.get("inline_data")
            if d:
                return base64.b64decode(d["data"])
        raise DomainError(f"{label}: Gemini lieferte kein Bild ({json.dumps(cand)[:200]})")

    def list_models(self) -> list[str]:
        r = requests.get(f"{self.BASE}/models?pageSize=200", headers={"x-goog-api-key": self.cfg.gemini_key}, timeout=60)
        return [m["name"].removeprefix("models/") for m in r.json().get("models", []) if "generateContent" in m.get("supportedGenerationMethods", [])]
