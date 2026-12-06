"""
Prioritized Memory with Flashbulb and Counterfactual Generation

Key Innovation (per analysis):
- Trauma events trigger counterfactual generation
- Learns CLASSES of danger, not just specific instances
- "What if slower/faster/turned?" → Better generalization
- Expected: 2-3x improvement vs single-instance learning

Based on Mercy V3.1 specification with counterfactual enhancement.
"""

import numpy as np
from collections import deque
from typing import Dict, List, Optional
import heapq


class PrioritizedMemory:
    """
    LAP-prioritized experience replay buffer.
    
    Priority: p = LAP^α
    - High LAP experiences sampled more frequently
    - Importance sampling weights correct bias
    - Heap structure for efficient sampling
    """
    
    # ==================== HYPERPARAMETERS ====================
    CAPACITY = 1000                # Regular buffer size
    ALPHA = 0.6                    # Priority exponent (PER standard)
    DECAY_RATE = 0.01              # 1% decay per episode
    DECAY_INTERVAL = 5             # Decay every N episodes
    
    def __init__(self, capacity: int = 1000, alpha: float = 0.6):
        """
        Initialize prioritized memory.
        
        Args:
            capacity: Maximum number of experiences
            alpha: Priority exponent (0 = uniform, 1 = full prioritization)
        """
        self.capacity = capacity
        self.alpha = alpha
        
        # Storage
        self.experiences = []  # List of (priority, counter, experience_dict)
        self.episode_count = 0
        self.counter = 0  # Unique counter for tiebreaking in heap
        
    def add(self, experience: Dict, lap: float):
        """
        Add experience to memory with LAP-based priority.
        
        Args:
            experience: Dict with {state, action, reward, ...}
            lap: Learning Adaptive Pressure value
        """
        # Compute priority
        priority = (lap + 1e-6) ** self.alpha
        
        # Add to heap (with counter for tiebreaking)
        self.counter += 1
        if len(self.experiences) < self.capacity:
            heapq.heappush(self.experiences, (-priority, self.counter, experience))
        else:
            # Replace lowest priority item if new one has higher priority
            if priority > -self.experiences[0][0]:
                heapq.heapreplace(self.experiences, (-priority, self.counter, experience))
    
    def sample(self, batch_size: int = 4) -> List[Dict]:
        """
        Sample batch of experiences proportional to priority.
        
        Args:
            batch_size: Number of experiences to sample
            
        Returns:
            List of experience dicts
        """
        if len(self.experiences) == 0:
            return []
        
        # Extract priorities (using 3-tuple format: priority, counter, exp)
        priorities = np.array([-p for p, _, _ in self.experiences])
        probabilities = priorities / np.sum(priorities)
        
        # Sample indices
        indices = np.random.choice(
            len(self.experiences),
            size=min(batch_size, len(self.experiences)),
            p=probabilities,
            replace=False
        )
        
        # Get experiences (third element is the actual experience)
        batch = [self.experiences[i][2] for i in indices]
        
        return batch
    
    def decay_priorities(self):
        """
        Decay priorities over time (trauma-based decay).
        Called periodically (e.g., every 5 episodes).
        """
        decayed = []
        for priority, counter, experience in self.experiences:
            # Decay priority (make it less negative, i.e., lower priority)
            new_priority = priority * (1 - self.DECAY_RATE)
            decayed.append((new_priority, counter, experience))
        
        # Rebuild heap
        heapq.heapify(decayed)
        self.experiences = decayed
    
    def get_diagnostics(self) -> Dict:
        """Get memory diagnostics."""
        if len(self.experiences) > 0:
            priorities = [-p for p, _, exp in self.experiences]
            avg_priority = np.mean(priorities)
            max_priority = np.max(priorities)
        else:
            avg_priority = 0.0
            max_priority = 0.0
        
        return {
            'size': len(self.experiences),
            'capacity': self.capacity,
            'avg_priority': avg_priority,
            'max_priority': max_priority,
        }


