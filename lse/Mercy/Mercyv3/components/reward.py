"""
Intrinsic Reward System for Mercy V3.1

Mercy's rewards come from WITHIN, not from external task goals.
This aligns with the IRL/CIRL philosophy where the robot:
1. Starts with intrinsic motivation (curiosity, learning drive)
2. Learns what's valuable from human feedback
3. External task rewards are OPTIONAL (for benchmarking only)

Key Principle: The robot should be curious and learning-driven by default,
then align with human values through interaction.
"""

import numpy as np
from typing import Dict, Optional
from dataclasses import dataclass


@dataclass
class RewardSignal:
    """A single reward component with metadata."""
    name: str
    value: float
    source: str  # 'intrinsic', 'learned', 'meta'
    
    def __repr__(self):
        return f"{self.name}: {self.value:.3f} ({self.source})"


class IntrinsicRewardComputer:
    """
    Computes intrinsic rewards from Mercy's cognitive state.
    
    Intrinsic rewards drive autonomous exploration and learning
    BEFORE any human feedback is received.
    
    Components:
    1. Novelty Reward - Curiosity drive (explore new states)
    2. Information Gain Reward - Learning drive (reduce uncertainty)
    3. Coherence Reward - Stability drive (predictable world model)
    4. Competence Reward - Skill acquisition (LAP improvement)
    """
    
    def __init__(self, 
                 novelty_scale: float = 1.0,
                 info_gain_scale: float = 0.5,
                 coherence_scale: float = 0.3,
                 competence_scale: float = 0.2):
        """
        Args:
            novelty_scale: Weight for curiosity drive
            info_gain_scale: Weight for learning drive
            coherence_scale: Weight for stability drive
            competence_scale: Weight for skill acquisition drive
        """
        self.novelty_scale = novelty_scale
        self.info_gain_scale = info_gain_scale
        self.coherence_scale = coherence_scale
        self.competence_scale = competence_scale
        
        # Track baselines for normalization
        self.novelty_baseline = 0.1
        self.info_gain_baseline = 0.01
        self.coherence_baseline = 0.5
    
    def compute(self, cognitive_state: Dict) -> Dict[str, RewardSignal]:
        """
        Compute intrinsic rewards from cognitive metrics.
        
        Args:
            cognitive_state: {
                'novelty': float,           # From CognitiveMetrics
                'confidence': float,        # From CognitiveMetrics
                'coherence': float,         # From CognitiveMetrics
                'information_gain': float,  # From EKF innovation
                'lap': float,               # From LAPTracker
                'theta_uncertainty': float  # From Mercy (IRL)
            }
        
        Returns:
            Dict of RewardSignal objects
        """
        rewards = {}
        
        # 1. NOVELTY REWARD - Curiosity Drive
        # High novelty = interesting situation = positive reward
        novelty = cognitive_state.get('novelty', 0.0)
        novelty_normalized = np.clip(novelty / self.novelty_baseline, 0, 2.0)
        novelty_reward = novelty_normalized * self.novelty_scale
        
        rewards['novelty'] = RewardSignal(
            name='novelty',
            value=float(novelty_reward),
            source='intrinsic'
        )
        
        # 2. INFORMATION GAIN REWARD - Learning Drive
        # Reducing uncertainty about the world = positive reward
        info_gain = cognitive_state.get('information_gain', 0.0)
        info_gain_normalized = np.clip(info_gain / self.info_gain_baseline, 0, 2.0)
        info_gain_reward = info_gain_normalized * self.info_gain_scale
        
        rewards['information_gain'] = RewardSignal(
            name='information_gain',
            value=float(info_gain_reward),
            source='intrinsic'
        )
        
        # 3. COHERENCE REWARD - Stability Drive
        # Predictable world model = positive reward
        coherence = cognitive_state.get('coherence', 0.5)
        coherence_normalized = coherence / self.coherence_baseline
        coherence_reward = coherence_normalized * self.coherence_scale
        
        rewards['coherence'] = RewardSignal(
            name='coherence',
            value=float(coherence_reward),
            source='intrinsic'
        )
        
        # 4. COMPETENCE REWARD - Skill Acquisition Drive
        # LAP indicates "importance" of situation for learning
        lap = cognitive_state.get('lap', 0.0)
        # High LAP situations are opportunities for growth
        competence_reward = np.clip(lap, 0, 2.0) * self.competence_scale
        
        rewards['competence'] = RewardSignal(
            name='competence',
            value=float(competence_reward),
            source='intrinsic'
        )
        
        return rewards


