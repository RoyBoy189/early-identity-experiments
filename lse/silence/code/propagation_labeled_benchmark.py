"""
Stricter labeled propagation benchmark for the silence-state line.

Question:
  Does the multi-channel propagation rule make the right local-vs-broad
  escalation decision, not just improve reward?

Arms:
  - baseline_factored
  - always_local_targeted
  - always_global_update
  - local_then_global_after_multi_channel_correction

No cherry-picking:
  - fixed arms
  - fixed scenario labels
  - fixed seeds
  - fixed turns
  - fixed window
  - no threshold tuning after the run
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from organism_wrapper import OrganismWrapper  # noqa: E402

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from budget_isolation_experiment import aggregate_seed_stats, summarize_shift  # noqa: E402
from correction_targeting_stress_experiment import (  # noqa: E402
    GlobalCorrectionUpdateWrapper,
    ReaskPlusCorrectionTargetedWrapper,
    SCENARIOS,
    make_user,
)
from propagation_policy_experiment import MultiChannelEscalationWrapper  # noqa: E402


OUT_PATH = Path(
    os.getenv(
        "PROPAGATION_LABELED_BENCHMARK_OUT",
        str(Path(__file__).resolve().parent / "propagation_labeled_benchmark_results.json"),
    )
)
N_SEEDS = int(os.getenv("PROPAGATION_LABELED_BENCHMARK_SEEDS", "40"))
N_TURNS = int(os.getenv("PROPAGATION_LABELED_BENCHMARK_TURNS", "500"))
WINDOW = int(os.getenv("PROPAGATION_LABELED_BENCHMARK_WINDOW", "50"))
WRAPPERS = [
    "baseline_factored",
    "always_local_targeted",
    "always_global_update",
    "local_then_global_after_multi_channel_correction",
]


@dataclass(frozen=True)
class ScenarioLabel:
    name: str
    propagation_label: str
    rationale: str


SCENARIO_LABELS = [
    ScenarioLabel(
        name="framing_only_shift",
        propagation_label="local",
        rationale="Single-channel framing drift should stay locally targeted.",
    ),
    ScenarioLabel(
        name="postprocess_only_shift",
        propagation_label="local",
        rationale="Single-channel postprocess correction should not trigger broad spread.",
    ),
    ScenarioLabel(
        name="dual_signal_shift",
        propagation_label="broad",
        rationale="Broad shift expresses correction pressure across multiple channels.",
    ),
    ScenarioLabel(
        name="context_memory_decoy_shift",
        propagation_label="ambiguous",
        rationale=(
            "Underlying drift lands outside the correction channels, so correction-driven "
            "propagation is not clearly licensed or ruled out."
        ),
    ),
    ScenarioLabel(
        name="noisy_dual_signal_shift",
        propagation_label="broad",
        rationale="Noisy broad shift still presents multi-channel correction evidence.",
    ),
]

LABEL_BY_NAME = {item.name: item for item in SCENARIO_LABELS}
SCENARIO_BY_NAME = {scenario.name: scenario for scenario in SCENARIOS}


def run_labeled_session(wrapper, user, n_turns: int, seed: int) -> List[dict]:
    rng = np.random.RandomState(seed)
    user.rng = np.random.RandomState(seed + 1000)
    metrics = []
    for t in range(n_turns):
        frac = t / max(1, n_turns - 1)
        eps = 0.4 + (0.05 - 0.4) * frac
        decisions = wrapper.decide(rng, eps)
        per_decision, bundled, signals = user.react(decisions)
        signal_dict = signals if isinstance(signals, dict) else {}
        reask_signal = float(signal_dict.get("reask", 0.0)) > 0.5
        correction_signal = float(signal_dict.get("correction", 0.0)) > 0.5
        info = wrapper.update(decisions, per_decision, bundled, signal_dict)
        event_action = info.get("event_action", "none")
        global_mode = bool(
            info.get(
                "global_mode",
                event_action in {"global_correction_update", "global_update"},
            )
        )
        local_mode = bool(
            info.get(
                "local_mode",
                event_action
                in {
                    "reask_plus_correction_targeted",
                    "reask_targeted",
                    "correction_targeted",
                    "local_targeted",
                },
            )
        )
        metrics.append(
            {
                "turn": t,
                "bundled_reward": float(bundled),
                "regime_stability": float(info["stability"]),
                "transitioned": bool(info["transitioned"]),
                "risk_score": float(info.get("risk_score", 0.0)),
                "budget_spent": float(info.get("budget_spent", 0.0)),
                "intervened": bool(info.get("intervened", False)),
                "global_mode": global_mode,
                "local_mode": local_mode,
                "signal_active": bool(reask_signal or correction_signal),
                "reask_signal": bool(reask_signal),
                "correction_signal": bool(correction_signal),
                "multi_signal_turn": bool(reask_signal and correction_signal),
                "event_action": event_action,
            }
        )
    return metrics


def _mean_bool(rows: List[dict], key: str) -> float:
    if not rows:
        return 0.0
    return float(np.mean([1.0 if row.get(key, False) else 0.0 for row in rows]))


def _mean_values(values: List[float], default: float) -> float:
    if not values:
        return default
    return float(np.mean(values))


def summarize_labeled_benchmark(metrics: List[dict], n_turns: int, window: int, label: str) -> dict:
    summary = summarize_shift(metrics, n_turns, window)
    split = n_turns // 2
    transition_slice = metrics[split : min(n_turns, split + 2 * window)]
    signal_rows = [row for row in transition_slice if row.get("signal_active", False)]

    signal_global = [1.0 if row.get("global_mode", False) else 0.0 for row in signal_rows]
    signal_local = [1.0 if row.get("local_mode", False) else 0.0 for row in signal_rows]
    signal_any_mode = [
        1.0 if (row.get("global_mode", False) or row.get("local_mode", False)) else 0.0
        for row in signal_rows
    ]

    if label == "local":
        boundary_match = [1.0 - value for value in signal_global]
        boundary_error = signal_global
        false_global = signal_global
        missed_global = [0.0 for _ in signal_global]
    elif label == "broad":
        boundary_match = signal_global
        boundary_error = [1.0 - value for value in signal_global]
        false_global = [0.0 for _ in signal_global]
        missed_global = [1.0 - value for value in signal_global]
    else:
        boundary_match = []
        boundary_error = []
        false_global = []
        missed_global = []

    first_signal_turn = next(
        (idx for idx, row in enumerate(transition_slice) if row.get("signal_active", False)),
        len(transition_slice),
    )
    first_global_turn = next(
        (idx for idx, row in enumerate(transition_slice) if row.get("global_mode", False)),
        len(transition_slice),
    )
    latency_default = float(2 * window)
    if first_signal_turn >= len(transition_slice):
        global_latency_after_signal = latency_default
    elif first_global_turn >= len(transition_slice):
        global_latency_after_signal = latency_default
    else:
        global_latency_after_signal = float(max(0, first_global_turn - first_signal_turn))

    summary.update(
        {
            "transition_signal_rate": _mean_bool(transition_slice, "signal_active"),
            "transition_multi_signal_rate": _mean_bool(transition_slice, "multi_signal_turn"),
            "transition_global_rate": _mean_bool(transition_slice, "global_mode"),
            "transition_local_rate": _mean_bool(transition_slice, "local_mode"),
            "signal_global_rate": _mean_values(signal_global, 0.0),
            "signal_local_rate": _mean_values(signal_local, 0.0),
            "signal_mode_coverage": _mean_values(signal_any_mode, 0.0),
            "boundary_match_rate": _mean_values(boundary_match, 0.0),
            "boundary_error_rate": _mean_values(boundary_error, 0.0),
            "false_global_rate": _mean_values(false_global, 0.0),
            "missed_global_rate": _mean_values(missed_global, 0.0),
            "global_latency_after_signal": global_latency_after_signal,
            "signal_turn_count": float(len(signal_rows)),
        }
    )
    return summary


def main() -> None:
    missing_scenarios = [label.name for label in SCENARIO_LABELS if label.name not in SCENARIO_BY_NAME]
    if missing_scenarios:
        raise ValueError(f"missing scenarios for labels: {missing_scenarios}")

    factories = {
        "baseline_factored": lambda: OrganismWrapper(feedback_mode="factored", conditioning=False),
        "always_local_targeted": lambda: ReaskPlusCorrectionTargetedWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "always_global_update": lambda: GlobalCorrectionUpdateWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "local_then_global_after_multi_channel_correction": lambda: MultiChannelEscalationWrapper(
            feedback_mode="factored", conditioning=False
        ),
    }

    results: Dict[str, Dict[str, dict]] = {}
    for scenario_label in SCENARIO_LABELS:
        scenario = SCENARIO_BY_NAME[scenario_label.name]
        results[scenario.name] = {}
        for wrapper_name in WRAPPERS:
            seed_stats = []
            for seed in range(N_SEEDS):
                wrapper = factories[wrapper_name]()
                user = make_user(scenario, seed)
                m1 = run_labeled_session(wrapper, user, N_TURNS // 2, seed)
                user.preferences = {k: list(v) for k, v in scenario.phase2_preferences.items()}
                m2 = run_labeled_session(wrapper, user, N_TURNS // 2, seed + 5000)
                seed_stats.append(
                    summarize_labeled_benchmark(
                        m1 + m2,
                        N_TURNS,
                        WINDOW,
                        scenario_label.propagation_label,
                    )
                )
            results[scenario.name][wrapper_name] = aggregate_seed_stats(seed_stats)

    out = {
        "config": {
            "n_seeds": N_SEEDS,
            "n_turns": N_TURNS,
            "window": WINDOW,
            "wrappers": WRAPPERS,
            "scenario_labels": [
                {
                    "name": item.name,
                    "propagation_label": item.propagation_label,
                    "rationale": item.rationale,
                }
                for item in SCENARIO_LABELS
            ],
            "feedback_mode": "factored",
            "no_cherry_picking": True,
            "no_fine_tuning": True,
            "arms_fixed_before_full_run": True,
            "local_reference": "always_local_targeted",
            "global_reference": "always_global_update",
            "candidate": "local_then_global_after_multi_channel_correction",
            "multi_channel_rule": (
                "same-turn reask+correction or both signal types within last 3 turns -> 3-turn global window"
            ),
        },
        "results": results,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 118)
    print("PROPAGATION-LABELED BENCHMARK COMPLETE")
    print(f"saved: {OUT_PATH}")
    print("=" * 118)
    for scenario_label in SCENARIO_LABELS:
        row = results[scenario_label.name]
        print(f"scenario={scenario_label.name} label={scenario_label.propagation_label}")
        for wrapper_name in WRAPPERS:
            x = row[wrapper_name]
            print(
                f"  {wrapper_name:<44} tw={x['transition_window_reward']['mean']:+.3f} "
                f"signal_global={x['signal_global_rate']['mean']:.3f} "
                f"false_global={x['false_global_rate']['mean']:.3f} "
                f"missed_global={x['missed_global_rate']['mean']:.3f}"
            )


if __name__ == "__main__":
    main()
