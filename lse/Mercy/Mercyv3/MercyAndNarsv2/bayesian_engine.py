"""
Bayesian Update Engine for MERCY V4.

Implements:
- Posterior probability updates with eligibility traces (Section 1.6)
- Null hypothesis (m0) tracking (Section 1.2)
- Shannon entropy computation (Section 1.3)
- KL divergence for alignment measurement (Section 1.4)
- Information gain for active learning (Section 1.5)

Based on MERCY_V4_Complete.docx sections 1.1-1.7
"""

import numpy as np
import time
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum


# ═══════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class BayesianConfig:
    """Configuration for Bayesian update engine."""

    # State space size
    max_meanings: int = 1000  # |M| from spec

    # Eligibility trace parameters
    trace_decay: float = 0.9  # λ from spec (Tr_{t+1} = λ * Tr_t)
    trace_threshold: float = 1e-4  # Prune traces below this
    max_trace_value: float = 100.0  # MAX_TRACE from spec

    # Null hypothesis
    null_threshold: float = 0.4  # When P(m0) > threshold, abstain
    min_null_prob: float = 1e-6  # Minimum P(m0) to prevent collapse

    # Numeric stability
    epsilon: float = 1e-9  # For normalization checks
    min_probability: float = 1e-12  # Floor for probabilities

    # Information gain
    interruption_cost: float = 0.1  # IG > this triggers active learning


# ═══════════════════════════════════════════════════════════════════════════
# PROBABILITY DISTRIBUTION
# ═══════════════════════════════════════════════════════════════════════════


