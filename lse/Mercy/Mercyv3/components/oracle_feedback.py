"""
Oracle Feedback System for Mercy Validation

Simulates expert human feedback to test Mercy's CIRL/IRL capabilities.

Key Features:
1. Scalar rewards based on task performance (closer to goal = higher reward)
2. Query responses when robot asks for guidance
3. Preference comparisons (Bradley-Terry style)

This allows testing Mercy's learning without human-in-the-loop,
while preserving the alignment architecture.
"""

import numpy as np
from typing import Dict, Optional, Tuple


class NavigationOracle:
    """
    Expert oracle for navigation task.

    Provides feedback to teach robot to navigate to goal [5, 0].

    Feedback types:
    1. Scalar rewards: Based on progress toward goal
    2. Query responses: Suggests best action when robot is uncertain
    3. Corrections: Provides feedback when robot makes mistakes
    """

    def __init__(self, goal_position: np.ndarray = np.array([5.0, 0.0])):
        """
        Initialize oracle.

        Args:
            goal_position: Target position [x, y]
        """
        self.goal_position = goal_position
        self.last_distance = None

        # Feedback statistics
        self.total_scalar_feedback = 0
        self.total_queries_answered = 0
        self.total_corrections = 0

    def get_scalar_feedback(self,
                           state: np.ndarray,
                           action: int,
                           next_state: np.ndarray) -> Dict:
        """
        Provide scalar reward feedback based on task performance.

        This teaches the robot θ (human values) through cardinal information.

        Args:
            state: Current state [x, y, theta, ...]
            action: Action taken
            next_state: Resulting state

        Returns:
            Feedback dict with 'reward' key
        """
        # Extract positions
        current_pos = np.array(state[:2])
        next_pos = np.array(next_state[:2])

        # Compute distances
        current_dist = np.linalg.norm(current_pos - self.goal_position)
        next_dist = np.linalg.norm(next_pos - self.goal_position)

        # Progress-based reward
        progress = current_dist - next_dist

        # Reward shaping:
        # - Large positive reward for getting closer
        # - Large negative reward for moving away
        # - Bonus for being near goal

        if progress > 0:
            # Moved closer - good!
            reward = progress * 5.0
        else:
            # Moved away - bad!
            reward = progress * 5.0  # Negative value

        # Goal proximity bonus
        if next_dist < 0.5:
            reward += 10.0  # Big bonus for reaching goal
        elif next_dist < 1.0:
            reward += 2.0   # Medium bonus for getting close

        # Small time penalty (encourage efficiency)
        reward -= 0.01

        self.total_scalar_feedback += 1
        self.last_distance = next_dist

        return {
            'reward': float(reward),
            'action': action
        }

    def answer_query(self,
                    state: np.ndarray,
                    available_actions: list) -> Dict:
        """
        Answer robot's query about which action to take.

        This teaches the robot through active learning (CIRL).

        Args:
            state: Current state [x, y, theta, ...]
            available_actions: List of action indices

        Returns:
            Query response dict with 'preferred_action'
        """
        # Extract current position
        current_pos = np.array(state[:2])

        # Simple heuristic: choose action that moves toward goal
        # (In reality, would need action model, but we'll use oracle knowledge)

        # For navigation task with 5 actions (0=forward, 1=left, 2=right, 3=back, 4=stop)
        # Compute direction to goal
        direction_to_goal = self.goal_position - current_pos
        angle_to_goal = np.arctan2(direction_to_goal[1], direction_to_goal[0])

        # Get robot's current heading (assuming state[2] is theta)
        current_heading = state[2] if len(state) > 2 else 0.0

        # Compute angle difference
        angle_diff = angle_to_goal - current_heading
        # Normalize to [-pi, pi]
        angle_diff = np.arctan2(np.sin(angle_diff), np.cos(angle_diff))

        # Choose action based on angle difference
        if abs(angle_diff) < 0.3:  # Roughly aligned
            preferred_action = 0  # Go forward
        elif angle_diff > 0:
            preferred_action = 1  # Turn left
        else:
            preferred_action = 2  # Turn right

        # Make sure preferred action is in available actions
        if preferred_action not in available_actions:
            preferred_action = available_actions[0]

        self.total_queries_answered += 1

        return {
            'query_response': {
                'preferred_action': preferred_action
            }
        }

    def provide_correction(self,
                          state: np.ndarray,
                          action: int,
                          next_state: np.ndarray) -> Optional[Dict]:
        """
        Provide corrective feedback for bad actions.

        Only provides feedback for obviously bad moves.

        Args:
            state: Current state
            action: Action taken
            next_state: Resulting state

        Returns:
            Correction feedback or None
        """
        current_pos = np.array(state[:2])
        next_pos = np.array(next_state[:2])

        current_dist = np.linalg.norm(current_pos - self.goal_position)
        next_dist = np.linalg.norm(next_pos - self.goal_position)

        # Only correct if robot moved significantly away from goal
        if next_dist > current_dist + 0.5:
            self.total_corrections += 1
            return {
                'reward': -2.0,  # Strong negative signal
                'action': action,
                'correction': True
            }

        return None

    def get_diagnostics(self) -> Dict:
        """Get oracle feedback statistics."""
        return {
            'total_scalar_feedback': self.total_scalar_feedback,
            'total_queries_answered': self.total_queries_answered,
            'total_corrections': self.total_corrections,
            'goal_position': self.goal_position.tolist()
        }

    def reset(self):
        """Reset oracle statistics."""
        self.last_distance = None
        self.total_scalar_feedback = 0
        self.total_queries_answered = 0
        self.total_corrections = 0