class LearnedRewardComputer:
    """
    Computes rewards learned from human feedback (IRL/CIRL).
    
    This is Mercy's core: learning what humans value from interactions.
    The reward function θ^T φ(s,a) is learned online through queries.
    """
    
    def __init__(self, mercy_belief_model):
        """
        Args:
            mercy_belief_model: Reference to MercyAligned instance
        """
        self.mercy = mercy_belief_model
    
    def compute(self, state: np.ndarray, action: int) -> Dict[str, RewardSignal]:
        """
        Compute learned reward from current belief about human preferences.
        
        Args:
            state: Robot state vector
            action: Action taken
            
        Returns:
            Dict of RewardSignal objects
        """
        rewards = {}
        
        # Get learned reward from IRL model
        # This is θ^T φ(s,a) - the robot's current belief about value
        if hasattr(self.mercy, '_estimate_value_uncertainty'):
            estimated_value, uncertainty = self.mercy._estimate_value_uncertainty(action)
            
            # Learned reward signal
            rewards['human_preference'] = RewardSignal(
                name='human_preference',
                value=float(estimated_value),
                source='learned'
            )
            
            # Uncertainty penalty - high uncertainty means we should explore/query
            # (This creates natural exploration drive)
            uncertainty_penalty = -uncertainty * 0.1
            rewards['epistemic_bonus'] = RewardSignal(
                name='epistemic_bonus',
                value=float(uncertainty_penalty),
                source='learned'
            )
        
        return rewards


class MetaRewardComputer:
    """
    Computes meta-rewards for learning progress itself.
    
    These rewards encourage the robot to:
    - Reduce uncertainty about human preferences
    - Improve confidence over time
    - Successfully resolve queries
    """
    
    def __init__(self):
        self.last_theta_uncertainty = None
        self.last_confidence = None
    
    def compute(self, cognitive_state: Dict, 
                query_resolved: bool = False) -> Dict[str, RewardSignal]:
        """
        Compute meta-rewards for learning progress.
        
        Args:
            cognitive_state: Current cognitive metrics
            query_resolved: Whether a query was just resolved by human
            
        Returns:
            Dict of RewardSignal objects
        """
        rewards = {}
        
        # 1. UNCERTAINTY REDUCTION REWARD
        # Reward for learning about human preferences
        theta_uncertainty = cognitive_state.get('theta_uncertainty', 1.0)
        
        if self.last_theta_uncertainty is not None:
            uncertainty_reduction = self.last_theta_uncertainty - theta_uncertainty
            if uncertainty_reduction > 0:
                rewards['learning_progress'] = RewardSignal(
                    name='learning_progress',
                    value=float(uncertainty_reduction * 5.0),
                    source='meta'
                )
        
        self.last_theta_uncertainty = theta_uncertainty
        
        # 2. CONFIDENCE IMPROVEMENT REWARD
        # Reward for becoming more confident in predictions
        confidence = cognitive_state.get('confidence', 0.0)
        
        if self.last_confidence is not None:
            confidence_gain = confidence - self.last_confidence
            if confidence_gain > 0:
                rewards['confidence_gain'] = RewardSignal(
                    name='confidence_gain',
                    value=float(confidence_gain * 2.0),
                    source='meta'
                )
        
        self.last_confidence = confidence
        
        # 3. QUERY RESOLUTION REWARD
        # Big reward for successfully learning from human
        if query_resolved:
            rewards['query_success'] = RewardSignal(
                name='query_success',
                value=2.0,
                source='meta'
            )
        
        return rewards


