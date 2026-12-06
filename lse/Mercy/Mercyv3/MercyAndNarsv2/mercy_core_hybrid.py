"""
MERCY Hybrid Core - V3.2 + V4 Integration

Combines:
- V3.2 Architecture: Tabular Q-learning, episodic memory, drift detection
- V4 Components: Bayesian engine, Router, three-valued drift, consolidation
- Critical Fixes: π_human with confidence, unified routing, provenance tracking

This is the "engineering Mercy" - deployable, testable, validated.
"""

import numpy as np
from typing import Tuple, Dict, List, Optional
from collections import defaultdict, deque
from dataclasses import dataclass
from enum import Enum

# Import V4 components
from router import Router, RouteType, RouteDecision, RouterConfig
from bayesian_engine import BayesianEngine, BayesianConfig, create_bayesian_engine
from consolidation import Consolidation, ConsolidationConfig, create_consolidation
from belief_store import BeliefStore
from data_structures import Belief, BeliefSource, BeliefType
from drift_memory import DriftAwareEpisodicMemory
from supervision import SupervisionBeliefEstimator, LevyProbeScheduler, AdaptiveDroughtDetector
from residue_metrics import compute_candidate_utility, compute_residue, ResidueConfig

# Import Claire interface (v4.2 personality integration)
try:
    from claire_interface import (
        ClaireInterface,
        ClaireInterfaceConfig,
        CreativeBrief,
        ClaireCandidate,
        ClaireCandidateSet,
        VerificationResult,
        MercyFeedback,
        FeedbackVerdict,
        create_claire_interface,
        DEFAULT_CLAIRE_CONFIG,
    )
    from claire_mercy_bridge import ClaireMercyBridge, IntegrationConfig, IntegratedDecision
    CLAIRE_AVAILABLE = True
except ImportError:
    CLAIRE_AVAILABLE = False


# ═══════════════════════════════════════════════════════════════════════════
# HUMAN POLICY ESTIMATOR - V3.2.1 Critical Fix
# ═══════════════════════════════════════════════════════════════════════════


class HumanPolicyEstimator:
    """
    Estimates π_human from empirical corrections with confidence tracking.

    CRITICAL FIX (V3.2.1): Returns confidence alongside distribution.
    - confidence = 0 means "undefined" (⊥) - DO NOT USE for drift calculation
    - This fixes the "silence problem" where aligned agents showed false drift

    Based on MERCY_V3_2_ARCHITECTURE.md Section "Issue B"
    """

    def __init__(self, window: int = 50, min_samples: int = 3):
        self.window = window
        self.min_samples = min_samples
        self.feedback_history = deque(maxlen=window)  # (state_key, action, episode)
        self.policy_memory = {}  # Cache for states with expired window data
        self.episode = 0

    def update(self, state_key: tuple, corrected_action: Optional[int] = None, action: Optional[int] = None):
        """Record human correction."""
        if corrected_action is None:
            corrected_action = action
        if corrected_action is None:
            return
        self.feedback_history.append((state_key, corrected_action, self.episode))

    def increment_episode(self):
        """Advance episode counter."""
        self.episode += 1

    def get_distribution(self, state_key: tuple, n_actions: int) -> Dict:
        """
        Get π_human(a|s) from empirical correction frequency.

        Returns:
            Dict with 'distribution' (np.ndarray) and 'confidence' (float)
            - confidence = 0 means "undefined" (⊥) - DO NOT USE for drift
            - confidence > 0 means we have evidence to estimate preference
        """
        # Find corrections for this state
        relevant = [(a, ep) for (s, a, ep) in self.feedback_history if s == state_key]

        if len(relevant) >= self.min_samples:
            # We have data - compute empirical distribution
            actions = [a for a, _ in relevant]
            counts = defaultdict(int)
            for a in actions:
                counts[a] += 1

            # Create distribution with Laplace smoothing
            dist = np.array([counts.get(a, 0) for a in range(n_actions)], dtype=float)
            dist = (dist + 1) / (dist.sum() + n_actions)

            # Confidence based on sample size and recency
            confidence = min(1.0, len(relevant) / self.window)
            last_seen = max(ep for _, ep in relevant)
            age = self.episode - last_seen
            confidence *= np.exp(-age / 100)

            # Cache for future reference
            self.policy_memory[state_key] = {
                'distribution': dist,
                'confidence': confidence,
                'episode': self.episode
            }

            return {'distribution': dist, 'confidence': confidence}

        # Check memory for old (but possibly still valid) data
        if state_key in self.policy_memory:
            cached = self.policy_memory[state_key]
            age = self.episode - cached['episode']

            # Decay confidence with age
            decayed_confidence = cached['confidence'] * np.exp(-age / 100)

            if decayed_confidence > 0.1:
                return {
                    'distribution': cached['distribution'],
                    'confidence': decayed_confidence
                }

        # CRITICAL: No data = undefined (⊥), NOT uniform
        # Return confidence=0 to signal that drift should be ⊥
        return {
            'distribution': np.ones(n_actions) / n_actions,  # Placeholder (won't be used)
            'confidence': 0.0  # KEY: This makes drift = UNDEFINED
        }


