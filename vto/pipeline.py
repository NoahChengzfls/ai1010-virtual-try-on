"""The try-on workflow: sanitise -> (optional) preprocess -> generate (with one retry) -> record.

Everything happens in memory. ``run_tryon`` never raises for expected
failures; it returns a result with ``ok=False`` and a classified error so the
UI can explain it and the evaluation can count it.
"""
from __future__ import annotations

import io
import time
from dataclasses import asdict, dataclass, field
from typing import Callable

from PIL import Image

from . import images, preprocess
from .config import Settings
from .errors import TryOnError
from .prompts import PROMPTS, VIDEO_NEGATIVE_PROMPT, VIDEO_PROMPTS
from .providers import ImageProvider, ImageRequest, VideoProvider


@dataclass(frozen=True)
class Variant:
    name: str
    prompt_version: str
    preprocess: bool
    description: str


VARIANTS: dict[str, Variant] = {
    "baseline": Variant("baseline", "baseline-v1", False, "Short instruction, photos as uploaded."),
    "improved_prompt": Variant("improved_prompt", "detailed-v1", False,
                               "Detailed preservation instruction, photos as uploaded."),
    "improved_preprocess": Variant("improved_preprocess", "baseline-v1", True,
                                   "Short instruction, garment cropped and person padded."),
}
DEFAULT_VARIANT = "improved_prompt"


@dataclass
class TryOnResult:
    ok: bool
    variant: str
    prompt_version: str
    preprocess: bool
    backend: str
    model: str
    aspect_ratio: str = ""
    latency_s: float = 0.0
    attempts: int = 0
    cost_usd: float = 0.0
    input_tokens: int | None = None
    error_kind: str = ""
    error_detail: str = ""
    user_message: str = ""
    model_note: str = ""
    image: bytes | None = field(default=None, repr=False)
    mime: str = ""

    def record(self) -> dict:
        """Loggable fields (no image data)."""
        data = asdict(self)
        data.pop("image")
        return data


@dataclass
class VideoResult:
    ok: bool
    backend: str
    model: str
    seconds: int = 0
    latency_s: float = 0.0
    attempts: int = 0
    cost_usd: float = 0.0
    error_kind: str = ""
    error_detail: str = ""
    user_message: str = ""
    video: bytes | None = field(default=None, repr=False)
    mime: str = ""


def _with_retry(fn: Callable, max_attempts: int, sleep: Callable[[float], None]):
    attempt = 0
    while True:
        attempt += 1
        try:
            return fn(), attempt
        except TryOnError as err:
            err.attempts = attempt
            if not err.retryable or attempt >= max_attempts:
                raise
            sleep(2.0 * attempt)


def estimate_image_cost(settings: Settings, input_tokens: int | None, images_billed: int) -> float:
    cost = images_billed * settings.price_image_output
    if input_tokens:
        cost += input_tokens / 1_000_000 * settings.price_input_per_m_tokens
    return round(cost, 5)


def run_tryon(person: bytes, garment: bytes, variant: str, provider: ImageProvider, settings: Settings,
              sleep: Callable[[float], None] = time.sleep) -> TryOnResult:
    v = VARIANTS[variant]
    result = TryOnResult(ok=False, variant=v.name, prompt_version=v.prompt_version, preprocess=v.preprocess,
                         backend=provider.name, model=provider.model)
    start = time.perf_counter()
    try:
        person_img = images.sanitize(person)
        garment_img = images.sanitize(garment)
        # Output ratio comes from the original person photo, so it is identical for every variant.
        result.aspect_ratio = preprocess.nearest_ratio(*person_img.size)
        if v.preprocess:
            person_img = preprocess.pad_person(person_img)
            garment_img = preprocess.crop_garment(garment_img)
        request = ImageRequest(
            person_jpeg=images.encode_jpeg(person_img),
            garment_jpeg=images.encode_jpeg(garment_img),
            instruction=PROMPTS[v.prompt_version],
            aspect_ratio=result.aspect_ratio,
        )
        response, result.attempts = _with_retry(lambda: provider.generate(request), settings.max_attempts, sleep)
        result.ok = True
        result.image, result.mime = response.image, response.mime
        result.model = response.model or result.model
        result.input_tokens = response.input_tokens
        result.model_note = response.note
        result.cost_usd = 0.0 if settings.is_mock else estimate_image_cost(settings, response.input_tokens, response.images_billed)
    except TryOnError as err:
        result.attempts = getattr(err, "attempts", result.attempts)
        result.error_kind, result.error_detail, result.user_message = err.kind, err.detail, err.user_message
    result.latency_s = round(time.perf_counter() - start, 3)
    return result


def video_aspect_ratio(image_bytes: bytes) -> str:
    w, h = Image.open(io.BytesIO(image_bytes)).size
    return "9:16" if h >= w else "16:9"


def run_video(tryon_image: bytes, provider: VideoProvider, settings: Settings,
              prompt_version: str = "showcase-v1", sleep: Callable[[float], None] = time.sleep) -> VideoResult:
    result = VideoResult(ok=False, backend=provider.name, model=provider.model)
    start = time.perf_counter()
    try:
        img = images.sanitize(tryon_image)
        png = images.encode_png(img)
        aspect = video_aspect_ratio(png)
        response, result.attempts = _with_retry(
            lambda: provider.generate(png, VIDEO_PROMPTS[prompt_version], VIDEO_NEGATIVE_PROMPT, aspect),
            settings.max_attempts, sleep)
        result.ok = True
        result.video, result.mime, result.seconds = response.video, response.mime, response.seconds
        result.cost_usd = 0.0 if settings.is_mock else round(response.seconds * settings.price_video_per_second, 4)
    except TryOnError as err:
        result.attempts = getattr(err, "attempts", result.attempts)
        result.error_kind, result.error_detail, result.user_message = err.kind, err.detail, err.user_message
    result.latency_s = round(time.perf_counter() - start, 3)
    return result
