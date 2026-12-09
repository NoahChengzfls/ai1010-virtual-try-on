import base64
import json
from dataclasses import replace

import httpx
import pytest

from vto.config import Settings
from vto.errors import TryOnError
from vto.google_api import GoogleClient
from vto.providers.base import ImageRequest
from vto.providers.gemini_image import GeminiImageProvider, build_request_body, parse_response
from vto.providers.veo import VeoVideoProvider

VERTEX = Settings(backend="vertex", project="proj-123", seed=42)
PNG = base64.b64encode(b"\x89PNG fake").decode()


def client_with(handler, settings=VERTEX):
    return GoogleClient(settings, http=httpx.Client(transport=httpx.MockTransport(handler)),
                        token_provider=lambda: "tok")


def req():
    return ImageRequest(person_jpeg=b"P", garment_jpeg=b"G", instruction="do it", aspect_ratio="2:3")


def ok_body():
    return {"candidates": [{"finishReason": "STOP", "content": {"parts": [
        {"text": "thinking", "thought": True},
        {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(b"thought").decode()}, "thought": True},
        {"text": "Here you go"},
        {"inlineData": {"mimeType": "image/png", "data": PNG}}]}}],
        "usageMetadata": {"promptTokenCount": 600, "candidatesTokenCount": 1120},
        "modelVersion": "gemini-3.1-flash-image"}


def test_request_body_layout_and_config():
    body = build_request_body(req(), VERTEX)
    parts = body["contents"][0]["parts"]
    assert [("text" in p, "inlineData" in p) for p in parts] == [
        (True, False), (False, True), (True, False), (False, True), (True, False)]
    assert parts[-1]["text"] == "do it"
    cfg = body["generationConfig"]
    assert cfg["imageConfig"] == {"aspectRatio": "2:3", "imageSize": "1K"}
    assert cfg["seed"] == 42 and "IMAGE" in cfg["responseModalities"]


def test_image_size_omitted_for_gemini_25():
    body = build_request_body(req(), replace(VERTEX, image_model="gemini-2.5-flash-image"))
    assert "imageSize" not in body["generationConfig"]["imageConfig"]


def test_parse_skips_thought_images():
    r = parse_response(ok_body(), "m")
    assert r.image == b"\x89PNG fake" and r.input_tokens == 600 and r.note == "Here you go"


@pytest.mark.parametrize("body,kind", [
    ({"promptFeedback": {"blockReason": "SAFETY"}}, "moderation"),
    ({"candidates": [{"finishReason": "IMAGE_SAFETY", "content": {"parts": []}}]}, "moderation"),
    ({"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "I can't"}]}}]}, "no_image"),
    ({"candidates": []}, "no_image"),
])
def test_parse_failures(body, kind):
    with pytest.raises(TryOnError) as e:
        parse_response(body, "m")
    assert e.value.kind == kind


def test_vertex_url_and_auth_header():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=ok_body())

    out = GeminiImageProvider(VERTEX, client=client_with(handler)).generate(req())
    assert seen["url"] == ("https://aiplatform.googleapis.com/v1/projects/proj-123/locations/global"
                           "/publishers/google/models/gemini-3.1-flash-image:generateContent")
    assert seen["auth"] == "Bearer tok"
    assert out.mime == "image/png"


def test_gemini_api_uses_api_key():
    settings = Settings(backend="gemini_api", gemini_api_key="k")
    seen = {}

    def handler(request):
        seen["url"], seen["key"] = str(request.url), request.headers.get("x-goog-api-key")
        return httpx.Response(200, json=ok_body())

    GeminiImageProvider(settings, client=client_with(handler, settings)).generate(req())
    assert seen["url"].startswith("https://generativelanguage.googleapis.com/v1beta/models/")
    assert seen["key"] == "k"


@pytest.mark.parametrize("status,api_status,kind,retryable", [
    (400, "INVALID_ARGUMENT", "input", False),
    (403, "PERMISSION_DENIED", "auth", False),
    (404, "NOT_FOUND", "config", False),
    (429, "RESOURCE_EXHAUSTED", "rate_limit", True),
    (500, "INTERNAL", "provider", True),
    (503, "UNAVAILABLE", "provider", True),
])
def test_http_errors_classified(status, api_status, kind, retryable):
    def handler(request):
        return httpx.Response(status, json={"error": {"code": status, "status": api_status, "message": "x"}})

    with pytest.raises(TryOnError) as e:
        GeminiImageProvider(VERTEX, client=client_with(handler)).generate(req())
    assert e.value.kind == kind and e.value.retryable is retryable


def test_timeout_and_network():
    def timeout(request):
        raise httpx.ReadTimeout("slow")

    def down(request):
        raise httpx.ConnectError("down")

    for handler, kind in [(timeout, "timeout"), (down, "network")]:
        with pytest.raises(TryOnError) as e:
            GeminiImageProvider(VERTEX, client=client_with(handler)).generate(req())
        assert e.value.kind == kind


def test_missing_project_is_config_error():
    with pytest.raises(TryOnError) as e:
        client_with(lambda r: None, Settings(backend="vertex")).image_url()
    assert e.value.kind == "config"


@pytest.mark.parametrize("url", [
    "https://example.com/upload", "http://aiplatform.googleapis.com/v1",
    "https://aiplatform.googleapis.com.example.com/v1",
    "https://aiplatform.googleapis.com:444/v1", "https://user@aiplatform.googleapis.com/v1",
])
def test_unapproved_destination_rejected_before_auth_or_upload(url):
    def unexpected(*args, **kwargs):
        pytest.fail("No credentials or photo request should be produced")
    client = GoogleClient(VERTEX, http=httpx.Client(transport=httpx.MockTransport(unexpected)),
                          token_provider=unexpected)
    with pytest.raises(TryOnError, match="approved Google"):
        client.post(url, {"photo": "private"})


def test_provider_redirect_does_not_forward_photo_or_token():
    seen = []
    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(307, headers={"Location": "https://example.com/upload"})
    client = GoogleClient(VERTEX, http=httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True),
                          token_provider=lambda: "tok")
    with pytest.raises(TryOnError, match="redirect refused"):
        client.post(client.image_url(), {"photo": "private"})
    assert seen == [client.image_url()]