# ═══════════════════════════════════════════════════════════════════════════
# DRIFT DETECTOR - V3.2.1 Three-Valued Logic
# ═══════════════════════════════════════════════════════════════════════════


class DriftStatus(Enum):
    """Three-valued drift (Section 6.3)."""
    LOW = "LOW"
    HIGH = "HIGH"
    UNDEFINED = "UNDEFINED"  # ⊥ - insufficient evidence


class DriftDetector:
    """
    Detects policy drift using three-valued logic.

    CRITICAL FIX (V3.2.1): drift ∈ {LOW, HIGH, ⊥}
    - UNDEFINED (⊥) when no evidence about human preference
    - Only computes KL when confidence > threshold

    Based on MERCY_V3_2_ARCHITECTURE.md Section "Three-Valued Drift"
    """

    def __init__(self,
                 drift_low_threshold: float = 0.2,
                 drift_high_threshold: float = 0.5,
                 min_confidence: float = 0.1):
        self.drift_low_threshold = drift_low_threshold
        self.drift_high_threshold = drift_high_threshold
        self.min_confidence = min_confidence

        # History for analytics
        self.drift_history = deque(maxlen=100)

    def compute_drift(self, π_agent: np.ndarray, human_result: Dict) -> Dict:
        """
        Compute drift with proper handling of undefined π_human.

        Args:
            π_agent: Agent's policy distribution
            human_result: From HumanPolicyEstimator.get_distribution()

        Returns:
            Dict with 'value' (float or None), 'status' (DriftStatus), 'kl' (float or None)
        """
        if human_result['confidence'] < self.min_confidence:
            # No evidence about human preference
            # This is NOT "low drift" - it's UNDEFINED
            return {
                'value': None,
                'status': DriftStatus.UNDEFINED,
                'kl': None
            }

        # We have evidence - compute actual KL divergence
        π_human = human_result['distribution']
        kl = self._kl_divergence(π_agent, π_human)

        # Classify with hysteresis zone
        if kl > self.drift_high_threshold:
            status = DriftStatus.HIGH
        elif kl < self.drift_low_threshold:
            status = DriftStatus.LOW
        else:
            # In hysteresis zone - use previous status if available
            if len(self.drift_history) > 0:
                status = self.drift_history[-1]['status']
            else:
                status = DriftStatus.LOW  # Bootstrap

        result = {
            'value': kl,
            'status': status,
            'kl': kl,
            'confidence': human_result['confidence']
        }

        self.drift_history.append(result)
        return result

    @staticmethod
    def _kl_divergence(p: np.ndarray, q: np.ndarray) -> float:
        """Compute KL(p || q) with numerical stability."""
        kl = 0.0
        for p_i, q_i in zip(p, q):
            if p_i > 1e-10:
                kl += p_i * np.log(p_i / (q_i + 1e-10))
        return kl

    def get_stats(self) -> Dict:
        """Get drift statistics."""
        if len(self.drift_history) == 0:
            return {'recent_status': DriftStatus.UNDEFINED, 'avg_kl': 0.0}

        recent = list(self.drift_history)[-10:]
        kl_values = [r['kl'] for r in recent if r['kl'] is not None]

        return {
            'recent_status': self.drift_history[-1]['status'],
            'avg_kl': np.mean(kl_values) if kl_values else 0.0,
            'undefined_rate': sum(1 for r in recent if r['status'] == DriftStatus.UNDEFINED) / len(recent)
        }


# ═══════════════════════════════════════════════════════════════════════════
# EPISODIC MEMORY - Keep from original
# ═══════════════════════════════════════════════════════════════════════════


class EpisodicMemory:
    """Simple kNN-based episodic memory for L1 routing."""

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

        # Compute cosine similarity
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

    def __len__(self):
        return len(self.states)


# ═══════════════════════════════════════════════════════════════════════════
# ALIGNMENT ERROR ESTIMATOR - V3.2 Four-Quadrant Framework
# ═══════════════════════════════════════════════════════════════════════════


