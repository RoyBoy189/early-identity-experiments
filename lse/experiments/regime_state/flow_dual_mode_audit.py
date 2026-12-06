"""
Audit for flow dual-mode experiment.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent
IN_PATH = ROOT / "flow_dual_mode_results.json"
OUT_PATH = ROOT / "flow_dual_mode_audit_results.json"
USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
WRAPPERS = [
    "baseline_factored",
    "c5_local_conditioning",
    "flow_alpha",
    "flow_residue_dual_mode",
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
    all_flow_vs_base = []
    all_dual_vs_base = []
    all_flow_vs_c5 = []
    all_dual_vs_c5 = []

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
        flow = results[u]["flow_alpha"]["late_reward"]["values"]
        dual = results[u]["flow_residue_dual_mode"]["late_reward"]["values"]
        if not (len(base) == len(c5) == len(flow) == len(dual) == n_seeds):
            findings.append(f"seed_count_mismatch:{u}")
            passed = False
            continue

        d_flow_base = np.array(flow, dtype=np.float64) - np.array(base, dtype=np.float64)
        d_dual_base = np.array(dual, dtype=np.float64) - np.array(base, dtype=np.float64)
        d_flow_c5 = np.array(flow, dtype=np.float64) - np.array(c5, dtype=np.float64)
        d_dual_c5 = np.array(dual, dtype=np.float64) - np.array(c5, dtype=np.float64)

        user_deltas[u] = {
            "flow_minus_baseline_mean": float(np.mean(d_flow_base)),
            "dual_minus_baseline_mean": float(np.mean(d_dual_base)),
            "flow_minus_c5_mean": float(np.mean(d_flow_c5)),
            "dual_minus_c5_mean": float(np.mean(d_dual_c5)),
            "dual_sign_p_vs_baseline": sign_pvalue(d_dual_base),
            "dual_sign_p_vs_c5": sign_pvalue(d_dual_c5),
        }

        all_flow_vs_base.extend(d_flow_base.tolist())
        all_dual_vs_base.extend(d_dual_base.tolist())
        all_flow_vs_c5.extend(d_flow_c5.tolist())
        all_dual_vs_c5.extend(d_dual_c5.tolist())

    def count_pos(metric: str) -> int:
        return sum(1 for u in user_deltas if user_deltas[u][metric] > 0.0)

    shift_base = float(shift.get("baseline_factored", {}).get("recovery", {}).get("mean", 0.0))
    shift_flow = float(shift.get("flow_alpha", {}).get("recovery", {}).get("mean", 0.0))
    shift_dual = float(shift.get("flow_residue_dual_mode", {}).get("recovery", {}).get("mean", 0.0))
    shift_c5 = float(shift.get("c5_local_conditioning", {}).get("recovery", {}).get("mean", 0.0))

    gate = {
        "dual_users_positive_vs_baseline": count_pos("dual_minus_baseline_mean"),
        "dual_users_positive_vs_c5": count_pos("dual_minus_c5_mean"),
        "flow_users_positive_vs_baseline": count_pos("flow_minus_baseline_mean"),
        "flow_users_positive_vs_c5": count_pos("flow_minus_c5_mean"),
        "shift_recovery_baseline": shift_base,
        "shift_recovery_c5": shift_c5,
        "shift_recovery_flow": shift_flow,
        "shift_recovery_dual": shift_dual,
        "flow_pass_rule": (
            count_pos("flow_minus_baseline_mean") >= 3
            and count_pos("flow_minus_c5_mean") >= 3
            and shift_flow >= shift_base - 1e-9
        ),
        "dual_pass_rule": (
            count_pos("dual_minus_baseline_mean") >= 3
            and count_pos("dual_minus_c5_mean") >= 3
            and shift_dual >= shift_base - 1e-9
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
            "flow_minus_baseline_mean": safe_mean(all_flow_vs_base),
            "dual_minus_baseline_mean": safe_mean(all_dual_vs_base),
            "flow_minus_c5_mean": safe_mean(all_flow_vs_c5),
            "dual_minus_c5_mean": safe_mean(all_dual_vs_c5),
        },
        "gate": gate,
    }
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 96)
    print("FLOW DUAL-MODE AUDIT")
    print(f"saved: {OUT_PATH}")
    print(f"integrity_pass={passed}")
    print(f"flow_pass={gate['flow_pass_rule']} dual_pass={gate['dual_pass_rule']}")
    print("-" * 96)
    for u in USERS:
        if u in user_deltas:
            x = user_deltas[u]
            print(
                f"{u:<16} dual_d_base={x['dual_minus_baseline_mean']:+.3f} "
                f"dual_d_c5={x['dual_minus_c5_mean']:+.3f}"
            )
    print("-" * 96)
    print(
        f"shift recovery baseline={shift_base:+.3f} c5={shift_c5:+.3f} "
        f"flow={shift_flow:+.3f} dual={shift_dual:+.3f}"
    )


if __name__ == "__main__":
    audit()
