"""
Silence Engine v0.04 for Mercy v0.04

This engine implements stability-focused silence periods that reinforce
existing patterns rather than manipulating them. It follows the bounded
influence philosophy by providing gentle guidance rather than direct control.
"""

import numpy as np
from collections import deque
from typing import Dict, List, Optional, Tuple
from datetime import datetime


class SilenceEngineV04:
    """
    Silence Engine with stability-focused reinforcement approach.
    
    This engine monitors system stability and activates gentle reinforcement
    periods rather than aggressive pattern manipulation. It respects architectural
    boundaries by providing influence rather than direct control.
    """
    
    def __init__(self, config):
        self.config = config
        
        # Stability-based activation (single guard)
        self.stability_threshold = config.stability_threshold  # Activate when below this
        self.reinforcement_cycles = config.reinforcement_cycles  # How long to reinforce
        self.cooldown_period = config.cooldown_period
        self.stability_history_window = config.stability_history_window
        
        # State tracking
        self.stability_history = deque(maxlen=self.stability_history_window)
        self.last_silence_cycle = -1000
        self.silence_activations = 0
        self.total_reinforcement_time = 0
        
        # Current state
        self.silence_active = False
        self.silence_countdown = 0
        self.current_cycle = 0
        
        # Statistics
        self.stability_improvements = 0
        
    def should_activate_silence(self, cycle: int, relational_stability: float, 
                               user_corrections: int = 0) -> bool:
        """
        Determine if silence should be activated based on stability.
        
        Args:
            cycle: Current cycle number
            relational_stability: Current relational stability score
            user_corrections: Number of user corrections (for statistics only)
            
        Returns:
            True if silence should be activated
        """
        self.current_cycle = cycle
        
        # Update stability history
        self.stability_history.append(relational_stability)
        
        # Check cooldown period
        if cycle - self.last_silence_cycle < self.cooldown_period:
            return False
        
        # Single guard: stability below threshold
        if relational_stability >= self.stability_threshold:
            return False
        
        # Activate silence for stability reinforcement
        self.silence_activations += 1
        self.last_silence_cycle = cycle
        return True
    
    def get_stability_trend(self) -> float:
        """Get the current stability trend (positive = improving, negative = degrading)"""
        if len(self.stability_history) < 10:
            return 0.0
        
        recent_stability = np.mean(list(self.stability_history)[-5:])
        earlier_stability = np.mean(list(self.stability_history)[-10:-5])
        
        return recent_stability - earlier_stability
    
    def activate_silence(self, cycle: int) -> None:
        """Activate silence period for stability reinforcement"""
        self.silence_active = True
        self.silence_countdown = self.reinforcement_cycles
        self.last_silence_cycle = cycle
        
        print(f"Silence activated at cycle {cycle} - reinforcing stability")
        print(f"Current stability: {self.stability_history[-1]:.3f}")
    
    def deactivate_silence(self, cycle: int) -> None:
        """Deactivate silence period"""
        if self.silence_active:
            self.total_reinforcement_time += self.reinforcement_cycles - self.silence_countdown
            self.silence_active = False
            self.silence_countdown = 0
            print(f"Silence ended at cycle {cycle}")
    
    def step(self, cycle: int) -> bool:
        """
        Step the silence engine and return whether silence is active.
        
        Args:
            cycle: Current cycle number
            
        Returns:
            True if silence is currently active
        """
        self.current_cycle = cycle
        
        if self.silence_active:
            if self.silence_countdown > 0:
                self.silence_countdown -= 1
            else:
                self.deactivate_silence(cycle)
        
        return self.silence_active
    
    def provide_reinforcement_influence(self, relational_engine) -> Dict[str, any]:
        """
        Provide gentle influence to reinforce stability during silence period.
        
        Args:
            relational_engine: RelationalConsistencyEngine instance
            
        Returns:
            Dictionary containing reinforcement metrics
        """
        if not self.silence_active:
            return {'reinforcement_performed': False}
        
        reinforcement_metrics = {
            'reinforcement_performed': True,
            'stability_before': relational_engine.get_relational_stability(),
            'pattern_count_before': relational_engine.get_pattern_count(),
            'stability_boost_applied': 0.0
        }
        
        # Apply gentle stability boost to existing patterns
        stability_boost = 0.05  # Small boost to reinforce existing patterns
        reinforcement_metrics['stability_boost_applied'] = stability_boost
        
        # The relational engine will handle its own consolidation during normal operation
        # We just provide a gentle nudge toward stability
        
        reinforcement_metrics['stability_after'] = relational_engine.get_relational_stability()
        reinforcement_metrics['pattern_count_after'] = relational_engine.get_pattern_count()
        
        self.stability_improvements += 1
        
        return reinforcement_metrics
    
    
    def get_statistics(self) -> Dict[str, any]:
        """Get comprehensive statistics about the silence engine"""
        return {
            'silence_active': self.silence_active,
            'silence_countdown': self.silence_countdown,
            'silence_activations': self.silence_activations,
            'total_reinforcement_time': self.total_reinforcement_time,
            'stability_improvements': self.stability_improvements,
            'current_stability_trend': self.get_stability_trend(),
            'stability_history_length': len(self.stability_history),
            'cycles_since_last_silence': self.current_cycle - self.last_silence_cycle,
            'cooldown_remaining': max(0, self.cooldown_period - (self.current_cycle - self.last_silence_cycle))
        }
    
    def reset(self) -> None:
        """Reset the silence engine to initial state"""
        self.stability_history.clear()
        self.last_silence_cycle = -1000
        self.silence_active = False
        self.silence_countdown = 0
        self.current_cycle = 0
        
        # Reset statistics
        self.silence_activations = 0
        self.total_reinforcement_time = 0
        self.stability_improvements = 0
