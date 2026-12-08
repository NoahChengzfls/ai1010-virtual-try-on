"""Local web app for the try-on prototype.

Run:  uvicorn app.server:app --host 127.0.0.1 --port 8000

Privacy design: photos arrive as base64 JSON, are processed in memory and are
never written to disk or logged by this app. The server keeps no session
state, so "Clear" in the browser removes everything the app holds. The only
copies outside this computer are those the model provider receives.
"""
from __future__ import annotations

import logging
import shutil
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from vto import images
from vto.config import get_settings
from vto.errors import TryOnError
from vto.pipeline import DEFAULT_VARIANT, VARIANTS, run_tryon, run_video
from vto.providers import make_image_provider, make_video_provider

log = logging.getLogger("vto")
STATIC = Path(__file__).parent / "static"
TEMP_DIR = Path(__file__).resolve().parent.parent / "tmp"

settings = get_settings()


@asynccontextmanager
async def lifespan(_app):
    # The app itself writes no temp files; this removes anything left by older versions or crashes.
    if TEMP_DIR.exists():
        shutil.rmtree(TEMP_DIR, ignore_errors=True)
    yield


app = FastAPI(title="AI Virtual Try-On (AI 1010)", docs_url=None, redoc_url=None, lifespan=lifespan)
_image_provider = None
_video_provider = None


def image_provider():
    global _image_provider
    if _image_provider is None:
        _image_provider = make_image_provider(settings)
    return _image_provider


def video_provider():
    global _video_provider
    if _video_provider is None:
        _video_provider = make_video_provider(settings)
    return _video_provider


@app.middleware("http")
async def limit_body_size(request: Request, call_next):
    length = request.headers.get("content-length")
    limit = int(settings.max_upload_bytes * 2.8)  # two base64 images plus JSON overhead
    if length and int(length) > limit:
        return JSONResponse({"ok": False, "error": {"kind": "input", "message": "Upload is too large."}},
                            status_code=413)
    return await call_next(request)


def disclosure() -> dict:
    if settings.is_mock:
        return {
            "mode": "mock",
            "summary": "Offline mock mode: photos never leave this computer and the output is a placeholder, not a real try-on.",
        }
    where = "Google Cloud Vertex AI" if settings.backend == "vertex" else "Google Gemini API (paid tier)"
    retention = (
        "Google may retain flagged prompts for abuse review for up to 90 days. Supported models also "
        "cache data for up to 24 hours by default; this course project's cache configuration is DURABLE, "
        "and no abuse-logging exemption has been verified. "
        if settings.backend == "vertex" else
        "Google retains paid-API prompts and outputs for a limited period to detect abuse. "
    )
    return {
        "mode": settings.backend,
        "summary": (
            f"Your two photos are sent to {where} ({settings.image_model}) to generate the preview. "
            "Google does not train its models on this data without permission. "
            + retention +
            "This app stores nothing on disk; Clear removes it from this page. "
            "Deleting here does not delete Google's copies. Outputs carry an invisible SynthID watermark. "
            "Only upload photos of yourself or of adults who agreed to this processing."
        ),
        "video": f"Make video sends the generated image to {settings.video_model} on Vertex AI.",
        "details": "See docs/provider.md for the verified terms and dates.",
    }


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/info")
def info():
    return {
        "backend": settings.backend,
        "image_model": settings.image_model,
        "video_model": settings.video_model,
        "default_variant": DEFAULT_VARIANT,
        "variants": {k: v.description for k, v in VARIANTS.items()},
        "estimated_cost_usd": {
            "image": settings.price_image_output,
            "video": round(settings.video_seconds * settings.price_video_per_second, 3),
            "video_seconds": settings.video_seconds,
        },
        "disclosure": disclosure(),
    }


class TryOnBody(BaseModel):
    person: str = Field(description="data URI")
    garment: str = Field(description="data URI")
    variant: str = DEFAULT_VARIANT
    consent: bool = False


class VideoBody(BaseModel):
    image: str
    consent: bool = False


def _error(kind: str, message: str, status: int = 400):
    return JSONResponse({"ok": False, "error": {"kind": kind, "message": message}}, status_code=status)


@app.post("/api/tryon")
def tryon(body: TryOnBody):
    if not body.consent:
        return _error("consent", "Please confirm you have permission to process these photos.")
    if body.variant not in VARIANTS:
        return _error("input", f"Unknown variant {body.variant}.")
    try:
        person, _ = images.decode_data_uri(body.person)
        garment, _ = images.decode_data_uri(body.garment)
    except TryOnError as err:
        return _error(err.kind, err.user_message)
    if max(len(person), len(garment)) > settings.max_upload_bytes:
        return _error("input", "Each photo must be under 15 MB.", 413)

    result = run_tryon(person, garment, body.variant, image_provider(), settings)
    log.info("tryon %s", {k: v for k, v in result.record().items() if k not in ("model_note",)})
    meta = {"variant": result.variant, "prompt_version": result.prompt_version, "model": result.model,
            "latency_s": result.latency_s, "attempts": result.attempts, "cost_usd": result.cost_usd,
            "aspect_ratio": result.aspect_ratio}
    if not result.ok:
        return JSONResponse({"ok": False, "meta": meta,
                             "error": {"kind": result.error_kind, "message": result.user_message,
                                       "detail": result.error_detail}}, status_code=502)
    return {"ok": True, "meta": meta, "image": images.to_data_uri(result.image, result.mime)}


@app.post("/api/video")
def video(body: VideoBody):
    if not body.consent:
        return _error("consent", "Please confirm you have permission to process these photos.")
    try:
        image, _ = images.decode_data_uri(body.image)
    except TryOnError as err:
        return _error(err.kind, err.user_message)
    result = run_video(image, video_provider(), settings)
    meta = {"model": result.model, "latency_s": result.latency_s, "attempts": result.attempts,
            "cost_usd": result.cost_usd, "seconds": result.seconds}
    log.info("video %s ok=%s kind=%s", meta, result.ok, result.error_kind)
    if not result.ok:
        return JSONResponse({"ok": False, "meta": meta,
                             "error": {"kind": result.error_kind, "message": result.user_message,
                                       "detail": result.error_detail}}, status_code=502)
    return {"ok": True, "meta": meta, "video": images.to_data_uri(result.video, result.mime)}