class MercyRewardSystem:
    """
    Complete reward system for Mercy V3.1.
    
    Integrates:
    - Intrinsic rewards (curiosity, learning, coherence)
    - Learned rewards (human preferences from IRL)
    - Meta rewards (learning progress)
    
    Philosophy:
    1. Robot starts curious and exploratory (intrinsic)
    2. Learns human values through interaction (learned)
    3. Gets rewarded for improving alignment (meta)
    4. External task rewards are OPTIONAL (for testing only)
    """
    
    def __init__(self, mercy_belief_model,
                 use_intrinsic: bool = True,
                 use_learned: bool = True,
                 use_meta: bool = True,
                 intrinsic_weight: float = 1.0,
                 learned_weight: float = 1.0,
                 meta_weight: float = 0.5):
        """
        Args:
            mercy_belief_model: Reference to MercyAligned instance
            use_intrinsic: Enable intrinsic motivation
            use_learned: Enable learned rewards (IRL)
            use_meta: Enable meta-learning rewards
            intrinsic_weight: Scale for intrinsic rewards
            learned_weight: Scale for learned rewards
            meta_weight: Scale for meta rewards
        """
        self.intrinsic_computer = IntrinsicRewardComputer() if use_intrinsic else None
        self.learned_computer = LearnedRewardComputer(mercy_belief_model) if use_learned else None
        self.meta_computer = MetaRewardComputer() if use_meta else None
        
        self.intrinsic_weight = intrinsic_weight
        self.learned_weight = learned_weight
        self.meta_weight = meta_weight
        
        # Track all reward signals for debugging
        self.last_signals = {}
    
    def compute_reward(self, cognitive_state: Dict, action: int,
                      query_resolved: bool = False) -> float:
        """
        Compute total reward from all sources.
        
        Args:
            cognitive_state: Current cognitive metrics
            action: Action taken
            query_resolved: Whether query was just resolved
            
        Returns:
            total_reward: float
        """
        all_signals = {}
        
        # Compute intrinsic rewards
        if self.intrinsic_computer:
            intrinsic_signals = self.intrinsic_computer.compute(cognitive_state)
            for name, signal in intrinsic_signals.items():
                signal.value *= self.intrinsic_weight
                all_signals[name] = signal
        
        # Compute learned rewards (IRL)
        if self.learned_computer:
            state = cognitive_state.get('state', np.zeros(5))
            learned_signals = self.learned_computer.compute(state, action)
            for name, signal in learned_signals.items():
                signal.value *= self.learned_weight
                all_signals[name] = signal
        
        # Compute meta rewards
        if self.meta_computer:
            meta_signals = self.meta_computer.compute(cognitive_state, query_resolved)
            for name, signal in meta_signals.items():
                signal.value *= self.meta_weight
                all_signals[name] = signal
        
        # Sum all rewards
        total_reward = sum(signal.value for signal in all_signals.values())
        
        # Store for diagnostics
        self.last_signals = all_signals
        
        return float(total_reward)
    
    def get_diagnostics(self) -> Dict:
        """Get breakdown of reward components."""
        return {
            'total': sum(s.value for s in self.last_signals.values()),
            'by_source': {
                'intrinsic': sum(s.value for s in self.last_signals.values() if s.source == 'intrinsic'),
                'learned': sum(s.value for s in self.last_signals.values() if s.source == 'learned'),
                'meta': sum(s.value for s in self.last_signals.values() if s.source == 'meta'),
            },
            'signals': {name: signal.value for name, signal in self.last_signals.items()}
        }
    
    def reset(self):
        """Reset meta-learning trackers."""
        if self.meta_computer:
            self.meta_computer.last_theta_uncertainty = None
            self.meta_computer.last_confidence = None


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def create_intrinsic_only_reward(mercy_belief_model):
    """
    Create reward system with ONLY intrinsic motivation.
    
    Use this for pure exploration before any human feedback.
    """
    return MercyRewardSystem(
        mercy_belief_model,
        use_intrinsic=True,
        use_learned=False,
        use_meta=False,
        intrinsic_weight=1.0
    )


def create_aligned_reward(mercy_belief_model):
    """
    Create full reward system for aligned behavior.
    
    Balances intrinsic drives with learned human preferences.
    """
    return MercyRewardSystem(
        mercy_belief_model,
        use_intrinsic=True,
        use_learned=True,
        use_meta=True,
        intrinsic_weight=0.3,  # Reduced as human preferences dominate
        learned_weight=1.0,     # Primary signal
        meta_weight=0.5         # Encourage learning progress
    )


