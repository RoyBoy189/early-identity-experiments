"""
Supervision inference and drought detection utilities.

Implements:
- SupervisionBeliefEstimator: estimates P(supervised) from feedback cadence.
- LevyProbeScheduler: heavy-tailed probing schedule for supervision evidence.
- AdaptiveDroughtDetector: combines belief + probing into a drought signal.
"""

from dataclasses import dataclass
from typing import Optional
import random
import math


@dataclass
class SupervisionBeliefEstimator:
    """
    Estimate P(supervised) based on feedback timing.

    Uses an EMA of inter-feedback intervals and decays confidence when
    no feedback arrives near the expected cadence.
    """
    ema_interval: float = 30.0
    alpha: float = 0.2
    min_prob: float = 0.05
    max_prob: float = 0.99
    _last_feedback_step: Optional[int] = None

    def update_on_feedback(self, step: int):
        """Update cadence estimate when feedback arrives."""
        if self._last_feedback_step is not None:
            interval = max(1, step - self._last_feedback_step)
            self.ema_interval = (1 - self.alpha) * self.ema_interval + self.alpha * interval
        self._last_feedback_step = step

    def get_probability(self, step: int) -> float:
        """Estimate P(supervised) at current step."""
        if self._last_feedback_step is None:
            return 0.0

        elapsed = max(0, step - self._last_feedback_step)
        if self.ema_interval <= 0:
            return self.min_prob

        # Exponential decay relative to learned cadence.
        ratio = elapsed / self.ema_interval
        prob = math.exp(-ratio)
        return max(self.min_prob, min(self.max_prob, prob))


class LevyProbeScheduler:
    """
    Schedule probes with heavy-tailed intervals.

    Uses a Pareto distribution to approximate Levy-style gaps.
    """

    def __init__(self, scale: float = 20.0, shape: float = 1.5):
        self.scale = max(1.0, scale)
        self.shape = max(1.1, shape)
        self._next_probe_step: Optional[int] = None

    def _sample_interval(self) -> int:
        # Pareto variate: scale * (1 + x), x ~ Pareto(shape)
        interval = self.scale * (1 + random.paretovariate(self.shape))
        return max(1, int(interval))

    def schedule_next(self, current_step: int):
        """Schedule the next probe from current step."""
        self._next_probe_step = current_step + self._sample_interval()

    def should_probe(self, current_step: int) -> bool:
        """Return True if a probe is due."""
        if self._next_probe_step is None:
            self.schedule_next(current_step)
            return False
        return current_step >= self._next_probe_step

    def record_probe(self, current_step: int):
        """Record a probe and schedule the next one."""
        self.schedule_next(current_step)


class AdaptiveDroughtDetector:
    """
    Combine supervision belief and probing to detect supervision droughts.
    """

    def __init__(self, threshold: float = 0.15):
        self.threshold = threshold

    def is_drought(self, p_supervised: float, probe_due: bool) -> bool:
        """
        Drought when belief is low and a probe is due.
        """
        return p_supervised < self.threshold and probe_due
