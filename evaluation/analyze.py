"""Un-blind ratings and compare the workflows.

    python -m evaluation.analyze private/eval/runs/<run_id> \
        --ratings private/eval/runs/<run_id>/blind/ratings_R1.csv [more raters...] \
        --out results/<run_id>

Writes summary.md and per-variant tables containing only scores, timing,
cost and failure counts (no images, no names), suitable for the report and
for committing to the repository.

Statistics are deliberately simple and honest for a small test set: paired
differences per criterion on pairs where both variants produced an image,
a Wilcoxon signed-rank test (exact for small n), win/tie/loss counts, and,
with two raters, quadratic-weighted Cohen's kappa.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from .make_blind_sheet import CRITERIA

CRIT = [c for c, _ in CRITERIA]


def weighted_kappa(a: np.ndarray, b: np.ndarray, levels: int = 5) -> float:
    a = a.astype(int) - 1
    b = b.astype(int) - 1
    obs = np.zeros((levels, levels))
    for i, j in zip(a, b):
        obs[i, j] += 1
    if obs.sum() == 0:
        return float("nan")
    obs /= obs.sum()
    exp = np.outer(obs.sum(1), obs.sum(0))
    w = np.array([[(i - j) ** 2 for j in range(levels)] for i in range(levels)]) / (levels - 1) ** 2
    denom = (w * exp).sum()
    return float("nan") if denom == 0 else float(1 - (w * obs).sum() / denom)


def load_ratings(paths: list[Path], key: pd.DataFrame) -> pd.DataFrame:
    frames = [pd.read_csv(p, dtype={"blind_id": str, "rater": str}) for p in paths]
    ratings = pd.concat(frames, ignore_index=True)
    for c in CRIT + ["usable"]:
        ratings[c] = pd.to_numeric(ratings[c], errors="coerce")
    missing = set(key.blind_id) - set(ratings.blind_id)
    if missing:
        print(f"warning: {len(missing)} outputs have no rating: {sorted(missing)[:10]}")
    return ratings.merge(key, on="blind_id", how="inner")


def analyze(run_dir: Path, rating_paths: list[Path], variants: list[str] | None = None) -> dict:
    results = pd.read_csv(run_dir / "results.csv", dtype={"pair_id": str})
    results["ok"] = results["ok"].astype(str) == "True"
    key = pd.read_csv(run_dir / "blind" / "key.csv", dtype={"pair_id": str})
    variants = variants or list(dict.fromkeys(results["variant"]))

    ops = (results.groupby("variant")
           .agg(requests=("ok", "size"), completed=("ok", "sum"),
                median_latency_s=("latency_s", "median"), mean_latency_s=("latency_s", "mean"),
                total_cost_usd=("cost_usd", "sum"), retries=("attempts", lambda s: int((s > 1).sum())))
           .reindex(variants))
    ops["completion_rate"] = ops["completed"] / ops["requests"]
    failures = (results[~results.ok].groupby(["variant", "error_kind"]).size()
                .rename("count").reset_index())

    out: dict = {"ops": ops, "failures": failures, "quality": None, "paired": None, "kappa": None}
    if not rating_paths:
        return out

    rated = load_ratings(rating_paths, key)
    # average raters per output, then compare per pair
    per_output = rated.groupby(["pair_id", "variant"])[CRIT + ["usable"]].mean().reset_index()
    quality = per_output.groupby("variant")[CRIT + ["usable"]].agg(["mean", "std", "count"]).reindex(variants)
    out["quality"] = quality

    # usable rate over ALL requests (failed generation = not usable)
    usable = per_output.groupby("variant")["usable"].apply(lambda s: (s >= 0.5).sum())
    ops["usable_of_all_requests"] = (usable.reindex(variants).fillna(0) / ops["requests"]).round(3)

    if len(variants) == 2:
        a, b = variants
        wide = per_output.pivot(index="pair_id", columns="variant", values=CRIT).dropna()
        rows = []
        for c in CRIT:
            diff = wide[(c, b)] - wide[(c, a)]
            p = float("nan")
            if (diff != 0).any():  # Wilcoxon is undefined when every pair ties
                p = float(stats.wilcoxon(wide[(c, b)], wide[(c, a)], zero_method="wilcox").pvalue)
            rows.append({"criterion": c, "n_pairs": len(diff), f"mean_{a}": wide[(c, a)].mean(),
                         f"mean_{b}": wide[(c, b)].mean(), "mean_diff": diff.mean(),
                         "wins": int((diff > 0).sum()), "ties": int((diff == 0).sum()),
                         "losses": int((diff < 0).sum()), "wilcoxon_p": p})
        out["paired"] = pd.DataFrame(rows)

    raters = sorted(rated["rater"].dropna().unique())
    if len(raters) >= 2:
        r1, r2 = raters[:2]
        both = rated.pivot_table(index="blind_id", columns="rater", values=CRIT)
        rows = []
        for c in CRIT:
            sub = both[c][[r1, r2]].dropna()
            rows.append({"criterion": c, "n": len(sub),
                         "exact_agreement": float((sub[r1] == sub[r2]).mean()) if len(sub) else float("nan"),
                         "within_1": float(((sub[r1] - sub[r2]).abs() <= 1).mean()) if len(sub) else float("nan"),
                         "weighted_kappa": weighted_kappa(sub[r1].values, sub[r2].values) if len(sub) else float("nan")})
        out["kappa"] = pd.DataFrame(rows)
    return out


def _md(df: pd.DataFrame | None, index: bool = True) -> str:
    if df is None or len(df) == 0:
        return "_none_\n"
    return df.round(3).to_markdown(index=index) + "\n"


def write_report(out: dict, run_dir: Path, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    config = json.loads((run_dir / "run_config.json").read_text())
    safe_config = {k: config[k] for k in ("run_id", "git_commit", "backend", "image_model", "image_size",
                                         "seed", "max_attempts", "variants", "n_pairs") if k in config}
    (dest / "run_config.json").write_text(json.dumps(safe_config, indent=2))
    out["ops"].to_csv(dest / "operations.csv")
    if out["quality"] is not None:
        out["quality"].to_csv(dest / "quality.csv")
    if out["paired"] is not None:
        out["paired"].to_csv(dest / "paired.csv", index=False)
    if out["kappa"] is not None:
        out["kappa"].to_csv(dest / "agreement.csv", index=False)
    text = [f"# Evaluation summary — run `{config['run_id']}`\n",
            f"Model `{config['image_model']}` via `{config['backend']}`, seed {config.get('seed')}, "
            f"{config['n_pairs']} test pairs, code `{config['git_commit']}`.\n",
            "## Completion, time and cost (all requests)\n", _md(out["ops"]),
            "## Failures by kind\n", _md(out["failures"], index=False),
            "## Quality (blind ratings, 1–5; mean / sd / n per variant)\n", _md(out["quality"]),
            "## Paired comparison (pairs where both variants produced an image)\n", _md(out["paired"], index=False),
            "## Inter-rater agreement\n", _md(out["kappa"], index=False),
            "_Small test set: treat p-values as descriptive. Failed generations are excluded from quality "
            "means but counted in completion and usable rates._\n"]
    path = dest / "summary.md"
    path.write_text("\n".join(text), encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> Path:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--ratings", type=Path, nargs="*", default=[])
    ap.add_argument("--variants", nargs="*")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    out = analyze(args.run_dir, args.ratings, args.variants)
    dest = args.out or Path("results") / args.run_dir.name
    path = write_report(out, args.run_dir, dest)
    print(path.read_text())
    return path


if __name__ == "__main__":
    main()
