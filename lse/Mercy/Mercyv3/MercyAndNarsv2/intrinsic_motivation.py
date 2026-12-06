"""
Intrinsic Motivation - Entropy-Aware Reward Shaping.

Synchronizes the Bayesian brain (entropy tracking) with RL brain (Q-learning)
by penalizing actions taken under high uncertainty.

Based on Logic Proposal Strategy 4: Dual-Brain Synchronization.
"""

from typing import Optional
from dataclasses import dataclass

from bayesian_engine import BayesianEngine


@dataclass
class RewardComponents:
    """Breakdown of reward calculation."""
    external_reward: float  # User feedback (+1/-1)
    entropy_penalty: float  # Penalty for acting under uncertainty
    total_reward: float     # Final reward for learning


class IntrinsicMotivation:
    """
    Adds intrinsic motivation to prevent acting blindly under uncertainty.

    Formula (from Logic Proposal):
        Reward = External_Feedback - (Alpha * Bayesian_Entropy)

    Effect:
    - High entropy + action → negative reward (even if user doesn't complain)
    - Forces system to favor clarification when confused
    - Synchronizes Bayesian uncertainty with RL policy
    """

    def __init__(
        self,
        bayesian_engine: BayesianEngine,
        alpha: float = 0.5,
        entropy_threshold: float = 0.7
    ):
        """
        Args:
            bayesian_engine: Bayesian engine for entropy tracking
            alpha: Penalty weight (0.0 = no penalty, 1.0 = full penalty)
            entropy_threshold: Entropy above this gets penalized
        """
        self.bayesian_engine = bayesian_engine
        self.alpha = alpha
        self.entropy_threshold = entropy_threshold

    def compute_reward(
        self,
        external_feedback: float,
        custom_entropy: Optional[float] = None
    ) -> RewardComponents:
        """
        Compute intrinsically motivated reward.

        Args:
            external_feedback: User feedback (+1.0 = good, -1.0 = bad, 0.0 = neutral)
            custom_entropy: Override entropy (for testing)

        Returns:
            RewardComponents with breakdown
        """
        # Get current entropy from Bayesian engine
        if custom_entropy is not None:
            entropy = custom_entropy
        else:
            entropy = self.bayesian_engine.posterior.entropy()

        # Compute normalized entropy (0.0-1.0)
        # Assuming max entropy = log2(n_meanings)
        import numpy as np
        n_meanings = len(self.bayesian_engine.meanings)
        max_entropy = np.log2(n_meanings) if n_meanings > 1 else 1.0
        normalized_entropy = entropy / max_entropy if max_entropy > 0 else 0.0

        # Compute entropy penalty (only if above threshold)
        if normalized_entropy > self.entropy_threshold:
            entropy_penalty = self.alpha * (normalized_entropy - self.entropy_threshold)
        else:
            entropy_penalty = 0.0

        # Total reward
        total_reward = external_feedback - entropy_penalty

        return RewardComponents(
            external_reward=external_feedback,
            entropy_penalty=entropy_penalty,
            total_reward=total_reward
        )

    def should_ask_for_clarification(
        self,
        action_q_value: float,
        clarification_q_value: float,
        entropy: Optional[float] = None
    ) -> bool:
        """
        Check if system should ask for clarification instead of acting.

        Logic:
        - If entropy is high, clarification gets bonus
        - If Q(action) - entropy_penalty < Q(clarify), ask

        Args:
            action_q_value: Q-value for proposed action
            clarification_q_value: Q-value for asking user
            entropy: Custom entropy (optional)

        Returns:
            True if should ask for clarification
        """
        if entropy is None:
            entropy = self.bayesian_engine.posterior.entropy()

        # Normalize entropy
        import numpy as np
        n_meanings = len(self.bayesian_engine.meanings)
        max_entropy = np.log2(n_meanings) if n_meanings > 1 else 1.0
        normalized_entropy = entropy / max_entropy if max_entropy > 0 else 0.0

        # Penalized action value
        entropy_penalty = self.alpha * normalized_entropy
        penalized_action_value = action_q_value - entropy_penalty

        # Ask if clarification is better than penalized action
        return penalized_action_value < clarification_q_value

    def get_current_entropy(self) -> float:
        """Get current normalized entropy (0.0-1.0)."""
        entropy = self.bayesian_engine.posterior.entropy()

        import numpy as np
        n_meanings = len(self.bayesian_engine.meanings)
        max_entropy = np.log2(n_meanings) if n_meanings > 1 else 1.0

        return entropy / max_entropy if max_entropy > 0 else 0.0

    def is_confused(self) -> bool:
        """Check if system is currently confused (high entropy)."""
        return self.get_current_entropy() > self.entropy_threshold

    def get_stats(self) -> dict:
        """Get intrinsic motivation statistics."""
        current_entropy = self.get_current_entropy()
        is_confused = current_entropy > self.entropy_threshold

        return {
            "current_entropy": current_entropy,
            "entropy_threshold": self.entropy_threshold,
            "is_confused": is_confused,
            "alpha": self.alpha,
            "penalty_active": is_confused
        }


