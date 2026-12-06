"""
Residue metrics for Claire-Mercy integration.

Residue captures the residue of suppressed counterfactuals relative to
the candidate space and Mercy's selection.
"""

from dataclasses import dataclass
from typing import List, Optional


@dataclass
class ResidueConfig:
    """Weights and settings for residue computation."""
    alpha_cr: float = 1.0
    beta_gap: float = 0.7
    gamma_nov: float = 0.3
    delta_risk: float = 0.4
    eps: float = 1e-9


@dataclass
class ResidueResult:
    """Per-turn residue metrics."""
    regret: float
    suppressed_best: int
    rejected_mass: float
    utility_var: float
    utility_entropy: float


class ResidueAccumulator:
    """EMA accumulator for residue metrics."""

    def __init__(self, decay: float = 0.9):
        self.decay = decay
        self.regret_ema = 0.0
        self.rejected_mass_ema = 0.0

    def update(self, residue: ResidueResult) -> None:
        self.regret_ema = self.decay * self.regret_ema + (1 - self.decay) * residue.regret
        self.rejected_mass_ema = (
            self.decay * self.rejected_mass_ema + (1 - self.decay) * residue.rejected_mass
        )


def compute_candidate_utility(signal_bundle, config: ResidueConfig) -> float:
    """Compute a simple utility from Claire signal bundle."""
    cr = getattr(signal_bundle, "cr", 0.5)
    gap = getattr(signal_bundle, "gap_log", 0.0) or 0.0
    nov = getattr(signal_bundle, "nov", 0.5)

    # Penalize overconfidence and excessive novelty as generic risk.
    risk = max(0.0, gap)
    return (
        config.alpha_cr * cr
        - config.beta_gap * risk
        - config.gamma_nov * nov
        - config.delta_risk * risk
    )


def compute_residue(
    utilities: List[float],
    selected_idx: int,
    gates: Optional[List[float]] = None,
    edit_cost: float = 0.0,
    config: Optional[ResidueConfig] = None,
) -> ResidueResult:
    """Compute residue metrics from utilities and selection."""
    if config is None:
        config = ResidueConfig()

    n = len(utilities)
    if n == 0:
        return ResidueResult(0.0, 0, 0.0, 0.0, 0.0)

    if gates is None:
        gates = [1.0] * n

    # Normalize gated weights
    weights = [max(0.0, g) for g in gates]
    total = sum(weights) + config.eps
    probs = [w / total for w in weights]

    # Regret
    u_max = max(utilities)
    u_sel = utilities[selected_idx]
    regret = max(0.0, u_max - u_sel) + edit_cost

    # Suppressed best indicator
    suppressed_best = 1 if selected_idx != utilities.index(u_max) else 0

    # Rejected mass
    rejected_mass = 1.0 - probs[selected_idx]

    # Utility variance and entropy
    mean_u = sum(u * p for u, p in zip(utilities, probs))
    utility_var = sum(p * (u - mean_u) ** 2 for u, p in zip(utilities, probs))
    utility_entropy = -sum(p * (0.0 if p <= 0.0 else _safe_log(p)) for p in probs)

    return ResidueResult(
        regret=regret,
        suppressed_best=suppressed_best,
        rejected_mass=rejected_mass,
        utility_var=utility_var,
        utility_entropy=utility_entropy,
    )


def _safe_log(x: float) -> float:
    if x <= 0.0:
        return 0.0
    # Local import avoids numpy dependency in core.
    import math

    return math.log(x)


# Backwards compatibility aliases (deprecated)
TraceConfig = ResidueConfig
TraceResult = ResidueResult
TraceAccumulator = ResidueAccumulator
compute_trace = compute_residue
