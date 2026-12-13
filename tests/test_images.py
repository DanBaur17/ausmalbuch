import io

from PIL import Image

from ausmalbuch.fake import FakeProvider
from ausmalbuch.images import check_lineart, to_lineart


def test_clean_lineart_passes():
    ok, why = check_lineart(FakeProvider().paint("x", [], "t"))
    assert ok, why


def test_shaded_image_fails():
    ok, why = check_lineart(FakeProvider(bad_first=1).paint("x", [], "t"))
    assert not ok and "Grau" in why


def test_empty_image_fails():
    buf = io.BytesIO()
    Image.new("L", (400, 300), 255).save(buf, "PNG")
    assert not check_lineart(buf.getvalue())[0]


def test_filled_black_image_fails():
    buf = io.BytesIO()
    Image.new("L", (400, 300), 0).save(buf, "PNG")
    assert not check_lineart(buf.getvalue())[0]


def test_to_lineart_is_pure_black_and_white():
    im = Image.open(io.BytesIO(to_lineart(FakeProvider(bad_first=1).paint("x", [], "t"))))
    h = im.histogram()
    assert sum(h[1:255]) == 0
