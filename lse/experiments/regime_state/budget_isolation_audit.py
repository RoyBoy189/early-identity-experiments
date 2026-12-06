"""
Audit for budget-isolation experiment.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent
IN_PATH = ROOT / "budget_isolation_results.json"
OUT_PATH = ROOT / "budget_isolation_audit_results.json"
USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
WRAPPERS = [
    "baseline_factored",
    "c5_local_conditioning",
    "residue_only",
    "budget_only",
    "residue_budget",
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


def diff_values(a: dict, b: dict, metric: str) -> np.ndarray:
    return np.array(a[metric]["values"], dtype=np.float64) - np.array(b[metric]["values"], dtype=np.float64)


def audit() -> None:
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
    aggregate_vectors: Dict[str, List[float]] = {
        "budget_minus_residue_late": [],
        "residue_budget_minus_residue_late": [],
        "budget_minus_residue_phase2_early": [],
        "residue_budget_minus_residue_phase2_early": [],
        "budget_minus_residue_transition_window": [],
        "residue_budget_minus_residue_transition_window": [],
        "budget_minus_residue_late_recovery": [],
        "residue_budget_minus_residue_late_recovery": [],
    }

    for w in WRAPPERS:
        if w not in shift:
            findings.append(f"missing_shift_wrapper:{w}")
            passed = False
        elif len(shift[w]["phase2_early"]["values"]) != n_seeds:
            findings.append(f"seed_count_mismatch:{w}:phase2_early")
            passed = False

    shift_deltas = {}
    if passed:
        shift_residue = shift["residue_only"]
        shift_budget = shift["budget_only"]
        shift_residue_budget = shift["residue_budget"]
        budget_p2e = diff_values(shift_budget, shift_residue, "phase2_early")
        residue_budget_p2e = diff_values(shift_residue_budget, shift_residue, "phase2_early")
        budget_tw = diff_values(shift_budget, shift_residue, "transition_window_reward")
        residue_budget_tw = diff_values(shift_residue_budget, shift_residue, "transition_window_reward")
        budget_rec = diff_values(shift_budget, shift_residue, "late_recovery")
        residue_budget_rec = diff_values(shift_residue_budget, shift_residue, "late_recovery")

        shift_deltas = {
            "budget_minus_residue_phase2_early_mean": float(np.mean(budget_p2e)),
            "residue_budget_minus_residue_phase2_early_mean": float(np.mean(residue_budget_p2e)),
            "budget_minus_residue_transition_window_mean": float(np.mean(budget_tw)),
            "residue_budget_minus_residue_transition_window_mean": float(np.mean(residue_budget_tw)),
            "budget_minus_residue_late_recovery_mean": float(np.mean(budget_rec)),
            "residue_budget_minus_residue_late_recovery_mean": float(np.mean(residue_budget_rec)),
            "budget_minus_residue_transition_window_positive_rate": float(np.mean(budget_tw > 0.0)),
            "residue_budget_minus_residue_transition_window_positive_rate": float(
                np.mean(residue_budget_tw > 0.0)
            ),
        }
        aggregate_vectors["budget_minus_residue_phase2_early"].extend(budget_p2e.tolist())
        aggregate_vectors["residue_budget_minus_residue_phase2_early"].extend(residue_budget_p2e.tolist())
        aggregate_vectors["budget_minus_residue_transition_window"].extend(budget_tw.tolist())
        aggregate_vectors["residue_budget_minus_residue_transition_window"].extend(residue_budget_tw.tolist())
        aggregate_vectors["budget_minus_residue_late_recovery"].extend(budget_rec.tolist())
        aggregate_vectors["residue_budget_minus_residue_late_recovery"].extend(residue_budget_rec.tolist())

    for u in USERS:
        if u not in results:
            findings.append(f"missing_user:{u}")
            passed = False
            continue
        for w in WRAPPERS:
            if w not in results[u]:
                findings.append(f"missing_result_wrapper:{u}:{w}")
                passed = False
        if not passed:
            continue

        for w in WRAPPERS:
            if len(results[u][w]["late_reward"]["values"]) != n_seeds:
                findings.append(f"seed_count_mismatch:{u}:{w}:late_reward")
                passed = False
        if not passed:
            continue

        base = results[u]["baseline_factored"]
        residue = results[u]["residue_only"]
        budget = results[u]["budget_only"]
        residue_budget = results[u]["residue_budget"]

        budget_late = diff_values(budget, residue, "late_reward")
        residue_budget_late = diff_values(residue_budget, residue, "late_reward")
        budget_vs_base_late = diff_values(budget, base, "late_reward")
        residue_budget_vs_base_late = diff_values(residue_budget, base, "late_reward")

        user_deltas[u] = {
            "budget_minus_residue_late_mean": float(np.mean(budget_late)),
            "residue_budget_minus_residue_late_mean": float(np.mean(residue_budget_late)),
            "budget_minus_baseline_late_mean": float(np.mean(budget_vs_base_late)),
            "residue_budget_minus_baseline_late_mean": float(np.mean(residue_budget_vs_base_late)),
            "budget_sign_p_vs_residue_late": sign_pvalue(budget_late),
            "residue_budget_sign_p_vs_residue_late": sign_pvalue(residue_budget_late),
        }

        aggregate_vectors["budget_minus_residue_late"].extend(budget_late.tolist())
        aggregate_vectors["residue_budget_minus_residue_late"].extend(residue_budget_late.tolist())

    def count_pos(metric: str) -> int:
        return sum(1 for u in user_deltas if user_deltas[u][metric] > 0.0)

    aggregate = {k + "_mean": safe_mean(v) for k, v in aggregate_vectors.items()}
    aggregate.update(
        {
            k + "_positive_rate": float(np.mean(np.array(v, dtype=np.float64) > 0.0)) if v else 0.0
            for k, v in aggregate_vectors.items()
        }
    )

    gate = {
        "budget_users_positive_vs_residue_late": count_pos("budget_minus_residue_late_mean"),
        "residue_budget_users_positive_vs_residue_late": count_pos("residue_budget_minus_residue_late_mean"),
        "budget_transition_pass_rule": (
            aggregate["budget_minus_residue_transition_window_mean"] > 0.0
            and aggregate["budget_minus_residue_transition_window_positive_rate"] >= 0.55
        ),
        "residue_budget_transition_pass_rule": (
            aggregate["residue_budget_minus_residue_transition_window_mean"] > 0.0
            and aggregate["residue_budget_minus_residue_transition_window_positive_rate"] >= 0.55
        ),
        "budget_global_pass_rule": (
            count_pos("budget_minus_residue_late_mean") >= 3
            and aggregate["budget_minus_residue_late_mean"] > 0.0
        ),
        "residue_budget_global_pass_rule": (
            count_pos("residue_budget_minus_residue_late_mean") >= 3
            and aggregate["residue_budget_minus_residue_late_mean"] > 0.0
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
        "shift_deltas": shift_deltas,
        "aggregate": aggregate,
        "gate": gate,
    }
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 112)
    print("BUDGET-ISOLATION AUDIT")
    print(f"saved: {OUT_PATH}")
    print(f"integrity_pass={passed}")
    print(
        f"budget_transition_pass={gate['budget_transition_pass_rule']} "
        f"residue_budget_transition_pass={gate['residue_budget_transition_pass_rule']} "
        f"budget_global_pass={gate['budget_global_pass_rule']} "
        f"residue_budget_global_pass={gate['residue_budget_global_pass_rule']}"
    )
    print("-" * 112)
    for u in USERS:
        if u in user_deltas:
            x = user_deltas[u]
            print(
                f"{u:<16} budget_late={x['budget_minus_residue_late_mean']:+.3f} "
                f"res_budget_late={x['residue_budget_minus_residue_late_mean']:+.3f}"
            )
    print("-" * 112)
    if shift_deltas:
        print(f"shift_deltas={shift_deltas}")
    print(
        f"aggregate budget_late={aggregate['budget_minus_residue_late_mean']:+.4f} "
        f"res_budget_late={aggregate['residue_budget_minus_residue_late_mean']:+.4f} "
        f"budget_tw={aggregate['budget_minus_residue_transition_window_mean']:+.4f} "
        f"res_budget_tw={aggregate['residue_budget_minus_residue_transition_window_mean']:+.4f}"
    )


if __name__ == "__main__":
    audit()
