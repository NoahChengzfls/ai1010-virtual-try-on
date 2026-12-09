"""Thin HTTP layer for Google's generative APIs (Vertex AI and the Gemini Developer API).

Uses plain REST over httpx so every request and failure mode is visible and
testable. Credentials stay on the server: they are read from the environment
or from Application Default Credentials and never sent to the browser.
"""
from __future__ import annotations

import os
import re
import threading
import time
from datetime import datetime, timezone
from typing import Callable
from urllib.parse import urlsplit

import httpx

from . import diagnostics
from .config import Settings
from .errors import TryOnError

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"


def _vertex_host(location: str) -> str:
    return "https://aiplatform.googleapis.com" if location == "global" else f"https://{location}-aiplatform.googleapis.com"


class _AdcTokenProvider:
    """Bearer tokens from Application Default Credentials (`gcloud auth application-default login`)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._creds = None

    def __call__(self) -> str:
        override = os.getenv("GOOGLE_ACCESS_TOKEN")
        if override:
            return override
        import google.auth
        import google.auth.transport.requests
        from google.auth.exceptions import DefaultCredentialsError, RefreshError

        with self._lock:
            try:
                if self._creds is None:
                    self._creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
                if not self._creds.valid:
                    self._creds.refresh(google.auth.transport.requests.Request())
            except (DefaultCredentialsError, RefreshError) as exc:
                raise TryOnError("auth", f"no usable Google credentials: {exc}") from exc
            return self._creds.token


_STATUS_TO_KIND = {
    "INVALID_ARGUMENT": "input",
    "FAILED_PRECONDITION": "config",
    "UNAUTHENTICATED": "auth",
    "PERMISSION_DENIED": "auth",
    "NOT_FOUND": "config",
    "RESOURCE_EXHAUSTED": "rate_limit",
    "INTERNAL": "provider",
    "UNAVAILABLE": "provider",
    "DEADLINE_EXCEEDED": "provider",
}
_GRPC_CODE_TO_STATUS = {3: "INVALID_ARGUMENT", 5: "NOT_FOUND", 7: "PERMISSION_DENIED", 8: "RESOURCE_EXHAUSTED",
                        9: "FAILED_PRECONDITION", 13: "INTERNAL", 14: "UNAVAILABLE", 16: "UNAUTHENTICATED",
                        4: "DEADLINE_EXCEEDED"}


def error_from_status(status: str | None, http_code: int | None, message: str) -> TryOnError:
    kind = _STATUS_TO_KIND.get(status or "")
    if kind is None and http_code is not None:
        if http_code in (401, 403):
            kind = "auth"
        elif http_code == 404:
            kind = "config"
        elif http_code == 429:
            kind = "rate_limit"
        elif http_code >= 500:
            kind = "provider"
        else:
            kind = "input"
    return TryOnError(kind or "provider", f"{status or http_code}: {message}"[:500])


def error_from_operation(err: dict) -> TryOnError:
    code = err.get("code")
    return error_from_status(_GRPC_CODE_TO_STATUS.get(code), None, err.get("message", ""))


class GoogleClient:
    def __init__(self, settings: Settings, http: httpx.Client | None = None,
                 token_provider: Callable[[], str] | None = None):
        self.settings = settings
        self.http = http or httpx.Client()
        self._token = token_provider or _AdcTokenProvider()
        self.diag = diagnostics.DiagnosticLog(settings.diag_log)

    # ---- URLs ---------------------------------------------------------
    def _vertex_model_url(self, location: str, model: str, method: str) -> str:
        if not self.settings.project:
            raise TryOnError("config", "GOOGLE_CLOUD_PROJECT is not set")
        return (f"{_vertex_host(location)}/v1/projects/{self.settings.project}/locations/{location}"
                f"/publishers/google/models/{model}:{method}")

    def image_url(self) -> str:
        if self.settings.backend == "gemini_api":
            return f"{GEMINI_API_BASE}/models/{self.settings.image_model}:generateContent"
        return self._vertex_model_url(self.settings.image_location, self.settings.image_model, "generateContent")

    def video_urls(self) -> tuple[str, str]:
        if self.settings.backend != "vertex":
            raise TryOnError("config", f"{self.settings.video_model} is served on Vertex AI only; set VTO_BACKEND=vertex")
        loc, model = self.settings.video_location, self.settings.video_model
        return (self._vertex_model_url(loc, model, "predictLongRunning"),
                self._vertex_model_url(loc, model, "fetchPredictOperation"))

    # ---- auth + transport --------------------------------------------
    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.settings.backend == "gemini_api":
            if not self.settings.gemini_api_key:
                raise TryOnError("config", "GEMINI_API_KEY is not set")
            headers["x-goog-api-key"] = self.settings.gemini_api_key
        elif self.settings.vertex_api_key:
            headers["x-goog-api-key"] = self.settings.vertex_api_key
        else:
            headers["Authorization"] = f"Bearer {self._token()}"
            if self.settings.project:
                # user ADC credentials need a quota project, otherwise Vertex may answer 403
                headers["x-goog-user-project"] = self.settings.project
        return headers

    def post(self, url: str, body: dict, timeout: float | None = None) -> dict:
        # Validate before obtaining credentials or transmitting any photo bytes.
        target = urlsplit(url)
        host = target.hostname or ""
        approved = host in {"aiplatform.googleapis.com", "generativelanguage.googleapis.com"} or bool(
            re.fullmatch(r"[a-z0-9-]+-aiplatform\.googleapis\.com", host))
        if not (target.scheme == "https" and approved and target.port in (None, 443)
                and target.username is None and target.password is None):
            raise TryOnError("config", "Photo requests require an approved Google HTTPS endpoint")
        headers = self._headers()
        diag_on = self.diag.enabled
        started = datetime.now(timezone.utc) if diag_on else None
        trace = diagnostics.TraceTimer() if diag_on else None
        extra = {"extensions": {"trace": trace}} if diag_on else {}
        t0 = time.perf_counter() if diag_on else 0.0
        try:
            resp = self.http.post(url, json=body, headers=headers,
                                  timeout=timeout or self.settings.timeout_s, follow_redirects=False, **extra)
        except httpx.TimeoutException as exc:
            self._record(url, body, headers, started, t0, trace, outcome="timeout", exc=exc)
            raise TryOnError("timeout", str(exc) or "request timed out") from exc
        except httpx.TransportError as exc:
            self._record(url, body, headers, started, t0, trace, outcome="network", exc=exc)
            raise TryOnError("network", str(exc)) from exc
        if 300 <= resp.status_code < 400:
            self._record(url, body, headers, started, t0, trace, outcome="redirect_refused", resp=resp)
            raise TryOnError("config", "Provider redirect refused; photos and credentials were not forwarded")
        try:
            payload = resp.json()
        except ValueError:
            payload = {}
        if resp.status_code >= 400:
            self._record(url, body, headers, started, t0, trace, outcome="http_error", resp=resp, payload=payload)
            err = payload.get("error", {}) if isinstance(payload, dict) else {}
            if isinstance(payload, list) and payload and isinstance(payload[0], dict):
                err = payload[0].get("error", {})
            raise error_from_status(err.get("status"), resp.status_code, err.get("message", resp.text[:300]))
        self._record(url, body, headers, started, t0, trace, outcome="ok", resp=resp)
        return payload

    def _record(self, url, body, headers, started, t0, trace, outcome, resp=None, payload=None, exc=None) -> None:
        """Write one privacy-safe diagnostic record. A no-op unless VTO_DIAG_LOG is set; never raises."""
        if not self.diag.enabled:
            return
        try:
            if self.settings.backend == "gemini_api" or self.settings.vertex_api_key:
                mode = "api_key"
            elif os.getenv("GOOGLE_ACCESS_TOKEN"):
                mode = "access_token_env"
            else:
                mode = "adc"
            creds = getattr(self._token, "_creds", None)
            g = diagnostics._guard
            record = {
                "started_utc": started.isoformat(timespec="milliseconds"),
                "elapsed_s": round(time.perf_counter() - t0, 3),
                "outcome": outcome, "backend": self.settings.backend,
                **(g(diagnostics.endpoint_facts, url, default={})),
                **(g(diagnostics.request_facts, body, default={})),
                **(g(diagnostics.auth_facts, mode, "x-goog-user-project" in headers, creds, default={})),
                **(g(diagnostics.proxy_facts, default={})),
                "new_connection": trace.new_connection, "tls_handshake": trace.tls_handshake, "ttfb_s": trace.ttfb_s,
            }
            if resp is not None:
                record.update(g(diagnostics.response_facts, resp, default={}))
            if outcome == "http_error":
                record["error"] = g(diagnostics.error_facts, payload, resp.status_code, default=None)
            if exc is not None:
                record["exception_class"] = diagnostics._valid(type(exc).__name__, r"[A-Za-z_][A-Za-z0-9_]{0,60}")
            self.diag.write(record)
        except Exception:  # never let diagnostics change the request outcome
            pass
