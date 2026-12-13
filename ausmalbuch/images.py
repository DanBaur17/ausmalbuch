"""Nachbearbeitung und Qualitätsprüfung der Ausmalbilder."""
import io

from PIL import Image, ImageOps


def to_lineart(png: bytes, max_width: int = 1800) -> bytes:
    """Erzwingt reine Schwarz-Weiss-Linien, damit nichts Graues den Drucker füllt."""
    im = ImageOps.autocontrast(Image.open(io.BytesIO(png)).convert("L")).point(lambda p: 255 if p > 170 else 0)
    if im.width > max_width:
        im = im.resize((max_width, round(im.height * max_width / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.convert("L").save(buf, "PNG")
    return buf.getvalue()


def check_lineart(png: bytes) -> tuple[bool, str]:
    """Prüft das Rohbild (vor to_lineart): sauberes Strichbild oder schattiert, gefüllt, leer?"""
    im = Image.open(io.BytesIO(png)).convert("L")
    im.thumbnail((400, 400))
    h = im.histogram()
    n = sum(h)
    black = sum(h[:60]) / n
    gray = sum(h[60:201]) / n
    if black < 0.003:
        return False, "Bild ist praktisch leer."
    if gray > 0.20:
        return False, f"Zu viele Grautöne ({gray:.0%}), vermutlich schattiert."
    if black > 0.35:
        return False, f"Zu viele schwarze Flächen ({black:.0%}), nicht ausmalbar."
    return True, ""
