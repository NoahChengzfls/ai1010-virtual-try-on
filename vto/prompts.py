"""Versioned generation instructions.

Both variants send the same request layout (label, person photo, label,
garment photo, instruction); only the final instruction text differs, so the
prompt comparison changes one thing at a time. Never edit a prompt after
evaluation has started: add a new version instead and record which one ran.
"""
from __future__ import annotations

PERSON_LABEL = "Image 1: photo of the person."
GARMENT_LABEL = "Image 2: photo of the garment (a top)."

PROMPTS: dict[str, str] = {
    "baseline-v1": "Show the person from Image 1 wearing the garment from Image 2.",
    "detailed-v1": (
        "Virtual try-on edit. Edit Image 1 so the person is wearing the top shown in Image 2.\n"
        "Keep unchanged from Image 1: the person's face and identity, skin tone, hair, body shape, "
        "pose, hands, lower-body clothing, background, lighting, camera angle and framing.\n"
        "Copy from Image 2 exactly: the garment's colour, pattern or print, any logos or text, "
        "fabric texture, neckline, sleeve length and overall cut. Do not invent new details or "
        "change its colour.\n"
        "Fit the garment naturally to the person's pose with realistic folds and shadows that "
        "match the lighting of Image 1. Replace only the existing top, fully covering it where "
        "the new garment sits. Do not add accessories, extra clothing, text or watermarks.\n"
        "Return one photorealistic image with the same framing as Image 1."
    ),
}

VIDEO_PROMPTS: dict[str, str] = {
    "showcase-v1": (
        "The person stands in place and turns slowly and naturally to show the outfit, "
        "with subtle natural movement. Static camera. The same person, the same clothes "
        "and the same background throughout. Photorealistic."
    ),
}
VIDEO_NEGATIVE_PROMPT = (
    "changing clothes, garment changing colour or pattern, distorted body, extra limbs, "
    "warped face, text, watermark"
)
