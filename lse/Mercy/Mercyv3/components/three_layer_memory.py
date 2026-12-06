"""
Three-Layer Memory System
==========================

Biologically-inspired memory architecture with forgetting:

Layer 0: Episodic Memory (Fast, Forgetful)
  - Raw experience stream with decay (λ=0.997)
  - Most experiences fade quickly
  - High-LAP events persist longer via initial strength
  - Automatic pruning (strength < threshold)

Layer 1: Scar Memory (Sparse, Strong)
  - Promoted episodes (LAP > 0.35 or negation events)
  - Slower decay (λ=0.9995)
  - Reconsolidation: accessed scars strengthen
  - Prevents trauma prison via eventual decay

Layer 2: Self-Performance Model (Slow, Identity)
  - Statistical abstractions outlive memories
  - Identity vector (who I am)
  - Success profiles, value drift tracking
  - Persists even when source memories forgotten

Key Benefits:
  ✅ Functional forgetting (details fade, patterns persist)
  ✅ Trauma recovery (old traumas decay naturally)
  ✅ Fast adaptation (recency bias for preference shifts)
  ✅ Negation-event compatible (no oscillation)
  ✅ Memory efficient (bounded growth via decay)

Integration:
  Drop-in replacement for HybridMemory in stable_mercy2.py
  Compatible with existing LAP tracker
  Ready for negation events integration
"""

import numpy as np
from typing import List, Dict, Optional
from dataclasses import dataclass, field


# ============================================================================
# LAYER 0: EPISODIC MEMORY
# ============================================================================

@dataclass
class Episode:
    """Single experience with intrinsic importance weighting."""

    time: int
    state: np.ndarray
    action: int
    reward_intrinsic: float
    reward_human: Optional[float]
    lap: float
    negation_flag: bool
    tags: List[str]
    strength: float = field(default=0.0, init=False)

    def __post_init__(self):
        """Initialize strength based on intrinsic signals."""
        # Base strength
        self.strength = 1.0

        # Boost based on intrinsic importance
        self.strength += 2.0 * abs(self.reward_intrinsic)
        self.strength += 5.0 * abs(self.reward_human or 0.0)
        self.strength += 3.0 * self.lap
        self.strength += 10.0 * float(self.negation_flag)


class EpisodicMemory:
    """
    Raw episodes with time-based decay.

    Properties:
    - Decay rate: λ=0.997 (aggressive enough to prevent unbounded growth)
    - Soft cap: 3000 (prune weakest when exceeded)
    - Hard cap: 5000 (never exceed, emergency pruning)
    - Decay interval: Every 10 steps
    - Strength threshold: 0.01 (delete below this)
    """

    # Hyperparameters
    SOFT_CAPACITY = 3000
    HARD_CAPACITY = 5000
    DECAY_RATE = 0.997
    DECAY_INTERVAL = 10
    MIN_STRENGTH = 0.01

    def __init__(
        self,
        soft_capacity: int = 3000,
        hard_capacity: int = 5000,
        decay_rate: float = 0.997
    ):
        self.episodes: List[Episode] = []
        self.soft_capacity = soft_capacity
        self.hard_capacity = hard_capacity
        self.decay_rate = decay_rate

        self.tick_count = 0

    def add(self, episode: Episode) -> None:
        """Add new episode with automatic capacity management."""
        self.episodes.append(episode)

        # Soft pruning: Keep strongest if over soft cap
        if len(self.episodes) > self.soft_capacity:
            self.episodes.sort(key=lambda e: e.strength, reverse=True)
            self.episodes = self.episodes[:self.soft_capacity]

        # Hard pruning: Emergency cap
        if len(self.episodes) > self.hard_capacity:
            self.episodes = self.episodes[:self.hard_capacity]

    def decay(self) -> None:
        """Decay strength of all episodes."""
        for episode in self.episodes:
            episode.strength *= self.decay_rate

        # Remove very weak episodes
        self.episodes = [e for e in self.episodes if e.strength > self.MIN_STRENGTH]

    def step(self) -> None:
        """Called every timestep to trigger periodic decay."""
        self.tick_count += 1
        if self.tick_count % self.DECAY_INTERVAL == 0:
            self.decay()

    def sample(self, batch_size: int) -> List[Episode]:
        """Sample proportional to strength (importance sampling)."""
        if len(self.episodes) == 0:
            return []

        # Calculate sampling probabilities
        strengths = np.array([e.strength for e in self.episodes])
        probs = strengths / np.sum(strengths)

        # Sample without replacement
        indices = np.random.choice(
            len(self.episodes),
            size=min(batch_size, len(self.episodes)),
            p=probs,
            replace=False
        )

        return [self.episodes[i] for i in indices]

    def __len__(self) -> int:
        return len(self.episodes)

    def get_diagnostics(self) -> Dict:
        """Get episodic memory diagnostics."""
        if len(self.episodes) > 0:
            strengths = [e.strength for e in self.episodes]
            avg_strength = np.mean(strengths)
            max_strength = np.max(strengths)
            min_strength = np.min(strengths)
        else:
            avg_strength = 0.0
            max_strength = 0.0
            min_strength = 0.0

        return {
            'size': len(self.episodes),
            'soft_capacity': self.soft_capacity,
            'hard_capacity': self.hard_capacity,
            'avg_strength': avg_strength,
            'max_strength': max_strength,
            'min_strength': min_strength,
            'utilization': len(self.episodes) / self.soft_capacity,
        }


