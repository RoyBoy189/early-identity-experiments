"""
Audit for correction-targeting stress test.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent
IN_PATH = ROOT / "correction_targeting_stress_results.json"
OUT_PATH = ROOT / "correction_targeting_stress_audit_results.json"
WRAPPERS = [
    "baseline_factored",
    "no_correction_update",
    "reask_targeted_only",
    "correction_targeted_only",
    "reask_plus_correction_targeted",
    "global_correction_update",
]
ARMS = [
    "no_correction_update",
    "reask_targeted_only",
    "correction_targeted_only",
    "reask_plus_correction_targeted",
    "global_correction_update",
]
EXPECTED_SCENARIOS = [
    "framing_only_shift",
    "postprocess_only_shift",
    "dual_signal_shift",
    "context_memory_decoy_shift",
    "noisy_dual_signal_shift",
]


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


def stat(arr: np.ndarray) -> dict:
    if arr.size == 0:
        return {"mean": 0.0, "positive_rate": 0.0, "sign_p": 1.0}
    return {
        "mean": float(np.mean(arr)),
        "positive_rate": float(np.mean(arr > 0.0)),
        "sign_p": sign_pvalue(arr),
    }


def collect_scenario_delta(results: dict, scenario: str, arm: str, ref: str, metric: str) -> np.ndarray:
    return diff_values(results[scenario][arm], results[scenario][ref], metric)


def audit() -> None:
    with IN_PATH.open("r", encoding="utf-8") as f:
        d = json.load(f)

    cfg = d.get("config", {})
    n_seeds = int(cfg.get("n_seeds", 0))
    wrappers = cfg.get("wrappers", [])
    scenarios = [s.get("name") for s in cfg.get("scenarios", [])]
    results = d.get("results", {})

    findings = []
    passed = True
    if wrappers != WRAPPERS:
        findings.append(f"wrapper_set_mismatch:{wrappers}")
        passed = False
    if scenarios != EXPECTED_SCENARIOS:
        findings.append(f"scenario_set_mismatch:{scenarios}")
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

    for scenario in EXPECTED_SCENARIOS:
        if scenario not in results:
            findings.append(f"missing_scenario:{scenario}")
            passed = False
            continue
        for w in WRAPPERS:
            if w not in results[scenario]:
                findings.append(f"missing_wrapper:{scenario}:{w}")
                passed = False
            elif len(results[scenario][w]["transition_window_reward"]["values"]) != n_seeds:
                findings.append(f"seed_count_mismatch:{scenario}:{w}")
                passed = False

    scenario_stats: Dict[str, Dict[str, dict]] = {arm: {} for arm in ARMS}
    aggregate_vectors: Dict[str, Dict[str, List[float]]] = {
        arm: {
            "transition_window_vs_baseline": [],
            "transition_window_vs_global": [],
            "transition_window_vs_no_update": [],
            "phase2_early_vs_baseline": [],
            "late_recovery_vs_baseline": [],
            "late_recovery_vs_global": [],
            "intervention_vs_baseline": [],
            "intervention_vs_global": [],
        }
        for arm in ARMS
    }

    if passed:
        for arm in ARMS:
            for scenario in EXPECTED_SCENARIOS:
                tw_base = collect_scenario_delta(
                    results, scenario, arm, "baseline_factored", "transition_window_reward"
                )
                tw_global = collect_scenario_delta(
                    results, scenario, arm, "global_correction_update", "transition_window_reward"
                )
                tw_no_update = collect_scenario_delta(
                    results, scenario, arm, "no_correction_update", "transition_window_reward"
                )
                p2e_base = collect_scenario_delta(
                    results, scenario, arm, "baseline_factored", "phase2_early"
                )
                rec_base = collect_scenario_delta(
                    results, scenario, arm, "baseline_factored", "late_recovery"
                )
                rec_global = collect_scenario_delta(
                    results, scenario, arm, "global_correction_update", "late_recovery"
                )
                int_base = collect_scenario_delta(
                    results, scenario, arm, "baseline_factored", "transition_intervention_rate"
                )
                int_global = collect_scenario_delta(
                    results, scenario, arm, "global_correction_update", "transition_intervention_rate"
                )

                scenario_stats[arm][scenario] = {
                    "transition_window_vs_baseline": stat(tw_base),
                    "transition_window_vs_global": stat(tw_global),
                    "transition_window_vs_no_update": stat(tw_no_update),
                    "phase2_early_vs_baseline": stat(p2e_base),
                    "late_recovery_vs_baseline": stat(rec_base),
                    "late_recovery_vs_global": stat(rec_global),
                    "intervention_vs_baseline": stat(int_base),
                    "intervention_vs_global": stat(int_global),
                }

                aggregate_vectors[arm]["transition_window_vs_baseline"].extend(tw_base.tolist())
                aggregate_vectors[arm]["transition_window_vs_global"].extend(tw_global.tolist())
                aggregate_vectors[arm]["transition_window_vs_no_update"].extend(tw_no_update.tolist())
                aggregate_vectors[arm]["phase2_early_vs_baseline"].extend(p2e_base.tolist())
                aggregate_vectors[arm]["late_recovery_vs_baseline"].extend(rec_base.tolist())
                aggregate_vectors[arm]["late_recovery_vs_global"].extend(rec_global.tolist())
                aggregate_vectors[arm]["intervention_vs_baseline"].extend(int_base.tolist())
                aggregate_vectors[arm]["intervention_vs_global"].extend(int_global.tolist())

    aggregate = {
        arm: {metric: stat(np.array(values, dtype=np.float64)) for metric, values in metrics.items()}
        for arm, metrics in aggregate_vectors.items()
    }

    gate = {}
    if passed:
        for arm in ARMS:
            agg = aggregate[arm]
            by = scenario_stats[arm]
            gate[arm] = {
                "overall_tw_beats_baseline": (
                    agg["transition_window_vs_baseline"]["mean"] > 0.0
                    and agg["transition_window_vs_baseline"]["positive_rate"] >= 0.55
                ),
                "overall_tw_beats_global": (
                    agg["transition_window_vs_global"]["mean"] > 0.0
                    and agg["transition_window_vs_global"]["positive_rate"] >= 0.55
                ),
                "overall_tw_beats_no_update": (
                    agg["transition_window_vs_no_update"]["mean"] > 0.0
                    and agg["transition_window_vs_no_update"]["positive_rate"] >= 0.55
                ),
                "no_late_recovery_regression_vs_baseline": (
                    agg["late_recovery_vs_baseline"]["mean"] >= -0.020
                ),
                "decoy_not_harmful": (
                    by["context_memory_decoy_shift"]["transition_window_vs_baseline"]["mean"] >= -0.010
                ),
                "framing_shift_positive": (
                    by["framing_only_shift"]["transition_window_vs_baseline"]["mean"] > 0.0
                ),
                "postprocess_shift_positive": (
                    by["postprocess_only_shift"]["transition_window_vs_baseline"]["mean"] > 0.0
                ),
                "dual_shift_positive": (
                    by["dual_signal_shift"]["transition_window_vs_baseline"]["mean"] > 0.0
                ),
                "noisy_dual_not_harmful": (
                    by["noisy_dual_signal_shift"]["transition_window_vs_baseline"]["mean"] >= -0.010
                ),
            }

        gate["reask_plus_correction_targeted"]["candidate_pass"] = bool(
            gate["reask_plus_correction_targeted"]["overall_tw_beats_baseline"]
            and gate["reask_plus_correction_targeted"]["overall_tw_beats_global"]
            and gate["reask_plus_correction_targeted"]["overall_tw_beats_no_update"]
            and gate["reask_plus_correction_targeted"]["no_late_recovery_regression_vs_baseline"]
            and gate["reask_plus_correction_targeted"]["decoy_not_harmful"]
            and gate["reask_plus_correction_targeted"]["framing_shift_positive"]
            and gate["reask_plus_correction_targeted"]["postprocess_shift_positive"]
            and gate["reask_plus_correction_targeted"]["dual_shift_positive"]
            and gate["reask_plus_correction_targeted"]["noisy_dual_not_harmful"]
        )
        for arm in ARMS:
            if "candidate_pass" not in gate[arm]:
                gate[arm]["candidate_pass"] = False

    out = {
        "passed_integrity_checks": passed,
        "findings": findings,
        "config": {
            "input_path": str(IN_PATH),
            "n_seeds": n_seeds,
            "wrappers": wrappers,
            "scenarios": scenarios,
        },
        "scenario_stats": scenario_stats,
        "aggregate": aggregate,
        "gate": gate,
    }
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 116)
    print("CORRECTION-TARGETING STRESS AUDIT")
    print(f"saved: {OUT_PATH}")
    print(f"integrity_pass={passed}")
    print("-" * 116)
    for arm in ARMS:
        agg = aggregate[arm]
        arm_gate = gate.get(arm, {})
        print(
            f"{arm:<34} pass={arm_gate.get('candidate_pass', False)} "
            f"tw_base={agg['transition_window_vs_baseline']['mean']:+.4f} "
            f"tw_global={agg['transition_window_vs_global']['mean']:+.4f} "
            f"tw_no_update={agg['transition_window_vs_no_update']['mean']:+.4f} "
            f"rec_base={agg['late_recovery_vs_baseline']['mean']:+.4f}"
        )
    print("-" * 116)
    for scenario in EXPECTED_SCENARIOS:
        if "reask_plus_correction_targeted" in scenario_stats:
            s = scenario_stats["reask_plus_correction_targeted"].get(scenario, {})
            if s:
                print(
                    f"targeted_both {scenario:<28} "
                    f"tw_base={s['transition_window_vs_baseline']['mean']:+.4f} "
                    f"tw_global={s['transition_window_vs_global']['mean']:+.4f} "
                    f"tw_no_update={s['transition_window_vs_no_update']['mean']:+.4f}"
                )


if __name__ == "__main__":
    audit()
