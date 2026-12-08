"""Image loading and sanitising.

Every uploaded photo goes through ``sanitize`` before anything else sees it:
it is decoded, rotated upright using its EXIF orientation, flattened to RGB,
downscaled if very large, and re-encoded from raw pixels. Re-encoding from
pixels drops all metadata (EXIF incl. GPS location, XMP, ICC, comments).
"""
from __future__ import annotations

import base64
import binascii
import io
import re

from PIL import Image, ImageOps, UnidentifiedImageError

from .errors import TryOnError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_SIDE = 2048  # long side after sanitising
Image.MAX_IMAGE_PIXELS = 40_000_000  # refuse decompression bombs

_DATA_URI = re.compile(r"^data:(?P<mime>[\w/+.-]+);base64,(?P<data>.+)$", re.S)


def decode_data_uri(uri: str) -> tuple[bytes, str]:
    match = _DATA_URI.match(uri.strip())
    if not match:
        raise TryOnError("input", "not a base64 data URI")
    try:
        return base64.b64decode(match["data"], validate=True), match["mime"]
    except (binascii.Error, ValueError) as exc:
        raise TryOnError("input", "invalid base64 data") from exc


def to_data_uri(data: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


def load(data: bytes) -> Image.Image:
    """Decode an upload into an upright RGB image (no metadata carried over)."""
    try:
        img = Image.open(io.BytesIO(data))
        fmt = img.format
        img.load()
    except Image.DecompressionBombError as exc:
        raise TryOnError("input", "image is too large") from exc
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise TryOnError("input", "file is not a readable image") from exc
    if fmt not in ALLOWED_FORMATS:
        raise TryOnError("input", f"unsupported image format {fmt}; use JPEG, PNG or WebP")

    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "P"):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        img = background
    else:
        img = img.convert("RGB")

    if max(img.size) > MAX_SIDE:
        img.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    if min(img.size) < 64:
        raise TryOnError("input", "image is too small (under 64 px)")

    # Rebuild from raw pixels so no ``info`` (exif, icc_profile, xmp...) survives.
    return Image.frombytes("RGB", img.size, img.tobytes())


def encode_jpeg(img: Image.Image, quality: int = 92) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def encode_png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def sanitize(data: bytes) -> Image.Image:
    return load(data)
