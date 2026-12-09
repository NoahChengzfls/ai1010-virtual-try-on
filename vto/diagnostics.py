"""Privacy-safe diagnostics for Google API calls. Off unless VTO_DIAG_LOG is set.

Purpose: tell apart IAM, billing/trial eligibility, quota, serving-location and network-path causes of a
PERMISSION_DENIED, which the HTTP status and message alone cannot do.

Privacy rule: **nothing is copied from the network or environment unless it passes a strict format
check.** Free text (the server's ``error.message``) is never stored, only a hash and a fixed-label
template class, because a server may echo request content. Response headers are an exact-name allowlist
with value formats. ErrorInfo ``reason``/``domain`` and a few metadata keys must match tight patterns.
Fields that fail validation are dropped. No function here may raise into the request path.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

_TOKEN_MARKERS = ("AIza", "ya29.", "Bearer ", "bearer ", "sk-", "-----BEGIN")

# exact response header name -> value pattern (full match). Nothing else is stored.
HEADER_PATTERNS = {
    "date": r"[A-Za-z]{3}, \d{2} [A-Za-z]{3} \d{4} \d{2}:\d{2}:\d{2} GMT",
    "content-type": r"[a-z]+/[a-z0-9.+-]{1,40}(; ?charset=[A-Za-z0-9-]{1,20})?",
    "content-length": r"\d{1,10}",
    "retry-after": r"\d{1,6}",
    "x-goog-request-id": r"[A-Za-z0-9._:-]{4,128}",
    "x-request-id": r"[A-Za-z0-9._:-]{4,128}",
    "x-cloud-trace-context": r"[0-9a-f]{32}(/\d{1,20})?(;o=[01])?",
}
# ErrorInfo.metadata: key -> value pattern. Anything else is dropped. Keys in HASHED_METADATA are
# stored only as a short hash (to compare across requests without keeping the value).
METADATA_PATTERNS = {
    "service": r"[a-z0-9][a-z0-9.-]{2,62}",
    "location": r"[a-z]{2,20}(-[a-z0-9]{1,12}){0,3}",
    "method": r"[A-Za-z][A-Za-z0-9]*(\.[A-Za-z][A-Za-z0-9]*){1,8}",
    "quota_metric": r"[a-z0-9./_-]{3,150}",
    "quota_limit": r"[A-Za-z0-9./_-]{3,150}",
    "permission": r"[a-z]+(\.[A-Za-z]+){2,3}",
}
HASHED_METADATA = {"consumer", "containerInfo"}
REASON = re.compile(r"[A-Z][A-Z0-9_]{2,63}")
DOMAIN = re.compile(r"[a-z0-9][a-z0-9.-]{2,62}")
RPC_STATUS = re.compile(r"[A-Z][A-Z_]{2,40}")
DETAIL_TYPE = re.compile(r"type\.googleapis\.com/google\.rpc\.([A-Za-z]{1,40})")
PROXY_SCHEMES = {"http", "https", "socks4", "socks4a", "socks5", "socks5h"}
PROXY_ENV = ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy", "HTTP_PROXY", "http_proxy")
HTTP_VERSIONS = {"HTTP/1.0", "HTTP/1.1", "HTTP/2"}
MAX_DETAILS = 8

# Fixed labels for known message templates. The message text itself is never stored.
MESSAGE_TEMPLATES = [
    ("billing_account_ineligible", r"eligible paid billing account"),
    ("billing_disabled", r"billing (account|to be enabled)|requires billing"),
    ("api_disabled_or_unused", r"has not been used in project|is disabled"),
    ("user_project_denied", r"does not have required permission to use project|user project"),
    ("iam_permission_missing", r"permission '[^']{1,100}' denied|iam permission"),
    ("quota", r"quota"),
    ("vpc_sc_or_org_policy", r"prohibited by organization|vpc service controls"),
    ("model_access_or_not_found", r"publisher model|not found|does not have access"),
    ("location_not_supported", r"location is not supported|region"),
]


def short_hash(value, n: int = 10) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    return hashlib.sha256(value[:2000].encode("utf-8", "replace")).hexdigest()[:n]


def _valid(value, pattern, max_len: int = 200) -> str | None:
    """Return ``value`` only if it is a short string that fully matches ``pattern`` and looks non-secret."""
    if not isinstance(value, str) or not 0 < len(value) <= max_len or "\n" in value or "\r" in value:
        return None
    if any(marker in value for marker in _TOKEN_MARKERS):
        return None
    if isinstance(pattern, str):
        pattern = re.compile(pattern)
    return value if pattern.fullmatch(value) else None


def _guard(fn, *args, default=None):
    try:
        return fn(*args)
    except Exception:
        return default


def classify_message(message) -> str:
    """Map a server message to a fixed template label. Returns a label, never any part of the text."""
    if not isinstance(message, str):
        return "unclassified"
    text = message[:2000].lower()
    for label, pattern in MESSAGE_TEMPLATES:
        if re.search(pattern, text):
            return label
    return "unclassified"


def endpoint_facts(url: str) -> dict:
    parts = urlsplit(url)
    facts = {"host": _valid(parts.hostname, r"[a-z0-9.-]{3,80}")}
    m = re.search(r"/projects/([^/]+)/locations/([^/]+)/publishers/[^/]+/models/([^/:]+):(\w+)", parts.path)
    if m:
        facts.update(project_hash=short_hash(m.group(1)), location=_valid(m.group(2), r"[a-z0-9-]{1,40}"),
                     model=_valid(m.group(3), r"[A-Za-z0-9._-]{1,80}"), method=_valid(m.group(4), r"[A-Za-z]{1,40}"))
    else:
        facts["path_hash"] = short_hash(parts.path)
    return facts


def request_facts(body) -> dict:
    """Sizes and counts only; image and prompt content are never read into the record."""
    images = 0
    contents = body.get("contents", []) if isinstance(body, dict) else []
    for content in contents if isinstance(contents, list) else []:
        parts = content.get("parts", []) if isinstance(content, dict) else []
        images += sum(1 for p in parts if isinstance(p, dict) and "inlineData" in p)
    return {"body_json_bytes": _guard(lambda: len(json.dumps(body, separators=(",", ":")))), "inline_images": images}


def proxy_facts(environ=None) -> dict:
    """Scheme and a hash of host:port only. A malformed proxy value never raises."""
    env = os.environ if environ is None else environ
    for name in PROXY_ENV:
        value = env.get(name)
        if not value:
            continue
        facts = {"proxy_env": name, "no_proxy_set": bool(env.get("NO_PROXY") or env.get("no_proxy"))}
        try:
            parts = urlsplit(value if "://" in value else "//" + value)
            scheme = (parts.scheme or "").lower()
            facts["proxy_scheme"] = scheme if scheme in PROXY_SCHEMES else "other"
            try:
                port = parts.port
            except ValueError:
                port = None
                facts["proxy_port_valid"] = False
            facts["proxy_endpoint_hash"] = short_hash(f"{parts.hostname}:{port}")
        except Exception:
            facts["proxy_scheme"] = "unparseable"
        return facts
    return {"proxy_env": None}


def auth_facts(mode: str, user_project_header: bool, creds=None) -> dict:
    facts = {"auth_mode": mode if mode in {"adc", "api_key", "access_token_env"} else "other",
             "user_project_header_sent": bool(user_project_header)}
    if creds is not None:
        facts["credential_class"] = _valid(type(creds).__name__, r"[A-Za-z_][A-Za-z0-9_]{0,60}")
        facts["credential_has_quota_project"] = bool(getattr(creds, "quota_project_id", None))
        expiry = getattr(creds, "expiry", None)
        if isinstance(expiry, datetime):
            seconds = (expiry.replace(tzinfo=timezone.utc) - datetime.now(timezone.utc)).total_seconds()
            facts["token_minutes_left_bucket"] = max(-1, min(60, int(seconds // 600) * 10))
    return facts


def response_facts(resp) -> dict:
    headers = {}
    for name, value in resp.headers.items():
        key = str(name).lower()
        if key in HEADER_PATTERNS and key not in headers:
            valid = _valid(value, HEADER_PATTERNS[key], 200)
            if valid is not None:
                headers[key] = valid
    version = getattr(resp, "http_version", None)
    return {"status_code": int(resp.status_code), "http_version": version if version in HTTP_VERSIONS else None,
            "response_bytes": len(resp.content), "headers": headers}


def _detail_facts(item) -> dict | None:
    if not isinstance(item, dict):
        return None
    type_match = DETAIL_TYPE.fullmatch(item.get("@type")) if isinstance(item.get("@type"), str) else None
    facts = {"type": type_match.group(1) if type_match else "other",
             "reason": _valid(item.get("reason"), REASON, 64), "domain": _valid(item.get("domain"), DOMAIN, 63),
             "metadata": {}}
    metadata = item.get("metadata")
    if isinstance(metadata, dict):
        for key in METADATA_PATTERNS:
            valid = _valid(metadata.get(key), METADATA_PATTERNS[key], 150)
            if valid is not None:
                facts["metadata"][key] = valid
        for key in HASHED_METADATA:
            hashed = short_hash(metadata.get(key))
            if hashed:
                facts["metadata"][key] = "sha:" + hashed
    return facts


def error_facts(payload, http_status) -> dict:
    """Status, code, ErrorInfo-style details and a template class. No free text from the server."""
    err = {}
    if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
        err = payload["error"]
    elif isinstance(payload, list) and payload and isinstance(payload[0], dict) and isinstance(payload[0].get("error"), dict):
        err = payload[0]["error"]
    raw_details = err.get("details")
    details = [d for d in (_detail_facts(i) for i in (raw_details if isinstance(raw_details, list) else [])[:MAX_DETAILS])
               if d is not None]
    code = err.get("code")
    return {"http_status": http_status if isinstance(http_status, int) else None,
            "rpc_status": _valid(err.get("status"), RPC_STATUS, 41),
            "rpc_code": code if isinstance(code, int) and not isinstance(code, bool) and 0 <= code <= 599 else None,
            "message_class": classify_message(err.get("message")), "message_hash": short_hash(err.get("message"), 12),
            "details": details}


class DiagnosticLog:
    """Append-only JSONL (owner-only permissions where supported). ``None`` path disables it."""

    def __init__(self, path):
        self.path = Path(path) if path else None
        self._lock = threading.Lock()
        self._seq = 0

    @property
    def enabled(self) -> bool:
        return self.path is not None

    def write(self, record: dict) -> None:
        if not self.enabled:
            return
        try:
            with self._lock:
                self._seq += 1
                line = json.dumps({"seq": self._seq, "pid": os.getpid(), **record}, sort_keys=True) + "\n"
                self.path.parent.mkdir(parents=True, exist_ok=True)
                fd = os.open(self.path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
                with os.fdopen(fd, "a", encoding="utf-8") as fh:
                    fh.write(line)
        except Exception:  # diagnostics must never break a request
            pass


class TraceTimer:
    """httpcore trace hook: new connection / TLS handshake / time to response headers.

    httpcore calls this inside the request, so it must never raise.
    """

    def __init__(self):
        self.t0 = time.perf_counter()
        self.new_connection = False
        self.tls_handshake = False
        self.ttfb_s = None

    def __call__(self, event, info=None) -> None:
        try:
            if not isinstance(event, str):
                return
            if event.startswith("connection.") and event.endswith(".started"):
                self.new_connection = True
            if event.startswith("connection.start_tls"):
                self.tls_handshake = True
            if event.endswith("receive_response_headers.complete") and self.ttfb_s is None:
                self.ttfb_s = round(time.perf_counter() - self.t0, 3)
        except Exception:
            pass
