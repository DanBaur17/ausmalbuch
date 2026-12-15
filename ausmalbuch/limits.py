"""Tageslimits für alle zusammen: begrenzt die Kosten, wenn der Dienst ohne Passwort öffentlich läuft."""
import datetime
import json
import threading
from pathlib import Path

from .errors import DomainError


class DailyLimits:
    def __init__(self, file: Path, max_books: int, max_steps: int):
        self.file, self.max = file, {"books": max_books, "steps": max_steps}
        self._lock = threading.Lock()
        self._day, self._n = self._today(), {"books": 0, "steps": 0}
        try:
            d = json.loads(file.read_text("utf-8"))
            if d.get("day") == self._day:
                self._n.update({k: int(d.get(k, 0)) for k in self._n})
        except (OSError, ValueError):
            pass

    @staticmethod
    def _today() -> str:
        return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")

    def hit(self, kind: str) -> None:
        """Zählt einen Verbrauch. Wirft DomainError, wenn das Tageslimit (0 = unbegrenzt) erreicht ist."""
        with self._lock:
            if self._day != self._today():
                self._day, self._n = self._today(), {"books": 0, "steps": 0}
            if self.max[kind] and self._n[kind] >= self.max[kind]:
                what = "Bücher" if kind == "books" else "Geschichten-Schritte"
                raise DomainError(f"Für heute sind alle {what} aufgebraucht, damit der Dienst bezahlbar bleibt. Morgen geht es wieder! 🌙")
            self._n[kind] += 1
            try:
                self.file.write_text(json.dumps({"day": self._day, **self._n}), "utf-8")
            except OSError:
                pass
