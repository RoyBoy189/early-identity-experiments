"""
Simple Environment for Mercy v0.09

Designed with LIMITED STATE SPACE for proper revisitation.
(Fixes the flaw from experiments 1-4)

This is a simplified version that doesn't require PyBullet,
making it easy to test. Can be replaced with real PyBullet later.
"""

import numpy as np
from typing import Dict, Any, Tuple


class SimpleHouseholdEnvironment:
    """
    Simplified household robot environment
    
    Key features:
    - LIMITED state space (ensures revisitation)
    - Discrete states (guarantees same contexts appear multiple times)
    - Stochastic outcomes (creates natural contradictions)
    - Realistic tasks (fetch, navigate, clean)
    """
    
    def __init__(self, 
                 num_locations=5,
                 stochasticity=0.3):
        """
        Args:
            num_locations: Number of discrete locations (limited for revisitation)
            stochasticity: Outcome noise (creates contradictions)
        """
        self.num_locations = num_locations
        self.stochasticity = stochasticity
        
        # Discrete state space
        self.locations = list(range(num_locations))
        self.energy_levels = ['low', 'medium', 'high']
        self.tasks = ['navigate', 'fetch', 'clean']
        
        # Current state
        self.current_location = 0
        self.current_energy = 'high'
        self.current_task = 'navigate'
        
        # Statistics
        self.step_count = 0
        self.task_successes = 0
        self.task_failures = 0
    
    def reset(self) -> Dict[str, Any]:
        """
        Reset to random initial state
        
        Uses discrete state space for guaranteed revisitation
        """
        self.current_location = np.random.choice(self.locations)
        self.current_energy = np.random.choice(self.energy_levels)
        self.current_task = np.random.choice(self.tasks)
        self.step_count = 0
        
        return self.get_state()
    
    def get_state(self) -> Dict[str, Any]:
        """
        Get current state
        
        Returns discrete state (ensures revisitation)
        """
        return {
            'location': self.current_location,
            'energy_level': self.current_energy,
            'task': self.current_task,
            'step': self.step_count
        }
    
    def step(self, action: int) -> Tuple[Dict[str, Any], Dict[str, Any], bool]:
        """
        Execute action
        
        Args:
            action: 0=slow, 1=medium, 2=fast
        
        Returns:
            next_state, causal_effects, done
        """
        self.step_count += 1
        
        # Record state before
        state_before = self.get_state()
        
        # Execute action with stochastic outcomes
        causal_effects = self._execute_action(action)
        
        # Update state
        self._update_state(action, causal_effects)
        
        # Get new state
        state_after = self.get_state()
        
        # Episode done if task completed or max steps
        done = causal_effects['success'] or self.step_count >= 20
        
        return state_after, causal_effects, done
    
    def _execute_action(self, action: int) -> Dict[str, Any]:
        """
        Execute action and compute causal effects
        
        Creates realistic contradictions through stochasticity
        """
        action_names = ['slow', 'medium', 'fast']
        speed = action_names[action]
        
        # Base success probability depends on action and context
        success_prob = self._compute_success_probability(action)
        
        # Add stochasticity (creates contradictions)
        noise = np.random.normal(0, self.stochasticity)
        success_prob = np.clip(success_prob + noise, 0.1, 0.9)
        
        # Determine success
        success = np.random.random() < success_prob
        
        # Compute causal effects (physics-like)
        position_delta = np.array([
            np.random.uniform(0, action * 0.5),  # Faster = more movement
            0,
            0
        ])
        
        energy_consumed = {
            0: 5.0,   # slow
            1: 10.0,  # medium
            2: 20.0   # fast
        }[action]
        
        # Collision more likely if fast and low energy
        collision = (action == 2 and 
                    self.current_energy == 'low' and 
                    np.random.random() < 0.3)
        
        if success:
            self.task_successes += 1
        else:
            self.task_failures += 1
        
        return {
            'success': success,
            'speed': speed,
            'position_delta': position_delta,
            'energy_consumed': energy_consumed,
            'collision': collision,
            'velocity_change': action * 0.5,
            'objects_moved': 1 if success else 0
        }
    
    def _compute_success_probability(self, action: int) -> float:
        """
        Compute base success probability
        
        Depends on action and current state (creates patterns)
        """
        base_prob = {
            'navigate': 0.7,
            'fetch': 0.6,
            'clean': 0.8
        }[self.current_task]
        
        # Energy affects success
        energy_modifier = {
            'high': 0.2,
            'medium': 0.0,
            'low': -0.3
        }[self.current_energy]
        
        # Speed affects success (fast = risky)
        speed_modifier = {
            0: 0.1,   # slow = safe
            1: 0.0,   # medium = neutral
            2: -0.2   # fast = risky
        }[action]
        
        return base_prob + energy_modifier + speed_modifier
    
    def _update_state(self, action: int, causal_effects: Dict[str, Any]):
        """
        Update state based on action and effects
        """
        # Update location if task succeeded
        if causal_effects['success'] and self.current_task == 'navigate':
            self.current_location = (self.current_location + 1) % self.num_locations
        
        # Update energy
        energy_cost = causal_effects['energy_consumed']
        if energy_cost > 15 and self.current_energy == 'high':
            self.current_energy = 'medium'
        elif energy_cost > 15 and self.current_energy == 'medium':
            self.current_energy = 'low'
        
        # Sometimes energy recharges
        if np.random.random() < 0.1:
            if self.current_energy == 'low':
                self.current_energy = 'medium'
            elif self.current_energy == 'medium':
                self.current_energy = 'high'
        
        # Change task if completed
        if causal_effects['success']:
            self.current_task = np.random.choice(self.tasks)
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get environment statistics"""
        total_tasks = self.task_successes + self.task_failures
        
        return {
            'total_steps': self.step_count,
            'task_successes': self.task_successes,
            'task_failures': self.task_failures,
            'success_rate': self.task_successes / max(1, total_tasks),
            'state_space_size': len(self.locations) * len(self.energy_levels) * len(self.tasks)
        }
    
    def __repr__(self):
        return (f"SimpleHouseholdEnvironment("
                f"location={self.current_location}, "
                f"energy={self.current_energy}, "
                f"task={self.current_task})")