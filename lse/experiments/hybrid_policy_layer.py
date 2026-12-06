"""
Hybrid Policy Layer (Claire-style signals + Mercy-style governance)
===================================================================

Purpose
-------
Provide a lightweight policy/governance layer that can sit on top of
Organism-style wrappers without requiring heavy model components.

Implements:
  - Pressure tracking (cp_user-like) from behavioral signals
  - Three-valued uncertainty state (LOW/HIGH/UNDEFINED)
  - Trigger policy for expensive judge calls
  - Route suggestion (L1/L2/L3)
  - Provenance logging per turn
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional

import numpy as np


class UncertaintyState(Enum):
    LOW = "LOW"
    HIGH = "HIGH"
    UNDEFINED = "UNDEFINED"


@dataclass
class GovernanceDecision:
    turn: int
    cp_user: float
    uncertainty: str
    should_trigger_judge: bool
    suggested_route: str
    rationale: str
    diagnostics: Dict[str, float] = field(default_factory=dict)


class HybridPolicyLayer:
    """
    Lightweight governance policy.

    - Claire-inspired: cp_user pressure and trigger-based expensive checks
    - Mercy-inspired: three-valued uncertainty + explicit route suggestion
    """

    def __init__(
        self,
        cp_decay: float = 0.9,
        cp_reask_weight: float = 0.35,
        cp_correction_weight: float = 0.30,
        cp_reformulation_weight: float = 0.20,
        cp_regen_weight: float = 0.25,
        cp_repetition_weight: float = 0.15,
        uncertainty_margin_threshold: float = 0.2,
        volatility_threshold: float = 0.35,
        min_history_for_uncertainty: int = 5,
    ):
        self.cp_decay = cp_decay
        self.cp_reask_weight = cp_reask_weight
        self.cp_correction_weight = cp_correction_weight
        self.cp_reformulation_weight = cp_reformulation_weight
        self.cp_regen_weight = cp_regen_weight
        self.cp_repetition_weight = cp_repetition_weight
        self.uncertainty_margin_threshold = uncertainty_margin_threshold
        self.volatility_threshold = volatility_threshold
        self.min_history_for_uncertainty = min_history_for_uncertainty

        self.cp_user = 0.0
        self.turn = 0
        self.governance_log: List[GovernanceDecision] = []

    def update_pressure(self, behavioral_signals: Dict[str, float]) -> float:
        """Update cp_user from observable user-pressure indicators."""
        pressure = 0.0
        pressure += self.cp_reask_weight * float(behavioral_signals.get("reask", 0.0))
        pressure += self.cp_correction_weight * float(behavioral_signals.get("correction", 0.0))
        pressure += self.cp_reformulation_weight * float(behavioral_signals.get("reformulation", 0.0))
        pressure += self.cp_regen_weight * float(behavioral_signals.get("explicit_regen", 0.0))
        pressure += self.cp_repetition_weight * float(behavioral_signals.get("repetition", 0.0))
        pressure = float(np.clip(pressure, 0.0, 1.0))

        self.cp_user = float(np.clip(self.cp_decay * self.cp_user + pressure, 0.0, 1.0))
        return self.cp_user

    def estimate_uncertainty(
        self,
        margins: List[float],
        recent_rewards: List[float],
    ) -> UncertaintyState:
        """
        Three-valued uncertainty:
          - UNDEFINED: insufficient evidence
          - HIGH: low decision margin or volatile rewards
          - LOW: otherwise
        """
        if not margins or len(recent_rewards) < self.min_history_for_uncertainty:
            return UncertaintyState.UNDEFINED

        avg_margin = float(np.mean(margins))
        reward_slice = np.array(recent_rewards[-min(len(recent_rewards), 10):], dtype=np.float64)
        volatility = float(np.std(reward_slice))

        if avg_margin < self.uncertainty_margin_threshold or volatility > self.volatility_threshold:
            return UncertaintyState.HIGH
        return UncertaintyState.LOW

    @staticmethod
    def should_trigger_judge(
        uncertainty: UncertaintyState,
        cp_user: float,
        recent_rewards: List[float],
    ) -> bool:
        """
        Trigger expensive judge checks only in high-stakes/uncertain turns.
        """
        if uncertainty == UncertaintyState.UNDEFINED:
            return False

        if len(recent_rewards) >= 6:
            recent_a = float(np.mean(recent_rewards[-3:]))
            recent_b = float(np.mean(recent_rewards[-6:-3]))
            reward_sign_change = recent_a * recent_b < 0
        else:
            reward_sign_change = False

        return uncertainty == UncertaintyState.HIGH and (cp_user > 0.3 or reward_sign_change)

    @staticmethod
    def suggest_route(
        uncertainty: UncertaintyState,
        cp_user: float,
        coherence_gate: float,
    ) -> str:
        """
        L1/L2/L3 route suggestion:
          - L3 for low coherence or high pressure under high uncertainty
          - L2 for generic high uncertainty
          - L1 otherwise
        """
        if coherence_gate < 0.3:
            return "L3"
        if uncertainty == UncertaintyState.HIGH and cp_user > 0.4:
            return "L3"
        if uncertainty == UncertaintyState.HIGH:
            return "L2"
        return "L1"

    def decide(
        self,
        behavioral_signals: Dict[str, float],
        margins: List[float],
        recent_rewards: List[float],
        coherence_gate: float,
    ) -> GovernanceDecision:
        self.turn += 1
        cp_user = self.update_pressure(behavioral_signals)
        uncertainty = self.estimate_uncertainty(margins, recent_rewards)
        trigger = self.should_trigger_judge(uncertainty, cp_user, recent_rewards)
        route = self.suggest_route(uncertainty, cp_user, coherence_gate)

        avg_margin = float(np.mean(margins)) if margins else 0.0
        recent_vol = (
            float(np.std(np.array(recent_rewards[-min(len(recent_rewards), 10):], dtype=np.float64)))
            if recent_rewards
            else 0.0
        )
        rationale = (
            f"uncertainty={uncertainty.value}, cp_user={cp_user:.2f}, "
            f"coherence_gate={coherence_gate:.2f}, avg_margin={avg_margin:.2f}, volatility={recent_vol:.2f}"
        )

        decision = GovernanceDecision(
            turn=self.turn,
            cp_user=cp_user,
            uncertainty=uncertainty.value,
            should_trigger_judge=trigger,
            suggested_route=route,
            rationale=rationale,
            diagnostics={
                "avg_margin": avg_margin,
                "reward_volatility": recent_vol,
                "coherence_gate": float(coherence_gate),
            },
        )
        self.governance_log.append(decision)
        return decision

    def get_stats(self) -> Dict[str, float]:
        if not self.governance_log:
            return {
                "turns": 0,
                "cp_user": 0.0,
                "judge_trigger_rate": 0.0,
                "l3_rate": 0.0,
            }
        turns = len(self.governance_log)
        trigger_rate = float(np.mean([1.0 if d.should_trigger_judge else 0.0 for d in self.governance_log]))
        l3_rate = float(np.mean([1.0 if d.suggested_route == "L3" else 0.0 for d in self.governance_log]))
        return {
            "turns": turns,
            "cp_user": float(self.cp_user),
            "judge_trigger_rate": trigger_rate,
            "l3_rate": l3_rate,
        }

