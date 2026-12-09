"""Regression checks for spending and honest evaluation reporting; no live calls."""
import csv
import json

import pandas as pd
import pytest

from evaluation import analyze, run_eval
from vto.errors import TryOnError


def manifest(tmp_path, person_bytes, garment_bytes, count=3):
    (tmp_path / "person.jpg").write_bytes(person_bytes)
    (tmp_path / "garment.png").write_bytes(garment_bytes)
    path = tmp_path / "manifest.csv"
    path.write_text("pair_id,person_file,garment_file\n" + "".join(
        f"T{i},person.jpg,garment.png\n" for i in range(count)))
    return path


def test_failed_attempts_consume_budget_and_stop_before_pair(tmp_path, monkeypatch, person_bytes, garment_bytes):
    class FailingProvider:
        name = "vertex"
        model = "test"
        calls = 0

        def generate(self, request):
            self.calls += 1
            raise TryOnError("provider", "temporary failure")

    monkeypatch.setenv("VTO_BACKEND", "vertex")
    monkeypatch.setenv("VTO_MAX_ATTEMPTS", "2")
    provider = FailingProvider()
    run = run_eval.main(["--manifest", str(manifest(tmp_path, person_bytes, garment_bytes)),
                         "--out", str(tmp_path / "runs"), "--max-cost", "0.81"],
                        provider=provider, sleep=lambda _: None)
    status = json.loads((run / "run_status.json").read_text())
    assert provider.calls == 4  # one complete pair, including two attempts per variant
    assert status["state"] == "budget_stopped"
    assert status["recorded_requests"] == 2
    assert status["budget_reserved_usd"] == pytest.approx(0.8)
    assert status["successful_response_estimate_usd"] == 0
    # Operational reporting works even when every output failed and no blind sheet exists.
    report = analyze.analyze(run, [])
    assert report["ops"].completed.sum() == 0


@pytest.mark.parametrize("pair_id", ["../escape", "a/b", "", "CON:device"])
def test_unsafe_pair_ids_fail_before_calls(tmp_path, person_bytes, garment_bytes, pair_id):
    path = manifest(tmp_path, person_bytes, garment_bytes, count=1)
    path.write_text(f"pair_id,person_file,garment_file\n{pair_id},person.jpg,garment.png\n")
    with pytest.raises(SystemExit, match="pair_id"):
        run_eval.read_manifest(path)


@pytest.mark.parametrize("fault", ["missing", "duplicate", "unknown", "fraction", "range", "empty_rater"])
def test_invalid_ratings_rejected(tmp_path, fault):
    key = pd.DataFrame({"blind_id": ["B001", "B002"], "pair_id": ["T1", "T1"],
                        "variant": ["baseline", "improved_prompt"]})
    rows = [{"blind_id": b, "rater": "R1", **{c: 3 for c in analyze.CRIT}, "usable": 1}
            for b in key.blind_id]
    if fault == "missing":
        rows.pop()
    elif fault == "duplicate":
        rows.append(rows[0].copy())
    elif fault == "unknown":
        rows[0]["blind_id"] = "B999"
    elif fault == "fraction":
        rows[0][analyze.CRIT[0]] = 2.5
    elif fault == "range":
        rows[0][analyze.CRIT[0]] = 6
    else:
        rows[0]["rater"] = " "
    path = tmp_path / "ratings.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    with pytest.raises(ValueError):
        analyze.load_ratings([path], key)


def test_mock_cost_is_zero(tmp_path, monkeypatch, person_bytes, garment_bytes):
    monkeypatch.setenv("VTO_BACKEND", "mock")
    run = run_eval.main(["--manifest", str(manifest(tmp_path, person_bytes, garment_bytes, 1)),
                         "--out", str(tmp_path / "runs")])
    assert json.loads((run / "run_status.json").read_text())["state"] == "complete"
    with (run / "results.csv").open(newline="") as fh:
        assert all(float(row["cost_usd"]) == 0 for row in csv.DictReader(fh))
