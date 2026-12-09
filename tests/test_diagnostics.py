import json
from dataclasses import replace

import httpx
import pytest

from vto import diagnostics
from vto.config import Settings
from vto.errors import TryOnError
from vto.google_api import GoogleClient
from vto.providers.base import ImageRequest
from vto.providers.gemini_image import GeminiImageProvider

SECRET_TOKEN = "ya29.SECRET-TOKEN-VALUE"
API_KEY = "AIzaSyD-FAKE-API-KEY-ECHOED-1234567890"
PROJECT = "my-secret-project-id"
PROMPT = "UNIQUE PROMPT TEXT 7f3a"
PHOTO = b"\xff\xd8PHOTO-BYTES-MARKER"
BILLING_MSG = "Access requires an eligible paid billing account in a supported region, subject to our terms and policies."
ECHO_MSG = f"Request rejected: key={API_KEY} prompt={PROMPT} owner someone@example.com projects/123456789012"


def settings(tmp_path, **kw):
    return Settings(backend="vertex", project=PROJECT, seed=42, diag_log=str(tmp_path / "diag.jsonl"), **kw)


def client(handler, st):
    return GoogleClient(st, http=httpx.Client(transport=httpx.MockTransport(handler)),
                        token_provider=lambda: SECRET_TOKEN)


def request():
    return ImageRequest(person_jpeg=PHOTO, garment_jpeg=PHOTO, instruction=PROMPT, aspect_ratio="2:3")


def error_response(message=BILLING_MSG, details=None, headers=None, status=403):
    body = {"error": {"code": status, "status": "PERMISSION_DENIED", "message": message,
                      "details": [] if details is None else details}}
    return httpx.Response(status, json=body, headers=headers or {})


def info(**over):
    item = {"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "SOME_REASON_CODE",
            "domain": "aiplatform.googleapis.com",
            "metadata": {"service": "aiplatform.googleapis.com", "consumer": "projects/123456789012",
                         "location": "global", "unlisted_key": "dropped"}}
    item.update(over)
    return item


def run_denied(tmp_path, response, monkeypatch=None):
    st = settings(tmp_path)
    with pytest.raises(TryOnError) as e:
        GeminiImageProvider(st, client=client(lambda r: response, st)).generate(request())
    return e.value, st


def records(tmp_path):
    return [json.loads(line) for line in (tmp_path / "diag.jsonl").read_text().splitlines()]


def raw(tmp_path):
    return (tmp_path / "diag.jsonl").read_text()


def test_403_record_keeps_diagnostics_and_original_classification(tmp_path, monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "socks5h://user:pw@proxy.internal.example:1080")
    headers = {"x-goog-request-id": "req-abc_123", "date": "Tue, 09 Dec 2026 01:02:03 GMT", "server": "ESF",
               "via": "1.1 proxy.internal.example", "alt-svc": 'h3=":443"; ma=2592000', "set-cookie": "sid=SECRET",
               "x-cloud-trace-context": "0123456789abcdef0123456789abcdef/12345;o=1"}
    err, _ = run_denied(tmp_path, error_response(details=[info()], headers=headers))
    assert err.kind == "auth" and err.retryable is False  # classification unchanged
    text = raw(tmp_path)
    for secret in (SECRET_TOKEN, PROJECT, PROMPT, "PHOTO-BYTES", "123456789012", "proxy.internal.example",
                   "user:pw", "SECRET", "unlisted_key", "ESF", "h3=", "eligible paid billing", "terms and policies"):
        assert secret not in text, secret
    (rec,) = records(tmp_path)
    assert rec["outcome"] == "http_error" and rec["status_code"] == 403
    assert (rec["location"], rec["model"], rec["method"]) == ("global", "gemini-3.1-flash-image", "generateContent")
    assert rec["inline_images"] == 2 and rec["user_project_header_sent"] is True and rec["auth_mode"] == "adc"
    assert (rec["proxy_scheme"], rec["proxy_env"]) == ("socks5h", "HTTPS_PROXY") and rec["proxy_endpoint_hash"]
    assert set(rec["headers"]) == {"date", "content-type", "content-length", "x-goog-request-id", "x-cloud-trace-context"}
    e = rec["error"]
    assert e["rpc_status"] == "PERMISSION_DENIED" and e["message_class"] == "billing_account_ineligible"
    assert "message" not in e and e["message_hash"]
    d = e["details"][0]
    assert (d["type"], d["reason"], d["domain"]) == ("ErrorInfo", "SOME_REASON_CODE", "aiplatform.googleapis.com")
    assert set(d["metadata"]) == {"service", "location", "consumer"} and d["metadata"]["consumer"].startswith("sha:")