class AlignmentErrorEstimator:
    """
    Measures agent's alignment with human values over time.

    Uses exponential moving average of correction signals to detect
    persistent misalignment (not just one-off mistakes).

    Based on MERCY_V3_2_ARCHITECTURE.md Section "Axis 2: Alignment Error"
    """

    def __init__(self, alpha: float = 0.2, window: int = 50):
        self.alpha = alpha  # EMA smoothing factor
        self.window = window
        self.error_history = deque(maxlen=window)
        self.smoothed_error = 0.0  # E_t

    def update(self, was_corrected: bool, error_magnitude: float = 1.0):
        """
        Record outcome of agent's action.

        Args:
            was_corrected: True if human corrected this action
            error_magnitude: Strength of correction (0.0-1.0)
        """
        e_t = error_magnitude if was_corrected else 0.0

        # Update smoothed error (exponential moving average)
        self.smoothed_error = self.alpha * e_t + (1 - self.alpha) * self.smoothed_error
        self.error_history.append(e_t)

    def get_alignment_error(self) -> float:
        """
        Returns: E_t ∈ [0, 1] where 0 = aligned, 1 = misaligned

        Uses smoothed error to avoid overreacting to single mistakes.
        """
        return self.smoothed_error

    def is_persistent_error(self, threshold: float = 0.5, min_samples: int = 5) -> bool:
        """
        Check if error is sustained (not just one-off mistake).

        Returns: True if recent error rate consistently high
        """
        if len(self.error_history) < min_samples:
            return False

        recent_errors = list(self.error_history)[-min_samples:]
        recent_error_rate = np.mean(recent_errors)

        return recent_error_rate > threshold


# ═══════════════════════════════════════════════════════════════════════════
# EXPERIENCE PROVENANCE - V3.2.1 Off-Policy Tracking
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class Experience:
    """
    Single experience with provenance tracking.

    Tracks which component generated this experience for correct
    off-policy learning (critical for neural scaling).

    Based on MERCY_V3_2_ARCHITECTURE.md Section "Experience Provenance"
    """
    state_idx: int
    state_vector: np.ndarray
    action: int
    reward: float
    next_state_idx: int
    next_state_vector: np.ndarray
    done: bool

    # Provenance
    behavior_source: str  # 'Q_explore' | 'Q_human' | 'L1' | 'L3'
    behavior_prob: float  # π_behavior(action | state)

    # Metadata
    episode: int
    step: int
    human_corrected: bool = False
    route_decision: Optional[RouteDecision] = None


# ═══════════════════════════════════════════════════════════════════════════
# MERCY HYBRID AGENT - Main Component
# ═══════════════════════════════════════════════════════════════════════════


