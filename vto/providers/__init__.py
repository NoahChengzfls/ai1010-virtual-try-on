"""Image and video providers. ``make_*`` pick the implementation from settings."""
from __future__ import annotations

from ..config import Settings
from .base import ImageProvider, ImageRequest, ImageResponse, VideoProvider, VideoResponse


def make_image_provider(settings: Settings, **kwargs) -> ImageProvider:
    if settings.is_mock:
        from .mock import MockImageProvider
        return MockImageProvider()
    from .gemini_image import GeminiImageProvider
    return GeminiImageProvider(settings, **kwargs)


def make_video_provider(settings: Settings, **kwargs) -> VideoProvider:
    if settings.is_mock:
        from .mock import MockVideoProvider
        return MockVideoProvider()
    from .veo import VeoVideoProvider
    return VeoVideoProvider(settings, **kwargs)


__all__ = ["ImageProvider", "ImageRequest", "ImageResponse", "VideoProvider", "VideoResponse",
           "make_image_provider", "make_video_provider"]
