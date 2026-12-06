"""
Audit for transition-budget experiment.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent
IN_PATH = ROOT / "transition_budget_results.json"
OUT_PATH = ROOT / "transition_budget_audit_results.json"
USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
WRAPPERS = ["baseline_factored", "always_budget", "transition_budget_only"]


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

    aggregate_vectors: Dict[str, List[float]] = {
        "transition_minus_baseline_late": [],
        "transition_minus_always_late": [],
        "transition_minus_baseline_transition_window": [],
        "transition_minus_always_transition_window": [],
        "transition_minus_baseline_phase2_early": [],
        "transition_minus_always_phase2_early": [],
        "transition_minus_baseline_late_recovery": [],
        "transition_minus_always_late_recovery": [],
        "transition_minus_always_stable_intervention": [],
        "transition_minus_always_unstable_intervention": [],
    }
    user_deltas: Dict[str, dict] = {}

    for w in WRAPPERS:
        if w not in shift:
            findings.append(f"missing_shift_wrapper:{w}")
            passed = False
        elif len(shift[w]["phase2_early"]["values"]) != n_seeds:
            findings.append(f"seed_count_mismatch:{w}:phase2_early")
            passed = False

    shift_deltas = {}
    if passed:
        base_shift = shift["baseline_factored"]
        always_shift = shift["always_budget"]
        trans_shift = shift["transition_budget_only"]
        for metric, key in [
            ("transition_window_reward", "transition_window"),
            ("phase2_early", "phase2_early"),
            ("late_recovery", "late_recovery"),
        ]:
            tb = diff_values(trans_shift, base_shift, metric)
            ta = diff_values(trans_shift, always_shift, metric)
            aggregate_vectors[f"transition_minus_baseline_{key}"].extend(tb.tolist())
            aggregate_vectors[f"transition_minus_always_{key}"].extend(ta.tolist())
            shift_deltas[f"transition_minus_baseline_{key}_mean"] = float(np.mean(tb))
            shift_deltas[f"transition_minus_always_{key}_mean"] = float(np.mean(ta))
            shift_deltas[f"transition_minus_baseline_{key}_positive_rate"] = float(np.mean(tb > 0.0))
            shift_deltas[f"transition_minus_always_{key}_positive_rate"] = float(np.mean(ta > 0.0))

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
        always = results[u]["always_budget"]
        transition = results[u]["transition_budget_only"]

        late_vs_base = diff_values(transition, base, "late_reward")
        late_vs_always = diff_values(transition, always, "late_reward")
        stable_int_vs_always = diff_values(transition, always, "stable_intervention_rate")
        unstable_int_vs_always = diff_values(transition, always, "unstable_intervention_rate")

        user_deltas[u] = {
            "transition_minus_baseline_late_mean": float(np.mean(late_vs_base)),
            "transition_minus_always_late_mean": float(np.mean(late_vs_always)),
            "transition_minus_always_stable_intervention_mean": float(np.mean(stable_int_vs_always)),
            "transition_minus_always_unstable_intervention_mean": float(np.mean(unstable_int_vs_always)),
            "transition_late_sign_p_vs_baseline": sign_pvalue(late_vs_base),
            "transition_late_sign_p_vs_always": sign_pvalue(late_vs_always),
        }

        aggregate_vectors["transition_minus_baseline_late"].extend(late_vs_base.tolist())
        aggregate_vectors["transition_minus_always_late"].extend(late_vs_always.tolist())
        aggregate_vectors["transition_minus_always_stable_intervention"].extend(
            stable_int_vs_always.tolist()
        )
        aggregate_vectors["transition_minus_always_unstable_intervention"].extend(
            unstable_int_vs_always.tolist()
        )

    aggregate = {k + "_mean": safe_mean(v) for k, v in aggregate_vectors.items()}
    aggregate.update(
        {
            k + "_positive_rate": float(np.mean(np.array(v, dtype=np.float64) > 0.0)) if v else 0.0
            for k, v in aggregate_vectors.items()
        }
    )

    def user_positive(metric: str) -> int:
        return sum(1 for u in user_deltas if user_deltas[u][metric] > 0.0)

    def user_negative(metric: str) -> int:
        return sum(1 for u in user_deltas if user_deltas[u][metric] < 0.0)

    gate = {
        "transition_improves_over_baseline_window": (
            aggregate["transition_minus_baseline_transition_window_mean"] > 0.0
            and aggregate["transition_minus_baseline_transition_window_positive_rate"] >= 0.55
        ),
        "transition_beats_always_window": (
            aggregate["transition_minus_always_transition_window_mean"] > 0.0
            and aggregate["transition_minus_always_transition_window_positive_rate"] >= 0.55
        ),
        "transition_no_late_regression_vs_baseline": (
            aggregate["transition_minus_baseline_late_mean"] >= -0.010
            and user_negative("transition_minus_baseline_late_mean") <= 2
        ),
        "transition_no_late_regression_vs_always": (
            aggregate["transition_minus_always_late_mean"] >= -0.010
            and user_negative("transition_minus_always_late_mean") <= 2
        ),
        "transition_avoids_stable_overintervention": (
            aggregate["transition_minus_always_stable_intervention_mean"] <= 0.005
            and aggregate["transition_minus_always_stable_intervention_positive_rate"] <= 0.35
        ),
        "transition_keeps_unstable_interventions_available": (
            aggregate["transition_minus_always_unstable_intervention_mean"] >= -0.150
        ),
        "transition_late_users_positive_vs_baseline": user_positive(
            "transition_minus_baseline_late_mean"
        ),
        "transition_late_users_positive_vs_always": user_positive("transition_minus_always_late_mean"),
    }
    gate["overall_transition_budget_pass"] = bool(
        gate["transition_improves_over_baseline_window"]
        and gate["transition_no_late_regression_vs_baseline"]
        and gate["transition_avoids_stable_overintervention"]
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
        "shift_deltas": shift_deltas,
        "aggregate": aggregate,
        "gate": gate,
    }
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 112)
    print("TRANSITION-BUDGET AUDIT")
    print(f"saved: {OUT_PATH}")
    print(f"integrity_pass={passed}")
    print(
        f"overall_pass={gate['overall_transition_budget_pass']} "
        f"baseline_window={gate['transition_improves_over_baseline_window']} "
        f"beats_always_window={gate['transition_beats_always_window']} "
        f"no_late_base={gate['transition_no_late_regression_vs_baseline']} "
        f"stable_int_ok={gate['transition_avoids_stable_overintervention']}"
    )
    print("-" * 112)
    for u in USERS:
        if u in user_deltas:
            x = user_deltas[u]
            print(
                f"{u:<16} late_vs_base={x['transition_minus_baseline_late_mean']:+.3f} "
                f"late_vs_always={x['transition_minus_always_late_mean']:+.3f} "
                f"stable_int_vs_always={x['transition_minus_always_stable_intervention_mean']:+.3f}"
            )
    print("-" * 112)
    if shift_deltas:
        print(f"shift_deltas={shift_deltas}")
    print(
        f"aggregate late_vs_base={aggregate['transition_minus_baseline_late_mean']:+.4f} "
        f"late_vs_always={aggregate['transition_minus_always_late_mean']:+.4f} "
        f"tw_vs_base={aggregate['transition_minus_baseline_transition_window_mean']:+.4f} "
        f"tw_vs_always={aggregate['transition_minus_always_transition_window_mean']:+.4f} "
        f"stable_int_vs_always={aggregate['transition_minus_always_stable_intervention_mean']:+.4f}"
    )


if __name__ == "__main__":
    audit()
