import base64
import csv
import io

import pytest
from PIL import Image

from conftest import make_garment, make_jpeg
from vto.config import Settings
from vto.errors import TryOnError
from vto.pipeline import VARIANTS, run_tryon, run_video
from vto.providers.base import ImageResponse
from vto.providers.mock import MockImageProvider, MockVideoProvider

S = Settings(backend="vertex", project="p")


class FlakyProvider:
    name, model = "vertex", "gemini-3.1-flash-image"

    def __init__(self, errors):
        self.errors = list(errors)
        self.requests = []

    def generate(self, request):
        self.requests.append(request)
        if self.errors:
            raise self.errors.pop(0)
        buf = io.BytesIO()
        Image.new("RGB", (64, 96)).save(buf, format="PNG")
        return ImageResponse(image=buf.getvalue(), mime="image/png", model=self.model, input_tokens=1000)


def test_success_records_cost_and_ratio(person_bytes, garment_bytes):
    res = run_tryon(person_bytes, garment_bytes, "baseline", FlakyProvider([]), S, sleep=lambda s: None)
    assert res.ok and res.attempts == 1 and res.aspect_ratio == "2:3"
    assert res.cost_usd == pytest.approx(0.067 + 1000 / 1e6 * 0.5)
    assert "image" not in res.record()


def test_retries_once_on_transient_error(person_bytes, garment_bytes):
    prov = FlakyProvider([TryOnError("rate_limit", "429")])
    res = run_tryon(person_bytes, garment_bytes, "baseline", prov, S, sleep=lambda s: None)
    assert res.ok and res.attempts == 2


def test_gives_up_after_max_attempts(person_bytes, garment_bytes):
    prov = FlakyProvider([TryOnError("provider"), TryOnError("provider"), TryOnError("provider")])
    res = run_tryon(person_bytes, garment_bytes, "baseline", prov, S, sleep=lambda s: None)
    assert not res.ok and res.error_kind == "provider" and res.attempts == 2 and res.cost_usd == 0


def test_no_retry_on_moderation(person_bytes, garment_bytes):
    prov = FlakyProvider([TryOnError("moderation")])
    res = run_tryon(person_bytes, garment_bytes, "baseline", prov, S, sleep=lambda s: None)
    assert not res.ok and res.attempts == 1 and len(prov.requests) == 1


def test_bad_input_never_reaches_provider(garment_bytes):
    prov = FlakyProvider([])
    res = run_tryon(b"junk", garment_bytes, "baseline", prov, S)
    assert not res.ok and res.error_kind == "input" and prov.requests == []


def test_variants_differ_in_exactly_one_thing(person_bytes, garment_bytes):
    reqs = {}
    for name in VARIANTS:
        prov = FlakyProvider([])
        run_tryon(person_bytes, garment_bytes, name, prov, S)
        reqs[name] = prov.requests[0]
    base, prompt, pre = reqs["baseline"], reqs["improved_prompt"], reqs["improved_preprocess"]
    # prompt variant: same images, different instruction
    assert prompt.person_jpeg == base.person_jpeg and prompt.garment_jpeg == base.garment_jpeg
    assert prompt.instruction != base.instruction
    # preprocess variant: same instruction, different garment image
    assert pre.instruction == base.instruction and pre.garment_jpeg != base.garment_jpeg
    # output aspect ratio held constant
    assert base.aspect_ratio == prompt.aspect_ratio == pre.aspect_ratio


def test_video_with_mock(person_bytes):
    res = run_video(person_bytes, MockVideoProvider(), Settings())
    assert res.ok and res.mime == "image/gif"


# ---------------- web app ----------------
@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient
    import app.server as server
    monkeypatch.setattr(server, "settings", Settings())
    monkeypatch.setattr(server, "_image_provider", MockImageProvider())
    monkeypatch.setattr(server, "_video_provider", MockVideoProvider())
    return TestClient(server.app)


def uri(data, mime="image/jpeg"):
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


def test_app_requires_consent(client):
    r = client.post("/api/tryon", json={"person": uri(make_jpeg()), "garment": uri(make_garment()), "consent": False})
    assert r.status_code == 400 and r.json()["error"]["kind"] == "consent"


def test_app_tryon_and_video(client):
    r = client.post("/api/tryon", json={"person": uri(make_jpeg()), "garment": uri(make_garment(), "image/png"),
                                        "variant": "baseline", "consent": True})
    assert r.status_code == 200 and r.json()["image"].startswith("data:image/png")
    v = client.post("/api/video", json={"image": r.json()["image"], "consent": True})
    assert v.status_code == 200 and v.json()["ok"]


def test_app_rejects_bad_image(client):
    r = client.post("/api/tryon", json={"person": uri(b"nope"), "garment": uri(make_garment()), "consent": True})
    assert r.status_code == 502 and r.json()["error"]["kind"] == "input"


def test_app_info_discloses_mode(client):
    assert client.get("/api/info").json()["disclosure"]["mode"] == "mock"


# ---------------- evaluation end to end ----------------
def test_eval_pipeline_end_to_end(tmp_path, monkeypatch):
    from evaluation import analyze, make_blind_sheet, run_eval
    monkeypatch.setenv("VTO_BACKEND", "mock")
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    rows = []
    for i in range(4):
        (inputs / f"p{i}.jpg").write_bytes(make_jpeg(color=(i * 40, 90, 90)))
        (inputs / f"g{i}.png").write_bytes(make_garment())
        rows.append({"pair_id": f"T{i:02d}", "person_file": f"inputs/p{i}.jpg", "garment_file": f"inputs/g{i}.png"})
    (inputs / "p3.jpg").write_bytes(b"broken")  # one failure must be counted, not hidden
    manifest = tmp_path / "manifest.csv"
    with manifest.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["pair_id", "person_file", "garment_file"])
        w.writeheader()
        w.writerows(rows)

    run_dir = run_eval.main(["--manifest", str(manifest), "--out", str(tmp_path / "runs"),
                             "--variants", "baseline", "improved_prompt"])
    blind = make_blind_sheet.main([str(run_dir)])
    assert (blind / "rating.html").exists()
    key = list(csv.DictReader((blind / "key.csv").open()))
    assert len(key) == 6  # 3 good pairs x 2 variants
    html = (blind / "rating.html").read_text()
    assert "baseline" not in html and "improved_prompt" not in html  # variant names hidden

    for rater, bump in [("R1", 0), ("R2", 1)]:
        with (blind / f"ratings_{rater}.csv").open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["blind_id", "rater", "garment_color", "garment_pattern_shape", "person_consistency",
                        "artifacts", "usable", "notes"])
            for k in key:
                s = 4 if k["variant"] == "improved_prompt" else 3
                w.writerow([k["blind_id"], rater, s, s, min(5, s + bump), s, 1, ""])
    out = analyze.analyze(run_dir, [blind / "ratings_R1.csv", blind / "ratings_R2.csv"])
    ops = out["ops"]
    assert ops.loc["baseline", "requests"] == 4 and ops.loc["baseline", "completed"] == 3
    paired = out["paired"].set_index("criterion")
    assert paired.loc["garment_color", "wins"] == 3 and paired.loc["garment_color", "mean_diff"] == 1
    assert out["kappa"] is not None
    summary = analyze.write_report(out, run_dir, tmp_path / "results")
    text = summary.read_text()
    assert "Paired comparison" in text and "Inter-rater agreement" in text
    assert "manifest" not in (tmp_path / "results" / "run_config.json").read_text()  # no local paths published
