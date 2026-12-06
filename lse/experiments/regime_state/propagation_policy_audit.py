"""
Audit for propagation-policy stress test.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent
IN_PATH = ROOT / "propagation_policy_results.json"
OUT_PATH = ROOT / "propagation_policy_audit_results.json"
WRAPPERS = [
    "baseline_factored",
    "always_local_targeted",
    "always_global_update",
    "local_then_global_after_persistent_correction",
    "local_then_global_after_multi_channel_correction",
]
CANDIDATES = [
    "local_then_global_after_persistent_correction",
    "local_then_global_after_multi_channel_correction",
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


def collect(results: dict, scenario: str, arm: str, ref: str, metric: str) -> np.ndarray:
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

    scenario_stats: Dict[str, Dict[str, dict]] = {arm: {} for arm in CANDIDATES}
    aggregate_vectors: Dict[str, Dict[str, List[float]]] = {
        arm: {
            "transition_window_vs_baseline": [],
            "transition_window_vs_local": [],
            "transition_window_vs_global": [],
            "late_recovery_vs_baseline": [],
            "global_rate_vs_global": [],
            "global_rate_vs_local": [],
        }
        for arm in CANDIDATES
    }

    if passed:
        for arm in CANDIDATES:
            for scenario in EXPECTED_SCENARIOS:
                tw_base = collect(results, scenario, arm, "baseline_factored", "transition_window_reward")
                tw_local = collect(results, scenario, arm, "always_local_targeted", "transition_window_reward")
                tw_global = collect(results, scenario, arm, "always_global_update", "transition_window_reward")
                rec_base = collect(results, scenario, arm, "baseline_factored", "late_recovery")
                g_global = collect(results, scenario, arm, "always_global_update", "transition_global_rate")
                g_local = collect(results, scenario, arm, "always_local_targeted", "transition_global_rate")

                scenario_stats[arm][scenario] = {
                    "transition_window_vs_baseline": stat(tw_base),
                    "transition_window_vs_local": stat(tw_local),
                    "transition_window_vs_global": stat(tw_global),
                    "late_recovery_vs_baseline": stat(rec_base),
                    "global_rate_vs_global": stat(g_global),
                    "global_rate_vs_local": stat(g_local),
                }

                aggregate_vectors[arm]["transition_window_vs_baseline"].extend(tw_base.tolist())
                aggregate_vectors[arm]["transition_window_vs_local"].extend(tw_local.tolist())
                aggregate_vectors[arm]["transition_window_vs_global"].extend(tw_global.tolist())
                aggregate_vectors[arm]["late_recovery_vs_baseline"].extend(rec_base.tolist())
                aggregate_vectors[arm]["global_rate_vs_global"].extend(g_global.tolist())
                aggregate_vectors[arm]["global_rate_vs_local"].extend(g_local.tolist())

    aggregate = {
        arm: {metric: stat(np.array(values, dtype=np.float64)) for metric, values in metrics.items()}
        for arm, metrics in aggregate_vectors.items()
    }

    gate = {}
    if passed:
        for arm in CANDIDATES:
            agg = aggregate[arm]
            by = scenario_stats[arm]
            gate[arm] = {
                "overall_tw_beats_baseline": (
                    agg["transition_window_vs_baseline"]["mean"] > 0.0
                    and agg["transition_window_vs_baseline"]["positive_rate"] >= 0.55
                ),
                "overall_tw_beats_local": (
                    agg["transition_window_vs_local"]["mean"] > 0.0
                    and agg["transition_window_vs_local"]["positive_rate"] >= 0.55
                ),
                "overall_tw_close_to_global": agg["transition_window_vs_global"]["mean"] >= -0.010,
                "no_late_recovery_regression_vs_baseline": (
                    agg["late_recovery_vs_baseline"]["mean"] >= -0.020
                ),
                "decoy_not_harmful": (
                    by["context_memory_decoy_shift"]["transition_window_vs_baseline"]["mean"] >= -0.010
                ),
                "decoy_less_global_than_global_control": (
                    by["context_memory_decoy_shift"]["global_rate_vs_global"]["mean"] <= -0.100
                ),
                "dual_shift_beats_local": (
                    by["dual_signal_shift"]["transition_window_vs_local"]["mean"] > 0.0
                ),
                "noisy_dual_beats_local": (
                    by["noisy_dual_signal_shift"]["transition_window_vs_local"]["mean"] > 0.0
                ),
                "framing_not_worse_than_local": (
                    by["framing_only_shift"]["transition_window_vs_local"]["mean"] >= -0.010
                ),
                "postprocess_not_worse_than_local": (
                    by["postprocess_only_shift"]["transition_window_vs_local"]["mean"] >= -0.010
                ),
            }
            gate[arm]["candidate_pass"] = bool(
                gate[arm]["overall_tw_beats_baseline"]
                and gate[arm]["overall_tw_beats_local"]
                and gate[arm]["overall_tw_close_to_global"]
                and gate[arm]["no_late_recovery_regression_vs_baseline"]
                and gate[arm]["decoy_not_harmful"]
                and gate[arm]["decoy_less_global_than_global_control"]
                and gate[arm]["dual_shift_beats_local"]
                and gate[arm]["noisy_dual_beats_local"]
                and gate[arm]["framing_not_worse_than_local"]
                and gate[arm]["postprocess_not_worse_than_local"]
            )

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

    print("=" * 118)
    print("PROPAGATION-POLICY AUDIT")
    print(f"saved: {OUT_PATH}")
    print(f"integrity_pass={passed}")
    print("-" * 118)
    for arm in CANDIDATES:
        agg = aggregate[arm]
        g = gate.get(arm, {})
        print(
            f"{arm:<48} pass={g.get('candidate_pass', False)} "
            f"tw_base={agg['transition_window_vs_baseline']['mean']:+.4f} "
            f"tw_local={agg['transition_window_vs_local']['mean']:+.4f} "
            f"tw_global={agg['transition_window_vs_global']['mean']:+.4f} "
            f"g_vs_global={agg['global_rate_vs_global']['mean']:+.4f}"
        )
    print("-" * 118)
    for scenario in EXPECTED_SCENARIOS:
        for arm in CANDIDATES:
            s = scenario_stats.get(arm, {}).get(scenario, {})
            if s:
                print(
                    f"{arm.split('local_then_global_after_')[-1]:<30} {scenario:<28} "
                    f"tw_local={s['transition_window_vs_local']['mean']:+.4f} "
                    f"tw_global={s['transition_window_vs_global']['mean']:+.4f} "
                    f"g_vs_global={s['global_rate_vs_global']['mean']:+.4f}"
                )


if __name__ == "__main__":
    audit()
