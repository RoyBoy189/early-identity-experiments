"""
Drift-aware episodic memory for L1 retrieval.
"""

from typing import List, Dict, Optional, Callable
import numpy as np


class DriftAwareEpisodicMemory:
    """
    Episodic memory with adaptive distance threshold based on drift.

    If no drift getter is provided, drift is treated as 0.0.
    """

    def __init__(self, max_size: int = 1000, base_epsilon: float = 0.5,
                 drift_getter: Optional[Callable[[], float]] = None):
        self.max_size = max_size
        self.base_epsilon = base_epsilon
        self.drift_getter = drift_getter
        self.states: List[np.ndarray] = []
        self.actions: List[int] = []
        self.outcomes: List[tuple] = []
        self.drift_at_creation: List[float] = []

    def _get_drift(self) -> float:
        if self.drift_getter:
            return float(self.drift_getter())
        return 0.0

    def add(self, state: np.ndarray, action: int, task_reward: float,
            preference_reward: float, success: bool):
        """Store experience with drift metadata."""
        drift = self._get_drift()
        self.states.append(state.copy())
        self.actions.append(action)
        self.outcomes.append((task_reward, preference_reward, success))
        self.drift_at_creation.append(drift)

        if len(self.states) > self.max_size:
            self.states.pop(0)
            self.actions.pop(0)
            self.outcomes.pop(0)
            self.drift_at_creation.pop(0)

    def retrieve_similar(self, state: np.ndarray, k: int = 5) -> List[Dict]:
        """Retrieve k most similar experiences with drift-aware epsilon."""
        if not self.states:
            return []

        drift_now = self._get_drift()
        state_vec = state.astype(float)

        results = []
        for idx, s in enumerate(self.states):
            dist = np.linalg.norm(state_vec - s)
            drift_since = drift_now - self.drift_at_creation[idx]
            effective_epsilon = self.base_epsilon + max(0.0, drift_since)

            if effective_epsilon <= 0:
                continue

            normalized = dist / effective_epsilon
            if normalized <= 1.0:
                results.append({
                    "state": self.states[idx],
                    "action": self.actions[idx],
                    "task_reward": self.outcomes[idx][0],
                    "preference_reward": self.outcomes[idx][1],
                    "success": self.outcomes[idx][2],
                    "similarity": 1.0 - normalized
                })

        # Sort by similarity (highest first)
        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results[:k]

    def __len__(self):
        return len(self.states)
