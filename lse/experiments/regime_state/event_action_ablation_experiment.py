"""
Event-action ablation for the silence-state line.

Question:
  Which specific bounded silence action helps, if any?

Arms:
  - baseline_factored
  - always_budget
  - memory_guard_only
  - undefined_probe_only
  - correction_targeted_only
  - transition_recover_only

No cherry-picking:
  - fixed users
  - fixed seeds
  - fixed turns
  - fixed shift scenario
  - no threshold tuning after seeing results
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from organism_wrapper import DECISION_SIZES, N_DECISIONS, OrganismWrapper, make_user_types  # noqa: E402

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from budget_isolation_experiment import (  # noqa: E402
    BudgetOnlyWrapper,
    aggregate_seed_stats,
    mean_metric,
    summarize_shift,
)
from silence_state_experiment import SignalScaffoldWrapper  # noqa: E402


OUT_PATH = Path(
    os.getenv(
        "EVENT_ACTION_ABLATION_OUT",
        str(Path(__file__).resolve().parent / "event_action_ablation_results.json"),
    )
)
N_SEEDS = int(os.getenv("EVENT_ACTION_ABLATION_SEEDS", "40"))
N_TURNS = int(os.getenv("EVENT_ACTION_ABLATION_TURNS", "500"))
WINDOW = int(os.getenv("EVENT_ACTION_ABLATION_WINDOW", "50"))
USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
WRAPPERS = [
    "baseline_factored",
    "always_budget",
    "memory_guard_only",
    "undefined_probe_only",
    "correction_targeted_only",
    "transition_recover_only",
]


class EventActionScaffold(SignalScaffoldWrapper):
    """
    Shared scaffold for single-action ablations.

    It preserves the same Q-table learning task as prior experiments, but lets
    subclasses choose one bounded action instead of a generic budget spend.
    """

    def __init__(self, feedback_mode: str = "factored", conditioning: bool = False):
        super().__init__(feedback_mode=feedback_mode, conditioning=conditioning)
        self.action_cooldown = 0
        self.memory_guard_cooldown = 0
        self.transition_history: List[float] = []
        self.last_event_flags: Dict[str, bool] = {}
        self.last_structural_event = False
        self.last_event_action = "none"
        self.last_action_alpha_scales = np.ones(N_DECISIONS, dtype=np.float64)
        self._action_was_active = False

    def _pre_update_action_scales(self, signals: Dict[str, float]) -> np.ndarray:
        return np.ones(N_DECISIONS, dtype=np.float64)

    def _event_risk(self, flags: Dict[str, bool], **_: float) -> float:
        return 0.0

    def _apply_event_action(
        self,
        flags: Dict[str, bool],
        risk: float,
        disagreement: float,
        low_conf_ratio: float,
        cp_proxy: float,
        transitioned: bool,
    ) -> None:
        self.last_priority = risk
        self.last_durability = 0.72 * self.last_durability + 0.28 * risk
        self.last_budget_level = 0.0
        self.last_budget_spent = 0.0
        self.last_mode = "steady"
        self.last_event_action = "none"
        self.last_intervened = self._action_was_active

    def _flags(
        self,
        transitioned: bool,
        stability: float,
        visits: int,
        disagreement: float,
        cp_proxy: float,
        low_conf_ratio: float,
    ) -> Dict[str, bool]:
        self.transition_history.append(1.0 if transitioned else 0.0)
        if len(self.transition_history) > 12:
            self.transition_history = self.transition_history[-12:]
        churn_rate = float(np.mean(self.transition_history)) if self.transition_history else 0.0

        return {
            "transition": bool(transitioned),
            "correction": bool(cp_proxy > 0.30),
            "undefined_policy": bool(low_conf_ratio >= 0.50 or disagreement > 0.93),
            "low_groundedness": bool(
                (visits < 3 or stability < 0.55)
                and (transitioned or cp_proxy > 0.18 or low_conf_ratio >= 0.50)
            ),
            "oscillation": bool(churn_rate >= 0.45 and len(self.transition_history) >= 6),
            "conflict": bool(cp_proxy > 0.22 and disagreement > 0.86),
        }

    def _alpha_scale(self) -> float:
        return 1.0

    def _epsilon_multiplier(self) -> float:
        return 1.0

    def update(self, decisions, per_decision_reward, bundled_reward, signals):
        state = self._feedback_to_state(self.prev_feedback)
        self.turn += 1

        signal_dict = signals if isinstance(signals, dict) else {}
        self._action_was_active = self.action_cooldown > 0 or self.memory_guard_cooldown > 0
        global_alpha_scale = self._alpha_scale()
        action_scales = self._pre_update_action_scales(signal_dict)
        self.last_alpha_scale = global_alpha_scale
        self.last_action_alpha_scales = action_scales

        update_mag = np.zeros(N_DECISIONS, dtype=np.float64)
        for i in range(N_DECISIONS):
            a = decisions[i]
            if self.feedback_mode == "factored":
                r = float(per_decision_reward[i])
            elif self.feedback_mode == "bundled":
                r = float(bundled_reward)
            else:
                r = float(bundled_reward)

            local_scale = float(np.clip(global_alpha_scale * action_scales[i], 0.05, 1.60))
            if self.conditioning and i > 0:
                upstream_a = decisions[i - 1]
                self.visits[i][state, upstream_a, a] += 1
                n = self.visits[i][state, upstream_a, a]
                alpha = (self.lr / (1 + self.lr_decay * n)) * local_scale
                old_q = float(self.Q[i][state, upstream_a, a])
                delta = alpha * (r - old_q)
                self.Q[i][state, upstream_a, a] = old_q + delta
                update_mag[i] = abs(delta)
            else:
                self.visits[i][state, a] += 1
                n = self.visits[i][state, a]
                alpha = (self.lr / (1 + self.lr_decay * n)) * local_scale
                old_q = float(self.Q[i][state, a])
                delta = alpha * (r - old_q)
                self.Q[i][state, a] = old_q + delta
                update_mag[i] = abs(delta)

        if self.action_cooldown > 0:
            self.action_cooldown -= 1
        if self.memory_guard_cooldown > 0:
            self.memory_guard_cooldown -= 1

        offdiag_flow = self._offdiag_mean(self.last_regret_vec, update_mag)
        self.last_offdiag_flow = offdiag_flow
        self.last_update_mag_mean = float(np.mean(update_mag))

        picked_q = []
        if self.last_policy_report and "per_decision" in self.last_policy_report:
            picked_q = [float(d.get("picked_q", 0.0)) for d in self.last_policy_report["per_decision"]]
        if len(picked_q) == N_DECISIONS:
            regret_vec = self._compute_regret_vec(per_decision_reward, picked_q)
        else:
            regret_vec = np.full(N_DECISIONS, abs(float(bundled_reward)), dtype=np.float64)
        self.last_regret_vec = regret_vec
        residue_mean = float(np.mean(regret_vec))

        graph_info = self.graph.update(decisions, bundled_reward)
        self.last_graph_info = graph_info

        low_conf_ratio = 0.0
        disagreement = 0.0
        if self.last_policy_report:
            low_conf_ratio = float(self.last_policy_report.get("low_conf_count", 0.0)) / float(N_DECISIONS)
            disagreement = float(self.last_policy_report.get("disagreement", 0.0))
        cp_proxy = self._cp_proxy(signal_dict)
        transitioned = bool(graph_info.get("transitioned", False))
        stability = float(graph_info.get("stability", 0.0))
        visits = int(graph_info.get("visits", 0))
        flags = self._flags(
            transitioned=transitioned,
            stability=stability,
            visits=visits,
            disagreement=disagreement,
            cp_proxy=cp_proxy,
            low_conf_ratio=low_conf_ratio,
        )
        risk = self._event_risk(
            flags,
            residue_mean=residue_mean,
            offdiag_flow=offdiag_flow,
            disagreement=disagreement,
            cp_proxy=cp_proxy,
            low_conf_ratio=low_conf_ratio,
        )
        self.last_event_flags = flags
        self.last_structural_event = any(flags.values())
        self.last_persistence = 0.75 * self.last_persistence + 0.25 * risk
        self._apply_event_action(
            flags=flags,
            risk=risk,
            disagreement=disagreement,
            low_conf_ratio=low_conf_ratio,
            cp_proxy=cp_proxy,
            transitioned=transitioned,
        )

        self.last_residue = residue_mean
        self.last_disagreement = disagreement
        self.last_cp_proxy = cp_proxy
        self.last_low_conf_ratio = low_conf_ratio
        self.last_risk = risk
        self.prev_feedback = bundled_reward

        return {
            **graph_info,
            "policy": self.last_policy_report,
            "offdiag_flow": float(self.last_offdiag_flow),
            "alpha_scale": float(self.last_alpha_scale),
            "update_mag_mean": float(self.last_update_mag_mean),
            "residue_mean": float(self.last_residue),
            "disagreement": float(self.last_disagreement),
            "cp_proxy": float(self.last_cp_proxy),
            "low_conf_ratio": float(self.last_low_conf_ratio),
            "risk_score": float(self.last_risk),
            "persistence": float(self.last_persistence),
            "route_guard": self.last_route_guard,
            "intervened": bool(self.last_intervened),
            "budget_level": float(self.last_budget_level),
            "budget_spent": float(self.last_budget_spent),
            "mode": self.last_mode,
            "priority": float(self.last_priority),
            "durability": float(self.last_durability),
            "structural_event": bool(self.last_structural_event),
            "event_action": self.last_event_action,
            "memory_alpha_scale": float(self.last_action_alpha_scales[5]),
            "target_alpha_mean": float(np.mean(self.last_action_alpha_scales)),
        }


class MemoryGuardOnlyWrapper(EventActionScaffold):
    """Low groundedness/churn only weakens the memory-update dimension."""

    def _pre_update_action_scales(self, signals: Dict[str, float]) -> np.ndarray:
        scales = np.ones(N_DECISIONS, dtype=np.float64)
        if self.memory_guard_cooldown > 0:
            scales[5] = 0.25
        return scales

    def _event_risk(self, flags: Dict[str, bool], **_: float) -> float:
        if flags["low_groundedness"] or flags["oscillation"]:
            return 0.70 if flags["oscillation"] else 0.55
        return 0.0

    def _apply_event_action(self, flags: Dict[str, bool], risk: float, **_: float) -> None:
        active = flags["low_groundedness"] or flags["oscillation"]
        if active:
            self.memory_guard_cooldown = max(self.memory_guard_cooldown, 6)
        self.last_priority = risk
        self.last_durability = 0.72 * self.last_durability + 0.28 * risk
        self.last_budget_level = float(self.memory_guard_cooldown) / 6.0
        self.last_budget_spent = 0.16 if active else 0.0
        self.last_mode = "memory_guard" if active or self.memory_guard_cooldown > 0 else "steady"
        self.last_event_action = self.last_mode
        self.last_intervened = active or self._action_was_active


class UndefinedProbeOnlyWrapper(EventActionScaffold):
    """Undefined/low-confidence policy gets one bounded probe/search window."""

    def _epsilon_multiplier(self) -> float:
        return 1.16 if self.action_cooldown > 0 else 1.0

    def _event_risk(self, flags: Dict[str, bool], **_: float) -> float:
        return 0.62 if flags["undefined_policy"] else 0.0

    def _apply_event_action(self, flags: Dict[str, bool], risk: float, **_: float) -> None:
        active = flags["undefined_policy"]
        if active:
            self.action_cooldown = max(self.action_cooldown, 3)
        self.last_priority = risk
        self.last_durability = 0.72 * self.last_durability + 0.28 * risk
        self.last_budget_level = float(self.action_cooldown) / 3.0
        self.last_budget_spent = 0.18 if active else 0.0
        self.last_mode = "undefined_probe" if active or self.action_cooldown > 0 else "steady"
        self.last_event_action = self.last_mode
        self.last_intervened = active or self._action_was_active


class CorrectionTargetedOnlyWrapper(EventActionScaffold):
    """Correction/reask strengthens only the implicated decision table."""

    def _pre_update_action_scales(self, signals: Dict[str, float]) -> np.ndarray:
        scales = np.ones(N_DECISIONS, dtype=np.float64)
        if float(signals.get("reask", 0.0)) > 0.5:
            scales[0] = 1.35
        if float(signals.get("correction", 0.0)) > 0.5:
            scales[4] = 1.35
        return scales

    def _event_risk(self, flags: Dict[str, bool], **_: float) -> float:
        return 0.58 if flags["correction"] or flags["conflict"] else 0.0

    def _apply_event_action(self, flags: Dict[str, bool], risk: float, **_: float) -> None:
        active = flags["correction"] or flags["conflict"]
        self.last_priority = risk
        self.last_durability = 0.72 * self.last_durability + 0.28 * risk
        self.last_budget_level = 0.0
        self.last_budget_spent = 0.12 if active else 0.0
        self.last_mode = "correction_targeted" if active else "steady"
        self.last_event_action = self.last_mode
        self.last_intervened = active


class TransitionRecoverOnlyWrapper(EventActionScaffold):
    """Actual transition or oscillation gets bounded recovery/search."""

    def _alpha_scale(self) -> float:
        return 0.98 if self.action_cooldown > 0 else 1.0

    def _epsilon_multiplier(self) -> float:
        return 1.18 if self.action_cooldown > 0 else 1.0

    def _event_risk(self, flags: Dict[str, bool], **_: float) -> float:
        if flags["transition"] or flags["oscillation"]:
            return 0.70 if flags["oscillation"] else 0.60
        return 0.0

    def _apply_event_action(self, flags: Dict[str, bool], risk: float, **_: float) -> None:
        active = flags["transition"] or flags["oscillation"]
        if active:
            self.action_cooldown = max(self.action_cooldown, 6)
        self.last_priority = risk
        self.last_durability = 0.72 * self.last_durability + 0.28 * risk
        self.last_budget_level = float(self.action_cooldown) / 6.0
        self.last_budget_spent = 0.24 if active else 0.0
        self.last_mode = "transition_recover" if active or self.action_cooldown > 0 else "steady"
        self.last_event_action = self.last_mode
        self.last_intervened = active or self._action_was_active


def cp_proxy(signals: Dict[str, float]) -> float:
    return SignalScaffoldWrapper._cp_proxy(signals)


def structural_event_from_info(info: dict, signals: Dict[str, float]) -> bool:
    policy = info.get("policy") or {}
    low_conf_ratio = float(info.get("low_conf_ratio", policy.get("low_conf_count", 0.0) / N_DECISIONS))
    disagreement = float(info.get("disagreement", policy.get("disagreement", 0.0)))
    cp = float(info.get("cp_proxy", cp_proxy(signals)))
    transitioned = bool(info.get("transitioned", False))
    stability = float(info.get("stability", 0.0))
    visits = int(info.get("visits", 0))
    low_groundedness = (visits < 3 or stability < 0.55) and (
        transitioned or cp > 0.18 or low_conf_ratio >= 0.50
    )
    return bool(
        transitioned
        or cp > 0.30
        or low_conf_ratio >= 0.50
        or disagreement > 0.93
        or low_groundedness
        or (cp > 0.22 and disagreement > 0.86)
    )


def run_session(wrapper, user, n_turns: int, seed: int) -> List[dict]:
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
        policy = info.get("policy") or getattr(wrapper, "last_policy_report", {}) or {}
        low_conf_ratio = float(info.get("low_conf_ratio", policy.get("low_conf_count", 0.0) / N_DECISIONS))
        disagreement = float(info.get("disagreement", policy.get("disagreement", 0.0)))
        cp = float(info.get("cp_proxy", cp_proxy(signal_dict)))
        structural_event = bool(info.get("structural_event", structural_event_from_info(info, signal_dict)))
        metrics.append(
            {
                "turn": t,
                "bundled_reward": float(bundled),
                "regime_stability": float(info["stability"]),
                "regime_visits": int(info.get("visits", 0)),
                "transitioned": bool(info["transitioned"]),
                "structural_event": structural_event,
                "alpha_scale": float(info.get("alpha_scale", 1.0)),
                "residue_mean": float(info.get("residue_mean", 0.0)),
                "risk_score": float(info.get("risk_score", 0.0)),
                "persistence": float(info.get("persistence", 0.0)),
                "budget_level": float(info.get("budget_level", 0.0)),
                "budget_spent": float(info.get("budget_spent", 0.0)),
                "intervened": bool(info.get("intervened", False)),
                "route_guard": info.get("route_guard", "L1"),
                "priority": float(info.get("priority", 0.0)),
                "durability": float(info.get("durability", 0.0)),
                "cp_proxy": cp,
                "low_conf_ratio": low_conf_ratio,
                "disagreement": disagreement,
                "memory_alpha_scale": float(info.get("memory_alpha_scale", 1.0)),
                "target_alpha_mean": float(info.get("target_alpha_mean", 1.0)),
                "event_action": info.get("event_action", "none"),
            }
        )
    return metrics


def summarize_session(metrics: List[dict], window: int) -> dict:
    n = len(metrics)
    stable_turns = [m for m in metrics if not m["structural_event"]]
    event_turns = [m for m in metrics if m["structural_event"]]

    def rate(rows: List[dict]) -> float:
        if not rows:
            return 0.0
        return float(np.mean([1.0 if m["intervened"] else 0.0 for m in rows]))

    return {
        "early_reward": mean_metric(metrics, "bundled_reward", 0, window),
        "late_reward": mean_metric(metrics, "bundled_reward", max(0, n - window), n),
        "improvement": mean_metric(metrics, "bundled_reward", max(0, n - window), n)
        - mean_metric(metrics, "bundled_reward", 0, window),
        "late_transitions": int(sum(1 for m in metrics[max(0, n - window) : n] if m["transitioned"])),
        "late_stability": mean_metric(metrics, "regime_stability", max(0, n - window), n),
        "alpha_scale_mean": mean_metric(metrics, "alpha_scale", 0, n),
        "risk_mean": mean_metric(metrics, "risk_score", 0, n),
        "budget_mean": mean_metric(metrics, "budget_level", 0, n),
        "budget_spent_mean": mean_metric(metrics, "budget_spent", 0, n),
        "priority_mean": mean_metric(metrics, "priority", 0, n),
        "durability_mean": mean_metric(metrics, "durability", 0, n),
        "intervention_rate": rate(metrics),
        "stable_intervention_rate": rate(stable_turns),
        "event_intervention_rate": rate(event_turns),
        "stable_turn_count": len(stable_turns),
        "event_turn_count": len(event_turns),
        "memory_alpha_mean": mean_metric(metrics, "memory_alpha_scale", 0, n),
        "target_alpha_mean": mean_metric(metrics, "target_alpha_mean", 0, n),
        "l3_rate": float(np.mean([1.0 if m["route_guard"] == "L3" else 0.0 for m in metrics])),
    }


def main() -> None:
    rng = np.random.RandomState(42)
    users = make_user_types(rng)
    factories = {
        "baseline_factored": lambda: OrganismWrapper(feedback_mode="factored", conditioning=False),
        "always_budget": lambda: BudgetOnlyWrapper(feedback_mode="factored", conditioning=False),
        "memory_guard_only": lambda: MemoryGuardOnlyWrapper(feedback_mode="factored", conditioning=False),
        "undefined_probe_only": lambda: UndefinedProbeOnlyWrapper(feedback_mode="factored", conditioning=False),
        "correction_targeted_only": lambda: CorrectionTargetedOnlyWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "transition_recover_only": lambda: TransitionRecoverOnlyWrapper(
            feedback_mode="factored", conditioning=False
        ),
    }

    results: Dict[str, Dict[str, dict]] = {}
    for user_name in USERS:
        user = users[user_name]
        results[user_name] = {}
        for wrapper_name in WRAPPERS:
            stats = []
            for seed in range(N_SEEDS):
                metrics = run_session(factories[wrapper_name](), user, N_TURNS, seed)
                stats.append(summarize_session(metrics, WINDOW))
            results[user_name][wrapper_name] = aggregate_seed_stats(stats)

    shift = {}
    shifter = users["shifter"]
    for wrapper_name in WRAPPERS:
        seed_stats = []
        for seed in range(N_SEEDS):
            w = factories[wrapper_name]()
            shifter.rng = np.random.RandomState(seed + 2000)
            shifter.preferences = {0: [1], 1: [1], 2: [1], 3: [0], 4: [3], 5: [2]}
            m1 = run_session(w, shifter, N_TURNS // 2, seed)
            shifter.preferences = {0: [0, 3], 1: [3], 2: [0, 3], 3: [0], 4: [1], 5: [1, 3]}
            m2 = run_session(w, shifter, N_TURNS // 2, seed + 5000)
            seed_stats.append(summarize_shift(m1 + m2, N_TURNS, WINDOW))
        shift[wrapper_name] = aggregate_seed_stats(seed_stats)

    out = {
        "config": {
            "n_seeds": N_SEEDS,
            "n_turns": N_TURNS,
            "window": WINDOW,
            "users": USERS,
            "wrappers": WRAPPERS,
            "decision_sizes": DECISION_SIZES,
            "feedback_mode": "factored",
            "no_cherry_picking": True,
            "no_fine_tuning": True,
            "arms_fixed_before_full_run": True,
            "event_action_arms": {
                "memory_guard_only": "low groundedness/churn weakens memory decision update only",
                "undefined_probe_only": "undefined/low-confidence policy gets one bounded probe window",
                "correction_targeted_only": "correction/reask strengthens only implicated decision dimension",
                "transition_recover_only": "actual transition/oscillation gets bounded recovery search",
            },
        },
        "results": results,
        "shift_results": shift,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 112)
    print("EVENT-ACTION ABLATION COMPLETE")
    print(f"saved: {OUT_PATH}")
    print("=" * 112)
    for u in USERS:
        r = out["results"][u]
        print(
            f"{u:<16} base={r['baseline_factored']['late_reward']['mean']:+.3f} "
            f"always={r['always_budget']['late_reward']['mean']:+.3f} "
            f"mem={r['memory_guard_only']['late_reward']['mean']:+.3f} "
            f"undef={r['undefined_probe_only']['late_reward']['mean']:+.3f} "
            f"corr={r['correction_targeted_only']['late_reward']['mean']:+.3f} "
            f"trans={r['transition_recover_only']['late_reward']['mean']:+.3f}"
        )
    print("-" * 112)
    for w in WRAPPERS:
        x = out["shift_results"][w]
        print(
            f"shift {w:<26} phase2_early={x['phase2_early']['mean']:+.3f} "
            f"trans_window={x['transition_window_reward']['mean']:+.3f} "
            f"late_recovery={x['late_recovery']['mean']:+.3f} "
            f"transition_int={x['transition_intervention_rate']['mean']:.3f}"
        )


if __name__ == "__main__":
    main()
