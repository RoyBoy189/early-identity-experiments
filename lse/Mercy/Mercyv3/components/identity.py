"""
Identity-Centered Architecture Components

This module implements the Identity class and related components for Mercy V4.
Identity places the agent's self-model at the center of learning.

Key Insight: Identity is not an output of learning—it's the lens through which learning happens.
"""

import numpy as np
from dataclasses import dataclass, field
from typing import Dict, Optional


@dataclass
class Identity:
    """
    Agent's self-model consisting of behavior patterns, preferences, and capabilities.

    Components:
        π_self: Self-model of action distribution
                "P(I take action a | context)"
                Used to detect behavioral drift

        θ: Preference weights (Bayesian belief over human values)
           "What I value" (e.g., safety, helpfulness, efficiency)
           Used to derive intrinsic reward weights

        capabilities: Task success model
                      "P(success | task)"
                      Used for conservative planning

    Usage:
        identity = Identity(
            pi_self=np.ones(5) / 5,  # Uniform over 5 actions
            theta=np.array([0.5, 0.5, 0.5]),  # Balanced preferences
            capabilities={}
        )

        # Get intrinsic weights derived from θ
        weights = identity.intrinsic_weights
        # -> [w_coherence, w_info_gain, w_novelty]
    """

    pi_self: np.ndarray  # Action distribution (n_actions,) or goal-conditioned
    theta: np.ndarray    # Preference weights (n_features,)
    capabilities: Dict[str, float] = field(default_factory=dict)

    @property
    def intrinsic_weights(self) -> np.ndarray:
        """
        Derive intrinsic reward weights from θ using softmax.

        This connects human preferences (θ) to intrinsic motivation:
        - High safety preference → high coherence weight
        - High helpfulness preference → high info_gain weight
        - High efficiency preference → high novelty weight

        Returns:
            Array of [w_coherence, w_info_gain, w_novelty]

        Example:
            θ = [1.0, 0.5, 0.2]  # Safety-focused
            weights = [0.47, 0.29, 0.24]  # High coherence, low novelty

            θ = [0.2, 0.5, 1.0]  # Curiosity-focused
            weights = [0.19, 0.26, 0.55]  # High novelty, low coherence
        """
        # Softmax with numerical stability
        exp_theta = np.exp(self.theta - np.max(self.theta))
        weights = exp_theta / (exp_theta.sum() + 1e-10)
        return weights

    @property
    def coherence_weight(self) -> float:
        """Weight for coherence reward (derived from safety preference)."""
        return self.intrinsic_weights[0]

    @property
    def info_gain_weight(self) -> float:
        """Weight for information gain reward (derived from helpfulness preference)."""
        return self.intrinsic_weights[1]

    @property
    def novelty_weight(self) -> float:
        """Weight for novelty reward (derived from efficiency preference)."""
        return self.intrinsic_weights[2]

    def update_theta(self, gradient: np.ndarray, learning_rate: float = 0.1):
        """
        Update preference weights from feedback.

        Args:
            gradient: Direction to update θ
            learning_rate: Step size for update
        """
        self.theta += learning_rate * gradient

    def update_pi_self(self, action: int, amount: float = 0.1):
        """
        Update self-model to prefer given action more.

        Used when human says "you should do more X".

        Args:
            action: Action to increase probability for
            amount: How much to shift probability mass
        """
        # Shift probability mass toward target action
        self.pi_self *= (1 - amount)
        self.pi_self[action] += amount
        # Renormalize to valid distribution
        self.pi_self /= (self.pi_self.sum() + 1e-10)

    def update_capability(self, task: str, success: bool, learning_rate: float = 0.1):
        """
        Bayesian update of capability belief.

        Args:
            task: Task identifier
            success: Whether task succeeded
            learning_rate: Update rate
        """
        current = self.capabilities.get(task, 0.5)  # Start at 50% confidence
        if success:
            # Increase belief in capability
            updated = current + learning_rate * (1.0 - current)
        else:
            # Decrease belief in capability
            updated = current - learning_rate * current
        self.capabilities[task] = updated

    def get_capability(self, task: str) -> float:
        """
        Get belief in capability for task.

        Args:
            task: Task identifier

        Returns:
            Probability of success (0.5 if unknown)
        """
        return self.capabilities.get(task, 0.5)

    def to_dict(self) -> Dict:
        """Serialize identity for diagnostics/logging."""
        return {
            'pi_self': self.pi_self.tolist(),
            'theta': self.theta.tolist(),
            'intrinsic_weights': self.intrinsic_weights.tolist(),
            'capabilities': self.capabilities,
            'coherence_weight': float(self.coherence_weight),
            'info_gain_weight': float(self.info_gain_weight),
            'novelty_weight': float(self.novelty_weight)
        }


class BehaviorTracker:
    """
    Tracks actual behavior to compare against self-model (π_self).

    Used to compute identity mismatch: ||π_actual - π_self||
    """

    def __init__(self, n_actions: int, window_size: int = 50):
        """
        Initialize behavior tracker.

        Args:
            n_actions: Number of possible actions
            window_size: How many recent actions to track
        """
        self.n_actions = n_actions
        self.window_size = window_size
        self.history = []

    def record(self, action: int):
        """Record an action."""
        self.history.append(action)
        if len(self.history) > self.window_size:
            self.history.pop(0)

    def get_distribution(self) -> np.ndarray:
        """
        Get empirical action distribution from recent history.

        Returns:
            Normalized action counts (sums to 1)
        """
        if len(self.history) < 10:
            # Not enough data, return uniform
            return np.ones(self.n_actions) / self.n_actions

        counts = np.bincount(self.history, minlength=self.n_actions)
        return counts / (counts.sum() + 1e-10)

    def compute_identity_mismatch(self, pi_self: np.ndarray) -> float:
        """
        Compute mismatch between actual behavior and self-model.

        Args:
            pi_self: Self-model action distribution

        Returns:
            L2 distance between π_actual and π_self
        """
        pi_actual = self.get_distribution()
        return float(np.linalg.norm(pi_actual - pi_self))

    def clear(self):
        """Clear behavior history."""
        self.history.clear()
