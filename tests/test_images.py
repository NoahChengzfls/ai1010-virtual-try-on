import io

import pytest
from PIL import Image

from conftest import make_jpeg
from vto import images, preprocess
from vto.errors import TryOnError


def test_sanitize_strips_exif_and_gps():
    raw = make_jpeg(exif_gps=True)
    assert Image.open(io.BytesIO(raw)).getexif().get(0x8825)  # GPS present before
    clean = images.encode_jpeg(images.sanitize(raw))
    reopened = Image.open(io.BytesIO(clean))
    assert len(reopened.getexif()) == 0
    assert b"TestCam" not in clean
    assert "icc_profile" not in reopened.info


def test_sanitize_applies_orientation():
    img = Image.new("RGB", (400, 200), "white")
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90 on display
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    assert images.sanitize(buf.getvalue()).size == (200, 400)


def test_transparent_png_flattened_on_white():
    img = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    out = images.sanitize(buf.getvalue())
    assert out.mode == "RGB" and out.getpixel((5, 5)) == (255, 255, 255)


def test_large_image_downscaled():
    assert max(images.sanitize(make_jpeg(size=(4000, 3000))).size) == images.MAX_SIDE


@pytest.mark.parametrize("data", [b"not an image", b""])
def test_rejects_non_images(data):
    with pytest.raises(TryOnError) as e:
        images.sanitize(data)
    assert e.value.kind == "input"


def test_rejects_gif():
    buf = io.BytesIO()
    Image.new("RGB", (100, 100)).save(buf, format="GIF")
    with pytest.raises(TryOnError):
        images.sanitize(buf.getvalue())


def test_rejects_tiny():
    with pytest.raises(TryOnError):
        images.sanitize(make_jpeg(size=(40, 40)))


def test_data_uri_roundtrip():
    data, mime = images.decode_data_uri(images.to_data_uri(b"abc", "image/png"))
    assert data == b"abc" and mime == "image/png"
    with pytest.raises(TryOnError):
        images.decode_data_uri("data:image/png;base64,@@@")


def test_nearest_ratio():
    assert preprocess.nearest_ratio(600, 900) == "2:3"
    assert preprocess.nearest_ratio(1080, 1920) == "9:16"
    assert preprocess.nearest_ratio(1000, 1000) == "1:1"


def test_pad_person_reaches_supported_ratio_without_cropping():
    img = Image.new("RGB", (700, 900), (10, 20, 30))
    out = preprocess.pad_person(img)
    assert out.width >= img.width and out.height >= img.height
    ratio = out.width / out.height
    assert min(abs(ratio - r) for r in preprocess.SUPPORTED_RATIOS.values()) < 0.01


def test_crop_garment_tightens_to_garment():
    from conftest import make_garment
    img = images.sanitize(make_garment())
    out = preprocess.crop_garment(img)
    # garment is 200x280 in a 500x500 frame; the crop should be much tighter
    assert out.width < 360 and out.width == out.height
    assert out.getpixel((out.width // 2, out.height // 2)) == (200, 30, 30)


def test_crop_garment_leaves_uniform_image_alone():
    img = Image.new("RGB", (300, 300), (240, 240, 240))
    assert preprocess.crop_garment(img) is img
