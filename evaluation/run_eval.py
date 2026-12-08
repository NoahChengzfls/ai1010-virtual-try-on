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
                 "output_file", "finished_at"]


def read_manifest(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if r.get("pair_id")]
    seen = set()
    for r in rows:
        if r["pair_id"] in seen:
            raise SystemExit(f"duplicate pair_id {r['pair_id']}")
        seen.add(r["pair_id"])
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
    ap.add_argument("--max-cost", type=float, default=5.0, help="stop before exceeding this estimated USD total")
    ap.add_argument("--backend", help="override VTO_BACKEND (mock | vertex | gemini_api)")
    args = ap.parse_args(argv)

    settings = get_settings()
    if args.backend:
        settings = replace(settings, backend=args.backend)
    provider = provider or make_image_provider(settings)

    pairs = read_manifest(args.manifest)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + f"_{settings.backend}"
    run_dir = args.out / run_id
    (run_dir / "outputs").mkdir(parents=True, exist_ok=False)
    config = {
        "run_id": run_id, "git_commit": git_commit(), "backend": settings.backend,
        "image_model": settings.image_model, "image_size": settings.image_size, "seed": settings.seed,
        "max_attempts": settings.max_attempts, "variants": {v: VARIANTS[v].__dict__ for v in args.variants},
        "prompts": {VARIANTS[v].prompt_version: PROMPTS[VARIANTS[v].prompt_version] for v in args.variants},
        "price_image_output": settings.price_image_output, "manifest": str(args.manifest),
        "n_pairs": len(pairs), "started_at": datetime.now(timezone.utc).isoformat(),
    }
    (run_dir / "run_config.json").write_text(json.dumps(config, indent=2))

    total_cost = 0.0
    per_call_estimate = settings.price_image_output * settings.max_attempts
    results_path = run_dir / "results.csv"
    with results_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=RESULT_FIELDS)
        writer.writeheader()
        for i, pair in enumerate(pairs, 1):
            base = args.manifest.parent
            person = (base / pair["person_file"]).read_bytes()
            garment = (base / pair["garment_file"]).read_bytes()
            for variant in args.variants:
                if not settings.is_mock and total_cost + per_call_estimate > args.max_cost:
                    print(f"Budget limit ${args.max_cost:.2f} reached; stopping.", file=sys.stderr)
                    return run_dir
                res = run_tryon(person, garment, variant, provider, settings, sleep=sleep)
                total_cost += res.cost_usd
                out_file = ""
                if res.ok:
                    ext = "png" if "png" in res.mime else "jpg"
                    out_file = f"outputs/{pair['pair_id']}__{variant}.{ext}"
                    (run_dir / out_file).write_bytes(res.image)
                rec = res.record()
                writer.writerow({**{k: rec.get(k, "") for k in RESULT_FIELDS},
                                 "pair_id": pair["pair_id"], "output_file": out_file,
                                 "finished_at": datetime.now(timezone.utc).isoformat()})
                fh.flush()
                status = "ok" if res.ok else f"FAIL {res.error_kind}"
                print(f"[{i}/{len(pairs)}] {pair['pair_id']} {variant}: {status} {res.latency_s}s ${res.cost_usd:.3f}")
    print(f"Done. Estimated cost ${total_cost:.2f}. Results: {results_path}")
    return run_dir


if __name__ == "__main__":
    main()