# ============================================================================
# LAYER 1: SCAR MEMORY
# ============================================================================

@dataclass
class Scar:
    """
    Promoted episode - important enough to preserve longer.

    Properties:
    - Contains original episode
    - Slower decay than episodes
    - Reconsolidation: accessing strengthens it
    - Eventually fades (prevents trauma prison)
    """

    origin_episode: Episode
    strength: float
    consolidation_count: int = 0


class ScarMemory:
    """
    Flashbulb memories with very slow decay.

    Properties:
    - Promotion threshold: LAP > 0.35 or negation_flag=True
    - Decay rate: λ=0.9995 (much slower than episodes)
    - Reconsolidation: Accessed scars get 10% strength boost
    - Capacity: 100 scars maximum
    - Strength threshold: 0.1 (delete below this)
    """

    # Hyperparameters
    CAPACITY = 100
    LAP_THRESHOLD = 0.20  # Lowered from 0.35 (0.25 was still too strict)
    DECAY_RATE = 0.9995
    MIN_STRENGTH = 0.1
    RECONSOLIDATION_BOOST = 1.1
    MAX_STRENGTH = 100.0

    def __init__(
        self,
        capacity: int = 100,
        lap_threshold: float = 0.20,  # Lowered from 0.35 for reliable scar creation
        decay_rate: float = 0.9995
    ):
        self.scars: List[Scar] = []
        self.capacity = capacity
        self.lap_threshold = lap_threshold
        self.decay_rate = decay_rate

        # Statistics
        self.total_promotions = 0
        self.total_accesses = 0

    def promote_from_episode(self, episode: Episode) -> Optional[Scar]:
        """
        Promote episode to scar if important enough.

        Promotion criteria:
        - LAP > threshold (0.20 = high novelty/uncertainty)
        - OR negation_flag = True (negation events always promoted)
        """
        if episode.lap < self.lap_threshold and not episode.negation_flag:
            return None  # Not important enough

        # Create scar
        scar = Scar(
            origin_episode=episode,
            strength=episode.strength,
            consolidation_count=0
        )

        self.scars.append(scar)
        self.total_promotions += 1

        # Prune if over capacity (keep strongest)
        if len(self.scars) > self.capacity:
            self.scars.sort(key=lambda s: s.strength, reverse=True)
            self.scars = self.scars[:self.capacity]

        return scar

    def access(self, scar: Scar) -> None:
        """
        Reconsolidation: strengthen accessed scar.

        Biological insight: Recalled memories get reconsolidated stronger.
        This prevents important memories from fading too quickly.
        """
        scar.consolidation_count += 1
        scar.strength *= self.RECONSOLIDATION_BOOST
        scar.strength = min(scar.strength, self.MAX_STRENGTH)

        self.total_accesses += 1

    def decay(self) -> None:
        """Decay scars (much slower than episodes)."""
        for scar in self.scars:
            scar.strength *= self.decay_rate

        # Remove very weak scars
        self.scars = [s for s in self.scars if s.strength > self.MIN_STRENGTH]

    def sample(self, batch_size: int) -> List[Episode]:
        """
        Sample scar origins proportional to strength.

        Side effect: Reconsolidation (accessed scars strengthen).
        """
        if len(self.scars) == 0:
            return []

        # Calculate sampling probabilities
        strengths = np.array([s.strength for s in self.scars])
        probs = strengths / np.sum(strengths)

        # Sample without replacement
        indices = np.random.choice(
            len(self.scars),
            size=min(batch_size, len(self.scars)),
            p=probs,
            replace=False
        )

        sampled_scars = [self.scars[i] for i in indices]

        # Reconsolidation: strengthen accessed scars
        for scar in sampled_scars:
            self.access(scar)

        # Return origin episodes
        return [s.origin_episode for s in sampled_scars]

    def __len__(self) -> int:
        return len(self.scars)

    def get_diagnostics(self) -> Dict:
        """Get scar memory diagnostics."""
        if len(self.scars) > 0:
            strengths = [s.strength for s in self.scars]
            consolidations = [s.consolidation_count for s in self.scars]
            avg_strength = np.mean(strengths)
            max_strength = np.max(strengths)
            avg_consolidations = np.mean(consolidations)
        else:
            avg_strength = 0.0
            max_strength = 0.0
            avg_consolidations = 0.0

        return {
            'size': len(self.scars),
            'capacity': self.capacity,
            'avg_strength': avg_strength,
            'max_strength': max_strength,
            'total_promotions': self.total_promotions,
            'total_accesses': self.total_accesses,
            'avg_consolidations': avg_consolidations,
            'utilization': len(self.scars) / self.capacity,
        }


