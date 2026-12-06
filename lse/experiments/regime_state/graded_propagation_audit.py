"""
Audit for the graded propagation benchmark.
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
        "GRADED_PROPAGATION_AUDIT_IN",
        str(ROOT / "graded_propagation_results.json"),
    )
)
OUT_PATH = Path(
    os.getenv(
        "GRADED_PROPAGATION_AUDIT_OUT",
        str(ROOT / "graded_propagation_audit_results.json"),
    )
)
WRAPPERS = [
    "baseline_factored",
    "always_local_targeted",
    "always_global_update",
    "rolling_window_multi_signal",
    "same_turn_multi_signal_only",
    "same_turn_soft_propagation",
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
SAME_TURN_REF = "same_turn_multi_signal_only"
CANDIDATE = "same_turn_soft_propagation"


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

    aggregate: Dict[str, dict] = {}
    gate: Dict[str, bool] = {}
    scenario_stats: Dict[str, Dict[str, float]] = {}

    if passed:
        vectors = {
            "local_false_nonlocal_vs_same_turn": [],
            "local_false_nonlocal_vs_failing": [],
            "local_false_nonlocal_vs_local": [],
            "local_false_global_vs_same_turn": [],
            "local_false_global_vs_failing": [],
            "local_tw_vs_local": [],
            "broad_missed_nonlocal_vs_local": [],
            "broad_missed_nonlocal_vs_same_turn": [],
            "broad_missed_nonlocal_vs_failing": [],
            "broad_tw_vs_local": [],
            "broad_tw_vs_same_turn": [],
            "broad_tw_vs_global": [],
            "ambiguous_nonlocal_vs_same_turn": [],
            "ambiguous_full_global_vs_same_turn": [],
            "ambiguous_tw_vs_baseline": [],
            "overall_full_global_vs_same_turn": [],
            "overall_full_global_vs_global": [],
            "overall_nonlocal_vs_same_turn": [],
            "overall_tw_vs_baseline": [],
        }
        for scenario, label in EXPECTED_LABELS:
            candidate = results[scenario][CANDIDATE]
            scenario_stats[scenario] = {
                "transition_signal_rate": candidate["transition_signal_rate"]["mean"],
                "transition_nonlocal_rate": candidate["transition_nonlocal_rate"]["mean"],
                "transition_global_rate": candidate["transition_global_rate"]["mean"],
                "transition_soft_rate": candidate["transition_soft_rate"]["mean"],
                "false_nonlocal_rate": candidate["false_nonlocal_rate"]["mean"],
                "false_global_rate": candidate["false_global_rate"]["mean"],
                "missed_nonlocal_rate": candidate["missed_nonlocal_rate"]["mean"],
            }

            vectors["overall_full_global_vs_same_turn"].append(
                collect(results, scenario, CANDIDATE, SAME_TURN_REF, "transition_global_rate")
            )
            vectors["overall_full_global_vs_global"].append(
                collect(results, scenario, CANDIDATE, GLOBAL_REF, "transition_global_rate")
            )
            vectors["overall_nonlocal_vs_same_turn"].append(
                collect(results, scenario, CANDIDATE, SAME_TURN_REF, "transition_nonlocal_rate")
            )
            vectors["overall_tw_vs_baseline"].append(
                collect(results, scenario, CANDIDATE, BASELINE, "transition_window_reward")
            )

            if label == "local":
                vectors["local_false_nonlocal_vs_same_turn"].append(
                    collect(results, scenario, CANDIDATE, SAME_TURN_REF, "false_nonlocal_rate")
                )
                vectors["local_false_nonlocal_vs_failing"].append(
                    collect(results, scenario, CANDIDATE, FAILING_REF, "false_nonlocal_rate")
                )
                vectors["local_false_nonlocal_vs_local"].append(
                    collect(results, scenario, CANDIDATE, LOCAL_REF, "false_nonlocal_rate")
                )
                vectors["local_false_global_vs_same_turn"].append(
                    collect(results, scenario, CANDIDATE, SAME_TURN_REF, "false_global_rate")
                )
                vectors["local_false_global_vs_failing"].append(
                    collect(results, scenario, CANDIDATE, FAILING_REF, "false_global_rate")
                )
                vectors["local_tw_vs_local"].append(
                    collect(results, scenario, CANDIDATE, LOCAL_REF, "transition_window_reward")
                )
            elif label == "broad":
                vectors["broad_missed_nonlocal_vs_local"].append(
                    collect(results, scenario, CANDIDATE, LOCAL_REF, "missed_nonlocal_rate")
                )
                vectors["broad_missed_nonlocal_vs_same_turn"].append(
                    collect(results, scenario, CANDIDATE, SAME_TURN_REF, "missed_nonlocal_rate")
                )
                vectors["broad_missed_nonlocal_vs_failing"].append(
                    collect(results, scenario, CANDIDATE, FAILING_REF, "missed_nonlocal_rate")
                )
                vectors["broad_tw_vs_local"].append(
                    collect(results, scenario, CANDIDATE, LOCAL_REF, "transition_window_reward")
                )
                vectors["broad_tw_vs_same_turn"].append(
                    collect(results, scenario, CANDIDATE, SAME_TURN_REF, "transition_window_reward")
                )
                vectors["broad_tw_vs_global"].append(
                    collect(results, scenario, CANDIDATE, GLOBAL_REF, "transition_window_reward")
                )
            else:
                vectors["ambiguous_nonlocal_vs_same_turn"].append(
                    collect(results, scenario, CANDIDATE, SAME_TURN_REF, "transition_nonlocal_rate")
                )
                vectors["ambiguous_full_global_vs_same_turn"].append(
                    collect(results, scenario, CANDIDATE, SAME_TURN_REF, "transition_global_rate")
                )
                vectors["ambiguous_tw_vs_baseline"].append(
                    collect(results, scenario, CANDIDATE, BASELINE, "transition_window_reward")
                )

        aggregate = {key: stat(flatten(value)) for key, value in vectors.items()}
        gate = {
            "local_false_nonlocal_not_much_above_same_turn": aggregate["local_false_nonlocal_vs_same_turn"]["mean"] <= 0.05,
            "local_false_nonlocal_better_than_failing": aggregate["local_false_nonlocal_vs_failing"]["mean"] < 0.0,
            "local_false_nonlocal_not_far_above_local": aggregate["local_false_nonlocal_vs_local"]["mean"] <= 0.25,
            "local_full_global_lower_than_same_turn": aggregate["local_false_global_vs_same_turn"]["mean"] < 0.0,
            "local_full_global_lower_than_failing": aggregate["local_false_global_vs_failing"]["mean"] < 0.0,
            "local_reward_close_to_local": aggregate["local_tw_vs_local"]["mean"] >= -0.010,
            "broad_missed_nonlocal_lower_than_local": aggregate["broad_missed_nonlocal_vs_local"]["mean"] < 0.0,
            "broad_missed_nonlocal_not_much_worse_than_same_turn": aggregate["broad_missed_nonlocal_vs_same_turn"]["mean"] <= 0.05,
            "broad_missed_nonlocal_not_much_worse_than_failing": aggregate["broad_missed_nonlocal_vs_failing"]["mean"] <= 0.05,
            "broad_reward_beats_local": aggregate["broad_tw_vs_local"]["mean"] > 0.0,
            "broad_reward_close_to_same_turn": aggregate["broad_tw_vs_same_turn"]["mean"] >= -0.010,
            "broad_reward_close_to_global": aggregate["broad_tw_vs_global"]["mean"] >= -0.015,
            "ambiguous_nonlocal_not_much_above_same_turn": aggregate["ambiguous_nonlocal_vs_same_turn"]["mean"] <= 0.05,
            "ambiguous_full_global_lower_than_same_turn": aggregate["ambiguous_full_global_vs_same_turn"]["mean"] < 0.0,
            "ambiguous_not_harmful_vs_baseline": aggregate["ambiguous_tw_vs_baseline"]["mean"] >= -0.010,
            "overall_full_global_lower_than_same_turn": aggregate["overall_full_global_vs_same_turn"]["mean"] < 0.0,
            "overall_full_global_lower_than_global": aggregate["overall_full_global_vs_global"]["mean"] < 0.0,
            "overall_nonlocal_not_much_above_same_turn": aggregate["overall_nonlocal_vs_same_turn"]["mean"] <= 0.05,
            "overall_tw_beats_baseline": aggregate["overall_tw_vs_baseline"]["mean"] > 0.0,
        }
        gate["candidate_pass"] = bool(all(gate.values()))

    out = {
        "integrity_pass": passed,
        "findings": findings,
        "candidate": CANDIDATE,
        "aggregate": aggregate,
        "gate": gate,
        "scenario_stats": scenario_stats,
        "pass": bool(passed and gate.get("candidate_pass", False)),
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 118)
    print("GRADED PROPAGATION AUDIT")
    print(f"integrity_pass={passed}")
    if passed:
        print(f"{CANDIDATE} pass={out['pass']}")
        print(
            "  local_false_nonlocal_vs_same_turn = "
            f"{aggregate['local_false_nonlocal_vs_same_turn']['mean']:+.4f}"
        )
        print(
            "  local_false_global_vs_same_turn = "
            f"{aggregate['local_false_global_vs_same_turn']['mean']:+.4f}"
        )
        print(
            "  broad_missed_nonlocal_vs_same_turn = "
            f"{aggregate['broad_missed_nonlocal_vs_same_turn']['mean']:+.4f}"
        )
        print(
            "  broad_tw_vs_same_turn = "
            f"{aggregate['broad_tw_vs_same_turn']['mean']:+.4f}"
        )
        print(
            "  ambiguous_nonlocal_vs_same_turn = "
            f"{aggregate['ambiguous_nonlocal_vs_same_turn']['mean']:+.4f}"
        )
        print(
            "  overall_full_global_vs_same_turn = "
            f"{aggregate['overall_full_global_vs_same_turn']['mean']:+.4f}"
        )
        print(
            "  overall_nonlocal_vs_same_turn = "
            f"{aggregate['overall_nonlocal_vs_same_turn']['mean']:+.4f}"
        )
    print(f"saved: {OUT_PATH}")


if __name__ == "__main__":
    audit()
