"""
Entropy Clock - Leaky Integrate-and-Fire

Adjusted per critical analysis:
- Used for SHORT-CIRCUIT signal, NOT blocking Brain
- Brain runs fixed 5Hz, checks entropy/novelty for short-circuit
- Watchdog ensures Brain never starves

Key innovation: Filters sensor noise while preserving significant events.
"""

import numpy as np
import time
from typing import Dict, Optional


class EntropyClock:
    """
    Leaky integrate-and-fire clock for detecting "Moments of Significance".
    
    Adjusted Design (per critical analysis):
    - Accumulates entropy: dS = (novelty × importance) - LEAK_RATE × dt
    - Provides signal to Brain for short-circuit decision
    - Brain runs FIXED 5Hz, uses this signal to skip expensive computations
    - Watchdog ensures regular updates (no starvation)
    
    This is NOT for event-driven blocking (that causes issues).
    This IS for intelligent short-circuiting in fixed-rate loop.
    """
    
    # ==================== HYPERPARAMETERS ====================
    THRESHOLD = 1.0              # Entropy threshold for "significance"
    LEAK_RATE = 0.1              # Forgiveness rate (units/second)
    MAX_SILENCE = 2.0            # Watchdog: force signal every 2s
    
    def __init__(self, threshold: float = 1.0, leak_rate: float = 0.1, 
                 max_silence: float = 2.0):
        """
        Initialize entropy clock.
        
        Args:
            threshold: Entropy threshold for significance
            leak_rate: Decay rate (forgiveness of natural noise)
            max_silence: Max time without signal before watchdog fires
        """
        self.threshold = threshold
        self.leak_rate = leak_rate
        self.max_silence = max_silence
        
        # State
        self.accumulated_entropy = 0.0
        self.last_fire_time = time.time()
        
        # Diagnostics
        self.total_fires = 0
        self.watchdog_fires = 0
        self.threshold_fires = 0
    
    def update(self, novelty: float, importance: float, dt: float) -> Dict[str, bool]:
        """
        Update entropy accumulator (leaky integrate-and-fire).
        
        Args:
            novelty: Prediction error / surprise
            importance: Uncertainty / value (1 - confidence)
            dt: Time step (seconds)
            
        Returns:
            dict: {
                'should_process_full': bool,  # True = run full cycle
                'is_significant': bool,        # True = high entropy
                'is_watchdog': bool,          # True = watchdog fired
                'accumulated_entropy': float  # Current value
            }
        """
        
        # Leaky integrate-and-fire
        # dS = (novelty × importance) - leak_rate × dt
        entropy_inflow = novelty * importance
        entropy_outflow = self.leak_rate * dt
        
        # Update accumulator
        self.accumulated_entropy += (entropy_inflow - entropy_outflow)
        
        # Physics constraint: entropy can't go negative
        if self.accumulated_entropy < 0:
            self.accumulated_entropy = 0.0
        
        # Check for fire conditions
        should_fire = False
        fire_reason = None
        
        # Condition 1: Threshold crossing (significant event)
        if self.accumulated_entropy > self.threshold:
            should_fire = True
            fire_reason = 'threshold'
            self.threshold_fires += 1
        
        # Condition 2: Watchdog (prevent starvation)
        time_since_fire = time.time() - self.last_fire_time
        if time_since_fire > self.max_silence:
            should_fire = True
            fire_reason = 'watchdog'
            self.watchdog_fires += 1
            # Commented out to reduce logging noise
            # print(f"EntropyClock: Watchdog fired (no novelty for {time_since_fire:.1f}s)")
        
        # Fire (discharge and reset)
        if should_fire:
            self._fire()
        
        return {
            'should_process_full': should_fire,  # Brain should do full update
            'is_significant': fire_reason == 'threshold',
            'is_watchdog': fire_reason == 'watchdog',
            'accumulated_entropy': self.accumulated_entropy,
            'fire_reason': fire_reason if should_fire else None,
        }
    
    def _fire(self):
        """Discharge and reset clock."""
        self.accumulated_entropy = 0.0
        self.last_fire_time = time.time()
        self.total_fires += 1
    
    def get_diagnostics(self) -> Dict:
        """Get diagnostic information."""
        time_since_fire = time.time() - self.last_fire_time
        
        return {
            'accumulated_entropy': self.accumulated_entropy,
            'total_fires': self.total_fires,
            'threshold_fires': self.threshold_fires,
            'watchdog_fires': self.watchdog_fires,
            'time_since_fire': time_since_fire,
            'threshold': self.threshold,
            'leak_rate': self.leak_rate,
        }
    
    def reset(self):
        """Reset clock state."""
        self.accumulated_entropy = 0.0
        self.last_fire_time = time.time()

