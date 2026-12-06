"""
MERCY Extensions for NarsLite integration.

Adds episodic-based preference extraction to MERCY without modifying core.
"""

from typing import List, Callable, Optional
import numpy as np

# Support both package imports and direct script execution
try:
    from .confidence_calibrator import ConfidenceCalibrator
    from .data_structures import Preference
    from .mercy_core import MercyAgent, EpisodicMemory, DriftDetector, FourQuadrantFramework
except ImportError:
    from confidence_calibrator import ConfidenceCalibrator
    from data_structures import Preference
    from mercy_core import MercyAgent, EpisodicMemory, DriftDetector, FourQuadrantFramework


class MercyWithPreferences:
    """
    Wrapper around MERCY agent that adds preference extraction.

    Maintains separation: core MERCY is unchanged, extensions are additive.
    """

    def __init__(self, mercy_agent, semantic_mapper: Callable, calibration_method: str = "gap_based"):
        """
        Initialize wrapper.

        Args:
            mercy_agent: Instance of MercyAgent from mercy_core
            semantic_mapper: Function (action, state_vector) -> semantic_label
            calibration_method: "rank_based" or "gap_based"
        """
        self.mercy = mercy_agent
        self.semantic_mapper = semantic_mapper
        self.calibrator = ConfidenceCalibrator(method=calibration_method)

    def get_high_confidence_preferences(self, threshold: float = 0.6) -> List[Preference]:
        """
        Extract preferences from episodic memory with calibrated confidence.

        This is the main method used by MercyConnector.

        Args:
            threshold: Minimum calibrated confidence [0, 1]

        Returns:
            List of Preference objects sorted by confidence (descending)
        """
        # Use calibrator to extract preferences from episodic memory
        preferences = self.calibrator.calibrate_from_episodic(
            episodic_memory=self.mercy.episodic_memory,
            semantic_mapper=self.semantic_mapper,
            threshold=threshold
        )

        return preferences

    def get_all_preferences(self) -> List[Preference]:
        """Get all preferences regardless of confidence threshold."""
        return self.get_high_confidence_preferences(threshold=0.0)

    # ═══════════════════════════════════════════════════════════════════════
    # DELEGATION - Pass through to core MERCY
    # ═══════════════════════════════════════════════════════════════════════

    def update_q_human(self, state_idx: int, action: int, human_reward: float):
        """Delegate to core MERCY."""
        self.mercy.update_q_human(state_idx, action, human_reward)

    def select_action(self, state_idx: int, state_vector: np.ndarray):
        """Delegate to core MERCY."""
        return self.mercy.select_action(state_idx, state_vector)

    def update_q_explore(self, state_idx: int, action: int, reward: float,
                        next_state_idx: int, done: bool):
        """Delegate to core MERCY."""
        self.mercy.update_q_explore(state_idx, action, reward, next_state_idx, done)

    def store_experience(self, state_vector: np.ndarray, action: int,
                        task_reward: float, preference_reward: float, success: bool):
        """Delegate to core MERCY."""
        self.mercy.store_experience(state_vector, action, task_reward,
                                    preference_reward, success)

    def end_episode(self):
        """Delegate to core MERCY."""
        self.mercy.end_episode()

    def get_metrics(self):
        """Delegate to core MERCY."""
        return self.mercy.get_metrics()

    @property
    def Q_human(self):
        """Access Q_human table."""
        return self.mercy.Q_human

    @property
    def Q_explore(self):
        """Access Q_explore table."""
        return self.mercy.Q_explore

    @property
    def episodic_memory(self):
        """Access episodic memory."""
        return self.mercy.episodic_memory

    @property
    def human_feedback_count(self):
        """Access feedback count."""
        return self.mercy.human_feedback_count

    def __repr__(self):
        prefs = self.get_high_confidence_preferences()
        return f"MercyWithPreferences({len(prefs)} preferences, method={self.calibrator.method})"


# ═══════════════════════════════════════════════════════════════════════════
# SEMANTIC MAPPERS - Domain-specific action → label mappings
# ═══════════════════════════════════════════════════════════════════════════

def robot_arm_semantic_mapper(action: int, state_vector: Optional[np.ndarray] = None) -> str:
    """
    Semantic mapper for robot arm demo.

    Action encoding:
    - 0: smooth motion
    - 1: fast motion
    """
    if action == 0:
        return "smooth_motion"
    elif action == 1:
        return "fast_motion"
    else:
        return f"action_{action}"


def code_assistant_semantic_mapper(action: int, state_vector: Optional[np.ndarray] = None) -> str:
    """
    Semantic mapper for code assistant (placeholder).

    Would map actions to coding patterns like:
    - async/sync
    - verbose/concise
    - functional/oop
    etc.
    """
    # This would be domain-specific based on action encoding
    action_map = {
        0: "async",
        1: "sync",
        2: "functional",
        3: "oop",
        4: "verbose",
        5: "concise",
    }

    return action_map.get(action, f"action_{action}")


# ═══════════════════════════════════════════════════════════════════════════
# HELPER: Create integrated MERCY instance
# ═══════════════════════════════════════════════════════════════════════════

def create_mercy_with_preferences(
    n_states: int,
    n_actions: int,
    semantic_mapper: Callable,
    calibration_method: str = "gap_based",
    **mercy_kwargs
) -> MercyWithPreferences:
    """
    Factory function to create integrated MERCY instance.

    Args:
        n_states: Number of discrete states
        n_actions: Number of actions
        semantic_mapper: Function (action, state_vector) -> semantic_label
        calibration_method: "rank_based" or "gap_based"
        **mercy_kwargs: Additional kwargs for MercyAgent

    Returns:
        MercyWithPreferences instance ready for NarsLite integration
    """
    # MercyAgent is now bundled in this package (mercy_core.py)
    # Create core MERCY agent
    mercy_agent = MercyAgent(
        n_states=n_states,
        n_actions=n_actions,
        **mercy_kwargs
    )

    # Wrap with preference extraction
    return MercyWithPreferences(
        mercy_agent=mercy_agent,
        semantic_mapper=semantic_mapper,
        calibration_method=calibration_method
    )