class DualBrainCoordinator:
    """
    Coordinates Bayesian (uncertainty) and RL (action) brains.

    Ensures the system doesn't act confidently when confused.
    """

    def __init__(
        self,
        bayesian_engine: BayesianEngine,
        alpha: float = 0.5
    ):
        """
        Args:
            bayesian_engine: Bayesian engine for uncertainty tracking
            alpha: Intrinsic motivation weight
        """
        self.intrinsic_motivation = IntrinsicMotivation(
            bayesian_engine=bayesian_engine,
            alpha=alpha
        )

    def evaluate_action(
        self,
        external_feedback: float,
        action_type: str = "code"
    ) -> RewardComponents:
        """
        Evaluate an action with entropy-aware reward.

        Args:
            external_feedback: User feedback
            action_type: Type of action ("code", "clarify", "explore")

        Returns:
            RewardComponents with intrinsic motivation
        """
        # Clarification actions get bonus under confusion
        if action_type == "clarify" and self.intrinsic_motivation.is_confused():
            # Reward asking when confused
            bonus = self.intrinsic_motivation.alpha * 0.5
            external_feedback += bonus

        return self.intrinsic_motivation.compute_reward(external_feedback)

    def recommend_route(
        self,
        code_q_value: float,
        clarify_q_value: float,
        explore_q_value: float
    ) -> str:
        """
        Recommend route considering entropy.

        Args:
            code_q_value: Q-value for coding action
            clarify_q_value: Q-value for asking user
            explore_q_value: Q-value for exploration

        Returns:
            Recommended route ("code", "clarify", "explore")
        """
        # Apply entropy penalty to non-clarification actions
        entropy = self.intrinsic_motivation.get_current_entropy()
        entropy_penalty = self.intrinsic_motivation.alpha * entropy

        penalized_code = code_q_value - entropy_penalty
        penalized_explore = explore_q_value - (entropy_penalty * 0.5)  # Less penalty

        # Clarification doesn't get penalized
        max_q = max(penalized_code, clarify_q_value, penalized_explore)

        if max_q == penalized_code:
            return "code"
        elif max_q == clarify_q_value:
            return "clarify"
        else:
            return "explore"

    def should_escalate_to_human(self, base_decision: str) -> bool:
        """
        Check if high entropy should override decision and escalate to human.

        Args:
            base_decision: Original routing decision

        Returns:
            True if should ask human instead
        """
        # If very confused and trying to code, escalate
        if base_decision == "code" and self.intrinsic_motivation.get_current_entropy() > 0.9:
            return True

        return False


def create_intrinsic_motivation(
    bayesian_engine: BayesianEngine,
    alpha: float = 0.5
) -> IntrinsicMotivation:
    """Factory function for IntrinsicMotivation."""
    return IntrinsicMotivation(
        bayesian_engine=bayesian_engine,
        alpha=alpha
    )


def create_dual_brain_coordinator(
    bayesian_engine: BayesianEngine,
    alpha: float = 0.5
) -> DualBrainCoordinator:
    """Factory function for DualBrainCoordinator."""
    return DualBrainCoordinator(
        bayesian_engine=bayesian_engine,
        alpha=alpha
    )