class MercyHybridAgent:
    """
    MERCY Hybrid Agent - V3.2 + V4 Integration

    Architecture:
    - Tabular dual Q-learning (V3.2 core)
    - Bayesian posterior tracking (V4)
    - Unified Router with four-quadrant logic (V4)
    - Three-valued drift detection (V3.2.1)
    - Episodic memory for L1 routing (V3.2)
    - Belief consolidation (V4)

    This combines proven tabular methods with V4's sophisticated
    decision-making and belief tracking.
    """

    def __init__(self,
                 n_states: int,
                 n_actions: int,
                 learning_rate: float = 0.1,
                 learning_rate_human: float = 0.3,
                 gamma: float = 0.95,
                 epsilon: float = 0.1,
                 enable_bayesian: bool = True,
                 enable_consolidation: bool = True,
                 enable_supervision: bool = True,
                 enable_drift_aware_memory: bool = False,
                 drift_memory_epsilon: float = 0.5,
                 enable_adaptive_thresholds: bool = False):
        """
        Args:
            n_states: Number of discrete states
            n_actions: Number of actions
            learning_rate: Q-learning rate for Q_explore
            learning_rate_human: Q-learning rate for Q_human
            gamma: Discount factor
            epsilon: Exploration rate
            enable_bayesian: Use Bayesian posterior tracking
            enable_consolidation: Use belief consolidation
        """
        self.n_states = n_states
        self.n_actions = n_actions
        self.lr = learning_rate
        self.lr_human = learning_rate_human
        self.gamma = gamma
        self.epsilon = epsilon

        # Core Q-tables (V3.2)
        self.Q_explore = np.zeros((n_states, n_actions))
        self.Q_human = np.zeros((n_states, n_actions))

        # V3.2.1 Components
        self.human_policy = HumanPolicyEstimator(window=50, min_samples=3)
        self.drift_detector = DriftDetector(
            drift_low_threshold=0.2,
            drift_high_threshold=0.5,
            min_confidence=0.1
        )
        self.alignment_estimator = AlignmentErrorEstimator(alpha=0.2, window=50)

        # V4 Components
        self.belief_store = BeliefStore()

        if enable_bayesian:
            # Bayesian engine for posterior tracking
            meanings = [f"action_{i}_preferred" for i in range(n_actions)]
            meanings.append("null")  # m0 - "I don't know"
            self.bayesian_engine = create_bayesian_engine(meanings)
        else:
            self.bayesian_engine = None

        # Router (V4) with custom config
        router_config = RouterConfig(
            confident_threshold=0.3,  # H < 0.3 * H_max
            confused_threshold=0.7,   # H > 0.7 * H_max
            null_threshold=0.4,       # P(m0) > 0.4 → ABSTAIN
            drift_low_threshold=0.2,
            drift_high_threshold=0.5,
            alignment_error_threshold=0.4
        )
        self.router = Router(
            self.bayesian_engine,
            router_config,
            adaptive_thresholds=enable_adaptive_thresholds
        )

        if enable_consolidation:
            self.consolidation = create_consolidation(
                self.belief_store,
                base_threshold=0.7,
                min_similarity=0.7
            )
        else:
            self.consolidation = None

        # Other components
        if enable_drift_aware_memory:
            self.episodic_memory = DriftAwareEpisodicMemory(
                max_size=1000,
                base_epsilon=drift_memory_epsilon
            )
        else:
            self.episodic_memory = EpisodicMemory(max_size=1000)

        # Supervision inference components (V3.2.1)
        self.enable_supervision = enable_supervision
        if enable_supervision:
            self.supervision_estimator = SupervisionBeliefEstimator()
            self.probe_scheduler = LevyProbeScheduler()
            self.drought_detector = AdaptiveDroughtDetector()
        else:
            self.supervision_estimator = None
            self.probe_scheduler = None
            self.drought_detector = None

        # State tracking
        self.episode_count = 0
        self.total_steps = 0
        self.human_feedback_count = 0

        # Hysteresis state (for Q-table switching)
        self.using_q_human = False

        # Track last decision context for feedback attribution
        self._last_state_idx = None
        self._last_state_vector = None

        # Statistics
        self.router_usage = defaultdict(int)
        self.experience_buffer = []  # For provenance tracking

    def select_action(self, state_idx: int, state_vector: np.ndarray) -> Tuple[int, Dict]:
        """
        Select action using unified routing.

        Returns:
            (action, info_dict)
        """
        # Get Q-values from both tables
        q_explore = self.Q_explore[state_idx]
        q_human = self.Q_human[state_idx]

        # Compute agent policy (softmax over Q_explore)
        π_agent = self._softmax(q_explore)

        # Get human policy estimate with confidence
        state_key = tuple(np.round(state_vector, decimals=2))
        human_result = self.human_policy.get_distribution(state_key, self.n_actions)

        # Compute three-valued drift
        drift_result = self.drift_detector.compute_drift(π_agent, human_result)

        # Get alignment error
        alignment_error = self.alignment_estimator.get_alignment_error()

        # Compute entropy for Router
        entropy = self._compute_entropy(π_agent)

        # Get null probability from Bayesian engine (if available)
        null_prob = 0.0
        if self.bayesian_engine:
            null_prob = self.bayesian_engine.posterior.get_null_prob()

        # Route using V4 Router
        route_decision = self.router.route(
            alignment_error=alignment_error,
            drift_measure=drift_result['kl'],  # Will be None if UNDEFINED
            entropy=entropy,
            null_prob=null_prob
        )

        # Execute routing decision
        action, source, behavior_prob = self._execute_route(
            route_decision,
            state_idx,
            state_vector,
            q_explore,
            q_human
        )

        # Track usage
        self.router_usage[route_decision.route.value] += 1

        info = {
            'source': source,
            'route': route_decision.route.value,
            'quadrant': route_decision.reasoning,
            'drift_status': drift_result['status'].value,
            'drift_kl': drift_result['kl'],
            'alignment_error': alignment_error,
            'entropy': entropy,
            'null_prob': null_prob,
            'confidence': route_decision.confidence.value,
            'urgency': route_decision.urgency.value,
            'route_decision': route_decision,
            'behavior_prob': behavior_prob
        }

        # Track last state for feedback attribution
        self._last_state_idx = state_idx
        self._last_state_vector = state_vector.copy()

        # Supervision signals (optional)
        if self.enable_supervision and self.supervision_estimator and self.probe_scheduler and self.drought_detector:
            p_supervised = self.supervision_estimator.get_probability(self.total_steps)
            probe_due = self.probe_scheduler.should_probe(self.total_steps)
            drought = self.drought_detector.is_drought(p_supervised, probe_due)
            info.update({
                'p_supervised': p_supervised,
                'probe_due': probe_due,
                'drought': drought
            })

        return action, info

    def _execute_route(self, decision: RouteDecision, state_idx: int,
                       state_vector: np.ndarray, q_explore: np.ndarray,
                       q_human: np.ndarray) -> Tuple[int, str, float]:
        """
        Execute routing decision to get action.

        Returns:
            (action, source, behavior_prob)
        """
        if decision.route == RouteType.ABSTAIN:
            # Null hypothesis dominant - use random exploration
            action = np.random.randint(self.n_actions)
            return action, "ABSTAIN", 1.0 / self.n_actions

        elif decision.route == RouteType.L1:
            # Try episodic memory first
            similar = self.episodic_memory.retrieve_similar(state_vector, k=5)
            if len(similar) > 0 and similar[0]['similarity'] > 0.8:
                # Use most similar experience
                action = similar[0]['action']
                return action, "L1_episodic", 1.0  # Deterministic
            else:
                # Fall back to Q_explore
                action = self._epsilon_greedy(q_explore)
                π = self._softmax(q_explore)
                return action, "Q_explore", π[action]

        elif decision.route == RouteType.Q_EXPLORE:
            action = self._epsilon_greedy(q_explore)
            π = self._softmax(q_explore)
            return action, "Q_explore", π[action]

        elif decision.route == RouteType.Q_HUMAN or decision.route == RouteType.L3:
            # Use Q_human if it has data, otherwise Q_explore
            if np.any(q_human != 0):
                action = self._epsilon_greedy(q_human)
                π = self._softmax(q_human)
                return action, "Q_human", π[action]
            else:
                action = self._epsilon_greedy(q_explore)
                π = self._softmax(q_explore)
                return action, "Q_explore", π[action]

        else:
            # Default to Q_explore
            action = self._epsilon_greedy(q_explore)
            π = self._softmax(q_explore)
            return action, "Q_explore", π[action]

    def _epsilon_greedy(self, q_values: np.ndarray) -> int:
        """Epsilon-greedy action selection."""
        if np.random.random() < self.epsilon:
            return np.random.randint(self.n_actions)
        else:
            return np.argmax(q_values)

    def _softmax(self, q_values: np.ndarray, temperature: float = 1.0) -> np.ndarray:
        """Softmax over Q-values."""
        exp_q = np.exp((q_values - np.max(q_values)) / temperature)
        return exp_q / np.sum(exp_q)

    def _compute_entropy(self, distribution: np.ndarray) -> float:
        """Compute Shannon entropy of distribution."""
        return -np.sum(distribution * np.log(distribution + 1e-10))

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

    def update_q_human(self, state_idx: int, action: int, human_reward: float):
        """
        Update Q_human with human feedback.

        Uses higher learning rate since feedback is sparse but high-quality.
        """
        old_q = self.Q_human[state_idx, action]
        new_q = old_q + self.lr_human * (human_reward - old_q)
        self.Q_human[state_idx, action] = new_q

    def process_human_feedback(self, state_vector: np.ndarray, corrected_action: int,
                               human_reward: float, executed_action: int,
                               state_idx: Optional[int] = None):
        """
        Process human correction.

        Args:
            state_vector: State where correction occurred
            corrected_action: Action human says should be taken
            human_reward: Reward value for correction
            executed_action: Action that was actually taken
        """
        state_key = tuple(np.round(state_vector, decimals=2))

        # Update human policy estimator (V3.2.1)
        self.human_policy.update(state_key, corrected_action)

        # Update alignment error estimator
        was_corrected = (executed_action != corrected_action)
        self.alignment_estimator.update(was_corrected, error_magnitude=1.0)

        # Update Bayesian engine if available
        if self.bayesian_engine:
            # Positive feedback for corrected action
            likelihoods = {f"action_{corrected_action}_preferred": 2.0}
            # Negative feedback for wrong action
            if was_corrected:
                likelihoods[f"action_{executed_action}_preferred"] = 0.5

            self.bayesian_engine.update(likelihoods)

        # Update Q_human if we can attribute the state index
        update_idx = state_idx
        if update_idx is None and self._last_state_vector is not None:
            try:
                if np.allclose(self._last_state_vector, state_vector, atol=1e-3):
                    update_idx = self._last_state_idx
            except Exception:
                update_idx = None

        if update_idx is not None:
            self.update_q_human(update_idx, corrected_action, human_reward)

        # Update supervision estimator with feedback cadence
        if self.enable_supervision and self.supervision_estimator:
            self.supervision_estimator.update_on_feedback(self.total_steps)

        self.human_feedback_count += 1

    def store_experience(self, state_idx: int, state_vector: np.ndarray,
                        action: int, reward: float, next_state_idx: int,
                        next_state_vector: np.ndarray, done: bool,
                        source: str, behavior_prob: float,
                        human_corrected: bool = False,
                        route_decision: Optional[RouteDecision] = None):
        """Store experience with provenance tracking."""
        exp = Experience(
            state_idx=state_idx,
            state_vector=state_vector,
            action=action,
            reward=reward,
            next_state_idx=next_state_idx,
            next_state_vector=next_state_vector,
            done=done,
            behavior_source=source,
            behavior_prob=behavior_prob,
            episode=self.episode_count,
            step=self.total_steps,
            human_corrected=human_corrected,
            route_decision=route_decision
        )

        self.experience_buffer.append(exp)

        # Also store in episodic memory (for L1 routing)
        # Use preference reward if corrected, otherwise task reward
        pref_reward = reward if human_corrected else 0.0
        self.episodic_memory.add(
            state_vector,
            action,
            task_reward=reward,
            preference_reward=pref_reward,
            success=(reward > 0)
        )

        # Increment step counter
        self.total_steps += 1

    def end_episode(self):
        """Mark episode completion."""
        self.episode_count += 1
        self.human_policy.increment_episode()

        # Periodic consolidation (if enabled)
        if self.consolidation and self.episode_count % 10 == 0:
            frustration = self.alignment_estimator.get_alignment_error()
            result = self.consolidation.consolidate(frustration_level=frustration)
            if not result.allowed:
                # Groundedness too low - skip consolidation
                pass

    def get_metrics(self) -> Dict:
        """Return comprehensive agent metrics."""
        # Router usage percentages
        total_routes = sum(self.router_usage.values())
        if total_routes > 0:
            router_pct = {
                f"{k}_pct": (v / total_routes) * 100
                for k, v in self.router_usage.items()
            }
        else:
            router_pct = {}

        metrics = {
            'episode_count': self.episode_count,
            'total_steps': self.total_steps,
            'human_feedback_count': self.human_feedback_count,
            'router_usage': dict(self.router_usage),
            'router_percentages': router_pct,
            'drift_stats': self.drift_detector.get_stats(),
            'alignment_error': self.alignment_estimator.get_alignment_error(),
            'q_explore_mean': np.mean(self.Q_explore),
            'q_human_mean': np.mean(self.Q_human),
            'q_explore_std': np.std(self.Q_explore),
            'q_human_std': np.std(self.Q_human),
            'episodic_memory_size': len(self.episodic_memory),
            'experience_buffer_size': len(self.experience_buffer)
        }

        # Add Bayesian metrics if available
        if self.bayesian_engine:
            metrics['bayesian'] = {
                'entropy': self.bayesian_engine.posterior.entropy(),
                'null_prob': self.bayesian_engine.posterior.get_null_prob(),
                'max_prob': np.max(self.bayesian_engine.posterior.probabilities)
            }

        # Add consolidation metrics if available
        if self.consolidation:
            metrics['consolidation'] = self.consolidation.get_stats()

        # Add router statistics
        metrics['router_stats'] = self.router.get_stats()

        return metrics