def create_bootstrap_reward(mercy_belief_model):
    """
    Create reward for initial learning phase.
    
    High intrinsic motivation to explore, with learning rewards
    to guide towards valuable interactions.
    """
    return MercyRewardSystem(
        mercy_belief_model,
        use_intrinsic=True,
        use_learned=True,
        use_meta=True,
        intrinsic_weight=1.0,   # Strong exploration
        learned_weight=0.5,     # Weak initial preferences
        meta_weight=1.0         # Encourage active learning
    )


# ============================================================================
# INTEGRATION WITH BRAIN LOOP
# ============================================================================

def integrate_with_mercy_brain_loop():
    """
    Example integration code for brain_loop.py
    
    This shows how to use intrinsic rewards instead of task rewards.
    """
    example_code = """
# In brain_loop.py __init__:

from components.reward import create_bootstrap_reward

def __init__(self, body_loop, memory=None, n_actions=5, user_id="robot"):
        # ... existing init ...
        
    # Use intrinsic reward system instead of task reward
    self.reward_system = create_bootstrap_reward(self.mercy)
    
    # Track query resolutions
    self.query_just_resolved = False


# In brain_loop.py run() method:
    
    def run(self):
        rate = Rate(5)
        
        while not self.shutdown_flag:
        # ... get feedback from body ...
        
        # Build cognitive state for reward computation
        cognitive_state = {
            'state': feedback['state'],
            'novelty': feedback.get('novelty', 0.0),
            'confidence': feedback.get('confidence', 0.0),
            'coherence': feedback.get('coherence', 0.0),
            'information_gain': feedback.get('information_gain', 0.0),
            'lap': self.mercy.lap_tracker.get_diagnostics()['current_lap'],
            'theta_uncertainty': self.mercy.diagnostics['theta_uncertainty']
        }
        
        # Get action from Mercy
        result = self.mercy.interact(context, feedback=None)
        action = result['action']
        
        # Compute INTRINSIC reward (not task reward!)
        reward = self.reward_system.compute_reward(
            cognitive_state, 
            action,
            query_resolved=self.query_just_resolved
        )
        
        # Learn from intrinsic reward
            self.mercy.learn(action, reward)
            
        # Reset query flag
        self.query_just_resolved = False
        
        rate.sleep()


# When query is resolved:

def handle_human_response(self, human_choice):
    # ... update beliefs from human feedback ...
    
    # Mark query as resolved for meta-reward
    self.query_just_resolved = True
"""
    return example_code


# ============================================================================
# USAGE EXAMPLE
# ============================================================================

if __name__ == '__main__':
    print("\n" + "="*70)
    print("MERCY V3.1 - INTRINSIC REWARD SYSTEM")
    print("="*70)
    
    print("\nPhilosophy:")
    print("1. Robot starts curious (intrinsic motivation)")
    print("2. Learns what's valuable from human feedback (IRL)")
    print("3. Task rewards are OPTIONAL (for benchmarking only)")
    print("4. Starts autonomous via intrinsic rewards")
    print("5. Becomes aligned via learned rewards")
    
    print("\n" + "-"*70)
    print("REWARD SOURCES")
    print("-"*70)
    
    print("\nINTRINSIC (Built-in drives):")
    print("  - Novelty: Curiosity about new states")
    print("  - Information Gain: Learning drive")
    print("  - Coherence: Stability preference")
    print("  - Competence: Skill acquisition (LAP)")
    
    print("\nLEARNED (From human):")
    print("  - Human Preference: θ^T φ(s,a) from IRL")
    print("  - Epistemic Bonus: Exploration when uncertain")
    
    print("\nMETA (Learning progress):")
    print("  - Learning Progress: Reducing θ uncertainty")
    print("  - Confidence Gain: Improving predictions")
    print("  - Query Success: Resolved human feedback")
    
    print("\n" + "-"*70)
    print("INTEGRATION EXAMPLE")
    print("-"*70)
    print(integrate_with_mercy_brain_loop())