def test_sensitive_echo_in_message_and_metadata_is_never_stored(tmp_path):
    details = [info(reason=f"{API_KEY}", domain=PROMPT,
                    metadata={"service": API_KEY, "location": PROMPT, "method": f"a.{API_KEY}",
                              "quota_metric": f"{PROMPT}", "permission": "x", "consumer": API_KEY}),
               info(reason="lower_case_reason", domain="UPPER.example", **{"@type": f"evil/{PROMPT}"})]
    run_denied(tmp_path, error_response(message=ECHO_MSG, details=details))
    text = raw(tmp_path)
    for secret in (API_KEY, PROMPT, "someone@example.com", "123456789012", "UPPER", "lower_case_reason", "evil"):
        assert secret not in text, secret
    e = records(tmp_path)[0]["error"]
    assert e["message_class"] == "unclassified"
    assert all(x["reason"] is None and x["domain"] is None for x in e["details"])
    assert e["details"][0]["metadata"] == {"consumer": e["details"][0]["metadata"]["consumer"]}  # hash only
    assert e["details"][1]["type"] == "other"


def test_malicious_headers_are_dropped(tmp_path):
    headers = {"x-goog-request-id": "bad value with spaces " + API_KEY, "x-goog-evil": SECRET_TOKEN,
               "x-request-id": "x" * 500, "date": f"Tue {PROMPT}", "content-type": f"text/{PROMPT} Bearer zz",
               "retry-after": "soon", "x-cloud-trace-context": PROMPT, "authorization": "Bearer " + SECRET_TOKEN}
    run_denied(tmp_path, error_response(headers=headers))
    text = raw(tmp_path)
    for secret in (API_KEY, SECRET_TOKEN, PROMPT, "x-goog-evil", "xxxx"):
        assert secret not in text, secret
    assert set(records(tmp_path)[0]["headers"]) == {"content-length"}  # content-type value was rejected too


@pytest.mark.parametrize("details", [
    "not a list", {"a": 1}, [None, 5, "x", [], {"metadata": []}, {"metadata": "m"}, {"metadata": {"service": 7}}],
    [{"@type": 5, "reason": 7, "domain": ["a"], "metadata": {"service": None, "consumer": {"nested": 1}}}],
    [info()] * 50, [{"reason": "A" * 5000, "domain": "a" * 5000, "metadata": {"service": "a" * 5000}}],
])
def test_odd_error_shapes_do_not_change_outcome_or_leak(tmp_path, details):
    err, _ = run_denied(tmp_path, error_response(details=details))
    assert err.kind == "auth"
    (rec,) = records(tmp_path)
    assert len(rec["error"]["details"]) <= diagnostics.MAX_DETAILS
    assert "AAAAAAAA" not in raw(tmp_path)


@pytest.mark.parametrize("payload", [None, [], [1], {"error": {"code": True, "status": 5, "message": 7}},
                                     {"error": {"code": 10 ** 9, "status": "lower"}}])
def test_odd_payload_shapes(tmp_path, payload):
    st = settings(tmp_path)
    with pytest.raises(TryOnError):
        GeminiImageProvider(st, client=client(lambda r: httpx.Response(403, json=payload), st)).generate(request())
    e = records(tmp_path)[0]["error"]
    assert e["rpc_code"] is None and e["rpc_status"] is None


@pytest.mark.parametrize("value", ["socks5h://host:notaport", "host:99999", "socks5://:1080", "http://[::1", "::::",
                                   "ftp://weird:1", "socks5://u:p@h:-1", "x" * 5000])
