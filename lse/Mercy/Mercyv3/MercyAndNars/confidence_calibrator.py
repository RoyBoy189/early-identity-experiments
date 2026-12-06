"""
ConfidenceCalibrator - Convert Q_human values to normalized belief confidences.

Implements rank-based and gap-based calibration to prevent raw reward scale
from polluting belief confidence values.
"""

import numpy as np
from typing import Dict, List, Tuple, Callable, Optional
from collections import defaultdict

from data_structures import Preference


class ConfidenceCalibrator:
    """
    Convert Q_human values to normalized [0, 1] confidence scores.

    Uses relative ranking and gap detection, NOT absolute values.

    Key insight: Q_human values are in arbitrary reward scale.
    We need to calibrate them to [0, 1] based on:
    - Rank (is this the top preference?)
    - Gap (how much better than alternatives?)
    """

    def __init__(self, method: str = "gap_based"):
        """
        Initialize calibrator.

        Args:
            method: "rank_based" or "gap_based"
                - rank_based: Top gets 0.9, bottom gets 0.1, linear interpolation
                - gap_based: Confidence reflects preference strength gaps
        """
        if method not in ["rank_based", "gap_based"]:
            raise ValueError(f"Unknown method: {method}. Use 'rank_based' or 'gap_based'")

        self.method = method

    def calibrate_from_episodic(
        self,
        episodic_memory,  # EpisodicMemory instance
        semantic_mapper: Callable,
        threshold: float = 0.6
    ) -> List[Preference]:
        """
        Extract preferences from episodic memory with calibrated confidence.

        This is the MAIN method - uses episodic aggregation, not Q-table iteration.

        Args:
            episodic_memory: EpisodicMemory instance from MERCY
            semantic_mapper: Function (action, state_vector) -> semantic_label
            threshold: Minimum confidence to include preference

        Returns:
            List of Preference objects with calibrated confidence
        """
        if len(episodic_memory.outcomes) < 50:
            return []  # Not enough data

        # Aggregate by semantic action label
        action_feedback = defaultdict(lambda: {
            "positive": 0,
            "negative": 0,
            "total_reward": 0.0,
            "count": 0
        })

        # Iterate over parallel lists
        for i in range(len(episodic_memory.outcomes)):
            state_vector = episodic_memory.states[i]
            action = episodic_memory.actions[i]
            task_reward, pref_reward, success = episodic_memory.outcomes[i]

            # Get semantic label for this action
            semantic = semantic_mapper(action, state_vector)

            # Aggregate feedback
            action_feedback[semantic]["total_reward"] += pref_reward
            action_feedback[semantic]["count"] += 1

            if pref_reward > 0:
                action_feedback[semantic]["positive"] += 1
            elif pref_reward < 0:
                action_feedback[semantic]["negative"] += 1

        # Calibrate confidences
        if self.method == "rank_based":
            calibrated = self._rank_based_calibration(action_feedback)
        else:
            calibrated = self._gap_based_calibration(action_feedback)

        # Convert to Preference objects
        preferences = []
        for semantic, conf_data in calibrated.items():
            confidence = conf_data["confidence"]

            if confidence >= threshold:
                stats = action_feedback[semantic]
                preferences.append(Preference(
                    name=semantic,
                    confidence=confidence,
                    evidence=f"+{stats['positive']}/-{stats['negative']} feedback ({stats['count']} total)",
                    context={
                        "total_reward": stats["total_reward"],
                        "positive_count": stats["positive"],
                        "negative_count": stats["negative"],
                        "total_count": stats["count"]
                    }
                ))

        return sorted(preferences, key=lambda p: p.confidence, reverse=True)

    def _rank_based_calibration(self, action_feedback: Dict) -> Dict:
        """
        Rank-based calibration: Top preference gets 0.9, bottom gets 0.1, interpolate.

        Preserves relative ordering, ignores absolute scale.

        Args:
            action_feedback: {semantic_label: {total_reward, positive, negative, count}}

        Returns:
            {semantic_label: {confidence: float, ...}}
        """
        if not action_feedback:
            return {}

        # Sort by total reward
        sorted_items = sorted(
            action_feedback.items(),
            key=lambda x: x[1]["total_reward"]
        )
        n = len(sorted_items)

        calibrated = {}
        for rank, (label, stats) in enumerate(sorted_items):
            # Map rank to [0.1, 0.9] confidence
            confidence = 0.1 + (rank / max(1, n - 1)) * 0.8

            calibrated[label] = {
                "confidence": confidence,
                **stats
            }

        return calibrated

    def _gap_based_calibration(self, action_feedback: Dict) -> Dict:
        """
        Gap-based calibration: Confidence reflects strength of preference gaps.

        Large gap between top and second = high confidence in top.
        Small gap = low confidence (user is indifferent).

        Args:
            action_feedback: {semantic_label: {total_reward, positive, negative, count}}

        Returns:
            {semantic_label: {confidence: float, ...}}
        """
        if not action_feedback:
            return {}

        # Sort by total reward (descending)
        sorted_items = sorted(
            action_feedback.items(),
            key=lambda x: x[1]["total_reward"],
            reverse=True
        )

        rewards = [stats["total_reward"] for _, stats in sorted_items]

        # Normalize to [0, 1] range
        min_reward = min(rewards)
        max_reward = max(rewards)
        reward_range = max_reward - min_reward

        if reward_range == 0:
            # All equal - low confidence in everything
            return {
                label: {"confidence": 0.3, **stats}
                for label, stats in sorted_items
            }

        calibrated = {}
        for idx, (label, stats) in enumerate(sorted_items):
            reward = stats["total_reward"]
            positive = stats["positive"]
            negative = stats["negative"]
            total = positive + negative

            # Component 1: Normalized reward position
            normalized = (reward - min_reward) / reward_range

            # Component 2: Gap to next lower item
            if idx < len(rewards) - 1:
                gap = rewards[idx] - rewards[idx + 1]
                gap_normalized = gap / reward_range
                # Strong gap = boost confidence
                gap_boost = 0.5 + 0.5 * gap_normalized
            else:
                gap_boost = 0.5  # Lowest item gets penalty

            # Component 3: Acceptance ratio
            if total > 0:
                ratio_conf = positive / total
            else:
                ratio_conf = 0.5

            # Blend components
            # - 40% normalized position
            # - 30% gap strength
            # - 30% acceptance ratio
            confidence = (
                0.4 * normalized +
                0.3 * gap_boost +
                0.3 * ratio_conf
            )

            # Clamp to [0.1, 0.95]
            confidence = max(0.1, min(0.95, confidence))

            calibrated[label] = {
                "confidence": confidence,
                **stats
            }

        return calibrated

    def calibrate_from_q_table(
        self,
        q_human: np.ndarray,
        semantic_mapper: Callable,
        threshold: float = 0.6
    ) -> List[Preference]:
        """
        Extract preferences from Q_human table with calibrated confidence.

        Alternative method when episodic memory isn't available.
        Less preferred than episodic aggregation.

        Args:
            q_human: Q_human table (n_states x n_actions)
            semantic_mapper: Function (action, state_idx) -> semantic_label
            threshold: Minimum confidence to include preference

        Returns:
            List of Preference objects with calibrated confidence
        """
        n_states, n_actions = q_human.shape

        # Aggregate Q-values by semantic label
        semantic_values = defaultdict(list)

        for state_idx in range(n_states):
            for action in range(n_actions):
                q_val = q_human[state_idx, action]

                if q_val != 0:  # Only consider trained entries
                    semantic = semantic_mapper(action, state_idx)
                    semantic_values[semantic].append(q_val)

        if not semantic_values:
            return []

        # Average Q-values per semantic label
        aggregated = {
            label: np.mean(values)
            for label, values in semantic_values.items()
        }

        # Calibrate
        if self.method == "rank_based":
            sorted_items = sorted(aggregated.items(), key=lambda x: x[1])
            n = len(sorted_items)

            preferences = []
            for rank, (label, _) in enumerate(sorted_items):
                confidence = 0.1 + (rank / max(1, n - 1)) * 0.8

                if confidence >= threshold:
                    preferences.append(Preference(
                        name=label,
                        confidence=confidence,
                        evidence=f"Learned from Q-table (avg={aggregated[label]:.2f})"
                    ))

        else:  # gap_based
            sorted_items = sorted(aggregated.items(), key=lambda x: x[1], reverse=True)
            values = [v for _, v in sorted_items]

            min_val = min(values)
            max_val = max(values)
            value_range = max_val - min_val

            if value_range == 0:
                return []

            preferences = []
            for idx, (label, value) in enumerate(sorted_items):
                normalized = (value - min_val) / value_range

                if idx < len(values) - 1:
                    gap = values[idx] - values[idx + 1]
                    gap_normalized = gap / value_range
                    confidence = normalized * (0.5 + 0.5 * gap_normalized)
                else:
                    confidence = normalized * 0.5

                confidence = max(0.1, min(0.95, confidence))

                if confidence >= threshold:
                    preferences.append(Preference(
                        name=label,
                        confidence=confidence,
                        evidence=f"Learned from Q-table (avg={value:.2f})"
                    ))

        return sorted(preferences, key=lambda p: p.confidence, reverse=True)
