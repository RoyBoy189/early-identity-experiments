"""
Audit for llm_interruption_experiment.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List

import numpy as np


IN_PATH = Path(__file__).resolve().parent / "llm_interruption_results.json"
OUT_PATH = Path(__file__).resolve().parent / "llm_interruption_audit_results.json"


def safe_corr(x: np.ndarray, y: np.ndarray) -> float:
    if len(x) < 3:
        return 0.0
    sx = float(np.std(x))
    sy = float(np.std(y))
    if sx < 1e-12 or sy < 1e-12:
        return 0.0
    return float(np.corrcoef(x, y)[0, 1])


def normal_two_sided_p(z: float) -> float:
    return float(math.erfc(abs(z) / math.sqrt(2.0)))


def mean_test(values: List[float]) -> Dict:
    arr = np.array(values, dtype=np.float64)
    n = len(arr)
    mean = float(np.mean(arr)) if n else 0.0
    std = float(np.std(arr, ddof=1)) if n > 1 else 0.0
    if n > 1 and std > 1e-12:
        se = std / math.sqrt(n)
        z = mean / se
        p = normal_two_sided_p(z)
    else:
        z = 0.0
        p = 1.0
    return {"n": n, "mean": mean, "std": std, "z": float(z), "p_approx": float(p)}


def run_audit():
    if not IN_PATH.exists():
        raise FileNotFoundError(f"Missing input: {IN_PATH}")
    with IN_PATH.open("r", encoding="utf-8") as f:
        data = json.load(f)

    runs = data.get("runs", [])
    if not runs:
        raise RuntimeError("No successful runs found.")

    # Group by repeat to reduce pseudo-replication
    repeats = sorted(list(set(int(r["repeat"]) for r in runs)))
    feature_names = [
        "mean_entropy",
        "std_entropy",
        "slope_entropy",
        "early_entropy",
        "mid_entropy",
        "late_entropy",
        "mid_spike",
    ]

    per_repeat_corrs = {f: [] for f in feature_names}
    overall_x = {f: [] for f in feature_names}
    overall_y = []

    for rep in repeats:
        rr = [r for r in runs if int(r["repeat"]) == rep and r["has_top_logprobs"]]
        if len(rr) < 3:
            continue
        y = np.array([float(r["score"]["quality"]) for r in rr], dtype=np.float64)
        overall_y.extend(list(y))
        for f_name in feature_names:
            x = np.array([float(r["trajectory_features"][f_name]) for r in rr], dtype=np.float64)
            per_repeat_corrs[f_name].append(safe_corr(x, y))
            overall_x[f_name].extend(list(x))

    audit = {
        "meta": {
            "input": str(IN_PATH),
            "n_runs": len(runs),
            "n_errors": len(data.get("errors", [])),
            "n_with_top_logprobs": int(sum(1 for r in runs if r["has_top_logprobs"])),
            "repeats": repeats,
        },
        "feature_correlations": {},
        "overall_correlations": {},
        "notes": [
            "Primary statistic: repeat-level correlation of feature vs quality.",
            "p-values are normal-approx over repeat-level means (small n warning).",
            "Treat as exploratory evidence, not final proof.",
        ],
    }

    for f_name in feature_names:
        audit["feature_correlations"][f_name] = mean_test(per_repeat_corrs[f_name])
        audit["feature_correlations"][f_name]["per_repeat_r"] = per_repeat_corrs[f_name]
        x_all = np.array(overall_x[f_name], dtype=np.float64)
        y_all = np.array(overall_y, dtype=np.float64)
        audit["overall_correlations"][f_name] = safe_corr(x_all, y_all)

    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(audit, f, indent=2)

    print("=" * 72)
    print("LLM INTERRUPTION AUDIT COMPLETE")
    print(f"Read:  {IN_PATH}")
    print(f"Wrote: {OUT_PATH}")
    print("=" * 72)
    for f_name in feature_names:
        s = audit["feature_correlations"][f_name]
        print(f"{f_name:14s} mean_r={s['mean']:+.4f} p={s['p_approx']:.4f} n={s['n']}")


if __name__ == "__main__":
    run_audit()