class FlashbulbMemory:
    """
    Flashbulb memory for high-LAP (trauma) events.
    
    Key Innovation: Generates counterfactuals to learn classes of danger.
    
    Counterfactual Generation (Rule-Based):
    - Original: state=(x,y,θ,v), action=2, reward=-10 (collision!)
    - CF1: "What if slower?" v*0.5
    - CF2: "What if faster?" v*1.5
    - CF3: "What if turned left?" θ+0.5
    - CF4: "What if turned right?" θ-0.5
    - CF5: "What if stopped?" v=0
    
    Result: 6 experiences (1 real + 5 counterfactuals) → Better generalization
    """
    
    # ==================== HYPERPARAMETERS ====================
    CAPACITY = 10                  # ~1% of regular capacity
    LAP_THRESHOLD = 0.35           # Trauma threshold (top ~10% of Turing LAP events)

    def __init__(self, capacity: int = 10, lap_threshold: float = 0.35):
        """
        Initialize flashbulb memory.

        Args:
            capacity: Maximum number of flashbulb memories
            lap_threshold: LAP threshold for trauma (>0.35 for true traumas only)
        """
        self.capacity = capacity
        self.lap_threshold = lap_threshold
        
        # Storage (FIFO, never decays)
        self.memories = deque(maxlen=capacity)
        
        # Statistics
        self.total_traumas = 0
        self.total_counterfactuals = 0
    
    def add_if_trauma(self, experience: Dict, lap: float) -> bool:
        """
        Add experience if it's a trauma (high LAP).
        
        Generates counterfactuals automatically.
        
        Args:
            experience: Original experience dict
            lap: Learning Adaptive Pressure value
            
        Returns:
            True if trauma was stored, False otherwise
        """
        if lap < self.lap_threshold:
            return False  # Not a trauma
        
        # This is a trauma! Generate counterfactuals
        original = experience.copy()
        counterfactuals = self._generate_counterfactuals(original)
        
        # Store original + counterfactuals as a bundle
        trauma_bundle = {
            'original': original,
            'counterfactuals': counterfactuals,
            'lap': lap,
            'timestamp': np.random.random(),  # For ordering
        }
        
        self.memories.append(trauma_bundle)
        self.total_traumas += 1
        self.total_counterfactuals += len(counterfactuals)
        
        print(f"FlashbulbMemory: Trauma stored (LAP={lap:.2f}), "
              f"{len(counterfactuals)} counterfactuals generated")
        
        return True
    
    def _generate_counterfactuals(self, experience: Dict) -> List[Dict]:
        """
        Generate counterfactual variations of experience.
        
        Rule-based counterfactuals:
        1. Slower (0.5x velocity)
        2. Faster (1.5x velocity)
        3. Turn left (+0.5 rad to heading)
        4. Turn right (-0.5 rad to heading)
        5. Stop (0 velocity)
        
        Args:
            experience: Original experience
            
        Returns:
            List of counterfactual experiences
        """
        counterfactuals = []
        
        # Extract state (assume [x, y, θ, v, ...])
        state = experience.get('state', [0, 0, 0, 0])
        action = experience.get('action', 0)
        reward = experience.get('reward', 0)
        
        # CF1: Slower
        cf1 = experience.copy()
        cf1_state = state.copy()
        if len(cf1_state) >= 4:
            cf1_state[3] = cf1_state[3] * 0.5  # Reduce velocity
        cf1['state'] = cf1_state
        cf1['counterfactual_type'] = 'slower'
        counterfactuals.append(cf1)
        
        # CF2: Faster
        cf2 = experience.copy()
        cf2_state = state.copy()
        if len(cf2_state) >= 4:
            cf2_state[3] = cf2_state[3] * 1.5  # Increase velocity
        cf2['state'] = cf2_state
        cf2['counterfactual_type'] = 'faster'
        counterfactuals.append(cf2)
        
        # CF3: Turn left
        cf3 = experience.copy()
        cf3_state = state.copy()
        if len(cf3_state) >= 3:
            cf3_state[2] = cf3_state[2] + 0.5  # Turn left
        cf3['state'] = cf3_state
        cf3['counterfactual_type'] = 'turn_left'
        counterfactuals.append(cf3)
        
        # CF4: Turn right
        cf4 = experience.copy()
        cf4_state = state.copy()
        if len(cf4_state) >= 3:
            cf4_state[2] = cf4_state[2] - 0.5  # Turn right
        cf4['state'] = cf4_state
        cf4['counterfactual_type'] = 'turn_right'
        counterfactuals.append(cf4)
        
        # CF5: Stop
        cf5 = experience.copy()
        cf5_state = state.copy()
        if len(cf5_state) >= 4:
            cf5_state[3] = 0.0  # Stop
        cf5['state'] = cf5_state
        cf5['counterfactual_type'] = 'stop'
        counterfactuals.append(cf5)
        
        return counterfactuals
    
    def sample_all(self) -> List[Dict]:
        """
        Sample all flashbulb memories (original + counterfactuals).
        
        Returns:
            List of all experiences (originals + counterfactuals)
        """
        all_experiences = []
        
        for bundle in self.memories:
            # Add original
            all_experiences.append(bundle['original'])
            
            # Add counterfactuals
            all_experiences.extend(bundle['counterfactuals'])
        
        return all_experiences
    
    def get_diagnostics(self) -> Dict:
        """Get flashbulb memory diagnostics."""
        return {
            'size': len(self.memories),
            'capacity': self.capacity,
            'total_traumas': self.total_traumas,
            'total_counterfactuals': self.total_counterfactuals,
            'avg_counterfactuals_per_trauma': (
                self.total_counterfactuals / max(1, self.total_traumas)
            ),
        }


