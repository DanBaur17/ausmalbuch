import os
from dataclasses import dataclass
from pathlib import Path

SCENES = 8          # Seiten pro Buch
MAX_FIGURES = 2     # Hauptfiguren pro Buch
MIN_AGE, MAX_AGE, DEFAULT_AGE = 3, 10, 5    # Alter der Kinder, bestimmt Linien, Details und Textlänge
MAX_DESC = 1000     # Zeichen pro Figurenbeschreibung
# Richtpreise in USD pro 1 Mio. Token (Eingabe, Bild-Ausgabe). Nur Schätzung, Google-Preisseite ist massgebend. Überschreibbar per IMAGE_PRICE_IN / IMAGE_PRICE_OUT.
IMAGE_PRICES = {"gemini-2.5-flash-image": (0.30, 30.0), "gemini-3.1-flash-image": (0.50, 60.0)}
DEFAULT_IMAGE_PRICE = (0.50, 60.0)
DEFAULT_TEXT_PRICE = (0.10, 0.40)   # grobe Annahme für ein Flash-Lite-Textmodell (Eingabe, Ausgabe); per TEXT_PRICE_IN / TEXT_PRICE_OUT anpassen
DEFAULT_DONATE_TEXT = "Gefällt euch das Tool? Für den Betrieb freue ich mich über einen Kaffee ☕ – per Twint oder Link."


@dataclass
class Config:
    gemini_key: str = ""
    text_model: str = "gemini-2.5-flash"
    image_model: str = "gemini-2.5-flash-image"
    max_calls: int = 16          # harte Obergrenze an Bildaufrufen pro Buch
    reroll_per_page: int = 1     # wie oft eine Seite neu gewürfelt werden darf
    books_dir: Path = Path("data/books")
    fake: bool = True
    app_password: str = ""       # wenn gesetzt: HTTP-Basic-Passwortschutz für alles
    price_in: float | None = None     # USD pro 1 Mio. Eingabe-Token, None = nach Modell
    price_out: float | None = None    # USD pro 1 Mio. Bild-Ausgabe-Token
    text_price_in: float | None = None
    text_price_out: float | None = None
    donate_text: str = DEFAULT_DONATE_TEXT
    public: bool = False              # True = bewusst ohne Passwort öffentlich (PUBLIC_ACCESS=1)
    max_books_per_day: int = 10       # alle Nutzer zusammen, 0 = unbegrenzt
    max_steps_per_day: int = 150      # Geschichten-Schritte (Text) pro Tag, 0 = unbegrenzt
    donate_url: str = ""              # z. B. Twint- oder Kaffee-Link; leer = nur Text ohne Link

    def text_prices(self) -> tuple[float, float]:
        return (self.text_price_in if self.text_price_in is not None else DEFAULT_TEXT_PRICE[0],
                self.text_price_out if self.text_price_out is not None else DEFAULT_TEXT_PRICE[1])

    def image_prices(self) -> tuple[float, float]:
        d = IMAGE_PRICES.get(self.image_model, DEFAULT_IMAGE_PRICE)
        return (self.price_in if self.price_in is not None else d[0], self.price_out if self.price_out is not None else d[1])

    @classmethod
    def from_env(cls, force_fake: bool = False) -> "Config":
        key = os.environ.get("GEMINI_API_KEY", "")
        return cls(
            gemini_key=key,
            text_model=os.environ.get("TEXT_MODEL", cls.text_model),
            image_model=os.environ.get("IMAGE_MODEL", cls.image_model),
            max_calls=int(os.environ.get("MAX_IMAGE_CALLS", cls.max_calls)),
            reroll_per_page=int(os.environ.get("REROLL_PER_PAGE", cls.reroll_per_page)),
            books_dir=Path(os.environ.get("BOOKS_DIR", "data/books")),
            fake=force_fake or not key,
            app_password=os.environ.get("APP_PASSWORD", ""),
            text_price_in=float(os.environ["TEXT_PRICE_IN"]) if os.environ.get("TEXT_PRICE_IN") else None,
            text_price_out=float(os.environ["TEXT_PRICE_OUT"]) if os.environ.get("TEXT_PRICE_OUT") else None,
            donate_text=os.environ.get("DONATE_TEXT") or DEFAULT_DONATE_TEXT,
            donate_url=os.environ.get("DONATE_URL", ""),
            public=os.environ.get("PUBLIC_ACCESS", "") in ("1", "true", "yes"),
            max_books_per_day=int(os.environ.get("MAX_BOOKS_PER_DAY", cls.max_books_per_day)),
            max_steps_per_day=int(os.environ.get("MAX_STEPS_PER_DAY", cls.max_steps_per_day)),
            price_in=float(os.environ["IMAGE_PRICE_IN"]) if os.environ.get("IMAGE_PRICE_IN") else None,
            price_out=float(os.environ["IMAGE_PRICE_OUT"]) if os.environ.get("IMAGE_PRICE_OUT") else None,
        )
