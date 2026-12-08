import io
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def make_jpeg(size=(600, 900), color=(120, 120, 120), exif_gps=False) -> bytes:
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    if exif_gps:
        exif = Image.Exif()
        exif[0x010F] = "TestCam"  # Make
        exif[0x8825] = {1: "N", 2: (36.0, 8.0, 0.0), 3: "W", 4: (86.0, 48.0, 0.0)}  # GPS
        img.save(buf, format="JPEG", exif=exif)
    else:
        img.save(buf, format="JPEG")
    return buf.getvalue()


def make_garment(size=(500, 500)) -> bytes:
    img = Image.new("RGB", size, (255, 255, 255))
    for x in range(150, 350):
        for y in range(120, 400):
            img.putpixel((x, y), (200, 30, 30))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def person_bytes():
    return make_jpeg()


@pytest.fixture
def garment_bytes():
    return make_garment()