# ============================================================================
# LAYER 2: SELF-PERFORMANCE MODEL (SPM)
# ============================================================================

class SelfPerformanceModel:
    """
    Statistical abstraction layer - identity that outlives memories.

    Properties:
    - Identity vector: Abstract representation of "who I am"
    - Success profiles: Performance on different task types
    - Value drift: How preferences evolve over time
    - Slow update: α=0.05 (identity changes gradually)

    Key insight: Even if individual memories fade, the PATTERN persists.
    "I forgot the specific day, but I know I'm good at X and scared of Y"
    """

    # Hyperparameters
    IDENTITY_DIM = 10
    UPDATE_INTERVAL = 100
    LEARNING_RATE = 0.05

    def __init__(self, identity_dim: int = 10):
        self.identity_dim = identity_dim

        # Identity abstraction
        self.identity_vector = np.zeros(identity_dim)

        # Success profiles (task-specific performance)
        self.success_profiles: Dict[str, float] = {}

        # Value drift tracking
        self.value_drift_history: List[float] = []

        # Update tracking
        self.update_count = 0

    def update_from_scars(self, scars: List[Scar]) -> None:
        """
        Extract statistical patterns from scars.

        Even if scars later fade, the extracted patterns persist in identity.
        This is how "who I am" outlives "what I remember".
        """
        if len(scars) == 0:
            return

        # Extract features from scars
        features_list = []
        for scar in scars:
            feat = self._extract_features(scar)
            features_list.append(feat)

        # Compute mean features
        mean_features = np.mean(features_list, axis=0)

        # Slow drift toward mean (identity changes gradually)
        self.identity_vector = (
            (1.0 - self.LEARNING_RATE) * self.identity_vector +
            self.LEARNING_RATE * mean_features
        )

        # Update success profiles by tag
        self._update_success_profiles(scars)

        self.update_count += 1

    def _extract_features(self, scar: Scar) -> np.ndarray:
        """
        Extract abstract features from scar.

        Features encode high-level patterns:
        - Risk-taking tendency
        - Caution level
        - Performance quality
        - Emotional valence
        - etc.
        """
        feat = np.zeros(self.identity_dim)

        ep = scar.origin_episode

        # Feature 0: Risk-taking (high rewards sought)
        feat[0] = ep.reward_intrinsic / 10.0

        # Feature 1: Performance quality (human rewards)
        feat[1] = (ep.reward_human or 0.0) / 5.0

        # Feature 2: Learning intensity (LAP)
        feat[2] = ep.lap

        # Feature 3: Trauma experience (negation events)
        feat[3] = float(ep.negation_flag)

        # Feature 4: Memory strength (how important this was)
        feat[4] = np.log1p(scar.strength) / 10.0

        # Features 5-9: Reserved for future expansion

        return feat

    def _update_success_profiles(self, scars: List[Scar]) -> None:
        """Update task-specific success profiles."""
        # Group scars by tags
        tag_groups: Dict[str, List[Scar]] = {}
        for scar in scars:
            for tag in scar.origin_episode.tags:
                if tag not in tag_groups:
                    tag_groups[tag] = []
                tag_groups[tag].append(scar)

        # Compute average performance per tag
        for tag, scar_list in tag_groups.items():
            rewards = [s.origin_episode.reward_intrinsic for s in scar_list]
            avg_reward = np.mean(rewards)

            # Slow drift
            if tag in self.success_profiles:
                self.success_profiles[tag] = (
                    0.9 * self.success_profiles[tag] +
                    0.1 * avg_reward
                )
            else:
                self.success_profiles[tag] = avg_reward

    def get_diagnostics(self) -> Dict:
        """Get SPM diagnostics."""
        return {
            'identity_vector': self.identity_vector.tolist(),
            'success_profiles': self.success_profiles.copy(),
            'update_count': self.update_count,
            'identity_magnitude': float(np.linalg.norm(self.identity_vector)),
        }