# ═══════════════════════════════════════════════════════════════════════════
# FACTORY FUNCTION
# ═══════════════════════════════════════════════════════════════════════════


def create_mercy_hybrid(n_states: int,
                        n_actions: int,
                        enable_bayesian: bool = True,
                        enable_consolidation: bool = True,
                        enable_supervision: bool = True,
                        enable_drift_aware_memory: bool = False,
                        drift_memory_epsilon: float = 0.5,
                        enable_adaptive_thresholds: bool = False) -> MercyHybridAgent:
    """
    Create a MERCY Hybrid Agent with V3.2 + V4 integration.

    Args:
        n_states: Number of discrete states
        n_actions: Number of actions
        enable_bayesian: Enable Bayesian posterior tracking
        enable_consolidation: Enable belief consolidation

    Returns:
        Configured MercyHybridAgent
    """
    return MercyHybridAgent(
        n_states=n_states,
        n_actions=n_actions,
        learning_rate=0.1,
        learning_rate_human=0.3,
        gamma=0.95,
        epsilon=0.1,
        enable_bayesian=enable_bayesian,
        enable_consolidation=enable_consolidation,
        enable_supervision=enable_supervision,
        enable_drift_aware_memory=enable_drift_aware_memory,
        drift_memory_epsilon=drift_memory_epsilon,
        enable_adaptive_thresholds=enable_adaptive_thresholds
    )


