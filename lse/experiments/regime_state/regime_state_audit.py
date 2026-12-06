"""
Audit for regime-state experiment.

Bias controls:
- checks completeness (all users/wrappers/seeds)
- checks identical seed counts across arms
- reports all user-level deltas (no subset filtering)
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent
IN_PATH = ROOT / "regime_state_results.json"
OUT_PATH = ROOT / "regime_state_audit_results.json"
USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
WRAPPERS = ["baseline_factored", "c5_local_conditioning", "regime_state"]


def safe_mean(x: List[float]) -> float:
    return float(np.mean(np.array(x, dtype=np.float64))) if x else 0.0


def paired_sign_pvalue(diffs: np.ndarray) -> float:
    """
    Two-sided sign test approximation via normal when n is moderate.
    """
    n = len(diffs)
    if n == 0:
        return 1.0
    pos = int(np.sum(diffs > 0))
    exp = n / 2.0
    var = n / 4.0
    if var < 1e-12:
        return 1.0
    z = (pos - exp) / math.sqrt(var)
    return float(math.erfc(abs(z) / math.sqrt(2.0)))


def audit():
    findings = []
    passed = True
    if not IN_PATH.exists():
        raise FileNotFoundError(f"missing input: {IN_PATH}")

    with IN_PATH.open("r", encoding="utf-8") as f:
        d = json.load(f)

    cfg = d.get("config", {})
    n_seeds = int(cfg.get("n_seeds", 0))
    n_turns = int(cfg.get("n_turns", 0))
    users = cfg.get("users", [])
    wrappers = cfg.get("wrappers", [])

    if users != USERS:
        findings.append(f"user_set_mismatch:{users}")
        passed = False
    if wrappers != WRAPPERS:
        findings.append(f"wrapper_set_mismatch:{wrappers}")
        passed = False
    if not cfg.get("no_cherry_picking", False):
        findings.append("flag_no_cherry_picking_false")
        passed = False
    if not cfg.get("no_fine_tuning", False):
        findings.append("flag_no_fine_tuning_false")
        passed = False

    results = d.get("results", {})
    user_deltas = {}
    all_seed_diffs_vs_base = []
    all_seed_diffs_vs_c5 = []

    for u in USERS:
        if u not in results:
            findings.append(f"missing_user:{u}")
            passed = False
            continue
        for w in WRAPPERS:
            if w not in results[u]:
                findings.append(f"missing_wrapper:{u}:{w}")
                passed = False

        if not passed:
            continue

        base_vals = results[u]["baseline_factored"]["late_reward"]["values"]
        c5_vals = results[u]["c5_local_conditioning"]["late_reward"]["values"]
        reg_vals = results[u]["regime_state"]["late_reward"]["values"]

        for tag, vals in [("base", base_vals), ("c5", c5_vals), ("regime", reg_vals)]:
            if len(vals) != n_seeds:
                findings.append(f"seed_count_mismatch:{u}:{tag}:{len(vals)}!= {n_seeds}")
                passed = False

        if len(base_vals) == len(c5_vals) == len(reg_vals) == n_seeds:
            d_base = np.array(reg_vals, dtype=np.float64) - np.array(base_vals, dtype=np.float64)
            d_c5 = np.array(reg_vals, dtype=np.float64) - np.array(c5_vals, dtype=np.float64)
            user_deltas[u] = {
                "regime_minus_baseline_mean": float(np.mean(d_base)),
                "regime_minus_baseline_std": float(np.std(d_base)),
                "regime_minus_baseline_positive_rate": float(np.mean(d_base > 0.0)),
                "regime_minus_baseline_sign_pvalue": paired_sign_pvalue(d_base),
                "regime_minus_c5_mean": float(np.mean(d_c5)),
                "regime_minus_c5_std": float(np.std(d_c5)),
                "regime_minus_c5_positive_rate": float(np.mean(d_c5 > 0.0)),
                "regime_minus_c5_sign_pvalue": paired_sign_pvalue(d_c5),
            }
            all_seed_diffs_vs_base.extend(d_base.tolist())
            all_seed_diffs_vs_c5.extend(d_c5.tolist())

    shift = d.get("shift_results", {})
    for w in WRAPPERS:
        if w not in shift:
            findings.append(f"missing_shift_wrapper:{w}")
            passed = False

    aggregate = {
        "regime_minus_baseline_mean": safe_mean(all_seed_diffs_vs_base),
        "regime_minus_baseline_positive_rate": float(
            np.mean(np.array(all_seed_diffs_vs_base, dtype=np.float64) > 0.0)
        )
        if all_seed_diffs_vs_base
        else 0.0,
        "regime_minus_c5_mean": safe_mean(all_seed_diffs_vs_c5),
        "regime_minus_c5_positive_rate": float(
            np.mean(np.array(all_seed_diffs_vs_c5, dtype=np.float64) > 0.0)
        )
        if all_seed_diffs_vs_c5
        else 0.0,
    }

    # Bias-resistant decision gate:
    # Require positive mean vs both comparators on >=3/4 users, plus non-negative
    # shift recovery delta vs baseline.
    users_pos_vs_base = sum(
        1 for u in user_deltas if user_deltas[u]["regime_minus_baseline_mean"] > 0.0
    )
    users_pos_vs_c5 = sum(1 for u in user_deltas if user_deltas[u]["regime_minus_c5_mean"] > 0.0)

    shift_reg = float(shift.get("regime_state", {}).get("recovery", {}).get("mean", 0.0))
    shift_base = float(shift.get("baseline_factored", {}).get("recovery", {}).get("mean", 0.0))
    shift_c5 = float(shift.get("c5_local_conditioning", {}).get("recovery", {}).get("mean", 0.0))

    gate = {
        "users_positive_vs_baseline": users_pos_vs_base,
        "users_positive_vs_c5": users_pos_vs_c5,
        "shift_recovery_regime": shift_reg,
        "shift_recovery_baseline": shift_base,
        "shift_recovery_c5": shift_c5,
        "pass_rule": (
            users_pos_vs_base >= 3
            and users_pos_vs_c5 >= 3
            and shift_reg >= shift_base - 1e-9
        ),
    }

    out = {
        "passed_integrity_checks": passed,
        "findings": findings,
        "config": {
            "input_path": str(IN_PATH),
            "n_seeds": n_seeds,
            "n_turns": n_turns,
            "users": users,
            "wrappers": wrappers,
        },
        "user_deltas": user_deltas,
        "aggregate": aggregate,
        "gate": gate,
    }
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 80)
    print("REGIME-STATE AUDIT")
    print(f"saved: {OUT_PATH}")
    print(f"integrity_pass={passed}")
    print(f"gate_pass={gate['pass_rule']}")
    print("-" * 80)
    for u in USERS:
        if u in user_deltas:
            x = user_deltas[u]
            print(
                f"{u:<16} d_vs_base={x['regime_minus_baseline_mean']:+.3f} "
                f"d_vs_c5={x['regime_minus_c5_mean']:+.3f} "
                f"pos_rate_base={x['regime_minus_baseline_positive_rate']:.2f}"
            )
    print("-" * 80)
    print(
        f"shift recovery: baseline={shift_base:+.3f} c5={shift_c5:+.3f} regime={shift_reg:+.3f}"
    )


if __name__ == "__main__":
    audit()