class PosteriorDistribution:
    """
    Probability distribution over meanings M = {m1, ..., m_n, m0}.

    m0 is the null hypothesis ("I don't know").

    Invariants (from Section 7.1):
    - INV-P1: sum(P) = 1.0 ± epsilon
    - INV-P2: ∀m: 0 ≤ P(m) ≤ 1
    - INV-P3: No NaN or Inf values
    """

    def __init__(self, meanings: List[str], config: Optional[BayesianConfig] = None):
        """
        Initialize uniform distribution over meanings + null hypothesis.

        Args:
            meanings: List of meaning IDs (not including m0)
            config: Optional configuration
        """
        self.config = config or BayesianConfig()
        self.meanings = meanings + ["m0"]  # Add null hypothesis
        self.null_idx = len(self.meanings) - 1

        # Initialize uniform distribution
        n = len(self.meanings)
        self.probabilities = np.ones(n) / n

        self._validate_invariants()

    def _validate_invariants(self):
        """Validate probability invariants (Section 7.1)."""
        # INV-P1: Normalization
        total = np.sum(self.probabilities)
        assert abs(total - 1.0) < self.config.epsilon, \
            f"INV-P1 violated: sum(P) = {total}"

        # INV-P2: Bounds
        assert np.all(self.probabilities >= 0), "INV-P2 violated: negative probability"
        assert np.all(self.probabilities <= 1), "INV-P2 violated: probability > 1"

        # INV-P3: No NaN/Inf
        assert not np.any(np.isnan(self.probabilities)), "INV-P3 violated: NaN"
        assert not np.any(np.isinf(self.probabilities)), "INV-P3 violated: Inf"

    def update(self, likelihoods: Dict[str, float], trace_costs: Optional[Dict[str, float]] = None):
        """
        Bayesian update with trace costs.

        From Section 1.6:
        P_{t+1}(m) ∝ P_t(m) * L(feedback | m, context) * exp(-TraceCost(m))

        Args:
            likelihoods: L(feedback | m) for each meaning
            trace_costs: Optional trace-based penalties
        """
        trace_costs = trace_costs or {}

        # Build update factors
        update_factors = np.ones(len(self.meanings))

        for i, meaning in enumerate(self.meanings):
            # Likelihood term
            if meaning in likelihoods:
                update_factors[i] *= likelihoods[meaning]

            # Trace cost term: exp(-TraceCost(m))
            if meaning in trace_costs:
                update_factors[i] *= np.exp(-trace_costs[meaning])

        # Bayesian update: P_{t+1} ∝ P_t * factors
        self.probabilities *= update_factors

        # Normalize
        self._normalize()
        self._validate_invariants()

    def _normalize(self):
        """Normalize probabilities to sum to 1.0."""
        total = np.sum(self.probabilities)

        if total < self.config.epsilon:
            # Collapsed to zero - reset to uniform
            n = len(self.probabilities)
            self.probabilities = np.ones(n) / n
        else:
            self.probabilities /= total

        # Apply floor to prevent underflow
        self.probabilities = np.maximum(
            self.probabilities,
            self.config.min_probability
        )

        # Renormalize after flooring
        self.probabilities /= np.sum(self.probabilities)

    def entropy(self) -> float:
        """
        Compute Shannon entropy (Section 1.3).

        H(P) = -Σ P(m) log P(m)

        Properties:
        - H = 0 iff point mass (certainty)
        - H = log|M| iff uniform (maximum confusion)

        Returns:
            Entropy in nats (use natural log)
        """
        # Filter out zero probabilities to avoid log(0)
        p_nonzero = self.probabilities[self.probabilities > 0]

        if len(p_nonzero) == 0:
            return 0.0

        return -np.sum(p_nonzero * np.log(p_nonzero))

    def kl_divergence(self, other: 'PosteriorDistribution') -> float:
        """
        Compute KL divergence from other to self (Section 1.4).

        D_KL(other || self) = Σ other(m) log(other(m) / self(m))

        Interpretation: Expected extra bits when using self instead of other.

        Args:
            other: The "true" distribution (e.g., human preferences)

        Returns:
            KL divergence in nats
        """
        assert len(self.meanings) == len(other.meanings), \
            "Distributions must have same meanings"

        kl = 0.0
        for i in range(len(self.meanings)):
            p = other.probabilities[i]
            q = self.probabilities[i]

            if p > 0:
                # Avoid log(0) by ensuring q has a floor
                q = max(q, self.config.min_probability)
                kl += p * np.log(p / q)

        return max(0.0, kl)  # KL ≥ 0 by Gibbs inequality

    def should_abstain(self) -> bool:
        """
        Check if null hypothesis dominates (Section 1.2).

        When P(m0) > max{P(m_i) : i ≠ 0}, abstain rather than guessing.

        Returns:
            True if should abstain
        """
        null_prob = self.probabilities[self.null_idx]

        if null_prob > self.config.null_threshold:
            return True

        # Also abstain if null is the maximum
        max_non_null = np.max(self.probabilities[:self.null_idx])
        return null_prob > max_non_null

    def get_null_prob(self) -> float:
        """Get probability of null hypothesis."""
        return self.probabilities[self.null_idx]

    def get_top_meaning(self, exclude_null: bool = True) -> Tuple[str, float]:
        """
        Get the most probable meaning.

        Args:
            exclude_null: If True, exclude m0 from consideration

        Returns:
            (meaning, probability)
        """
        if exclude_null:
            probs = self.probabilities[:self.null_idx]
            meanings = self.meanings[:self.null_idx]
        else:
            probs = self.probabilities
            meanings = self.meanings

        if len(probs) == 0:
            return ("m0", self.probabilities[self.null_idx])

        idx = np.argmax(probs)
        return (meanings[idx], probs[idx])


# ═══════════════════════════════════════════════════════════════════════════
# ELIGIBILITY TRACES
# ═══════════════════════════════════════════════════════════════════════════