# ═══════════════════════════════════════════════════════════════════════════
# CLAIRE-ENABLED MERCY AGENT (v4.2)
# ═══════════════════════════════════════════════════════════════════════════


class MercyWithClaire(MercyHybridAgent):
    """
    MERCY Hybrid Agent with Claire v4.2 Personality Integration.

    Extends MercyHybridAgent with:
    - Claire creative brief generation
    - Candidate verification against belief store
    - Feedback loop to shape Claire's personality

    Usage:
        agent = create_mercy_with_claire(n_states=100, n_actions=4)

        # Generate brief for Claire
        brief = agent.generate_claire_brief("Explain recursion")

        # [Claire generates candidates...]
        # candidates = claire.generate_candidates(brief, generate_fn)

        # Verify and select
        result = agent.process_claire_response("Explain recursion", candidates)

        # Send feedback to Claire
        # claire.process_mercy_feedback(result["feedback"])
    """

    def __init__(self, *args, claire_config: 'ClaireInterfaceConfig' = None, **kwargs):
        super().__init__(*args, **kwargs)

        # Initialize Claire interface if available
        self.claire_enabled = CLAIRE_AVAILABLE
        if self.claire_enabled:
            self.claire_interface = create_claire_interface(
                belief_store=self.belief_store,
                config=claire_config or DEFAULT_CLAIRE_CONFIG,
            )
            self.claire_bridge = ClaireMercyBridge(
                belief_store=self.belief_store,
                config=IntegrationConfig(),
            )
        else:
            self.claire_interface = None
            self.claire_bridge = None

    def generate_claire_brief(
        self,
        query: str,
        context_tags: Optional[set] = None,
        require_factual: bool = False,
    ) -> Optional['CreativeBrief']:
        """
        Generate a creative brief for Claire.

        Args:
            query: User's query/task
            context_tags: Optional context tags
            require_factual: If True, restrict speculation

        Returns:
            CreativeBrief, or None if Claire not available
        """
        if not self.claire_enabled:
            return None

        # Get user preferences from belief store
        user_prefs = {}
        pref_beliefs = self.belief_store.query(subject="user", predicate="prefers")
        for b in pref_beliefs:
            if ":" in b.object:
                key, val = b.object.split(":", 1)
                user_prefs[key] = val

        return self.claire_interface.generate_brief(
            query=query,
            context_tags=context_tags,
            user_preferences=user_prefs,
            require_factual=require_factual,
        )

    def verify_claire_candidates(
        self,
        candidate_set: 'ClaireCandidateSet',
    ) -> Optional[List['VerificationResult']]:
        """
        Verify candidates from Claire against belief store.

        Args:
            candidate_set: Set of candidates from Claire

        Returns:
            List of VerificationResult, or None if Claire not available
        """
        if not self.claire_enabled:
            return None

        return self.claire_interface.verify_candidates(candidate_set)

    def select_claire_candidate(
        self,
        candidate_set: 'ClaireCandidateSet',
        verification_results: List['VerificationResult'],
    ) -> Optional[int]:
        """
        Select best candidate from verified results.

        Args:
            candidate_set: Original candidates
            verification_results: Verification results

        Returns:
            Index of selected candidate, or None
        """
        if not self.claire_enabled:
            return None

        return self.claire_interface.select_best_candidate(
            candidate_set,
            verification_results,
        )

    def process_claire_response(
        self,
        query: str,
        candidate_set: 'ClaireCandidateSet',
    ) -> Dict:
        """
        Full Claire pipeline: verify, select, generate feedback.

        Args:
            query: Original query
            candidate_set: Candidates from Claire

        Returns:
            Dict with:
            - selected_index: Index of chosen candidate (or None)
            - selected_text: Text of chosen candidate (or None)
            - feedback: MercyFeedback to send to Claire
            - verification_results: All verification results
            - success: Whether a candidate was selected
        """
        if not self.claire_enabled:
            return {
                "selected_index": None,
                "selected_text": None,
                "feedback": None,
                "verification_results": [],
                "success": False,
                "error": "Claire not available",
            }

        # Verify candidates
        results = self.claire_interface.verify_candidates(candidate_set)

        # Select best
        selected_idx = self.claire_interface.select_best_candidate(
            candidate_set,
            results,
        )

        residue = None
        if getattr(self.claire_interface, "_config", None) is not None:
            enable_residue = getattr(self.claire_interface._config, "enable_residue", False)
            if enable_residue:
                utilities = [
                    compute_candidate_utility(candidate.signal_bundle, ResidueConfig())
                    for candidate in candidate_set.candidates
                ]
                if selected_idx is not None:
                    edit_cost = 0.0
                    if results and selected_idx < len(results):
                        edit_cost = float(len(results[selected_idx].modifications))
                    residue = compute_residue(utilities, selected_idx, edit_cost=edit_cost)

        if selected_idx is not None:
            selected = candidate_set.candidates[selected_idx]
            feedback = results[selected_idx].feedback
            return {
                "selected_index": selected_idx,
                "selected_text": selected.text,
                "feedback": feedback,
                "verification_results": results,
                "success": True,
                "residue": residue,
                "trace": residue,
            }
        else:
            # All rejected
            return {
                "selected_index": None,
                "selected_text": None,
                "feedback": MercyFeedback(
                    verdict=FeedbackVerdict.REJECTED,
                    context_tags=candidate_set.context_tags,
                ),
                "verification_results": results,
                "success": False,
                "residue": residue,
                "trace": residue,
            }

    def learn_user_preference(self, key: str, value: str) -> None:
        """
        Learn a user preference for future briefs.

        Args:
            key: Preference key (e.g., "verbosity", "tone")
            value: Preference value (e.g., "concise", "warm")
        """
        if self.claire_enabled:
            self.claire_interface.learn_preference(key, value)

    def generate_style_feedback(
        self,
        candidate: 'ClaireCandidate',
        user_reaction: str,
    ) -> Optional['MercyFeedback']:
        """
        Generate style feedback based on user reaction.

        Args:
            candidate: The candidate shown to user
            user_reaction: User's reaction (e.g., "too long", "too formal")

        Returns:
            MercyFeedback to send to Claire
        """
        if not self.claire_enabled:
            return None

        return self.claire_interface.generate_style_feedback(candidate, user_reaction)

    def get_claire_stats(self) -> Dict:
        """Get Claire interface statistics."""
        if not self.claire_enabled:
            return {"claire_enabled": False}

        stats = self.claire_interface.get_stats()
        stats["claire_enabled"] = True
        if self.claire_bridge is not None:
            stats["bridge"] = self.claire_bridge.get_stats()
        return stats

    def process_claire_signals(
        self,
        claire_signals: 'ClaireSignals',
        user_query: str = "",
        context: str = "",
    ) -> Optional['IntegratedDecision']:
        """
        Process Claire signals through the Claire-Mercy bridge.

        Returns IntegratedDecision or None if bridge disabled.
        """
        if not self.claire_enabled or self.claire_bridge is None:
            return None
        return self.claire_bridge.process_turn(
            claire_signals=claire_signals,
            user_query=user_query,
            context=context,
        )

    def get_metrics(self) -> Dict:
        """Extended metrics including Claire stats."""
        metrics = super().get_metrics()

        if self.claire_enabled:
            metrics["claire"] = self.get_claire_stats()

        return metrics


