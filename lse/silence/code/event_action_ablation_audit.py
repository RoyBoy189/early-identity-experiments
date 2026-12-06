"""
Audit for event-action ablation experiment.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent
IN_PATH = ROOT / "event_action_ablation_results.json"
OUT_PATH = ROOT / "event_action_ablation_audit_results.json"
USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
WRAPPERS = [
    "baseline_factored",
    "always_budget",
    "memory_guard_only",
    "undefined_probe_only",
    "correction_targeted_only",
    "transition_recover_only",
]
ARMS = [
    "memory_guard_only",
    "undefined_probe_only",
    "correction_targeted_only",
    "transition_recover_only",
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


def vector_stats(values: List[float]) -> dict:
    arr = np.array(values, dtype=np.float64)
    if arr.size == 0:
        return {"mean": 0.0, "positive_rate": 0.0, "sign_p": 1.0}
    return {
        "mean": float(np.mean(arr)),
        "positive_rate": float(np.mean(arr > 0.0)),
        "sign_p": sign_pvalue(arr),
    }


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
    if not cfg.get("arms_fixed_before_full_run", False):
        findings.append("arms_fixed_before_full_run_false")
        passed = False

    results = d.get("results", {})
    shift = d.get("shift_results", {})
    for w in WRAPPERS:
        if w not in shift:
            findings.append(f"missing_shift_wrapper:{w}")
            passed = False
        elif len(shift[w]["phase2_early"]["values"]) != n_seeds:
            findings.append(f"seed_count_mismatch:{w}:shift")
            passed = False

    for u in USERS:
        if u not in results:
            findings.append(f"missing_user:{u}")
            passed = False
            continue
        for w in WRAPPERS:
            if w not in results[u]:
                findings.append(f"missing_result_wrapper:{u}:{w}")
                passed = False
            elif len(results[u][w]["late_reward"]["values"]) != n_seeds:
                findings.append(f"seed_count_mismatch:{u}:{w}:late_reward")
                passed = False

    arm_vectors: Dict[str, Dict[str, List[float]]] = {
        arm: {
            "late_vs_baseline": [],
            "late_vs_always": [],
            "transition_window_vs_baseline": [],
            "transition_window_vs_always": [],
            "phase2_early_vs_baseline": [],
            "phase2_early_vs_always": [],
            "late_recovery_vs_baseline": [],
            "late_recovery_vs_always": [],
            "intervention_vs_always": [],
            "stable_intervention_vs_always": [],
            "event_intervention_vs_always": [],
        }
        for arm in ARMS
    }
    user_deltas: Dict[str, Dict[str, dict]] = {arm: {} for arm in ARMS}

    if passed:
        base_shift = shift["baseline_factored"]
        always_shift = shift["always_budget"]
        for arm in ARMS:
            arm_shift = shift[arm]
            for metric, key in [
                ("transition_window_reward", "transition_window"),
                ("phase2_early", "phase2_early"),
                ("late_recovery", "late_recovery"),
            ]:
                arm_vectors[arm][f"{key}_vs_baseline"].extend(
                    diff_values(arm_shift, base_shift, metric).tolist()
                )
                arm_vectors[arm][f"{key}_vs_always"].extend(
                    diff_values(arm_shift, always_shift, metric).tolist()
                )

        for u in USERS:
            base = results[u]["baseline_factored"]
            always = results[u]["always_budget"]
            for arm in ARMS:
                arm_result = results[u][arm]
                late_vs_base = diff_values(arm_result, base, "late_reward")
                late_vs_always = diff_values(arm_result, always, "late_reward")
                int_vs_always = diff_values(arm_result, always, "intervention_rate")
                stable_int_vs_always = diff_values(arm_result, always, "stable_intervention_rate")
                event_int_vs_always = diff_values(arm_result, always, "event_intervention_rate")

                arm_vectors[arm]["late_vs_baseline"].extend(late_vs_base.tolist())
                arm_vectors[arm]["late_vs_always"].extend(late_vs_always.tolist())
                arm_vectors[arm]["intervention_vs_always"].extend(int_vs_always.tolist())
                arm_vectors[arm]["stable_intervention_vs_always"].extend(
                    stable_int_vs_always.tolist()
                )
                arm_vectors[arm]["event_intervention_vs_always"].extend(event_int_vs_always.tolist())

                user_deltas[arm][u] = {
                    "late_vs_baseline_mean": float(np.mean(late_vs_base)),
                    "late_vs_always_mean": float(np.mean(late_vs_always)),
                    "intervention_vs_always_mean": float(np.mean(int_vs_always)),
                    "stable_intervention_vs_always_mean": float(np.mean(stable_int_vs_always)),
                    "event_intervention_vs_always_mean": float(np.mean(event_int_vs_always)),
                    "late_sign_p_vs_baseline": sign_pvalue(late_vs_base),
                    "late_sign_p_vs_always": sign_pvalue(late_vs_always),
                }

    aggregate = {
        arm: {metric: vector_stats(values) for metric, values in metrics.items()}
        for arm, metrics in arm_vectors.items()
    }

    def user_negative(arm: str, metric: str) -> int:
        return sum(1 for u in user_deltas[arm] if user_deltas[arm][u][metric] < 0.0)

    gate = {}
    for arm in ARMS:
        a = aggregate[arm]
        gate[arm] = {
            "transition_window_beats_baseline": (
                a["transition_window_vs_baseline"]["mean"] > 0.0
                and a["transition_window_vs_baseline"]["positive_rate"] >= 0.55
            ),
            "transition_window_beats_always": (
                a["transition_window_vs_always"]["mean"] > 0.0
                and a["transition_window_vs_always"]["positive_rate"] >= 0.55
            ),
            "no_late_regression_vs_baseline": (
                a["late_vs_baseline"]["mean"] >= -0.010
                and user_negative(arm, "late_vs_baseline_mean") <= 2
            ),
            "no_late_regression_vs_always": (
                a["late_vs_always"]["mean"] >= -0.010
                and user_negative(arm, "late_vs_always_mean") <= 2
            ),
            "stable_intervention_not_worse_than_always": (
                a["stable_intervention_vs_always"]["mean"] <= 0.005
                and a["stable_intervention_vs_always"]["positive_rate"] <= 0.35
            ),
            "not_broadly_more_active_than_always": a["intervention_vs_always"]["mean"] <= 0.100,
        }
        broad_activity_ok = (
            True
            if arm in {"memory_guard_only", "correction_targeted_only"}
            else gate[arm]["not_broadly_more_active_than_always"]
        )
        gate[arm]["action_scope_activity_ok"] = bool(broad_activity_ok)
        gate[arm]["candidate_pass"] = bool(
            gate[arm]["transition_window_beats_baseline"]
            and gate[arm]["no_late_regression_vs_baseline"]
            and gate[arm]["stable_intervention_not_worse_than_always"]
            and gate[arm]["action_scope_activity_ok"]
        )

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
        "aggregate": aggregate,
        "gate": gate,
    }
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 112)
    print("EVENT-ACTION ABLATION AUDIT")
    print(f"saved: {OUT_PATH}")
    print(f"integrity_pass={passed}")
    print("-" * 112)
    for arm in ARMS:
        a = aggregate[arm]
        g = gate[arm]
        print(
            f"{arm:<28} pass={g['candidate_pass']} "
            f"tw_base={a['transition_window_vs_baseline']['mean']:+.4f} "
            f"tw_always={a['transition_window_vs_always']['mean']:+.4f} "
            f"late_base={a['late_vs_baseline']['mean']:+.4f} "
            f"late_always={a['late_vs_always']['mean']:+.4f} "
            f"int_always={a['intervention_vs_always']['mean']:+.4f}"
        )
    print("-" * 112)
    print(json.dumps(gate, indent=2))


if __name__ == "__main__":
    audit()
