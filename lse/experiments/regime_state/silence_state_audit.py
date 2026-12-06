"""
Audit for silence-state experiment.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent
IN_PATH = ROOT / "silence_state_results.json"
OUT_PATH = ROOT / "silence_state_audit_results.json"
USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
WRAPPERS = [
    "baseline_factored",
    "c5_local_conditioning",
    "residue_only",
    "composite_signal",
    "composite_budgeted",
]


def safe_mean(x: List[float]) -> float:
    return float(np.mean(np.array(x, dtype=np.float64))) if x else 0.0


def sign_pvalue(diffs: np.ndarray) -> float:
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
    with IN_PATH.open("r", encoding="utf-8") as f:
        d = json.load(f)

    findings = []
    passed = True
    cfg = d.get("config", {})
    n_seeds = int(cfg.get("n_seeds", 0))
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
    shift = d.get("shift_results", {})
    user_deltas: Dict[str, dict] = {}
    all_residue_vs_base = []
    all_composite_vs_base = []
    all_budgeted_vs_base = []
    all_composite_vs_residue = []
    all_budgeted_vs_composite = []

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

        base = results[u]["baseline_factored"]["late_reward"]["values"]
        c5 = results[u]["c5_local_conditioning"]["late_reward"]["values"]
        residue = results[u]["residue_only"]["late_reward"]["values"]
        composite = results[u]["composite_signal"]["late_reward"]["values"]
        budgeted = results[u]["composite_budgeted"]["late_reward"]["values"]
        if not (len(base) == len(c5) == len(residue) == len(composite) == len(budgeted) == n_seeds):
            findings.append(f"seed_count_mismatch:{u}")
            passed = False
            continue

        d_residue_base = np.array(residue, dtype=np.float64) - np.array(base, dtype=np.float64)
        d_composite_base = np.array(composite, dtype=np.float64) - np.array(base, dtype=np.float64)
        d_budgeted_base = np.array(budgeted, dtype=np.float64) - np.array(base, dtype=np.float64)
        d_residue_c5 = np.array(residue, dtype=np.float64) - np.array(c5, dtype=np.float64)
        d_composite_residue = np.array(composite, dtype=np.float64) - np.array(residue, dtype=np.float64)
        d_budgeted_composite = np.array(budgeted, dtype=np.float64) - np.array(composite, dtype=np.float64)

        user_deltas[u] = {
            "residue_minus_baseline_mean": float(np.mean(d_residue_base)),
            "residue_minus_c5_mean": float(np.mean(d_residue_c5)),
            "composite_minus_baseline_mean": float(np.mean(d_composite_base)),
            "composite_minus_residue_mean": float(np.mean(d_composite_residue)),
            "budgeted_minus_baseline_mean": float(np.mean(d_budgeted_base)),
            "budgeted_minus_composite_mean": float(np.mean(d_budgeted_composite)),
            "composite_sign_p_vs_residue": sign_pvalue(d_composite_residue),
            "budgeted_sign_p_vs_composite": sign_pvalue(d_budgeted_composite),
        }

        all_residue_vs_base.extend(d_residue_base.tolist())
        all_composite_vs_base.extend(d_composite_base.tolist())
        all_budgeted_vs_base.extend(d_budgeted_base.tolist())
        all_composite_vs_residue.extend(d_composite_residue.tolist())
        all_budgeted_vs_composite.extend(d_budgeted_composite.tolist())

    def count_pos(metric: str) -> int:
        return sum(1 for u in user_deltas if user_deltas[u][metric] > 0.0)

    shift_base = float(shift.get("baseline_factored", {}).get("recovery", {}).get("mean", 0.0))
    shift_residue = float(shift.get("residue_only", {}).get("recovery", {}).get("mean", 0.0))
    shift_composite = float(shift.get("composite_signal", {}).get("recovery", {}).get("mean", 0.0))
    shift_budgeted = float(shift.get("composite_budgeted", {}).get("recovery", {}).get("mean", 0.0))

    gate = {
        "residue_users_positive_vs_baseline": count_pos("residue_minus_baseline_mean"),
        "composite_users_positive_vs_baseline": count_pos("composite_minus_baseline_mean"),
        "composite_users_positive_vs_residue": count_pos("composite_minus_residue_mean"),
        "budgeted_users_positive_vs_baseline": count_pos("budgeted_minus_baseline_mean"),
        "budgeted_users_positive_vs_composite": count_pos("budgeted_minus_composite_mean"),
        "shift_recovery_baseline": shift_base,
        "shift_recovery_residue": shift_residue,
        "shift_recovery_composite": shift_composite,
        "shift_recovery_budgeted": shift_budgeted,
        "residue_pass_rule": (
            count_pos("residue_minus_baseline_mean") >= 3
            and shift_residue >= shift_base - 1e-9
        ),
        "composite_pass_rule": (
            count_pos("composite_minus_baseline_mean") >= 3
            and count_pos("composite_minus_residue_mean") >= 3
            and shift_composite >= shift_base - 1e-9
        ),
        "budgeted_pass_rule": (
            count_pos("budgeted_minus_baseline_mean") >= 3
            and count_pos("budgeted_minus_composite_mean") >= 3
            and shift_budgeted >= shift_composite - 1e-9
        ),
    }

    out = {
        "passed_integrity_checks": passed,
        "findings": findings,
        "config": {
            "input_path": str(IN_PATH),
            "n_seeds": n_seeds,
            "users": users,
            "wrappers": wrappers,
        },
        "user_deltas": user_deltas,
        "aggregate": {
            "residue_minus_baseline_mean": safe_mean(all_residue_vs_base),
            "composite_minus_baseline_mean": safe_mean(all_composite_vs_base),
            "budgeted_minus_baseline_mean": safe_mean(all_budgeted_vs_base),
            "composite_minus_residue_mean": safe_mean(all_composite_vs_residue),
            "budgeted_minus_composite_mean": safe_mean(all_budgeted_vs_composite),
        },
        "gate": gate,
    }
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 108)
    print("SILENCE-STATE AUDIT")
    print(f"saved: {OUT_PATH}")
    print(f"integrity_pass={passed}")
    print(
        f"residue_pass={gate['residue_pass_rule']} "
        f"composite_pass={gate['composite_pass_rule']} "
        f"budgeted_pass={gate['budgeted_pass_rule']}"
    )
    print("-" * 108)
    for u in USERS:
        if u in user_deltas:
            x = user_deltas[u]
            print(
                f"{u:<16} residue_d_base={x['residue_minus_baseline_mean']:+.3f} "
                f"comp_d_residue={x['composite_minus_residue_mean']:+.3f} "
                f"budget_d_comp={x['budgeted_minus_composite_mean']:+.3f}"
            )
    print("-" * 108)
    print(
        f"shift recovery baseline={shift_base:+.3f} residue={shift_residue:+.3f} "
        f"composite={shift_composite:+.3f} budgeted={shift_budgeted:+.3f}"
    )


if __name__ == "__main__":
    audit()