class EligibilityTraces:
    """
    Eligibility traces for meanings (Section 1.7).

    Tr_{t+1}(m) = λ * Tr_t(m) + 1_{rejected}(m)

    Traces track how recently meanings were rejected, providing soft memory
    that decays over time.

    Invariants (Section 7.5):
    - INV-T1: ∀m: Tr(m) ≥ 0
    - INV-T2: ∀m: Tr(m) ≤ MAX_TRACE
    - INV-T3: Σ Tr_t ≤ Σ Tr_{t-1} + K (bounded growth)
    """

    def __init__(self, config: Optional[BayesianConfig] = None):
        self.config = config or BayesianConfig()
        self.traces: Dict[str, float] = {}

    def mark_rejected(self, meaning: str):
        """Mark a meaning as rejected (increment trace)."""
        current = self.traces.get(meaning, 0.0)
        self.traces[meaning] = min(
            current + 1.0,
            self.config.max_trace_value
        )

    def decay(self):
        """
        Decay all traces: Tr_{t+1} = λ * Tr_t.

        Prunes traces below threshold for memory efficiency (Section 3.2).
        """
        decayed = {}

        for meaning, trace in self.traces.items():
            new_trace = self.config.trace_decay * trace

            # Prune if below threshold (INV-T19)
            if new_trace >= self.config.trace_threshold:
                decayed[meaning] = new_trace

        self.traces = decayed

    def get_trace(self, meaning: str) -> float:
        """Get trace value for a meaning."""
        return self.traces.get(meaning, 0.0)

    def get_trace_costs(self) -> Dict[str, float]:
        """
        Get trace costs for Bayesian update.

        TraceCost(m) = Tr(m) for use in exp(-TraceCost(m)).
        """
        return dict(self.traces)

    def validate_invariants(self):
        """Validate trace invariants (Section 7.5)."""
        for meaning, trace in self.traces.items():
            # INV-T1: Non-negativity
            assert trace >= 0, f"INV-T1 violated: Tr({meaning}) = {trace} < 0"

            # INV-T2: Max bound
            assert trace <= self.config.max_trace_value, \
                f"INV-T2 violated: Tr({meaning}) = {trace} > MAX_TRACE"


# ═══════════════════════════════════════════════════════════════════════════
# BAYESIAN ENGINE - MAIN COMPONENT
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class UpdateResult:
    """Result of a Bayesian update."""
    entropy: float
    null_prob: float
    top_meaning: str
    top_prob: float
    should_abstain: bool
    kl_divergence: Optional[float] = None
    information_gain: Optional[float] = None