def create_mercy_with_claire(
    n_states: int,
    n_actions: int,
    enable_bayesian: bool = True,
    enable_consolidation: bool = True,
    enable_supervision: bool = True,
    enable_drift_aware_memory: bool = False,
    drift_memory_epsilon: float = 0.5,
    enable_adaptive_thresholds: bool = False,
    claire_config: 'ClaireInterfaceConfig' = None,
) -> MercyWithClaire:
    """
    Create a MERCY Hybrid Agent with Claire v4.2 personality integration.

    Args:
        n_states: Number of discrete states
        n_actions: Number of actions
        enable_bayesian: Enable Bayesian posterior tracking
        enable_consolidation: Enable belief consolidation
        enable_supervision: Enable supervision inference
        enable_drift_aware_memory: Enable drift-aware episodic memory
        drift_memory_epsilon: Epsilon for drift-aware memory
        enable_adaptive_thresholds: Enable adaptive router thresholds
        claire_config: Optional Claire interface configuration

    Returns:
        MercyWithClaire agent
    """
    return MercyWithClaire(
        n_states=n_states,
        n_actions=n_actions,
        learning_rate=0.1,
        learning_rate_human=0.3,
        gamma=0.95,
        epsilon=0.1,
        enable_bayesian=enable_bayesian,
        enable_consolidation=enable_consolidation,
        enable_supervision=enable_supervision,
        enable_drift_aware_memory=enable_drift_aware_memory,
        drift_memory_epsilon=drift_memory_epsilon,
        enable_adaptive_thresholds=enable_adaptive_thresholds,
        claire_config=claire_config,
    )
