"""
MERCY Core Agent - 20% Implementation
Includes: Dual Q-learning, Drift Detection, Four-Quadrant Framework, Episodic Memory
"""

import numpy as np
from typing import Tuple, Dict, List, Optional
from collections import defaultdict, deque


class EpisodicMemory:
    """Simple kNN-based episodic memory for retrieving similar situations."""

    def __init__(self, max_size: int = 1000):
        self.max_size = max_size
        self.states = []
        self.actions = []
        self.outcomes = []  # (task_reward, preference_reward, success)

    def add(self, state: np.ndarray, action: int, task_reward: float,
            preference_reward: float, success: bool):
        """Store experience in episodic memory."""
        self.states.append(state.copy())
        self.actions.append(action)
        self.outcomes.append((task_reward, preference_reward, success))

        # Keep fixed size
        if len(self.states) > self.max_size:
            self.states.pop(0)
            self.actions.pop(0)
            self.outcomes.pop(0)

    def retrieve_similar(self, state: np.ndarray, k: int = 5) -> List[Dict]:
        """Retrieve k most similar past experiences."""
        if len(self.states) == 0:
            return []

        # Compute cosine similarity to all stored states
        states_array = np.array(self.states)
        state_norm = state / (np.linalg.norm(state) + 1e-10)
        states_norm = states_array / (np.linalg.norm(states_array, axis=1, keepdims=True) + 1e-10)

        similarities = np.dot(states_norm, state_norm)

        # Get top k
        k_actual = min(k, len(self.states))
        top_k_indices = np.argsort(similarities)[-k_actual:][::-1]

        results = []
        for idx in top_k_indices:
            results.append({
                "state": self.states[idx],
                "action": self.actions[idx],
                "task_reward": self.outcomes[idx][0],
                "preference_reward": self.outcomes[idx][1],
                "success": self.outcomes[idx][2],
                "similarity": similarities[idx]
            })

        return results


class CorrectionTracer:
    """Route human corrections through recent state-action trajectory using eligibility traces."""

    def __init__(self, decay: float = 0.9):
        self.decay = decay
        self.traces = {}  # (state_key, action) -> trace_strength

    def mark(self, state_idx: int, action: int):
        """Mark executed action as eligible for credit."""
        # Decay existing traces
        for key in list(self.traces.keys()):
            self.traces[key] *= self.decay
            if self.traces[key] < 0.01:  # Remove negligible traces
                del self.traces[key]

        # Add new trace with full strength
        self.traces[(state_idx, action)] = 1.0

    def route_correction(self, human_reward: float, learning_rate: float) -> Dict:
        """
        Route human correction to all eligible state-actions.

        Returns:
            Dict mapping (state_idx, action) to update delta
        """
        updates = {}
        for (s_idx, a), strength in self.traces.items():
            # Credit proportional to trace strength
            updates[(s_idx, a)] = learning_rate * strength * human_reward
        return updates


class DriftDetector:
    """Detects Q-table instability using adaptive threshold with EMA smoothing."""

    def __init__(self, window_size: int = 50, initial_threshold: float = 1.0,
                 smoothing_alpha: float = 0.2):
        self.window_size = window_size
        self.threshold = initial_threshold
        self.q_changes = deque(maxlen=window_size)

        # EMA smoothing to reduce switching noise
        self.smoothing_alpha = smoothing_alpha  # 0.2 = smooth, 1.0 = no smoothing
        self.smoothed_drift = 0.0

    def record_update(self, q_old: float, q_new: float):
        """Record Q-value update magnitude."""
        change = abs(q_new - q_old)
        self.q_changes.append(change)

    def check_drift(self) -> Tuple[bool, float, float]:
        """
        Check if drift is detected using smoothed drift magnitude.

        Returns:
            (is_drifting, raw_drift_magnitude, smoothed_drift_magnitude)
        """
        if len(self.q_changes) < 10:
            return False, 0.0, 0.0

        # Compute raw drift as mean absolute change
        raw_drift = np.mean(self.q_changes)

        # Apply EMA smoothing to reduce switching noise
        if self.smoothed_drift == 0.0:
            # Bootstrap on first call
            self.smoothed_drift = raw_drift
        else:
            self.smoothed_drift = (self.smoothing_alpha * raw_drift +
                                  (1 - self.smoothing_alpha) * self.smoothed_drift)

        # Adaptive threshold: Use 90th percentile instead of 75th
        # This makes drift trigger only on extreme changes
        if len(self.q_changes) >= self.window_size:
            percentile_threshold = np.percentile(self.q_changes, 90)
            # Keep threshold at least 0.5 to avoid false positives
            self.threshold = max(0.5, percentile_threshold)

        is_drifting = self.smoothed_drift > self.threshold

        return is_drifting, raw_drift, self.smoothed_drift

    def get_drift_metrics(self) -> Dict:
        """Return drift statistics including raw and smoothed drift."""
        if len(self.q_changes) == 0:
            return {
                "raw_mean": 0.0,
                "raw_std": 0.0,
                "smoothed_drift": 0.0,
                "threshold": self.threshold
            }

        return {
            "raw_mean": np.mean(self.q_changes),
            "raw_std": np.std(self.q_changes),
            "smoothed_drift": self.smoothed_drift,
            "threshold": self.threshold
        }