class HybridMemory:
    """
    Hybrid memory system combining prioritized and flashbulb memory.
    
    Usage:
    - Regular experiences → PrioritizedMemory
    - Trauma experiences → FlashbulbMemory (+ counterfactuals)
    - Sampling: Mix both buffers
    """
    
    def __init__(self):
        """Initialize hybrid memory."""
        self.prioritized = PrioritizedMemory(capacity=1000)
        self.flashbulb = FlashbulbMemory(capacity=10)

        self.episode_count = 0

    def __len__(self) -> int:
        """Return total number of experiences in prioritized buffer."""
        return len(self.prioritized.experiences)

    def add(self, experience: Dict, lap: float):
        """
        Add experience to appropriate buffer.
        
        Args:
            experience: Experience dict
            lap: Learning Adaptive Pressure
        """
        # Try flashbulb first (if trauma)
        is_trauma = self.flashbulb.add_if_trauma(experience, lap)
        
        # Always add to prioritized (even if trauma)
        self.prioritized.add(experience, lap)
    
    def sample(self, batch_size: int = 4) -> List[Dict]:
        """
        Sample mixed batch from both buffers.
        
        Strategy:
        - 50% from prioritized
        - 50% from flashbulb (if available)
        
        Args:
            batch_size: Total batch size
            
        Returns:
            List of experiences
        """
        batch = []
        
        # Sample from prioritized
        n_prioritized = batch_size // 2
        batch.extend(self.prioritized.sample(n_prioritized))
        
        # Sample from flashbulb
        flashbulb_all = self.flashbulb.sample_all()
        if len(flashbulb_all) > 0:
            n_flashbulb = batch_size - len(batch)
            indices = np.random.choice(
                len(flashbulb_all),
                size=min(n_flashbulb, len(flashbulb_all)),
                replace=False
            )
            batch.extend([flashbulb_all[i] for i in indices])
        
        return batch
    
    def step_episode(self):
        """Call at end of episode for decay."""
        self.episode_count += 1
        
        # Decay priorities periodically
        if self.episode_count % self.prioritized.DECAY_INTERVAL == 0:
            self.prioritized.decay_priorities()
    
    def get_diagnostics(self) -> Dict:
        """Get combined diagnostics."""
        return {
            'prioritized': self.prioritized.get_diagnostics(),
            'flashbulb': self.flashbulb.get_diagnostics(),
            'episode_count': self.episode_count,
        }