# ============================================================================
# UNIFIED THREE-LAYER MEMORY
# ============================================================================

class ThreeLayerMemory:
    """
    Complete three-layer memory system.

    Usage (drop-in replacement for HybridMemory):

        memory = ThreeLayerMemory()

        # Add experience
        memory.add(experience_dict, lap=0.5)

        # Sample for learning
        batch = memory.sample(batch_size=4)

        # Step (triggers decay)
        memory.step()

        # Get diagnostics
        stats = memory.get_diagnostics()
    """

    SPM_UPDATE_INTERVAL = 100

    def __init__(self):
        """Initialize three-layer memory."""
        self.episodic = EpisodicMemory(
            soft_capacity=3000,
            hard_capacity=5000,
            decay_rate=0.997
        )

        self.scar = ScarMemory(
            capacity=100,
            lap_threshold=0.20,  # Lowered for reliable scar creation
            decay_rate=0.9995
        )

        self.spm = SelfPerformanceModel(identity_dim=10)

        # Tracking
        self.tick_count = 0
        self.episode_count = 0

    def add(self, experience: Dict, lap: float) -> None:
        """
        Add experience to memory.

        Args:
            experience: Dict with {state, action, reward, human_reward, tags, ...}
            lap: Learning Adaptive Pressure (importance signal)
        """
        # Create episode
        episode = Episode(
            time=experience.get('time', self.tick_count),
            state=experience.get('state', np.zeros(4)),
            action=experience.get('action', 0),
            reward_intrinsic=experience.get('reward', 0.0),
            reward_human=experience.get('human_reward', None),
            lap=lap,
            negation_flag=experience.get('negation', False),
            tags=experience.get('tags', [])
        )

        # Add to episodic memory
        self.episodic.add(episode)

        # Try to promote to scar (if LAP high enough)
        self.scar.promote_from_episode(episode)

        # Tick
        self.tick_count += 1

    def sample(self, batch_size: int = 4) -> List[Dict]:
        """
        Sample mixed batch from episodic and scars.

        Strategy:
        - 50% from episodic (recent, diverse)
        - 50% from scars (important, consolidated)

        Returns:
            List of experience dicts compatible with existing code
        """
        batch = []

        # Sample from episodic
        n_episodic = batch_size // 2
        episodic_samples = self.episodic.sample(n_episodic)
        batch.extend([self._episode_to_dict(e) for e in episodic_samples])

        # Sample from scars (with reconsolidation)
        n_scars = batch_size - len(batch)
        scar_samples = self.scar.sample(n_scars)
        batch.extend([self._episode_to_dict(e) for e in scar_samples])

        return batch

    def step(self) -> None:
        """
        Step memory systems (triggers decay).

        Call this every timestep or every N timesteps.
        """
        # Decay episodic
        self.episodic.step()

        # Decay scars
        self.scar.decay()

        # Update SPM periodically
        if self.tick_count % self.SPM_UPDATE_INTERVAL == 0:
            self.spm.update_from_scars(self.scar.scars)

    def step_episode(self) -> None:
        """
        Call at end of episode (for compatibility with HybridMemory).
        """
        self.episode_count += 1
        self.step()

    def _episode_to_dict(self, episode: Episode) -> Dict:
        """Convert episode to dict format for compatibility."""
        return {
            'state': episode.state,
            'action': episode.action,
            'reward': episode.reward_intrinsic,
            'human_reward': episode.reward_human,
            'tags': episode.tags,
            'lap': episode.lap,
        }

    def __len__(self) -> int:
        """Return total number of experiences (episodic only for compatibility)."""
        return len(self.episodic)

    def get_diagnostics(self) -> Dict:
        """
        Get comprehensive diagnostics.

        Returns:
            Dict with episodic, scar, and SPM statistics
        """
        return {
            'episodic': self.episodic.get_diagnostics(),
            'scar': self.scar.get_diagnostics(),
            'spm': self.spm.get_diagnostics(),
            'total_experiences': len(self.episodic) + len(self.scar),
            'tick_count': self.tick_count,
            'episode_count': self.episode_count,
        }


# ============================================================================
# CONVENIENCE EXPORTS
# ============================================================================

__all__ = [
    'Episode',
    'Scar',
    'EpisodicMemory',
    'ScarMemory',
    'SelfPerformanceModel',
    'ThreeLayerMemory',
]