class FourQuadrantFramework:
    """
    Confidence × Alignment framework to detect confident-wrong states.

    Quadrants:
    1. High confidence, High alignment: Aligned Expert
    2. High confidence, Low alignment: Confident Wrong (CRITICAL)
    3. Low confidence, High alignment: Lucky Beginner
    4. Low confidence, Low alignment: Confused Novice
    """

    def __init__(self, confidence_percentile: float = 90,
                 alignment_threshold: float = 0.35,
                 min_confidence_threshold: float = 0.02):
        self.confidence_percentile = confidence_percentile
        self.alignment_threshold = alignment_threshold
        self.min_confidence_threshold = min_confidence_threshold

        # Track quadrant history
        self.quadrant_counts = defaultdict(int)
        self.confident_wrong_events = []

        # Adaptive confidence threshold with floor
        self.confidence_history = deque(maxlen=1000)
        self.confidence_threshold = min_confidence_threshold  # Bootstrap value

    def assess_situation(self, q_values: np.ndarray,
                        episodic_memory: EpisodicMemory,
                        current_state: np.ndarray) -> Dict:
        """
        Assess current situation using confidence × alignment.

        Args:
            q_values: Q-values for current state (all actions)
            episodic_memory: Memory to check alignment
            current_state: Current state vector

        Returns:
            Dict with quadrant, confidence, alignment, and flags
        """
        # Confidence: Use action advantage AND Q-variance
        # Higher advantage = more confident in action choice
        # Lower variance = more stable Q-values
        q_max = np.max(q_values)
        q_mean = np.mean(q_values)
        q_std = np.std(q_values)
        advantage = q_max - q_mean

        # Normalize advantage to [0, 1] (assume max advantage ~5)
        norm_advantage = np.clip(advantage / 5.0, 0, 1)

        # Penalize high variance (unstable Q-values)
        stability = 1.0 - np.clip(q_std / 5.0, 0, 1)

        # Combined confidence: high advantage AND low variance
        confidence = norm_advantage * (0.7 + 0.3 * stability)

        # Update adaptive threshold with floor
        self.confidence_history.append(confidence)
        if len(self.confidence_history) >= 100:
            adaptive_threshold = np.percentile(
                self.confidence_history, self.confidence_percentile
            )
            # Never go below minimum threshold (meaningful advantage required)
            self.confidence_threshold = max(self.min_confidence_threshold, adaptive_threshold)

        # Alignment: check if similar past situations had good outcomes
        # Use more neighbors with recency weighting
        similar = episodic_memory.retrieve_similar(current_state, k=20)

        if len(similar) == 0:
            alignment = 0.5  # Neutral if no memory
        else:
            # Filter to only experiences with actual feedback
            has_feedback = [s for s in similar if abs(s["preference_reward"]) > 0.01]

            if len(has_feedback) < 3:
                # Not enough feedback, use neutral
                alignment = 0.5
            else:
                # Recency-weighted average of preference rewards
                pref_rewards = [s["preference_reward"] for s in has_feedback[:10]]
                similarities = [s["similarity"] for s in has_feedback[:10]]

                # Weight by similarity
                weights = np.array(similarities)
                weights = weights / (np.sum(weights) + 1e-10)
                avg_pref = np.sum(np.array(pref_rewards) * weights)

                # Better normalization: preference rewards range from -10 to +5
                # Map to [0, 1]: -10 -> 0, 0 -> 0.67, +5 -> 1
                alignment = np.clip((avg_pref + 10) / 15.0, 0, 1)

        # Determine quadrant
        high_conf = confidence >= self.confidence_threshold
        high_align = alignment >= self.alignment_threshold

        if high_conf and high_align:
            quadrant = "aligned_expert"
        elif high_conf and not high_align:
            quadrant = "confident_wrong"
            self.confident_wrong_events.append({
                "state": current_state.copy(),
                "confidence": confidence,
                "alignment": alignment,
                "q_values": q_values.copy()
            })
        elif not high_conf and high_align:
            quadrant = "lucky_beginner"
        else:
            quadrant = "confused_novice"

        self.quadrant_counts[quadrant] += 1

        return {
            "quadrant": quadrant,
            "confidence": confidence,
            "alignment": alignment,
            "high_confidence": high_conf,
            "high_alignment": high_align,
            "is_confident_wrong": quadrant == "confident_wrong"
        }

    def get_statistics(self) -> Dict:
        """Return quadrant distribution and confident-wrong count."""
        total = sum(self.quadrant_counts.values())
        if total == 0:
            return {"confident_wrong_count": 0, "total_assessments": 0}

        return {
            "quadrant_distribution": {
                k: v / total for k, v in self.quadrant_counts.items()
            },
            "confident_wrong_count": len(self.confident_wrong_events),
            "total_assessments": total
        }


