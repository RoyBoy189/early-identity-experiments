"""
Learning Adaptive Pressure (LAP) Tracker

Core meta-learning signal for Mercy V3.1.
Computes LAP = novelty × (1 - confidence) × persistence

Key features:
- Per-goal tracking with rolling windows
- Stuck detection (improvement < 10% over 10 episodes)
- Bored detection (LAP < 0.01, measured in FEP units)
- Learning rate multipliers (1.0x - 3.0x)
"""

import numpy as np
from collections import deque, defaultdict
from typing import Dict, Optional, Tuple


class LAPTracker:
    """
    Tracks Learning Adaptive Pressure for meta-learning.
    
    LAP measures how much the agent should be "paying attention" and learning.
    High LAP = novel, uncertain, important situation → learn fast
    Low LAP = familiar, certain situation → learn slow or introspect
    """
    
    # ==================== HYPERPARAMETERS ====================
    WINDOW_SIZE = 50              # Rolling window for statistics
    PERSISTENCE_DECAY = 0.995     # Decay rate for goal persistence (slower decay)
    PERSISTENCE_FLOOR = 0.1       # Minimum persistence value, prevents LAP collapse
    
    # Detection thresholds
    LAP_THRESHOLD_BORED = 0.01    # Below this: trigger introspection
    LAP_THRESHOLD_HIGH = 1.0      # Above this: high learning state
    
    # Stuck detection
    STUCK_LOOKBACK = 10           # Episodes to check for improvement
    STUCK_IMPROVEMENT_THRESHOLD = 0.1  # <10% improvement = stuck
    
    # Learning rate modulation
    LR_MULTIPLIER_MIN = 1.0
    LR_MULTIPLIER_MAX = 3.0
    
    def __init__(self):
        """Initialize LAP tracker."""
        # Per-goal traces
        self.traces = defaultdict(lambda: {
            'novelty_history': deque(maxlen=self.WINDOW_SIZE),
            'importance_history': deque(maxlen=self.WINDOW_SIZE),
            'lap_history': deque(maxlen=self.WINDOW_SIZE),
            'reward_history': deque(maxlen=self.WINDOW_SIZE),
            'persistence': 1.0,
            'episode_count': 0,
            'last_lap': 0.0,
        })
        
        # Complete history (for validation/analysis, no max length)
        self.complete_lap_history = defaultdict(list)  # goal -> [all LAP values]
        self.complete_persistence_history = defaultdict(list)  # goal -> [all persistence values]
        self.complete_novelty_history = defaultdict(list)  # goal -> [all novelty values]
        self.complete_importance_history = defaultdict(list)  # goal -> [all importance values]
        
        # Global statistics
        self.total_episodes = 0
        
    def update(self, goal: str, novelty: float, importance: float, 
               reward: Optional[float] = None) -> float:
        """
        Update LAP for a goal.
        
        Args:
            goal: Goal identifier
            novelty: Prediction error / surprise (from cognitive metrics)
            importance: Uncertainty / information value (1 - confidence)
            reward: Optional reward signal for tracking improvement
            
        Returns:
            Current LAP value
        """
        trace = self.traces[goal]
        
        # Compute LAP
        lap = novelty * importance * trace['persistence']
        
        # Store in rolling history (fixed window)
        trace['novelty_history'].append(novelty)
        trace['importance_history'].append(importance)
        trace['lap_history'].append(lap)
        if reward is not None:
            trace['reward_history'].append(reward)
        
        # Store in complete history (for validation analysis)
        self.complete_lap_history[goal].append(lap)
        self.complete_persistence_history[goal].append(trace['persistence'])
        self.complete_novelty_history[goal].append(novelty)
        self.complete_importance_history[goal].append(importance)
        
        # Update persistence (decays over time)
        trace['persistence'] *= self.PERSISTENCE_DECAY
        
        # Apply persistence floor to prevent LAP from collapsing
        trace['persistence'] = max(self.PERSISTENCE_FLOOR, trace['persistence'])
        
        # Boost persistence on high novelty to prevent decay dominating spikes
        if novelty > 0.5:
            trace['persistence'] = min(1.0, trace['persistence'] + 0.3)
        
        trace['episode_count'] += 1
        trace['last_lap'] = lap
        
        self.total_episodes += 1
        
        return lap
    
    def boost_persistence(self, goal: str, amount: float = 0.5):
        """
        Boost persistence for a goal (e.g., after human feedback).
        
        Args:
            goal: Goal to boost
            amount: Amount to add to persistence (clamped to [0, 1])
        """
        trace = self.traces[goal]
        trace['persistence'] = min(1.0, trace['persistence'] + amount)
    
    def get_lap(self, goal: str) -> float:
        """Get current LAP value for goal."""
        return self.traces[goal]['last_lap']
    
    def get_mean_lap(self, goal: str) -> float:
        """Get mean LAP over recent window."""
        history = self.traces[goal]['lap_history']
        if len(history) == 0:
            return 0.0
        return float(np.mean(history))
    
    def get_lr_multiplier(self, goal: str) -> float:
        """
        Compute learning rate multiplier based on LAP.
        
        High LAP → faster learning (up to 3x)
        Low LAP → normal learning (1x)
        
        Returns:
            Multiplier in range [1.0, 3.0]
        """
        lap = self.get_lap(goal)
        
        # Map LAP to multiplier
        # LAP = 0 → 1.0x
        # LAP = 1.0 (threshold_high) → 2.0x
        # LAP > 2.0 → 3.0x
        
        if lap < self.LAP_THRESHOLD_BORED:
            return self.LR_MULTIPLIER_MIN
        
        # Linear mapping from LAP to multiplier
        multiplier = self.LR_MULTIPLIER_MIN + (lap / self.LAP_THRESHOLD_HIGH)
        multiplier = np.clip(multiplier, self.LR_MULTIPLIER_MIN, self.LR_MULTIPLIER_MAX)
        
        return float(multiplier)
    
    def is_stuck(self, goal: str) -> bool:
        """
        Detect if agent is stuck (not improving).
        
        Stuck = reward improvement < 10% over last 10 episodes
        
        Returns:
            True if stuck, False otherwise
        """
        trace = self.traces[goal]
        history = trace['reward_history']
        
        # Need at least STUCK_LOOKBACK episodes
        if len(history) < self.STUCK_LOOKBACK:
            return False
        
        # Compare recent performance to older performance
        recent = list(history)[-self.STUCK_LOOKBACK // 2:]
        older = list(history)[-self.STUCK_LOOKBACK:-self.STUCK_LOOKBACK // 2]
        
        if len(recent) == 0 or len(older) == 0:
            return False
        
        recent_mean = np.mean(recent)
        older_mean = np.mean(older)
        
        # Compute improvement
        if abs(older_mean) < 1e-6:
            improvement = 0.0
        else:
            improvement = (recent_mean - older_mean) / (abs(older_mean) + 1e-6)
        
        # Stuck if improvement below threshold
        return improvement < self.STUCK_IMPROVEMENT_THRESHOLD
    
    def is_bored(self, goal: str) -> bool:
        """
        Detect if agent is bored (low LAP).
        
        Bored = LAP < 0.01 for extended period
        Triggers introspection.
        
        Returns:
            True if bored, False otherwise
        """
        # Check mean LAP over recent window
        mean_lap = self.get_mean_lap(goal)
        return mean_lap < self.LAP_THRESHOLD_BORED
    
    def is_high_lap(self, goal: str) -> bool:
        """
        Detect if agent is in high LAP state (intense learning).
        
        Returns:
            True if LAP > threshold, False otherwise
        """
        lap = self.get_lap(goal)
        return lap > self.LAP_THRESHOLD_HIGH
    
    def get_diagnostics(self, goal: Optional[str] = None) -> Dict:
        """
        Get diagnostic information.
        
        Args:
            goal: Optional goal to get diagnostics for. If None, returns all.
            
        Returns:
            Dictionary of diagnostic info
        """
        if goal is not None:
            trace = self.traces[goal]
            return {
                'goal': goal,
                'current_lap': trace.get('last_lap', 0.0),
                'mean_lap': self.get_mean_lap(goal),
                'persistence': trace.get('persistence', 1.0),
                'episode_count': trace.get('episode_count', 0),
                'lr_multiplier': self.get_lr_multiplier(goal),
                'is_stuck': self.is_stuck(goal),
                'is_bored': self.is_bored(goal),
                'is_high_lap': self.is_high_lap(goal),
            }
        else:
            # Return diagnostics for all goals with aggregate top-level keys
            all_goals_diags = {g: self.get_diagnostics(g) for g in self.traces.keys()}
            
            all_laps = [d.get('current_lap', 0.0) for d in all_goals_diags.values()]
            all_stuck = [d.get('is_stuck', False) for d in all_goals_diags.values()]
            all_bored = [d.get('is_bored', False) for d in all_goals_diags.values()]
            
            return {
                'current_lap': np.mean(all_laps) if all_laps else 0.0,
                'is_bored': any(all_bored),
                'is_stuck': any(all_stuck),
                'total_episodes': self.total_episodes,
                'goals': all_goals_diags
            }
    
    def reset_goal(self, goal: str):
        """Reset tracking for a specific goal."""
        if goal in self.traces:
            del self.traces[goal]
    
    def get_exploration_bonus(self, goal: str) -> float:
        """
        Compute exploration bonus based on LAP.
        
        High LAP → higher exploration (seek information)
        Low LAP → lower exploration (exploit knowledge)
        
        Returns:
            Exploration bonus to add to action values
        """
        lap = self.get_lap(goal)
        
        # Map LAP to exploration bonus
        # LAP = 0 → 0 bonus
        # LAP = 1.0 → 0.3 bonus
        # LAP > 2.0 → 0.5 bonus
        
        bonus = 0.3 * min(lap / self.LAP_THRESHOLD_HIGH, 1.0)
        
        if lap > self.LAP_THRESHOLD_HIGH * 2:
            bonus = 0.5
        
        return float(bonus)

    def get_complete_history(self, goal: str) -> Dict:
        """
        Get complete history for a goal (for validation/analysis).
        
        Args:
            goal: Goal identifier
            
        Returns:
            Dict with complete LAP, persistence, novelty, importance histories
        """
        return {
            'lap': list(self.complete_lap_history[goal]),
            'persistence': list(self.complete_persistence_history[goal]),
            'novelty': list(self.complete_novelty_history[goal]),
            'importance': list(self.complete_importance_history[goal]),
        }
    
    def save_complete_history(self, goal: str, filename: str):
        """
        Save complete LAP history to CSV for analysis.
        
        Args:
            goal: Goal identifier
            filename: Output CSV filename
        """
        import csv
        
        history = self.get_complete_history(goal)
        
        if not history['lap']:
            print(f"[LAPTracker] No history data for goal '{goal}'")
            return
        
        with open(filename, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['episode', 'lap', 'persistence', 'novelty', 'importance'])
            
            for i in range(len(history['lap'])):
                writer.writerow([
                    i,
                    history['lap'][i],
                    history['persistence'][i],
                    history['novelty'][i],
                    history['importance'][i],
                ])
        
        print(f"[LAPTracker] Saved {len(history['lap'])} episodes to {filename}")
    
    def get_all_goals_history(self) -> Dict:
        """
        Get complete history for all goals.
        
        Returns:
            Dict mapping goal -> history dict
        """
        all_history = {}
        for goal in self.complete_lap_history.keys():
            all_history[goal] = self.get_complete_history(goal)
        return all_history
    
    def clear_history(self):
        """Clear complete history (for memory management in long experiments)."""
        self.complete_lap_history.clear()
        self.complete_persistence_history.clear()
        self.complete_novelty_history.clear()
        self.complete_importance_history.clear()