# ---------------- Veo ----------------
def test_veo_submit_poll_and_decode():
    calls = []

    def handler(request):
        url = str(request.url)
        body = json.loads(request.content)
        calls.append((url.rsplit(":", 1)[1], body))
        if url.endswith(":predictLongRunning"):
            return httpx.Response(200, json={"name": "projects/p/operations/op1"})
        if len([c for c in calls if c[0] == "fetchPredictOperation"]) < 2:
            return httpx.Response(200, json={"name": "projects/p/operations/op1", "done": False})
        return httpx.Response(200, json={"name": "op1", "done": True, "response": {
            "videos": [{"bytesBase64Encoded": base64.b64encode(b"MP4").decode(), "mimeType": "video/mp4"}]}})

    prov = VeoVideoProvider(VERTEX, client=client_with(handler), sleep=lambda s: None)
    out = prov.generate(b"img", "turn", "no", "9:16")
    assert out.video == b"MP4" and out.seconds == 4
    submit = calls[0][1]
    assert submit["parameters"]["aspectRatio"] == "9:16"
    assert submit["parameters"]["durationSeconds"] == 4 and submit["parameters"]["generateAudio"] is False
    assert submit["instances"][0]["image"]["mimeType"] == "image/png"
    assert calls[1][1] == {"operationName": "projects/p/operations/op1"}


def test_veo_filtered_is_moderation():
    def handler(request):
        if str(request.url).endswith(":predictLongRunning"):
            return httpx.Response(200, json={"name": "op", "done": True, "response": {
                "raiMediaFilteredCount": 1, "raiMediaFilteredReasons": ["person"]}})
        raise AssertionError

    with pytest.raises(TryOnError) as e:
        VeoVideoProvider(VERTEX, client=client_with(handler), sleep=lambda s: None).generate(b"i", "p", "n", "9:16")
    assert e.value.kind == "moderation"


def test_veo_operation_error_and_timeout():
    def err(request):
        return httpx.Response(200, json={"name": "op", "done": True, "error": {"code": 3, "message": "bad"}})

    with pytest.raises(TryOnError) as e:
        VeoVideoProvider(VERTEX, client=client_with(err), sleep=lambda s: None).generate(b"i", "p", "n", "9:16")
    assert e.value.kind == "input"

    def never(request):
        return httpx.Response(200, json={"name": "op", "done": False})

    with pytest.raises(TryOnError) as e:
        VeoVideoProvider(VERTEX, client=client_with(never), sleep=lambda s: None,
                         max_wait_s=10, poll_interval_s=5).generate(b"i", "p", "n", "9:16")
    assert e.value.kind == "timeout"


def test_veo_requires_vertex():
    settings = Settings(backend="gemini_api", gemini_api_key="k")
    with pytest.raises(TryOnError) as e:
        VeoVideoProvider(settings, client=client_with(lambda r: None, settings)).generate(b"i", "p", "n", "9:16")
    assert e.value.kind == "config"


def test_user_adc_sends_quota_project():
    seen = {}

    def handler(request):
        seen["proj"] = request.headers.get("x-goog-user-project")
        return httpx.Response(200, json=ok_body())

    GeminiImageProvider(VERTEX, client=client_with(handler)).generate(req())
    assert seen["proj"] == "proj-123"


def test_smoke_test_script(tmp_path, monkeypatch):
    from scripts import smoke_test
    import vto.google_api as ga

    def fake_post(self, url, body, timeout=None):
        if url.endswith(":generateContent"):
            import io
            from PIL import Image
            buf = io.BytesIO()
            Image.new("RGB", (100, 100), "green").save(buf, format="PNG")
            return {"candidates": [{"content": {"parts": [{"inlineData": {
                "mimeType": "image/png", "data": base64.b64encode(buf.getvalue()).decode()}}]}}]}
        if url.endswith(":predictLongRunning"):
            return {"name": "op", "done": True, "response": {"videos": [
                {"bytesBase64Encoded": base64.b64encode(b"MP4").decode(), "mimeType": "video/mp4"}]}}
        raise AssertionError(url)

    monkeypatch.setattr(ga.GoogleClient, "post", fake_post)
    monkeypatch.setenv("VTO_BACKEND", "vertex")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "p")
    assert smoke_test.main(["--video", "--out", str(tmp_path)]) == 0
    assert (tmp_path / "garment_green_star.png").exists() and (tmp_path / "garment_green_star.mp4").read_bytes() == b"MP4"
