"""Offline stand-ins so the app, pipeline and evaluation can run with no API and no upload.

The mock output is NOT a try-on: it pastes the garment over the torso area and
stamps "MOCK" on it. It exists only to exercise the plumbing.
"""
from __future__ import annotations

import io

from PIL import Image, ImageDraw

from .base import ImageRequest, ImageResponse, VideoResponse


class MockImageProvider:
    name = "mock"
    model = "mock-tryon"

    def generate(self, request: ImageRequest) -> ImageResponse:
        person = Image.open(io.BytesIO(request.person_jpeg)).convert("RGB")
        garment = Image.open(io.BytesIO(request.garment_jpeg)).convert("RGB")
        w, h = person.size
        g = garment.copy()
        g.thumbnail((int(w * 0.45), int(h * 0.35)))
        out = person.copy()
        out.paste(g, ((w - g.width) // 2, int(h * 0.3)))
        ImageDraw.Draw(out).text((8, 8), "MOCK", fill=(255, 0, 0))
        buf = io.BytesIO()
        out.save(buf, format="PNG")
        return ImageResponse(image=buf.getvalue(), mime="image/png", model=self.model,
                             input_tokens=0, output_tokens=0, images_billed=0)


class MockVideoProvider:
    name = "mock"
    model = "mock-video"

    def generate(self, image_png: bytes, prompt: str, negative_prompt: str, aspect_ratio: str) -> VideoResponse:
        img = Image.open(io.BytesIO(image_png)).convert("RGB")
        img.thumbnail((480, 480))
        frames = []
        for i in range(12):  # gentle zoom in, as an animated GIF
            scale = 1 + 0.01 * i
            w, h = img.size
            cw, ch = int(w / scale), int(h / scale)
            frames.append(img.crop(((w - cw) // 2, (h - ch) // 2, (w + cw) // 2, (h + ch) // 2)).resize((w, h)))
        buf = io.BytesIO()
        frames[0].save(buf, format="GIF", save_all=True, append_images=frames[1:], duration=120, loop=0)
        return VideoResponse(video=buf.getvalue(), mime="image/gif", model=self.model, seconds=0)
