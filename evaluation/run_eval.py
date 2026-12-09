"""Run every test pair through each workflow variant and record the outcome.

    python -m evaluation.run_eval --manifest private/eval/manifest.csv \
        --variants baseline improved_prompt --max-cost 5

Manifest columns: pair_id, person_file, garment_file[, notes]; file paths are
relative to the manifest's folder. Outputs (images) go to a run folder under
private/eval/runs/ (git-ignored). Every attempt is logged, including failures,
so completion rates reflect the full set. Variants are interleaved per pair to
spread any time-of-day drift in the service evenly over both workflows.
"""
from __future__ import annotations

import argparse
import csv
import json
import hashlib
import math
import re
import subprocess
import sys
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from vto.config import get_settings
from vto.pipeline import VARIANTS, run_tryon
from vto.prompts import PROMPTS
from vto.providers import make_image_provider

RESULT_FIELDS = ["pair_id", "variant", "prompt_version", "preprocess", "ok", "error_kind", "error_detail",
                 "latency_s", "attempts", "cost_usd", "input_tokens", "aspect_ratio", "backend", "model",
                 "budget_reserved_usd", "output_file", "finished_at"]


def read_manifest(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if not {"pair_id", "person_file", "garment_file"}.issubset(reader.fieldnames or []):
            raise SystemExit("Manifest requires pair_id, person_file, garment_file")
        rows = list(reader)
    if not rows:
        raise SystemExit("Manifest is empty")
    seen = set()
    for r in rows:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", r.get("pair_id") or ""):
            raise SystemExit("pair_id must be 1-64 letters, digits, underscores or hyphens")
        if r["pair_id"] in seen:
            raise SystemExit(f"duplicate pair_id {r['pair_id']}")
        seen.add(r["pair_id"])
        for field in ("person_file", "garment_file"):
            if not r.get(field) or not (path.parent / r[field]).is_file():
                raise SystemExit(f"Missing {field} for {r['pair_id']}")
    return rows


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def main(argv: list[str] | None = None, provider=None, sleep=time.sleep) -> Path:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--variants", nargs="+", default=["baseline", "improved_prompt"], choices=list(VARIANTS))
    ap.add_argument("--out", type=Path, default=Path("private/eval/runs"))
    ap.add_argument("--max-cost", type=float, default=5.0, help="reservation limit for this run; not a Cloud billing cap")
    ap.add_argument("--reserve-per-attempt", type=float, default=0.20,
                    help="USD reserved for every attempt, including failures; verify current pricing")
    ap.add_argument("--backend", help="override VTO_BACKEND (mock | vertex | gemini_api)")
    args = ap.parse_args(argv)
    if any(not math.isfinite(x) or x <= 0 for x in (args.max_cost, args.reserve_per_attempt)):
        ap.error("Budget and per-attempt reserve must be positive finite numbers")
    if len(set(args.variants)) != len(args.variants):
        ap.error("Duplicate variants would bias the comparison")

    settings = get_settings()
    if args.backend:
        settings = replace(settings, backend=args.backend)
    if settings.max_attempts < 1:
        ap.error("VTO_MAX_ATTEMPTS must be at least 1")

    pairs = read_manifest(args.manifest)
    provider = provider or make_image_provider(settings)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + f"_{settings.backend}"
    run_dir = args.out / run_id
    (run_dir / "outputs").mkdir(parents=True, exist_ok=False)
    config = {
        "run_id": run_id, "git_commit": git_commit(), "backend": settings.backend,
        "image_model": settings.image_model, "image_size": settings.image_size, "seed": settings.seed,
        "max_attempts": settings.max_attempts, "variants": {v: VARIANTS[v].__dict__ for v in args.variants},
        "prompts": {VARIANTS[v].prompt_version: PROMPTS[VARIANTS[v].prompt_version] for v in args.variants},
        "price_image_output": settings.price_image_output, "manifest": str(args.manifest),
        "n_pairs": len(pairs), "started_at": datetime.now(timezone.utc).isoformat(),
        "manifest_sha256": hashlib.sha256(args.manifest.read_bytes()).hexdigest(),
        "input_sha256": {p["pair_id"]: {f: hashlib.sha256((args.manifest.parent / p[f]).read_bytes()).hexdigest()
                                       for f in ("person_file", "garment_file")} for p in pairs},
        "max_cost_usd": args.max_cost, "reserve_per_attempt_usd": args.reserve_per_attempt,
    }
    (run_dir / "run_config.json").write_text(json.dumps(config, indent=2))

    total_cost = 0.0
    reserved = 0.0
    completed = 0
    per_call_reserve = args.reserve_per_attempt * settings.max_attempts
    def save_status(state):
        (run_dir / "run_status.json").write_text(json.dumps({
            "state": state, "planned_requests": len(pairs) * len(args.variants),
            "recorded_requests": completed, "budget_reserved_usd": round(reserved, 6),
            "successful_response_estimate_usd": round(total_cost, 6),
            "billing_note": "Estimates are not invoices. Failed or timed-out calls may be billed."
        }, indent=2), encoding="utf-8")
    save_status("running")
    results_path = run_dir / "results.csv"
    with results_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=RESULT_FIELDS)
        writer.writeheader()
        for i, pair in enumerate(pairs, 1):
            # Reserve the whole pair first, so budget stopping cannot favor one variant.
            if not settings.is_mock and reserved + per_call_reserve * len(args.variants) > args.max_cost + 1e-9:
                save_status("budget_stopped")
                print(f"Budget reservation limit ${args.max_cost:.2f} reached; stopping before next pair.")
                return run_dir
            base = args.manifest.parent
            person = (base / pair["person_file"]).read_bytes()
            garment = (base / pair["garment_file"]).read_bytes()
            for variant in args.variants:
                call_reserve = 0.0 if settings.is_mock else per_call_reserve
                reserved += call_reserve  # never refund a failed or uncertain call
                save_status("running")
                res = run_tryon(person, garment, variant, provider, settings, sleep=sleep)
                total_cost += res.cost_usd
                completed += 1
                out_file = ""
                if res.ok:
                    ext = "png" if "png" in res.mime else "jpg"
                    out_file = f"outputs/{pair['pair_id']}__{variant}.{ext}"
                    (run_dir / out_file).write_bytes(res.image)
                rec = res.record()
                writer.writerow({**{k: rec.get(k, "") for k in RESULT_FIELDS},
                                 "pair_id": pair["pair_id"], "output_file": out_file,
                                 "budget_reserved_usd": call_reserve,
                                 "finished_at": datetime.now(timezone.utc).isoformat()})
                fh.flush()
                save_status("running")
                status = "ok" if res.ok else f"FAIL {res.error_kind}"
                print(f"[{i}/{len(pairs)}] {pair['pair_id']} {variant}: {status} {res.latency_s}s ${res.cost_usd:.3f}")
    save_status("complete")
    print(f"Done. Successful-response estimate ${total_cost:.2f}; reserved ${reserved:.2f}. Results: {results_path}")
    return run_dir


if __name__ == "__main__":
    main()
