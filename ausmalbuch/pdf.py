"""PDF-Export: Geschichtenbuch (A4 hoch, mit Text) und reines Ausmalheft (A4 quer, nur Bilder)."""
import datetime
from pathlib import Path

from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

FONT_DIR = Path(__file__).parent / "fonts"
_CANDIDATES = [(FONT_DIR / "Andika-Regular.ttf", FONT_DIR / "Andika-Bold.ttf"),
               ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
               ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
               ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
               ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf")]


def pick_font() -> tuple[str, str]:
    for r, b in _CANDIDATES:
        if Path(r).exists() and Path(b).exists():
            pdfmetrics.registerFont(TTFont("AB-F", str(r)))
            pdfmetrics.registerFont(TTFont("AB-FB", str(b)))
            return "AB-F", "AB-FB"
    return "Helvetica", "Helvetica-Bold"


def build_pdf(out: Path, titel: str, kids: list[str], texts: list[str], figure_files: list[Path], page_files: list[Path]) -> None:
    F, FB = pick_font()
    W, H, M = 210 * mm, 297 * mm, 15 * mm
    c = canvas.Canvas(str(out), pagesize=(W, H))
    c.setTitle(titel)

    def image(path: Path, y_top: float, max_h: float) -> float:
        im = ImageReader(str(path))
        iw, ih = im.getSize()
        w = W - 2 * M
        h = w * ih / iw
        if h > max_h:
            h, w = max_h, max_h * iw / ih
        c.drawImage(im, (W - w) / 2, y_top - h, w, h)
        return y_top - h

    c.setFont(FB, 34)
    for k, line in enumerate(simpleSplit(titel, FB, 34, W - 2 * M)):
        c.drawCentredString(W / 2, H - 45 * mm - k * 14 * mm, line)
    y = H - 85 * mm
    for fp in figure_files:
        y = image(fp, y, 150 * mm / len(figure_files)) - 5 * mm
    c.setFont(F, 18)
    c.drawCentredString(W / 2, 40 * mm, "Ein Buch von " + " und ".join(k for k in kids if k))
    c.setFont(F, 12)
    c.drawCentredString(W / 2, 30 * mm, datetime.date.today().strftime("%d.%m.%Y"))
    c.showPage()
    for i, (text, pf) in enumerate(zip(texts, page_files)):
        y = image(pf, H - M, 190 * mm) - 12 * mm
        c.setFont(F, 22)
        for line in simpleSplit(text, F, 22, W - 2 * M - 10 * mm):
            c.drawString(M + 5 * mm, y, line)
            y -= 11 * mm
        c.setFont(F, 10)
        c.drawRightString(W - M, M - 5 * mm, str(i + 1))
        c.showPage()
    c.setFont(FB, 40)
    c.drawCentredString(W / 2, H / 2, "Ende")
    c.showPage()
    c.save()


def build_images_pdf(out: Path, titel: str, page_files: list[Path]) -> None:
    """Ausmalheft: A4 quer, pro Seite genau ein Bild, so gross wie möglich, ohne Text."""
    W, H, M = 297 * mm, 210 * mm, 10 * mm
    c = canvas.Canvas(str(out), pagesize=(W, H))
    c.setTitle(titel + " (Ausmalbilder)")
    for pf in page_files:
        im = ImageReader(str(pf))
        iw, ih = im.getSize()
        s = min((W - 2 * M) / iw, (H - 2 * M) / ih)
        w, h = iw * s, ih * s
        c.drawImage(im, (W - w) / 2, (H - h) / 2, w, h)
        c.showPage()
    c.save()
