"""
CoherenceGate: controls whether this turn should strongly update learning.

This module is content-agnostic. It only checks whether observed feedback
signals are coherent enough to learn from.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

import numpy as np


@dataclass
class GateDecision:
    gate_value: float
    reason: str
    flags: List[str] = field(default_factory=list)
    signal_coherence: float = 1.0
    temporal_coherence: float = 1.0
    confidence_hold: float = 1.0
    novelty_persistence: float = 0.0


class CoherenceGate:
    """
    Conservative learning gate with explicit cold-start handling.

    Key behavior:
      - Burn-in disables novelty persistence penalties for early turns.
      - EMA smoothing on novelty reduces one-turn spikes.
      - Novelty cannot dominate structural detectors; it scales them.
    """

    def __init__(
        self,
        history_window: int = 20,
        novelty_window: int = 10,
        signal_contradiction_threshold: float = 0.6,
        temporal_volatility_threshold: float = 0.5,
        temporal_mode: str = "switch_penalty",
        temporal_switch_scale: float = 1.6,
        novelty_persistence_threshold: float = 0.7,
        confidence_hold_margin: float = 0.4,
        min_gate: float = 0.05,
        burn_in_turns: int = 25,
        novelty_ema_alpha: float = 0.30,
        novelty_max_gate_reduction: float = 0.40,
    ):
        self.history_window = history_window
        self.novelty_window = novelty_window
        self.signal_contradiction_threshold = signal_contradiction_threshold
        self.temporal_volatility_threshold = temporal_volatility_threshold
        self.temporal_mode = str(temporal_mode).strip().lower()
        self.temporal_switch_scale = float(max(0.2, temporal_switch_scale))
        self.novelty_persistence_threshold = novelty_persistence_threshold
        self.confidence_hold_margin = confidence_hold_margin
        self.min_gate = min_gate

        self.burn_in_turns = max(0, int(burn_in_turns))
        self.novelty_ema_alpha = float(np.clip(novelty_ema_alpha, 0.05, 0.8))
        self.novelty_max_gate_reduction = float(np.clip(novelty_max_gate_reduction, 0.0, 0.9))

        self.reward_history: List[float] = []
        self.signal_history: List[Dict[str, float]] = []
        self.novelty_history: List[float] = []
        self.gate_history: List[float] = []
        self._smoothed_novelty: float = 0.0

    def evaluate(
        self,
        behavioral_signals: Dict[str, float],
        bundled_reward: float,
        margins: List[float],
        novelty: float = 0.0,
        cp_user: float = 0.0,
        cr: float = 0.5,
        cs: float = 0.5,
    ) -> GateDecision:
        flags: List[str] = []

        signal_coherence = self._check_signal_coherence(behavioral_signals)
        if signal_coherence < self.signal_contradiction_threshold:
            flags.append("signal_contradiction")

        temporal_coherence = self._check_temporal_coherence(float(bundled_reward))
        if temporal_coherence < self.temporal_volatility_threshold:
            flags.append("temporal_volatility")

        confidence_hold = self._check_confidence_hold(margins, float(cp_user), float(cr), float(cs))
        if confidence_hold < 0.5:
            flags.append("confidence_hold")

        # EMA smoothing to avoid one-turn novelty spikes.
        novelty = float(np.clip(novelty, 0.0, 1.0))
        self._smoothed_novelty = (1.0 - self.novelty_ema_alpha) * self._smoothed_novelty + self.novelty_ema_alpha * novelty

        novelty_persistence = self._check_novelty_persistence(self._smoothed_novelty)
        if novelty_persistence > self.novelty_persistence_threshold:
            flags.append("novelty_persistent")

        # Structural detectors define baseline trust.
        structural_gate = float(np.clip(min(signal_coherence, temporal_coherence, confidence_hold), self.min_gate, 1.0))
        # Novelty only scales structural gate; it cannot dominate it.
        novelty_factor = float(np.clip(1.0 - self.novelty_max_gate_reduction * novelty_persistence, 1.0 - self.novelty_max_gate_reduction, 1.0))
        gate = float(np.clip(structural_gate * novelty_factor, self.min_gate, 1.0))

        if not flags:
            reason = "coherent - learn normally"
        else:
            reason = "reduced: " + ", ".join(flags)

        decision = GateDecision(
            gate_value=gate,
            reason=reason,
            flags=flags,
            signal_coherence=signal_coherence,
            temporal_coherence=temporal_coherence,
            confidence_hold=confidence_hold,
            novelty_persistence=novelty_persistence,
        )

        self.reward_history.append(float(bundled_reward))
        self.signal_history.append(dict(behavioral_signals))
        self.novelty_history.append(float(self._smoothed_novelty))
        self.gate_history.append(gate)

        self.reward_history = self.reward_history[-self.history_window:]
        self.signal_history = self.signal_history[-self.history_window:]
        self.novelty_history = self.novelty_history[-self.novelty_window:]
        self.gate_history = self.gate_history[-self.history_window:]
        return decision

    def _check_signal_coherence(self, signals: Dict[str, float]) -> float:
        engagement = float(signals.get("engagement", 0.5))
        reask = float(signals.get("reask", 0.0))
        correction = float(signals.get("correction", 0.0))
        abandonment = float(signals.get("abandonment", 0.0))

        contradictions = 0.0
        checks = 0

        if abandonment > 0.5 and engagement > 0.7:
            contradictions += 1.0
        checks += 1

        if reask > 0.5 and engagement > 0.8:
            contradictions += 0.3
        checks += 1

        neg_count = sum(
            1
            for key in ("reask", "correction", "abandonment", "reformulation", "explicit_regen", "repetition")
            if float(signals.get(key, 0.0)) > 0.5
        )
        if neg_count >= 3:
            contradictions += 0.5
        checks += 1

        return float(np.clip(1.0 - (contradictions / max(checks, 1)), 0.0, 1.0))

    def _check_temporal_coherence(self, current_reward: float) -> float:
        if self.temporal_mode == "switch_penalty":
            if not self.reward_history:
                return 1.0
            prev = float(self.reward_history[-1])
            delta = abs(float(current_reward) - prev)
            return float(np.clip(1.0 - (delta / self.temporal_switch_scale), 0.0, 1.0))

        # Legacy sign-flip mode.
        if len(self.reward_history) < 5:
            return 1.0

        recent = np.array(self.reward_history[-10:] + [current_reward], dtype=np.float64)
        sign_flips = np.sum(np.abs(np.diff(np.sign(recent))) > 1)
        flip_rate = sign_flips / max(len(recent) - 1, 1)
        if flip_rate <= 0.4:
            return 1.0
        volatility = (flip_rate - 0.4) / 0.6
        return float(np.clip(1.0 - volatility, 0.0, 1.0))

    def _check_confidence_hold(self, margins: List[float], cp_user: float, cr: float, cs: float) -> float:
        if not margins:
            return 1.0
        avg_margin = float(np.mean(margins))
        if avg_margin > self.confidence_hold_margin and cs > 0.6 and cp_user > 0.3 and cr > 0.6:
            hold_strength = min(avg_margin, cr, cs) * cp_user
            return float(np.clip(1.0 - hold_strength, 0.1, 1.0))
        return 1.0

    def _check_novelty_persistence(self, current_novelty: float) -> float:
        # Burn-in: high novelty is expected before the system has enough context.
        if len(self.reward_history) < self.burn_in_turns:
            return 0.0

        history = self.novelty_history + [float(current_novelty)]
        if len(history) < 5:
            return 0.0

        recent = np.array(history[-self.novelty_window:], dtype=np.float64)
        mean_nov = float(np.mean(recent))
        mid = len(recent) // 2
        if mid > 0:
            early_mean = float(np.mean(recent[:mid]))
            late_mean = float(np.mean(recent[mid:]))
            not_decreasing = late_mean >= (early_mean - 0.05)
        else:
            not_decreasing = True

        if mean_nov > 0.6 and not_decreasing:
            return float(np.clip((mean_nov - 0.6) / 0.4, 0.0, 1.0))
        return 0.0

    def get_stats(self) -> dict:
        if not self.gate_history:
            return {"turns": 0, "avg_gate": 1.0, "gated_turns": 0}
        gates = np.array(self.gate_history, dtype=np.float64)
        return {
            "turns": int(len(gates)),
            "avg_gate": float(np.mean(gates)),
            "min_gate": float(np.min(gates)),
            "gated_turns": int(np.sum(gates < 0.5)),
            "frozen_turns": int(np.sum(gates < 0.1)),
            "normal_turns": int(np.sum(gates > 0.9)),
            "burn_in_turns": int(self.burn_in_turns),
            "smoothed_novelty": float(self._smoothed_novelty),
        }