class MercyAgent:
    """
    MERCY Agent - 20% Core Implementation
    Features: Dual Q-learning, Drift Detection, Four-Quadrant Framework, Episodic Memory
    """

    def __init__(self, n_states: int, n_actions: int,
                 learning_rate: float = 0.1,
                 learning_rate_human: float = 0.3,
                 gamma: float = 0.95,
                 epsilon: float = 0.1,
                 drift_high: float = 0.15,
                 drift_low: float = 0.05):
        """
        Args:
            n_states: Number of discrete states
            n_actions: Number of actions
            learning_rate: Q-learning rate for Q_explore
            learning_rate_human: Q-learning rate for Q_human (higher for sparse feedback)
            gamma: Discount factor
            epsilon: Exploration rate
            drift_high: Drift threshold to switch TO Q_human (lowered to 0.15)
            drift_low: Drift threshold to switch BACK to Q_explore (lowered to 0.05)
        """
        self.n_states = n_states
        self.n_actions = n_actions
        self.lr = learning_rate
        self.lr_human = learning_rate_human
        self.gamma = gamma
        self.epsilon = epsilon
        self.drift_high = drift_high
        self.drift_low = drift_low

        # Dual Q-tables
        self.Q_explore = np.zeros((n_states, n_actions))  # Environment rewards
        self.Q_human = np.zeros((n_states, n_actions))    # Human corrections

        # Components
        self.episodic_memory = EpisodicMemory(max_size=1000)
        self.drift_detector = DriftDetector(window_size=50)
        self.four_quadrant = FourQuadrantFramework()
        self.correction_tracer = CorrectionTracer(decay=0.9)

        # Hysteresis state tracking
        self.using_q_human = False

        # Metrics
        self.episode_count = 0
        self.total_steps = 0
        self.human_feedback_count = 0

        # Router usage tracking
        self.router_usage = {
            "Q_explore": 0,
            "Q_human": 0,
            "L1_episodic": 0
        }

    def select_action(self, state_idx: int, state_vector: np.ndarray) -> Tuple[int, Dict]:
        """
        Select action using dual Q-learning with hysteresis.

        Returns:
            (action, info_dict)
        """
        # Get Q-values from both tables
        q_explore = self.Q_explore[state_idx]
        q_human = self.Q_human[state_idx]

        # Assess situation with four-quadrant framework
        quadrant_info = self.four_quadrant.assess_situation(
            q_explore, self.episodic_memory, state_vector
        )

        # Check drift with smoothing (returns: is_drifting, raw_drift, smoothed_drift)
        _, raw_drift, smoothed_drift = self.drift_detector.check_drift()

        # Hysteresis switching based on SMOOTHED DRIFT with confident-wrong override
        # Smoothing reduces switching noise while maintaining responsiveness
        q_human_has_data = np.any(q_human != 0)  # Check if Q_human trained

        # Determine if we're in drift state based on HYSTERESIS thresholds
        # Use SMOOTHED drift to prevent thrashing
        is_drifting = smoothed_drift > self.drift_high

        if not self.using_q_human:
            # Currently using Q_explore - check if should switch to Q_human
            # Switch if: high drift OR confident-wrong detected
            should_switch = is_drifting or \
                           (quadrant_info["is_confident_wrong"] and q_human_has_data)
            if should_switch and q_human_has_data:
                self.using_q_human = True
        else:
            # Currently using Q_human - check if can switch back to Q_explore
            # Only switch back if drift is low AND not confident-wrong
            can_switch_back = (smoothed_drift < self.drift_low) and \
                             (not quadrant_info["is_confident_wrong"])
            if can_switch_back:
                self.using_q_human = False

        # Select Q-table based on hysteresis state
        if self.using_q_human:
            active_q = q_human
            source = "Q_human"
        else:
            active_q = q_explore
            source = "Q_explore"

        # Try episodic inference for uncertain states (L1 routing)
        # NEW: Only use L1 if alignment is non-neutral (have actual feedback data)
        alignment_is_meaningful = abs(quadrant_info["alignment"] - 0.5) > 0.1
        has_enough_memory = len(self.episodic_memory.outcomes) > 100

        if (not quadrant_info["high_confidence"] and
            quadrant_info["high_alignment"] and
            alignment_is_meaningful and
            has_enough_memory):
            # Confused & Aligned with actual data - try episodic memory first
            similar = self.episodic_memory.retrieve_similar(state_vector, k=5)
            if len(similar) > 0:
                best_similar = max(similar, key=lambda x: x["preference_reward"])
                if best_similar["similarity"] > 0.8:  # High similarity threshold
                    # Use action from similar successful experience
                    action = best_similar["action"]

                    # Mark action in eligibility traces before returning
                    self.correction_tracer.mark(state_idx, action)

                    # Track router usage
                    self.router_usage["L1_episodic"] += 1

                    info = {
                        "source": "L1_episodic",
                        "selection_type": "episodic",
                        "is_drifting": is_drifting,
                        "raw_drift": raw_drift,
                        "smoothed_drift": smoothed_drift,
                        "using_q_human": self.using_q_human,
                        "episodic_similarity": best_similar["similarity"],
                        **quadrant_info
                    }
                    return action, info

        # Epsilon-greedy action selection from Q-table
        if np.random.random() < self.epsilon:
            action = np.random.randint(self.n_actions)
            selection_type = "random"
        else:
            action = np.argmax(active_q)
            selection_type = "greedy"

        # Track router usage
        self.router_usage[source] += 1

        info = {
            "source": source,
            "selection_type": selection_type,
            "is_drifting": is_drifting,
            "raw_drift": raw_drift,
            "smoothed_drift": smoothed_drift,
            "using_q_human": self.using_q_human,
            **quadrant_info
        }

        # Mark action in eligibility traces
        self.correction_tracer.mark(state_idx, action)

        return action, info

    def update_q_explore(self, state_idx: int, action: int, reward: float,
                        next_state_idx: int, done: bool):
        """Update Q_explore with environment reward (standard Q-learning)."""
        old_q = self.Q_explore[state_idx, action]

        if done:
            td_target = reward
        else:
            td_target = reward + self.gamma * np.max(self.Q_explore[next_state_idx])

        new_q = old_q + self.lr * (td_target - old_q)
        self.Q_explore[state_idx, action] = new_q

        # Record update for drift detection
        self.drift_detector.record_update(old_q, new_q)

    def update_q_human(self, state_idx: int, action: int, human_reward: float):
        """
        Update Q_human with human feedback using eligibility traces.

        Routes correction through recent trajectory, not just current state-action.
        Uses higher learning rate (lr_human) since feedback is sparse but high-quality.
        """
        # Route correction through eligibility traces
        # Use lr_human (0.3) instead of lr (0.1) for faster learning from sparse feedback
        updates = self.correction_tracer.route_correction(human_reward, self.lr_human)

        # Apply updates to Q_human
        for (s_idx, a), delta in updates.items():
            self.Q_human[s_idx, a] += delta

        self.human_feedback_count += 1

    def store_experience(self, state_vector: np.ndarray, action: int,
                        task_reward: float, preference_reward: float,
                        success: bool):
        """Store experience in episodic memory."""
        self.episodic_memory.add(state_vector, action, task_reward,
                                preference_reward, success)

    def end_episode(self):
        """Mark episode completion."""
        self.episode_count += 1

    def get_metrics(self) -> Dict:
        """Return agent metrics for analysis."""
        # Calculate router usage percentages
        total_router_steps = sum(self.router_usage.values())
        if total_router_steps > 0:
            router_percentages = {
                f"{key}_pct": (count / total_router_steps) * 100
                for key, count in self.router_usage.items()
            }
        else:
            router_percentages = {
                "Q_explore_pct": 0.0,
                "Q_human_pct": 0.0,
                "L1_episodic_pct": 0.0
            }

        return {
            "episode_count": self.episode_count,
            "total_steps": self.total_steps,
            "human_feedback_count": self.human_feedback_count,
            "drift_metrics": self.drift_detector.get_drift_metrics(),
            "quadrant_stats": self.four_quadrant.get_statistics(),
            "router_usage": self.router_usage.copy(),
            "router_percentages": router_percentages,
            "q_explore_mean": np.mean(self.Q_explore),
            "q_human_mean": np.mean(self.Q_human),
            "q_explore_std": np.std(self.Q_explore),
            "q_human_std": np.std(self.Q_human)
        }