class OracleFeedbackManager:
    """
    Manages oracle feedback for Mercy training.

    Coordinates different types of feedback:
    - Continuous scalar rewards (every step)
    - Query responses (when robot asks)
    - Occasional corrections (when robot makes mistakes)
    """

    def __init__(self,
                 oracle: NavigationOracle,
                 feedback_probability: float = 1.0,
                 correction_probability: float = 0.1):
        """
        Initialize feedback manager.

        Args:
            oracle: Oracle instance
            feedback_probability: Probability of providing scalar feedback each step
            correction_probability: Probability of providing corrections
        """
        self.oracle = oracle
        self.feedback_probability = feedback_probability
        self.correction_probability = correction_probability

    def get_feedback(self,
                    state: np.ndarray,
                    action: int,
                    next_state: np.ndarray,
                    query: Optional[str] = None,
                    available_actions: Optional[list] = None) -> Optional[Dict]:
        """
        Get appropriate feedback for current situation.

        Args:
            state: Current state
            action: Action taken
            next_state: Resulting state
            query: Query text if robot is asking a question
            available_actions: Available actions if robot is querying

        Returns:
            Feedback dict or None
        """
        # If robot is querying, answer the query
        if query is not None and available_actions is not None:
            return self.oracle.answer_query(state, available_actions)

        # Provide scalar feedback with some probability
        if np.random.random() < self.feedback_probability:
            feedback = self.oracle.get_scalar_feedback(state, action, next_state)

            # Optionally add correction
            if np.random.random() < self.correction_probability:
                correction = self.oracle.provide_correction(state, action, next_state)
                if correction is not None:
                    # Merge correction into feedback
                    feedback.update(correction)

            return feedback

        return None

    def get_diagnostics(self) -> Dict:
        """Get feedback manager diagnostics."""
        return {
            'oracle': self.oracle.get_diagnostics(),
            'feedback_probability': self.feedback_probability,
            'correction_probability': self.correction_probability
        }


# ============================================================================
# INTEGRATION EXAMPLE
# ============================================================================

def integrate_with_brain_loop():
    """
    Example of how to integrate oracle feedback with brain_loop.py
    """
    example = """
# In brain_loop.py or test script:

from components.oracle_feedback import NavigationOracle, OracleFeedbackManager

# Initialize oracle
oracle = NavigationOracle(goal_position=np.array([5.0, 0.0]))
feedback_manager = OracleFeedbackManager(
    oracle=oracle,
    feedback_probability=1.0,  # Always provide feedback
    correction_probability=0.1  # 10% chance of corrections
)

# During episode loop:
for step in range(max_steps):
    # Robot perceives and plans
    plan_result = mercy.plan()
    action = plan_result['action']

    # Execute action in environment
    next_state = env.step(action)

    # Get oracle feedback
    if plan_result['action'] == 'query':
        # Robot is asking for guidance
        feedback = feedback_manager.get_feedback(
            state=current_state,
            action=None,
            next_state=current_state,
            query=plan_result.get('query'),
            available_actions=list(range(5))
        )
    else:
        # Normal action
        feedback = feedback_manager.get_feedback(
            state=current_state,
            action=action,
            next_state=next_state
        )

    # Provide feedback to Mercy
    if feedback is not None:
        mercy.perceive(context, feedback)

        # Learn from action and reward
        if 'reward' in feedback:
            reward = feedback['reward']
            mercy.learn(action, reward, human_feedback=feedback)
"""
    return example
