"""Image-to-video with Veo on Vertex AI (default: veo-3.1-fast-generate-001).

Veo is a long-running operation: submit with :predictLongRunning, then poll
:fetchPredictOperation. Without a storageUri, Vertex returns the MP4 bytes
inline, so nothing is written to Cloud Storage.
"""
from __future__ import annotations

import base64
import time
from typing import Callable

from ..config import Settings
from ..errors import TryOnError
from ..google_api import GoogleClient, error_from_operation
from .base import VideoResponse


class VeoVideoProvider:
    def __init__(self, settings: Settings, client: GoogleClient | None = None,
                 sleep: Callable[[float], None] = time.sleep, poll_interval_s: float = 5.0,
                 max_wait_s: float = 360.0):
        self.settings = settings
        self.client = client or GoogleClient(settings)
        self.sleep = sleep
        self.poll_interval_s = poll_interval_s
        self.max_wait_s = max_wait_s
        self.name = settings.backend
        self.model = settings.video_model

    def build_body(self, image_png: bytes, prompt: str, negative_prompt: str, aspect_ratio: str) -> dict:
        params = {
            "aspectRatio": aspect_ratio,
            "durationSeconds": self.settings.video_seconds,
            "resolution": self.settings.video_resolution,
            "generateAudio": self.settings.video_audio,
            "personGeneration": "allow_adult",
            "sampleCount": 1,
            "negativePrompt": negative_prompt,
        }
        if self.settings.seed is not None:
            params["seed"] = self.settings.seed
        return {
            "instances": [{
                "prompt": prompt,
                "image": {"bytesBase64Encoded": base64.b64encode(image_png).decode("ascii"),
                          "mimeType": "image/png"},
            }],
            "parameters": params,
        }

    def generate(self, image_png: bytes, prompt: str, negative_prompt: str, aspect_ratio: str) -> VideoResponse:
        submit_url, poll_url = self.client.video_urls()
        op = self.client.post(submit_url, self.build_body(image_png, prompt, negative_prompt, aspect_ratio))
        name = op.get("name")
        if not name:
            raise TryOnError("provider", "no operation name returned")
        waited = 0.0
        while not op.get("done"):
            if waited >= self.max_wait_s:
                raise TryOnError("timeout", f"video not ready after {self.max_wait_s:.0f}s (operation {name})")
            self.sleep(self.poll_interval_s)
            waited += self.poll_interval_s
            op = self.client.post(poll_url, {"operationName": name})
        if op.get("error"):
            raise error_from_operation(op["error"])
        response = op.get("response") or {}
        videos = response.get("videos") or []
        if not videos:
            if response.get("raiMediaFilteredCount"):
                reasons = "; ".join(response.get("raiMediaFilteredReasons") or [])
                raise TryOnError("moderation", f"video filtered: {reasons}"[:300])
            raise TryOnError("no_image", "operation finished without a video")
        video = videos[0]
        if not video.get("bytesBase64Encoded"):
            raise TryOnError("config", "video was written to Cloud Storage instead of returned inline")
        return VideoResponse(
            video=base64.b64decode(video["bytesBase64Encoded"]),
            mime=video.get("mimeType", "video/mp4"),
            model=self.model,
            seconds=self.settings.video_seconds,
            extra={"operation": name},
        )
