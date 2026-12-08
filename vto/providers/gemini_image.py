"""Try-on generation with a Gemini image model (default: gemini-3.1-flash-image)."""
from __future__ import annotations

import base64

from ..config import Settings
from ..errors import TryOnError
from ..google_api import GoogleClient
from ..prompts import GARMENT_LABEL, PERSON_LABEL
from .base import ImageRequest, ImageResponse

SAFETY_FINISH_REASONS = {
    "SAFETY", "IMAGE_SAFETY", "PROHIBITED_CONTENT", "IMAGE_PROHIBITED_CONTENT",
    "BLOCKLIST", "SPII", "RECITATION", "IMAGE_RECITATION",
}


def build_request_body(req: ImageRequest, settings: Settings) -> dict:
    def image_part(data: bytes) -> dict:
        return {"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(data).decode("ascii")}}

    image_config: dict = {"aspectRatio": req.aspect_ratio}
    if settings.image_size and not settings.image_model.startswith("gemini-2.5"):
        image_config["imageSize"] = settings.image_size
    generation_config: dict = {"responseModalities": ["TEXT", "IMAGE"], "imageConfig": image_config}
    if settings.seed is not None:
        generation_config["seed"] = settings.seed
    return {
        "contents": [{
            "role": "user",
            "parts": [
                {"text": PERSON_LABEL}, image_part(req.person_jpeg),
                {"text": GARMENT_LABEL}, image_part(req.garment_jpeg),
                {"text": req.instruction},
            ],
        }],
        "generationConfig": generation_config,
    }


def parse_response(body: dict, model: str) -> ImageResponse:
    usage = body.get("usageMetadata") or {}
    block = (body.get("promptFeedback") or {}).get("blockReason")
    if block:
        raise TryOnError("moderation", f"prompt blocked: {block}")
    candidates = body.get("candidates") or []
    if not candidates:
        raise TryOnError("no_image", "response had no candidates")
    cand = candidates[0]
    finish = cand.get("finishReason", "")
    parts = (cand.get("content") or {}).get("parts") or []
    images = []
    texts = []
    for part in parts:
        if part.get("thought"):
            continue  # interim "thinking" images are not the answer
        blob = part.get("inlineData") or part.get("inline_data")
        if blob and blob.get("data"):
            images.append(blob)
        elif part.get("text"):
            texts.append(part["text"])
    if not images:
        detail = f"finishReason={finish or 'none'}"
        if texts:
            detail += f"; model said: {' '.join(texts)[:200]}"
        if finish in SAFETY_FINISH_REASONS:
            raise TryOnError("moderation", detail)
        raise TryOnError("no_image", detail)
    blob = images[-1]
    return ImageResponse(
        image=base64.b64decode(blob["data"]),
        mime=blob.get("mimeType") or blob.get("mime_type") or "image/png",
        model=body.get("modelVersion") or model,
        input_tokens=usage.get("promptTokenCount"),
        output_tokens=usage.get("candidatesTokenCount"),
        note=" ".join(texts)[:300],
    )


class GeminiImageProvider:
    def __init__(self, settings: Settings, client: GoogleClient | None = None):
        self.settings = settings
        self.client = client or GoogleClient(settings)
        self.name = settings.backend
        self.model = settings.image_model

    def generate(self, request: ImageRequest) -> ImageResponse:
        body = build_request_body(request, self.settings)
        payload = self.client.post(self.client.image_url(), body)
        return parse_response(payload, self.model)