def test_bad_proxy_values_never_break_the_request(tmp_path, monkeypatch, value):
    monkeypatch.setenv("HTTPS_PROXY", value)
    facts = diagnostics.proxy_facts()
    assert facts["proxy_env"] == "HTTPS_PROXY" and "proxy_scheme" in facts
    err, _ = run_denied(tmp_path, error_response())
    assert err.kind == "auth" and len(records(tmp_path)) == 1
    assert "notaport" not in raw(tmp_path) and "u:p" not in raw(tmp_path)


def test_internal_failures_do_not_change_outcome(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("diagnostics bug")

    for name in ("endpoint_facts", "request_facts", "auth_facts", "proxy_facts", "response_facts", "error_facts"):
        monkeypatch.setattr(diagnostics, name, boom)
    err, _ = run_denied(tmp_path, error_response())
    assert err.kind == "auth"
    monkeypatch.setattr(diagnostics.DiagnosticLog, "write", boom)
    err, _ = run_denied(tmp_path, error_response())
    assert err.kind == "auth"


def test_trace_hook_never_raises():
    t = diagnostics.TraceTimer()
    for event in (None, 5, b"x", "connection.connect_tcp.started", "connection.start_tls.started",
                  "http11.receive_response_headers.complete"):
        t(event, object())
    assert t.new_connection and t.tls_handshake and t.ttfb_s is not None


def test_unwritable_log_does_not_change_outcome(tmp_path):
    blocked = tmp_path / "file"
    blocked.write_text("x")
    st = replace(settings(tmp_path), diag_log=str(blocked / "sub" / "diag.jsonl"))
    with pytest.raises(TryOnError) as e:
        GeminiImageProvider(st, client=client(lambda r: error_response(), st)).generate(request())
    assert e.value.kind == "auth"


def test_network_error_records_class_only(tmp_path):
    def down(request_):
        raise httpx.ConnectError("connect to proxy.internal.example failed")

    st = settings(tmp_path)
    with pytest.raises(TryOnError) as e:
        GeminiImageProvider(st, client=client(down, st)).generate(request())
    assert e.value.kind == "network"
    assert "proxy.internal.example" not in raw(tmp_path)
    assert records(tmp_path)[0]["exception_class"] == "ConnectError"


def test_success_record_has_no_response_body(tmp_path):
    st = settings(tmp_path)
    c = client(lambda r: httpx.Response(200, json={"marker": "RESPONSE-BODY-MARKER"}), st)
    assert c.post(c.image_url(), {"contents": []}) == {"marker": "RESPONSE-BODY-MARKER"}
    assert "RESPONSE-BODY-MARKER" not in raw(tmp_path) and records(tmp_path)[0]["outcome"] == "ok"


def test_disabled_adds_no_behavior(tmp_path, monkeypatch):
    seen = []

    def handler(request_):
        seen.append((str(request_.url), dict(request_.headers), request_.content))
        return httpx.Response(200, json={})

    def forbidden(*a, **k):
        pytest.fail("diagnostics code must not run when disabled")

    off = replace(settings(tmp_path), diag_log=None)
    monkeypatch.setattr(diagnostics, "TraceTimer", forbidden)
    for name in ("endpoint_facts", "request_facts", "auth_facts", "proxy_facts", "response_facts", "error_facts"):
        monkeypatch.setattr(diagnostics, name, forbidden)
    c = client(handler, off)
    c.post(c.image_url(), {"contents": [{"parts": [{"text": "x"}]}]})
    monkeypatch.undo()
    on = settings(tmp_path)
    c2 = client(handler, on)
    c2.post(c2.image_url(), {"contents": [{"parts": [{"text": "x"}]}]})
    assert seen[0] == seen[1]  # identical wire request with and without diagnostics
    assert len(records(tmp_path)) == 1


@pytest.mark.parametrize("message,label", [
    (BILLING_MSG, "billing_account_ineligible"), ("Quota exceeded for x", "quota"),
    ("Permission 'aiplatform.endpoints.predict' denied on resource", "iam_permission_missing"),
    ("Vertex AI API has not been used in project 1 before or it is disabled", "api_disabled_or_unused"),
    (ECHO_MSG, "unclassified"), (None, "unclassified"), (12, "unclassified")])
def test_message_template_classes(message, label):
    assert diagnostics.classify_message(message) == label


def test_error_body_that_is_a_bare_string_behaves_exactly_as_before(tmp_path):
    """Pre-existing behaviour (an AttributeError in error parsing) is not altered by diagnostics."""
    outcomes = []
    for log in (None, str(tmp_path / "diag.jsonl")):
        st = replace(settings(tmp_path), diag_log=log)
        c = client(lambda r: httpx.Response(403, json={"error": "string"}), st)
        with pytest.raises(AttributeError):
            c.post(c.image_url(), {"contents": []})
        outcomes.append("AttributeError")
    assert outcomes == ["AttributeError"] * 2


# ---- review additions: real transport trace, hostile-data fuzz, file permissions ------------------------
import os
import random
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


class _Keepalive(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        body = b'{"ok": true}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def test_trace_hook_on_a_real_connection_sees_new_then_reused_connection():
    server = HTTPServer(("127.0.0.1", 0), _Keepalive)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/"
        with httpx.Client(trust_env=False) as http:
            first, second = diagnostics.TraceTimer(), diagnostics.TraceTimer()
            assert http.get(url, extensions={"trace": first}).status_code == 200
            assert http.get(url, extensions={"trace": second}).status_code == 200
        assert first.new_connection is True and first.ttfb_s is not None
        assert second.new_connection is False and second.ttfb_s is not None
    finally:
        server.shutdown()


CANARY = "ZZ canary_SECRET 0xDEADBEEF"  # contains a space and mixed case, so it can never pass a validator


def _hostile(rng, depth=0):
    kinds = ["str", "int", "none", "list", "dict", "bool", "float"]
    kind = rng.choice(kinds if depth < 3 else ["str", "int", "none"])
    if kind == "str":
        return rng.choice([CANARY, "OK_REASON", "x" * rng.randint(0, 400), "a.b.c", "", f"{CANARY}\n{CANARY}"])
    if kind == "int":
        return rng.choice([0, 403, -1, 10 ** 12])
    if kind == "list":
        return [_hostile(rng, depth + 1) for _ in range(rng.randint(0, 12))]
    if kind == "dict":
        keys = ["message", "status", "code", "details", "metadata", "reason", "domain", "@type", "service",
                "location", "consumer", CANARY, "x-goog-" + CANARY]
        return {rng.choice(keys): _hostile(rng, depth + 1) for _ in range(rng.randint(0, 8))}
    if kind == "bool":
        return rng.random() < 0.5
    if kind == "float":
        return 1e308
    return None


def test_fuzz_hostile_error_bodies_and_headers_never_leak_free_text(tmp_path):
    rng = random.Random(20261209)
    st = settings(tmp_path)
    for i in range(300):
        body = {"error": {"code": 403, "status": "PERMISSION_DENIED", "message": CANARY * rng.randint(0, 3),
                          "details": [_hostile(rng) for _ in range(rng.randint(0, 6))]}} if i % 3 else _hostile(rng)
        headers = {"x-goog-request-id": CANARY, "date": CANARY, "retry-after": CANARY, "x-goog-" + CANARY.split()[0]: "v"}
        try:
            resp = httpx.Response(rng.choice([400, 401, 403, 429, 500]), json=body, headers=headers)
        except (TypeError, ValueError):
            continue
        c = client(lambda r, resp=resp: resp, st)
        try:
            c.post(c.image_url(), {"contents": []})
        except (TryOnError, AttributeError):  # AttributeError is the pre-existing bare-string parsing bug
            pass
    text = raw(tmp_path)
    assert "canary" not in text.lower() and "DEADBEEF" not in text
    assert len(text.splitlines()) > 150  # the fuzz really exercised the writer
    assert all(json.loads(line) for line in text.splitlines())


@pytest.mark.skipif(os.name == "nt", reason="POSIX permission bits")
def test_log_file_is_owner_only(tmp_path):
    run_denied(tmp_path, error_response())
    assert (tmp_path / "diag.jsonl").stat().st_mode & 0o077 == 0
