"""One live call to check credentials, billing and model access, using no photo of anyone.

    python -m scripts.smoke_test            # image only, about $0.07
    python -m scripts.smoke_test --video    # also Veo, about $0.32 more

It asks the image model for a plain product shot of a t-shirt (text prompt
only), then optionally animates that shirt with Veo. Outputs go to
private/smoke/ (git-ignored). The generated shirt can be reused as a
licence-free garment image in the test set.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from vto import images
from vto.config import get_settings
from vto.errors import TryOnError
from vto.google_api import GoogleClient
from vto.providers.gemini_image import parse_response
from vto.providers.veo import VeoVideoProvider

PROMPT = ("Product photo of a plain short-sleeved crew-neck t-shirt in forest green with a small white "
          "star printed on the chest, laid flat on a pure white background, soft even studio light, no people.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", action="store_true", help="also test Veo image-to-video")
    ap.add_argument("--out", type=Path, default=Path("private/smoke"))
    args = ap.parse_args(argv)

    s = get_settings()
    if s.is_mock:
        print("VTO_BACKEND is 'mock'. Set VTO_BACKEND=vertex and GOOGLE_CLOUD_PROJECT in .env first.")
        return 2
    print(f"backend={s.backend} project={s.project} image_model={s.image_model} ({s.image_location})")
    args.out.mkdir(parents=True, exist_ok=True)
    client = GoogleClient(s)

    body = {"contents": [{"role": "user", "parts": [{"text": PROMPT}]}],
            "generationConfig": {"responseModalities": ["TEXT", "IMAGE"],
                                 "imageConfig": {"aspectRatio": "1:1", **({"imageSize": s.image_size} if s.image_size else {})}}}
    t0 = time.perf_counter()
    try:
        res = parse_response(client.post(client.image_url(), body), s.image_model)
    except TryOnError as e:
        print(f"IMAGE FAILED [{e.kind}] {e.detail}")
        print(HINTS.get(e.kind, ""))
        return 1
    ext = "png" if "png" in res.mime else "jpg"
    path = args.out / f"garment_green_star.{ext}"
    path.write_bytes(res.image)
    print(f"IMAGE OK in {time.perf_counter() - t0:.1f}s -> {path}  (model {res.model}, input tokens {res.input_tokens})")

    if args.video:
        print(f"video_model={s.video_model} ({s.video_location}); this takes 1-3 minutes...")
        t0 = time.perf_counter()
        try:
            png = images.encode_png(images.sanitize(res.image))
            vid = VeoVideoProvider(s, client=client).generate(
                png, "The t-shirt ripples gently as if in a light breeze. Static camera.", "people, text", "16:9")
        except TryOnError as e:
            print(f"VIDEO FAILED [{e.kind}] {e.detail}")
            print(HINTS.get(e.kind, ""))
            return 1
        vpath = args.out / "garment_green_star.mp4"
        vpath.write_bytes(vid.video)
        print(f"VIDEO OK in {time.perf_counter() - t0:.0f}s -> {vpath}")
    print("All checks passed.")
    return 0


HINTS = {
    "auth": "Run `gcloud auth application-default login`, and check you are Owner/Vertex AI User on the project.",
    "config": "Check GOOGLE_CLOUD_PROJECT, that the Vertex AI API is enabled, and the model/location names.",
    "input": "The request was rejected as invalid; paste the message above to Claude.",
    "rate_limit": "Quota or rate limit hit; wait a minute, or check Vertex AI quotas in the console.",
}

if __name__ == "__main__":
    sys.exit(main())
