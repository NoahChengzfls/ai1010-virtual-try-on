"""Error taxonomy shared by providers, the pipeline, the web app and the evaluation."""
from __future__ import annotations

# kind -> (retryable, message shown to the user)
ERROR_KINDS: dict[str, tuple[bool, str]] = {
    "input": (False, "The photo could not be used. Try a clear, front-facing photo (JPEG, PNG or WebP)."),
    "moderation": (False, "The model declined this request under its safety policy."),
    "no_image": (True, "The model did not return an image."),
    "auth": (False, "The API credentials were rejected. Check the server configuration."),
    "config": (False, "The server is misconfigured (model, project or region)."),
    "quota": (False, "The API quota or budget is exhausted."),
    "rate_limit": (True, "The API is busy (rate limit). Please try again shortly."),
    "timeout": (False, "The request timed out."),
    "provider": (True, "The model service had an internal error."),
    "network": (True, "Could not reach the model service."),
}


class TryOnError(Exception):
    """A classified failure. ``kind`` is one of ERROR_KINDS."""

    def __init__(self, kind: str, detail: str = "", *, retryable: bool | None = None):
        if kind not in ERROR_KINDS:
            raise ValueError(f"unknown error kind: {kind}")
        default_retryable, user_message = ERROR_KINDS[kind]
        self.kind = kind
        self.detail = detail
        self.retryable = default_retryable if retryable is None else retryable
        self.user_message = user_message
        super().__init__(f"{kind}: {detail}" if detail else kind)
