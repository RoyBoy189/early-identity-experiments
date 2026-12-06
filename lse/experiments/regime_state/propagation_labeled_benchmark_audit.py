"""
Audit for the stricter labeled propagation benchmark.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Dict, List

import numpy as np


ROOT = Path(__file__).resolve().parent
IN_PATH = Path(
    os.getenv(
        "PROPAGATION_LABELED_BENCHMARK_AUDIT_IN",
        str(ROOT / "propagation_labeled_benchmark_results.json"),
    )
)
OUT_PATH = Path(
    os.getenv(
        "PROPAGATION_LABELED_BENCHMARK_AUDIT_OUT",
        str(ROOT / "propagation_labeled_benchmark_audit_results.json"),
    )
)
WRAPPERS = [
    "baseline_factored",
    "always_local_targeted",
    "always_global_update",
    "local_then_global_after_multi_channel_correction",
]
EXPECTED_LABELS = [
    ("framing_only_shift", "local"),
    ("postprocess_only_shift", "local"),
    ("dual_signal_shift", "broad"),
    ("context_memory_decoy_shift", "ambiguous"),
    ("noisy_dual_signal_shift", "broad"),
]
CANDIDATE = "local_then_global_after_multi_channel_correction"
LOCAL_REF = "always_local_targeted"
GLOBAL_REF = "always_global_update"
BASELINE = "baseline_factored"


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


def flatten(vectors: List[np.ndarray]) -> np.ndarray:
    if not vectors:
        return np.array([], dtype=np.float64)
    if len(vectors) == 1:
        return vectors[0]
    return np.concatenate(vectors)


def audit() -> None:
    with IN_PATH.open("r", encoding="utf-8") as f:
        data = json.load(f)

    cfg = data.get("config", {})
    results = data.get("results", {})
    n_seeds = int(cfg.get("n_seeds", 0))
    wrappers = cfg.get("wrappers", [])
    labels = [(item.get("name"), item.get("propagation_label")) for item in cfg.get("scenario_labels", [])]

    findings = []
    passed = True
    if wrappers != WRAPPERS:
        findings.append(f"wrapper_set_mismatch:{wrappers}")
        passed = False
    if labels != EXPECTED_LABELS:
        findings.append(f"scenario_label_mismatch:{labels}")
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

    for scenario, _ in EXPECTED_LABELS:
        if scenario not in results:
            findings.append(f"missing_scenario:{scenario}")
            passed = False
            continue
        for wrapper in WRAPPERS:
            if wrapper not in results[scenario]:
                findings.append(f"missing_wrapper:{scenario}:{wrapper}")
                passed = False
                continue
            if len(results[scenario][wrapper]["transition_window_reward"]["values"]) != n_seeds:
                findings.append(f"seed_count_mismatch:{scenario}:{wrapper}")
                passed = False

    scenario_stats: Dict[str, Dict[str, dict]] = {}
    aggregate_vectors: Dict[str, List[np.ndarray]] = {
        "local_false_global_vs_global": [],
        "local_false_global_vs_local": [],
        "local_tw_vs_local": [],
        "broad_missed_global_vs_local": [],
        "broad_missed_global_vs_global": [],
        "broad_tw_vs_local": [],
        "broad_tw_vs_global": [],
        "ambiguous_global_vs_global": [],
        "ambiguous_tw_vs_baseline": [],
        "overall_global_rate_vs_global": [],
        "overall_tw_vs_baseline": [],
    }

    if passed:
        for scenario, label in EXPECTED_LABELS:
            candidate = results[scenario][CANDIDATE]
            local_ref = results[scenario][LOCAL_REF]
            global_ref = results[scenario][GLOBAL_REF]
            baseline = results[scenario][BASELINE]
            scenario_stats[scenario] = {
                "label": label,
                "candidate_transition_signal_rate": candidate["transition_signal_rate"]["mean"],
                "candidate_transition_global_rate": candidate["transition_global_rate"]["mean"],
                "candidate_false_global_rate": candidate["false_global_rate"]["mean"],
                "candidate_missed_global_rate": candidate["missed_global_rate"]["mean"],
                "candidate_boundary_match_rate": candidate["boundary_match_rate"]["mean"],
                "candidate_global_latency_after_signal": candidate["global_latency_after_signal"]["mean"],
            }

            aggregate_vectors["overall_global_rate_vs_global"].append(
                collect(results, scenario, CANDIDATE, GLOBAL_REF, "transition_global_rate")
            )
            aggregate_vectors["overall_tw_vs_baseline"].append(
                collect(results, scenario, CANDIDATE, BASELINE, "transition_window_reward")
            )

            if label == "local":
                aggregate_vectors["local_false_global_vs_global"].append(
                    collect(results, scenario, CANDIDATE, GLOBAL_REF, "false_global_rate")
                )
                aggregate_vectors["local_false_global_vs_local"].append(
                    collect(results, scenario, CANDIDATE, LOCAL_REF, "false_global_rate")
                )
                aggregate_vectors["local_tw_vs_local"].append(
                    collect(results, scenario, CANDIDATE, LOCAL_REF, "transition_window_reward")
                )
            elif label == "broad":
                aggregate_vectors["broad_missed_global_vs_local"].append(
                    collect(results, scenario, CANDIDATE, LOCAL_REF, "missed_global_rate")
                )
                aggregate_vectors["broad_missed_global_vs_global"].append(
                    collect(results, scenario, CANDIDATE, GLOBAL_REF, "missed_global_rate")
                )
                aggregate_vectors["broad_tw_vs_local"].append(
                    collect(results, scenario, CANDIDATE, LOCAL_REF, "transition_window_reward")
                )
                aggregate_vectors["broad_tw_vs_global"].append(
                    collect(results, scenario, CANDIDATE, GLOBAL_REF, "transition_window_reward")
                )
            else:
                aggregate_vectors["ambiguous_global_vs_global"].append(
                    collect(results, scenario, CANDIDATE, GLOBAL_REF, "transition_global_rate")
                )
                aggregate_vectors["ambiguous_tw_vs_baseline"].append(
                    collect(results, scenario, CANDIDATE, BASELINE, "transition_window_reward")
                )

    aggregate = {
        key: stat(flatten(vectors))
        for key, vectors in aggregate_vectors.items()
    }

    gate = {}
    if passed:
        local_signal_ok = all(
            results[scenario][CANDIDATE]["transition_signal_rate"]["mean"] >= 0.08
            for scenario, label in EXPECTED_LABELS
            if label == "local"
        )
        broad_signal_ok = all(
            results[scenario][CANDIDATE]["transition_signal_rate"]["mean"] >= 0.08
            for scenario, label in EXPECTED_LABELS
            if label == "broad"
        )
        gate = {
            "local_scenarios_emit_signal": local_signal_ok,
            "broad_scenarios_emit_signal": broad_signal_ok,
            "local_false_global_lower_than_global": (
                aggregate["local_false_global_vs_global"]["mean"] < 0.0
            ),
            "local_false_global_not_far_above_local": (
                aggregate["local_false_global_vs_local"]["mean"] <= 0.20
            ),
            "local_reward_close_to_local": (
                aggregate["local_tw_vs_local"]["mean"] >= -0.010
            ),
            "broad_missed_global_lower_than_local": (
                aggregate["broad_missed_global_vs_local"]["mean"] < 0.0
            ),
            "broad_missed_global_close_to_global": (
                aggregate["broad_missed_global_vs_global"]["mean"] <= 0.20
            ),
            "broad_reward_beats_local": (
                aggregate["broad_tw_vs_local"]["mean"] > 0.0
            ),
            "broad_reward_close_to_global": (
                aggregate["broad_tw_vs_global"]["mean"] >= -0.015
            ),
            "ambiguous_less_global_than_global": (
                aggregate["ambiguous_global_vs_global"]["mean"] <= -0.100
            ),
            "ambiguous_not_harmful_vs_baseline": (
                aggregate["ambiguous_tw_vs_baseline"]["mean"] >= -0.010
            ),
            "overall_less_global_than_global": (
                aggregate["overall_global_rate_vs_global"]["mean"] < 0.0
            ),
            "overall_tw_beats_baseline": (
                aggregate["overall_tw_vs_baseline"]["mean"] > 0.0
            ),
        }
        gate["candidate_pass"] = bool(
            gate["local_scenarios_emit_signal"]
            and gate["broad_scenarios_emit_signal"]
            and gate["local_false_global_lower_than_global"]
            and gate["local_false_global_not_far_above_local"]
            and gate["local_reward_close_to_local"]
            and gate["broad_missed_global_lower_than_local"]
            and gate["broad_missed_global_close_to_global"]
            and gate["broad_reward_beats_local"]
            and gate["broad_reward_close_to_global"]
            and gate["ambiguous_less_global_than_global"]
            and gate["ambiguous_not_harmful_vs_baseline"]
            and gate["overall_less_global_than_global"]
            and gate["overall_tw_beats_baseline"]
        )

    out = {
        "passed_integrity_checks": passed,
        "findings": findings,
        "config": {
            "input_path": str(IN_PATH),
            "n_seeds": n_seeds,
            "wrappers": wrappers,
            "scenario_labels": labels,
        },
        "scenario_stats": scenario_stats,
        "aggregate": aggregate,
        "gate": gate,
    }
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 118)
    print("PROPAGATION-LABELED BENCHMARK AUDIT")
    print(f"saved: {OUT_PATH}")
    print(f"integrity_pass={passed}")
    print("-" * 118)
    print(
        f"{CANDIDATE:<48} pass={gate.get('candidate_pass', False)} "
        f"local_fg_vs_global={aggregate['local_false_global_vs_global']['mean']:+.4f} "
        f"broad_mg_vs_local={aggregate['broad_missed_global_vs_local']['mean']:+.4f} "
        f"broad_tw_vs_local={aggregate['broad_tw_vs_local']['mean']:+.4f} "
        f"overall_g_vs_global={aggregate['overall_global_rate_vs_global']['mean']:+.4f}"
    )
    print("-" * 118)
    for scenario, label in EXPECTED_LABELS:
        s = scenario_stats.get(scenario, {})
        if s:
            print(
                f"{scenario:<28} label={label:<9} "
                f"signal_rate={s['candidate_transition_signal_rate']:.3f} "
                f"global_rate={s['candidate_transition_global_rate']:.3f} "
                f"false_global={s['candidate_false_global_rate']:.3f} "
                f"missed_global={s['candidate_missed_global_rate']:.3f} "
                f"latency={s['candidate_global_latency_after_signal']:.2f}"
            )


if __name__ == "__main__":
    audit()
