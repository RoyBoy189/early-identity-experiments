"""
Audit for the semantic-packet propagation benchmark.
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
        "SEMANTIC_PACKET_PROPAGATION_AUDIT_IN",
        str(ROOT / "semantic_packet_propagation_results.json"),
    )
)
OUT_PATH = Path(
    os.getenv(
        "SEMANTIC_PACKET_PROPAGATION_AUDIT_OUT",
        str(ROOT / "semantic_packet_propagation_audit_results.json"),
    )
)
WRAPPERS = [
    "baseline_factored",
    "always_local_targeted",
    "always_global_update",
    "rolling_window_multi_signal",
    "same_turn_multi_signal_only",
    "semantic_cluster_promote",
    "semantic_pair_persistence",
]
EXPECTED_LABELS = [
    ("framing_only_shift", "local"),
    ("postprocess_only_shift", "local"),
    ("dual_signal_shift", "broad"),
    ("context_memory_decoy_shift", "ambiguous"),
    ("noisy_dual_signal_shift", "broad"),
]
BASELINE = "baseline_factored"
LOCAL_REF = "always_local_targeted"
GLOBAL_REF = "always_global_update"
FAILING_REF = "rolling_window_multi_signal"
CANDIDATES = [
    "same_turn_multi_signal_only",
    "semantic_cluster_promote",
    "semantic_pair_persistence",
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

    scenario_stats: Dict[str, Dict[str, Dict[str, float]]] = {}
    aggregate: Dict[str, Dict[str, dict]] = {}
    gate: Dict[str, Dict[str, bool]] = {}

    if passed:
        for arm in CANDIDATES:
            scenario_stats[arm] = {}
            vectors = {
                "local_false_global_vs_global": [],
                "local_false_global_vs_local": [],
                "local_false_global_vs_failing": [],
                "local_tw_vs_local": [],
                "broad_missed_global_vs_local": [],
                "broad_missed_global_vs_global": [],
                "broad_missed_global_vs_failing": [],
                "broad_tw_vs_local": [],
                "broad_tw_vs_global": [],
                "broad_tw_vs_failing": [],
                "ambiguous_global_vs_global": [],
                "ambiguous_global_vs_failing": [],
                "ambiguous_tw_vs_baseline": [],
                "overall_global_rate_vs_global": [],
                "overall_global_rate_vs_failing": [],
                "overall_tw_vs_baseline": [],
            }
            for scenario, label in EXPECTED_LABELS:
                candidate = results[scenario][arm]
                scenario_stats[arm][scenario] = {
                    "transition_signal_rate": candidate["transition_signal_rate"]["mean"],
                    "transition_global_rate": candidate["transition_global_rate"]["mean"],
                    "false_global_rate": candidate["false_global_rate"]["mean"],
                    "missed_global_rate": candidate["missed_global_rate"]["mean"],
                    "packet_pair_rate": candidate["packet_pair_rate"]["mean"],
                    "signal_cluster_hits_mean": candidate["signal_cluster_hits_mean"]["mean"],
                }

                vectors["overall_global_rate_vs_global"].append(
                    collect(results, scenario, arm, GLOBAL_REF, "transition_global_rate")
                )
                vectors["overall_global_rate_vs_failing"].append(
                    collect(results, scenario, arm, FAILING_REF, "transition_global_rate")
                )
                vectors["overall_tw_vs_baseline"].append(
                    collect(results, scenario, arm, BASELINE, "transition_window_reward")
                )

                if label == "local":
                    vectors["local_false_global_vs_global"].append(
                        collect(results, scenario, arm, GLOBAL_REF, "false_global_rate")
                    )
                    vectors["local_false_global_vs_local"].append(
                        collect(results, scenario, arm, LOCAL_REF, "false_global_rate")
                    )
                    vectors["local_false_global_vs_failing"].append(
                        collect(results, scenario, arm, FAILING_REF, "false_global_rate")
                    )
                    vectors["local_tw_vs_local"].append(
                        collect(results, scenario, arm, LOCAL_REF, "transition_window_reward")
                    )
                elif label == "broad":
                    vectors["broad_missed_global_vs_local"].append(
                        collect(results, scenario, arm, LOCAL_REF, "missed_global_rate")
                    )
                    vectors["broad_missed_global_vs_global"].append(
                        collect(results, scenario, arm, GLOBAL_REF, "missed_global_rate")
                    )
                    vectors["broad_missed_global_vs_failing"].append(
                        collect(results, scenario, arm, FAILING_REF, "missed_global_rate")
                    )
                    vectors["broad_tw_vs_local"].append(
                        collect(results, scenario, arm, LOCAL_REF, "transition_window_reward")
                    )
                    vectors["broad_tw_vs_global"].append(
                        collect(results, scenario, arm, GLOBAL_REF, "transition_window_reward")
                    )
                    vectors["broad_tw_vs_failing"].append(
                        collect(results, scenario, arm, FAILING_REF, "transition_window_reward")
                    )
                else:
                    vectors["ambiguous_global_vs_global"].append(
                        collect(results, scenario, arm, GLOBAL_REF, "transition_global_rate")
                    )
                    vectors["ambiguous_global_vs_failing"].append(
                        collect(results, scenario, arm, FAILING_REF, "transition_global_rate")
                    )
                    vectors["ambiguous_tw_vs_baseline"].append(
                        collect(results, scenario, arm, BASELINE, "transition_window_reward")
                    )

            aggregate[arm] = {key: stat(flatten(value)) for key, value in vectors.items()}
            agg = aggregate[arm]
            gate[arm] = {
                "local_false_global_lower_than_global": agg["local_false_global_vs_global"]["mean"] < 0.0,
                "local_false_global_not_far_above_local": agg["local_false_global_vs_local"]["mean"] <= 0.20,
                "local_false_global_better_than_failing": agg["local_false_global_vs_failing"]["mean"] < 0.0,
                "local_reward_close_to_local": agg["local_tw_vs_local"]["mean"] >= -0.010,
                "broad_missed_global_lower_than_local": agg["broad_missed_global_vs_local"]["mean"] < 0.0,
                "broad_missed_global_close_to_global": agg["broad_missed_global_vs_global"]["mean"] <= 0.20,
                "broad_missed_global_not_worse_than_failing": agg["broad_missed_global_vs_failing"]["mean"] <= 0.05,
                "broad_reward_beats_local": agg["broad_tw_vs_local"]["mean"] > 0.0,
                "broad_reward_close_to_global": agg["broad_tw_vs_global"]["mean"] >= -0.015,
                "broad_reward_not_worse_than_failing": agg["broad_tw_vs_failing"]["mean"] >= -0.010,
                "ambiguous_less_global_than_global": agg["ambiguous_global_vs_global"]["mean"] <= -0.100,
                "ambiguous_less_global_than_failing": agg["ambiguous_global_vs_failing"]["mean"] <= 0.0,
                "ambiguous_not_harmful_vs_baseline": agg["ambiguous_tw_vs_baseline"]["mean"] >= -0.010,
                "overall_less_global_than_global": agg["overall_global_rate_vs_global"]["mean"] < 0.0,
                "overall_less_global_than_failing": agg["overall_global_rate_vs_failing"]["mean"] < 0.0,
                "overall_tw_beats_baseline": agg["overall_tw_vs_baseline"]["mean"] > 0.0,
            }
            gate[arm]["candidate_pass"] = bool(
                gate[arm]["local_false_global_lower_than_global"]
                and gate[arm]["local_false_global_not_far_above_local"]
                and gate[arm]["local_false_global_better_than_failing"]
                and gate[arm]["local_reward_close_to_local"]
                and gate[arm]["broad_missed_global_lower_than_local"]
                and gate[arm]["broad_missed_global_close_to_global"]
                and gate[arm]["broad_missed_global_not_worse_than_failing"]
                and gate[arm]["broad_reward_beats_local"]
                and gate[arm]["broad_reward_close_to_global"]
                and gate[arm]["broad_reward_not_worse_than_failing"]
                and gate[arm]["ambiguous_less_global_than_global"]
                and gate[arm]["ambiguous_less_global_than_failing"]
                and gate[arm]["ambiguous_not_harmful_vs_baseline"]
                and gate[arm]["overall_less_global_than_global"]
                and gate[arm]["overall_less_global_than_failing"]
                and gate[arm]["overall_tw_beats_baseline"]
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
    print("SEMANTIC-PACKET PROPAGATION AUDIT")
    print(f"saved: {OUT_PATH}")
    print(f"integrity_pass={passed}")
    print("-" * 118)
    for arm in CANDIDATES:
        agg = aggregate.get(arm, {})
        g = gate.get(arm, {})
        if agg:
            print(
                f"{arm:<32} pass={g.get('candidate_pass', False)} "
                f"local_fg_vs_failing={agg['local_false_global_vs_failing']['mean']:+.4f} "
                f"broad_mg_vs_failing={agg['broad_missed_global_vs_failing']['mean']:+.4f} "
                f"broad_tw_vs_failing={agg['broad_tw_vs_failing']['mean']:+.4f} "
                f"overall_g_vs_failing={agg['overall_global_rate_vs_failing']['mean']:+.4f}"
            )


if __name__ == "__main__":
    audit()
