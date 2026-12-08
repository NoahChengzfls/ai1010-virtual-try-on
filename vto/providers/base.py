from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class ImageRequest:
    person_jpeg: bytes
    garment_jpeg: bytes
    instruction: str
    aspect_ratio: str


@dataclass
class ImageResponse:
    image: bytes
    mime: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    images_billed: int = 1
    note: str = ""


@dataclass
class VideoResponse:
    video: bytes
    mime: str
    model: str
    seconds: int
    extra: dict = field(default_factory=dict)


class ImageProvider(Protocol):
    name: str
    model: str

    def generate(self, request: ImageRequest) -> ImageResponse: ...


class VideoProvider(Protocol):
    name: str
    model: str

    def generate(self, image_png: bytes, prompt: str, negative_prompt: str, aspect_ratio: str) -> VideoResponse: ...
