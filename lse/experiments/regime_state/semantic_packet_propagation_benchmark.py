"""
Semantic-packet propagation benchmark for the silence-state line.

Question:
  Can a minimal typed contradiction layer improve the local-vs-broad
  propagation boundary over the failing rolling-window rule?

Arms:
  - baseline_factored
  - always_local_targeted
  - always_global_update
  - rolling_window_multi_signal
  - same_turn_multi_signal_only
  - semantic_cluster_promote
  - semantic_pair_persistence

No cherry-picking:
  - fixed arms
  - fixed labels
  - fixed seeds
  - fixed turns
  - fixed promotion rules
  - no post-run tuning
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from organism_wrapper import N_DECISIONS, OrganismWrapper  # noqa: E402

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
from propagation_labeled_benchmark import SCENARIO_LABELS  # noqa: E402
from propagation_policy_experiment import (  # noqa: E402
    MultiChannelEscalationWrapper,
    PropagationPolicyScaffold,
)
from silence_semantics import (  # noqa: E402
    ContradictionPacket,
    contradiction_packets_from_signals,
    distinct_predicate_classes,
    has_distinct_high_authority_pair,
    packet_cluster_signature,
)


OUT_PATH = Path(
    os.getenv(
        "SEMANTIC_PACKET_PROPAGATION_OUT",
        str(Path(__file__).resolve().parent / "semantic_packet_propagation_results.json"),
    )
)
N_SEEDS = int(os.getenv("SEMANTIC_PACKET_PROPAGATION_SEEDS", "40"))
N_TURNS = int(os.getenv("SEMANTIC_PACKET_PROPAGATION_TURNS", "500"))
WINDOW = int(os.getenv("SEMANTIC_PACKET_PROPAGATION_WINDOW", "50"))
WRAPPERS = [
    "baseline_factored",
    "always_local_targeted",
    "always_global_update",
    "rolling_window_multi_signal",
    "same_turn_multi_signal_only",
    "semantic_cluster_promote",
    "semantic_pair_persistence",
]

SCENARIO_BY_NAME = {scenario.name: scenario for scenario in SCENARIOS}


class SemanticPacketScaffold(PropagationPolicyScaffold):
    """
    Typed-packet propagation scaffold.

    Local targeted updates remain the default. Propagation rules inspect typed
    contradiction packets rather than raw unions of signal names.
    """

    signal_memory_window = 4
    cluster_promotion_hits = 2

    def __init__(self, feedback_mode: str = "factored", conditioning: bool = False):
        super().__init__(feedback_mode=feedback_mode, conditioning=conditioning)
        self.current_packets: List[ContradictionPacket] = []
        self.packet_turn_history: List[Tuple[ContradictionPacket, ...]] = []
        self.signal_turn_packet_history: List[Tuple[ContradictionPacket, ...]] = []
        self.current_cluster_signature: Tuple[Tuple[str, str], ...] = tuple()
        self.last_packet_predicates: Tuple[str, ...] = tuple()

    def _capture_signals(self, signals: Dict[str, float]) -> None:
        super()._capture_signals(signals)
        packets = contradiction_packets_from_signals(signals)
        packet_turn = tuple(packets)
        self.current_packets = list(packet_turn)
        self.packet_turn_history.append(packet_turn)
        if len(self.packet_turn_history) > self.signal_memory_window:
            self.packet_turn_history = self.packet_turn_history[-self.signal_memory_window :]

        if packet_turn:
            self.signal_turn_packet_history.append(packet_turn)
            if len(self.signal_turn_packet_history) > self.signal_memory_window:
                self.signal_turn_packet_history = self.signal_turn_packet_history[-self.signal_memory_window :]

        self.current_cluster_signature = packet_cluster_signature(packet_turn)
        self.last_packet_predicates = distinct_predicate_classes(packet_turn)

    def _current_pair_active(self) -> bool:
        return has_distinct_high_authority_pair(self.current_packets)

    def _signal_turns(self) -> Iterable[Tuple[ContradictionPacket, ...]]:
        return self.signal_turn_packet_history

    def _cluster_signature_hits(self) -> int:
        if not self.current_cluster_signature:
            return 0
        return sum(
            1
            for packet_turn in self._signal_turns()
            if packet_cluster_signature(packet_turn) == self.current_cluster_signature
            and has_distinct_high_authority_pair(packet_turn)
        )

    def _predicate_turn_count(self, predicate_class: str) -> int:
        return sum(
            1
            for packet_turn in self._signal_turns()
            if predicate_class in distinct_predicate_classes(packet_turn)
        )

    def update(self, decisions, per_decision_reward, bundled_reward, signals):
        out = super().update(decisions, per_decision_reward, bundled_reward, signals)
        out["packet_count"] = int(len(self.current_packets))
        out["packet_predicates"] = list(self.last_packet_predicates)
        out["current_cluster_signature"] = [list(sig) for sig in self.current_cluster_signature]
        out["cluster_signature_hits"] = int(self._cluster_signature_hits())
        out["packet_pair_active"] = bool(self._current_pair_active())
        if self.last_packet_predicates:
            out["packet_predicate_turn_count_min"] = int(
                min(self._predicate_turn_count(predicate) for predicate in self.last_packet_predicates)
            )
        else:
            out["packet_predicate_turn_count_min"] = 0
        return out


class SameTurnMultiSignalOnlyWrapper(SemanticPacketScaffold):
    """Escalate only on a same-turn distinct-predicate packet pair."""

    def _should_escalate_current(self) -> bool:
        return self._current_pair_active()


class SemanticClusterPromoteWrapper(SemanticPacketScaffold):
    """
    Escalate only after a same-turn packet pair has recurred enough to be
    promoted from a pattern to a broad-shift candidate.
    """

    def _should_escalate_current(self) -> bool:
        return self._current_pair_active() and self._cluster_signature_hits() >= self.cluster_promotion_hits


class SemanticPairPersistenceWrapper(SemanticPacketScaffold):
    """
    Escalate only if the current same-turn packet pair is present and each
    implicated predicate has shown repeated correction pressure recently.
    """

    predicate_turn_min = 2

    def _should_escalate_current(self) -> bool:
        if not self._current_pair_active():
            return False
        return bool(
            self.last_packet_predicates
            and min(self._predicate_turn_count(predicate) for predicate in self.last_packet_predicates)
            >= self.predicate_turn_min
        )


def run_semantic_session(wrapper, user, n_turns: int, seed: int) -> List[dict]:
    rng = np.random.RandomState(seed)
    user.rng = np.random.RandomState(seed + 1000)
    metrics = []
    for t in range(n_turns):
        frac = t / max(1, n_turns - 1)
        eps = 0.4 + (0.05 - 0.4) * frac
        decisions = wrapper.decide(rng, eps)
        per_decision, bundled, signals = user.react(decisions)
        signal_dict = signals if isinstance(signals, dict) else {}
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
                "signal_active": bool(float(signal_dict.get("reask", 0.0)) > 0.5 or float(signal_dict.get("correction", 0.0)) > 0.5),
                "reask_signal": bool(float(signal_dict.get("reask", 0.0)) > 0.5),
                "correction_signal": bool(float(signal_dict.get("correction", 0.0)) > 0.5),
                "multi_signal_turn": bool(
                    float(signal_dict.get("reask", 0.0)) > 0.5 and float(signal_dict.get("correction", 0.0)) > 0.5
                ),
                "packet_pair_active": bool(info.get("packet_pair_active", False)),
                "packet_count": int(info.get("packet_count", 0)),
                "cluster_signature_hits": int(info.get("cluster_signature_hits", 0)),
                "packet_predicate_turn_count_min": int(info.get("packet_predicate_turn_count_min", 0)),
                "event_action": event_action,
            }
        )
    return metrics


def _mean_bool(rows: List[dict], key: str) -> float:
    if not rows:
        return 0.0
    return float(np.mean([1.0 if row.get(key, False) else 0.0 for row in rows]))


def _mean_float(rows: List[dict], key: str) -> float:
    if not rows:
        return 0.0
    return float(np.mean([float(row.get(key, 0.0)) for row in rows]))


def _mean_values(values: List[float], default: float) -> float:
    if not values:
        return default
    return float(np.mean(values))


def summarize_semantic_benchmark(metrics: List[dict], n_turns: int, window: int, label: str) -> dict:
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
    if first_signal_turn >= len(transition_slice) or first_global_turn >= len(transition_slice):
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
            "packet_pair_rate": _mean_bool(signal_rows, "packet_pair_active"),
            "signal_cluster_hits_mean": _mean_float(signal_rows, "cluster_signature_hits"),
            "signal_predicate_turn_count_min": _mean_float(signal_rows, "packet_predicate_turn_count_min"),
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
        "rolling_window_multi_signal": lambda: MultiChannelEscalationWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "same_turn_multi_signal_only": lambda: SameTurnMultiSignalOnlyWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "semantic_cluster_promote": lambda: SemanticClusterPromoteWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "semantic_pair_persistence": lambda: SemanticPairPersistenceWrapper(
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
                m1 = run_semantic_session(wrapper, user, N_TURNS // 2, seed)
                user.preferences = {k: list(v) for k, v in scenario.phase2_preferences.items()}
                m2 = run_semantic_session(wrapper, user, N_TURNS // 2, seed + 5000)
                seed_stats.append(
                    summarize_semantic_benchmark(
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
            "candidate_arms": [
                "same_turn_multi_signal_only",
                "semantic_cluster_promote",
                "semantic_pair_persistence",
            ],
            "reference_arms": {
                "local": "always_local_targeted",
                "global": "always_global_update",
                "failing_reference": "rolling_window_multi_signal",
            },
            "typed_packet_schema": {
                "reask": {
                    "predicate_class": "framing",
                    "belief_action": "refine",
                    "independence_group": "answer_structure",
                },
                "correction": {
                    "predicate_class": "postprocess",
                    "belief_action": "replace",
                    "independence_group": "output_surface",
                },
            },
            "same_turn_rule": "current turn must contain a distinct high-authority packet pair",
            "semantic_cluster_rule": "same-turn packet pair + same packet-cluster observed at least twice in last 4 signal-active turns",
            "semantic_pair_persistence_rule": (
                "same-turn packet pair + each implicated predicate observed in at least 2 of last 4 signal-active turns"
            ),
            "rolling_window_reference_rule": (
                "same-turn reask+correction or both signal types within last 3 turns -> 3-turn global window"
            ),
        },
        "results": results,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 118)
    print("SEMANTIC-PACKET PROPAGATION BENCHMARK COMPLETE")
    print(f"saved: {OUT_PATH}")
    print("=" * 118)
    for scenario_label in SCENARIO_LABELS:
        row = results[scenario_label.name]
        print(f"scenario={scenario_label.name} label={scenario_label.propagation_label}")
        for wrapper_name in WRAPPERS:
            x = row[wrapper_name]
            print(
                f"  {wrapper_name:<32} tw={x['transition_window_reward']['mean']:+.3f} "
                f"signal_global={x['signal_global_rate']['mean']:.3f} "
                f"false_global={x['false_global_rate']['mean']:.3f} "
                f"missed_global={x['missed_global_rate']['mean']:.3f}"
            )


if __name__ == "__main__":
    main()
