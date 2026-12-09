"""Settings read from environment variables (and an optional, git-ignored .env file)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


def _env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    return value if value not in (None, "") else default


def _bool(name: str, default: bool) -> bool:
    value = _env(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    backend: str = "mock"  # mock | vertex | gemini_api
    project: str | None = None
    image_location: str = "global"
    video_location: str = "us-central1"
    vertex_api_key: str | None = field(default=None, repr=False)
    gemini_api_key: str | None = field(default=None, repr=False)

    image_model: str = "gemini-3.1-flash-image"
    video_model: str = "veo-3.1-fast-generate-001"
    image_size: str | None = "1K"
    seed: int | None = 42
    timeout_s: float = 120.0
    max_attempts: int = 2  # one retry for transient failures

    video_seconds: int = 4
    video_resolution: str = "720p"
    video_audio: bool = False

    price_image_output: float = 0.067
    price_input_per_m_tokens: float = 0.50
    price_video_per_second: float = 0.08

    max_upload_bytes: int = 15 * 1024 * 1024
    diag_log: str | None = None  # JSONL path for privacy-safe Google API diagnostics; off by default

    @property
    def is_mock(self) -> bool:
        return self.backend == "mock"


def get_settings() -> Settings:
    seed = _env("VTO_SEED", "42")
    return Settings(
        backend=_env("VTO_BACKEND", "mock").lower(),
        project=_env("GOOGLE_CLOUD_PROJECT"),
        image_location=_env("VERTEX_IMAGE_LOCATION", "global"),
        video_location=_env("VERTEX_VIDEO_LOCATION", "us-central1"),
        vertex_api_key=_env("VERTEX_API_KEY"),
        gemini_api_key=_env("GEMINI_API_KEY"),
        image_model=_env("VTO_IMAGE_MODEL", "gemini-3.1-flash-image"),
        video_model=_env("VTO_VIDEO_MODEL", "veo-3.1-fast-generate-001"),
        image_size=_env("VTO_IMAGE_SIZE", "1K"),
        seed=None if seed.lower() == "none" else int(seed),
        timeout_s=float(_env("VTO_REQUEST_TIMEOUT_S", "120")),
        max_attempts=int(_env("VTO_MAX_ATTEMPTS", "2")),
        video_seconds=int(_env("VTO_VIDEO_SECONDS", "4")),
        video_resolution=_env("VTO_VIDEO_RESOLUTION", "720p"),
        video_audio=_bool("VTO_VIDEO_AUDIO", False),
        price_image_output=float(_env("VTO_PRICE_IMAGE_OUTPUT", "0.067")),
        price_input_per_m_tokens=float(_env("VTO_PRICE_INPUT_PER_M_TOKENS", "0.50")),
        price_video_per_second=float(_env("VTO_PRICE_VIDEO_PER_SECOND", "0.08")),
        diag_log=_env("VTO_DIAG_LOG"),
    )
