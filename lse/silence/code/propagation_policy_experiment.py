"""
Propagation-policy stress test for the silence-state line.

Question:
  When should correction pressure propagate from local targeted update to
  global update?

Arms:
  - baseline_factored
  - always_local_targeted
  - always_global_update
  - local_then_global_after_persistent_correction
  - local_then_global_after_multi_channel_correction

No cherry-picking:
  - fixed arms
  - fixed escalation rules
  - fixed stress scenarios
  - fixed seeds
  - fixed turns
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Dict, List, Set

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
    CorrectionSignalScaffold,
    GlobalCorrectionUpdateWrapper,
    ReaskPlusCorrectionTargetedWrapper,
    SCENARIOS,
    make_user,
)


OUT_PATH = Path(
    os.getenv(
        "PROPAGATION_POLICY_OUT",
        str(Path(__file__).resolve().parent / "propagation_policy_results.json"),
    )
)
N_SEEDS = int(os.getenv("PROPAGATION_POLICY_SEEDS", "40"))
N_TURNS = int(os.getenv("PROPAGATION_POLICY_TURNS", "500"))
WINDOW = int(os.getenv("PROPAGATION_POLICY_WINDOW", "50"))
WRAPPERS = [
    "baseline_factored",
    "always_local_targeted",
    "always_global_update",
    "local_then_global_after_persistent_correction",
    "local_then_global_after_multi_channel_correction",
]


class PropagationPolicyScaffold(CorrectionSignalScaffold):
    """
    Start with local targeted updates.

    Subclasses define when correction pressure has earned permission to
    propagate into a global update window.
    """

    target_scale = 1.35
    global_scale = 1.35
    global_window = 3

    def __init__(self, feedback_mode: str = "factored", conditioning: bool = False):
        super().__init__(feedback_mode=feedback_mode, conditioning=conditioning)
        self.signal_streak = 0
        self.recent_signal_types: List[Set[str]] = []
        self.last_global_mode = False
        self.last_local_mode = False
        self.last_recent_union: Set[str] = set()

    def _capture_signals(self, signals: Dict[str, float]) -> None:
        super()._capture_signals(signals)
        current_types: Set[str] = set()
        if self._reask_signal:
            current_types.add("reask")
        if self._correction_signal:
            current_types.add("correction")

        if current_types:
            self.signal_streak += 1
        else:
            self.signal_streak = 0

        self.recent_signal_types.append(current_types)
        if len(self.recent_signal_types) > 3:
            self.recent_signal_types = self.recent_signal_types[-3:]

        union: Set[str] = set()
        for s in self.recent_signal_types:
            union.update(s)
        self.last_recent_union = union

    def _should_escalate_current(self) -> bool:
        return False

    def _pre_update_action_scales(self, signals: Dict[str, float]) -> np.ndarray:
        self._capture_signals(signals)
        any_signal = self._reask_signal or self._correction_signal

        global_now = self.action_cooldown > 0
        if not global_now and any_signal and self._should_escalate_current():
            self.action_cooldown = max(self.action_cooldown, self.global_window)
            global_now = True

        self.last_global_mode = bool(global_now and any_signal)
        self.last_local_mode = bool(any_signal and not global_now)

        if not any_signal:
            return np.ones(N_DECISIONS, dtype=np.float64)

        if global_now:
            return np.full(N_DECISIONS, self.global_scale, dtype=np.float64)

        scales = np.ones(N_DECISIONS, dtype=np.float64)
        if self._reask_signal:
            scales[0] = self.target_scale
        if self._correction_signal:
            scales[4] = self.target_scale
        return scales

    def _event_risk(self, flags: Dict[str, bool], **_: float) -> float:
        if self.last_global_mode:
            return 0.72
        return super()._event_risk(flags, **_)

    def _apply_event_action(self, flags: Dict[str, bool], risk: float, **_: float) -> None:
        active = self._reask_signal or self._correction_signal
        if self.last_global_mode:
            self._record_action(active=active, mode="global_update", risk=risk, spent=0.18)
        elif self.last_local_mode:
            self._record_action(active=active, mode="local_targeted", risk=risk, spent=0.12)
        else:
            self._record_action(active=False, mode="steady", risk=risk, spent=0.0)

    def update(self, decisions, per_decision_reward, bundled_reward, signals):
        out = super().update(decisions, per_decision_reward, bundled_reward, signals)
        out["global_mode"] = bool(self.last_global_mode)
        out["local_mode"] = bool(self.last_local_mode)
        out["signal_streak"] = int(self.signal_streak)
        out["recent_signal_union"] = sorted(self.last_recent_union)
        return out


class PersistentEscalationWrapper(PropagationPolicyScaffold):
    """
    Escalate after persistent correction pressure.

    Fixed rule:
      any correction signal on 2 consecutive turns -> global update window
    """

    def _should_escalate_current(self) -> bool:
        return self.signal_streak >= 2


class MultiChannelEscalationWrapper(PropagationPolicyScaffold):
    """
    Escalate after multi-channel correction pressure.

    Fixed rule:
      - reask and correction on the same turn, or
      - both signal types observed within the last 3 turns
    """

    def _should_escalate_current(self) -> bool:
        if self._reask_signal and self._correction_signal:
            return True
        return "reask" in self.last_recent_union and "correction" in self.last_recent_union


def run_policy_session(wrapper, user, n_turns: int, seed: int) -> List[dict]:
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
                "target_alpha_mean": float(info.get("target_alpha_mean", 1.0)),
                "cp_proxy": float(info.get("cp_proxy", 0.0)),
                "low_conf_ratio": float(info.get("low_conf_ratio", 0.0)),
                "event_action": event_action,
            }
        )
    return metrics


def summarize_policy_stress(metrics: List[dict], n_turns: int, window: int) -> dict:
    shift_summary = summarize_shift(metrics, n_turns, window)
    split = n_turns // 2
    transition_slice = metrics[split : min(n_turns, split + 2 * window)]

    def mean_bool(rows: List[dict], key: str) -> float:
        if not rows:
            return 0.0
        return float(np.mean([1.0 if m.get(key, False) else 0.0 for m in rows]))

    def mean_float(rows: List[dict], key: str) -> float:
        if not rows:
            return 0.0
        return float(np.mean([float(m.get(key, 0.0)) for m in rows]))

    shift_summary.update(
        {
            "transition_global_rate": mean_bool(transition_slice, "global_mode"),
            "transition_local_rate": mean_bool(transition_slice, "local_mode"),
            "transition_target_alpha_mean": mean_float(transition_slice, "target_alpha_mean"),
        }
    )
    return shift_summary


def main() -> None:
    factories = {
        "baseline_factored": lambda: OrganismWrapper(feedback_mode="factored", conditioning=False),
        "always_local_targeted": lambda: ReaskPlusCorrectionTargetedWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "always_global_update": lambda: GlobalCorrectionUpdateWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "local_then_global_after_persistent_correction": lambda: PersistentEscalationWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "local_then_global_after_multi_channel_correction": lambda: MultiChannelEscalationWrapper(
            feedback_mode="factored", conditioning=False
        ),
    }

    results: Dict[str, Dict[str, dict]] = {}
    for scenario in SCENARIOS:
        results[scenario.name] = {}
        for wrapper_name in WRAPPERS:
            seed_stats = []
            for seed in range(N_SEEDS):
                wrapper = factories[wrapper_name]()
                user = make_user(scenario, seed)
                m1 = run_policy_session(wrapper, user, N_TURNS // 2, seed)
                user.preferences = {k: list(v) for k, v in scenario.phase2_preferences.items()}
                m2 = run_policy_session(wrapper, user, N_TURNS // 2, seed + 5000)
                seed_stats.append(summarize_policy_stress(m1 + m2, N_TURNS, WINDOW))
            results[scenario.name][wrapper_name] = aggregate_seed_stats(seed_stats)

    out = {
        "config": {
            "n_seeds": N_SEEDS,
            "n_turns": N_TURNS,
            "window": WINDOW,
            "wrappers": WRAPPERS,
            "scenarios": [
                {
                    "name": s.name,
                    "expected_signal": s.expected_signal,
                    "tolerance": s.tolerance,
                    "noise": s.noise,
                    "phase1_preferences": s.phase1_preferences,
                    "phase2_preferences": s.phase2_preferences,
                }
                for s in SCENARIOS
            ],
            "feedback_mode": "factored",
            "no_cherry_picking": True,
            "no_fine_tuning": True,
            "arms_fixed_before_full_run": True,
            "persistent_rule": "2 consecutive turns with any correction/reask signal -> 3-turn global window",
            "multi_channel_rule": (
                "same-turn reask+correction or both signal types within last 3 turns -> 3-turn global window"
            ),
            "target_scale": 1.35,
            "global_scale": 1.35,
            "global_window": 3,
        },
        "results": results,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 118)
    print("PROPAGATION-POLICY EXPERIMENT COMPLETE")
    print(f"saved: {OUT_PATH}")
    print("=" * 118)
    for scenario in SCENARIOS:
        print(f"scenario={scenario.name} expected={scenario.expected_signal}")
        row = results[scenario.name]
        for w in WRAPPERS:
            x = row[w]
            print(
                f"  {w:<44} phase2_early={x['phase2_early']['mean']:+.3f} "
                f"tw={x['transition_window_reward']['mean']:+.3f} "
                f"late_recovery={x['late_recovery']['mean']:+.3f} "
                f"global_rate={x['transition_global_rate']['mean']:.3f}"
            )


if __name__ == "__main__":
    main()
