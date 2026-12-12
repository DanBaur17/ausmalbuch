import os
from dataclasses import dataclass
from pathlib import Path

SCENES = 8          # Seiten pro Buch
MAX_FIGURES = 2     # Hauptfiguren pro Buch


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
        )