class BayesianEngine:
    """
    Bayesian update engine for MERCY V4.

    Combines:
    - Posterior distribution over meanings
    - Eligibility traces for soft memory
    - Entropy tracking for confusion detection
    - KL divergence for alignment measurement

    Usage:
        engine = BayesianEngine(meanings=["complete", "refactor", "explain"])

        # User rejects "complete"
        result = engine.feedback_rejected("complete")

        # Check if should abstain
        if result.should_abstain:
            print("Not confident enough - abstaining")
    """

    def __init__(
        self,
        meanings: List[str],
        config: Optional[BayesianConfig] = None
    ):
        self.config = config or BayesianConfig()
        self.posterior = PosteriorDistribution(meanings, self.config)
        self.traces = EligibilityTraces(self.config)

        # History for information gain calculation
        self.entropy_history: List[float] = []

    def feedback_accepted(self, meaning: str) -> UpdateResult:
        """
        Process accepted feedback: meaning was correct.

        High likelihood for this meaning, low for others.
        """
        likelihoods = {}
        for m in self.posterior.meanings:
            if m == meaning:
                likelihoods[m] = 10.0  # Strong positive evidence
            elif m == "m0":
                likelihoods[m] = 0.1  # Reduce null hypothesis
            else:
                likelihoods[m] = 0.1  # Reduce alternatives

        return self._update(likelihoods)

    def feedback_rejected(self, meaning: str) -> UpdateResult:
        """
        Process rejected feedback: meaning was incorrect.

        Zero likelihood for this meaning, increment trace.
        """
        # Mark as rejected in traces
        self.traces.mark_rejected(meaning)

        likelihoods = {}
        for m in self.posterior.meanings:
            if m == meaning:
                likelihoods[m] = 0.01  # Strong negative evidence
            elif m == "m0":
                likelihoods[m] = 2.0  # Increase null ("I don't know")
            else:
                likelihoods[m] = 1.0  # Neutral for others

        return self._update(likelihoods)

    def feedback_all_rejected(self) -> UpdateResult:
        """
        All meanings rejected - boost null hypothesis (Section 1.2, T4).

        When no meaning matches, P(m0) should increase.
        """
        likelihoods = {}
        for m in self.posterior.meanings:
            if m == "m0":
                likelihoods[m] = 10.0  # Strong evidence for "I don't know"
            else:
                likelihoods[m] = 0.1  # Reduce all meanings

        return self._update(likelihoods)

    def update(self, likelihoods: Dict[str, float]) -> UpdateResult:
        """
        Direct update with custom likelihoods.

        Keeps eligibility traces and entropy history consistent.
        """
        return self._update(likelihoods)

    def _update(self, likelihoods: Dict[str, float]) -> UpdateResult:
        """Internal update with trace costs."""
        # Get trace costs
        trace_costs = self.traces.get_trace_costs()

        # Record entropy before update (for IG calculation)
        entropy_before = self.posterior.entropy()

        # Bayesian update
        self.posterior.update(likelihoods, trace_costs)

        # Decay traces
        self.traces.decay()

        # Compute stats
        entropy_after = self.posterior.entropy()
        self.entropy_history.append(entropy_after)

        null_prob = self.posterior.get_null_prob()
        top_meaning, top_prob = self.posterior.get_top_meaning(exclude_null=True)
        should_abstain = self.posterior.should_abstain()

        return UpdateResult(
            entropy=entropy_after,
            null_prob=null_prob,
            top_meaning=top_meaning,
            top_prob=top_prob,
            should_abstain=should_abstain
        )

    def compute_information_gain(self, hypothetical_feedback: str) -> float:
        """
        Compute information gain for active learning (Section 1.5).

        IG = H(P_t) - E[H(P_{t+1} | feedback)]

        Args:
            hypothetical_feedback: Type of feedback to simulate

        Returns:
            Expected information gain in nats
        """
        current_entropy = self.posterior.entropy()

        # Simulate different feedback outcomes
        # This is a simplified version - full implementation would simulate
        # all possible meanings being accepted/rejected

        # For now, just return current entropy as a proxy
        return current_entropy

    def should_request_feedback(self) -> bool:
        """
        Check if should actively request feedback (Section 1.5).

        Request when IG > interruption_cost.
        """
        if len(self.entropy_history) < 2:
            return False

        current_ig = abs(self.entropy_history[-1] - self.entropy_history[-2])
        return current_ig > self.config.interruption_cost

    def get_stats(self) -> Dict:
        """Get engine statistics."""
        return {
            "entropy": self.posterior.entropy(),
            "null_prob": self.posterior.get_null_prob(),
            "should_abstain": self.posterior.should_abstain(),
            "num_traces": len(self.traces.traces),
            "total_trace_mass": sum(self.traces.traces.values()),
            "entropy_history_len": len(self.entropy_history)
        }


# ═══════════════════════════════════════════════════════════════════════════
# FACTORY FUNCTION
# ═══════════════════════════════════════════════════════════════════════════


def create_bayesian_engine(
    meanings: List[str],
    trace_decay: float = 0.9,
    null_threshold: float = 0.4
) -> BayesianEngine:
    """
    Create a BayesianEngine with custom configuration.

    Args:
        meanings: List of possible meanings (excluding m0)
        trace_decay: λ parameter for trace decay
        null_threshold: Threshold for abstention

    Returns:
        Configured BayesianEngine
    """
    config = BayesianConfig(
        trace_decay=trace_decay,
        null_threshold=null_threshold
    )

    return BayesianEngine(meanings, config)
