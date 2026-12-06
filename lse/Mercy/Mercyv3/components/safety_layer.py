"""
Safety Layer with Deadlock Detection

Critical addition per analysis: Prevents "Zeno behavior" (infinite oscillation).

Key features:
1. CBF-inspired velocity limiting
2. Anti-Zeno deadlock detection (25 consecutive vetoes = 0.5s)
3. Backoff maneuver to escape deadlock
4. HARD_VETO signal to force Brain re-plan
"""

import numpy as np
from typing import Dict, Optional, Tuple


class SafetyLayer:
    """
    Safety layer with Control Barrier Function (CBF) and deadlock detection.
    
    Critical innovation (per analysis):
    - Detects "Zeno behavior" (robot oscillates: forward → veto → forward → veto)
    - Forces backoff maneuver after 25 consecutive vetoes (0.5s at 50Hz)
    - Sends HARD_VETO signal to Brain to force re-planning
    
    Budget: 2ms per filter operation
    """
    
    # ==================== HYPERPARAMETERS ====================
    # Obstacle avoidance
    MIN_OBSTACLE_DISTANCE = 0.3    # 30cm safety margin
    CAUTION_DISTANCE = 0.6         # 60cm slow-down zone
    MAX_VELOCITY = 0.5             # 0.5 m/s max speed
    MAX_ANGULAR = 1.0              # 1.0 rad/s max turn rate
    
    # Deadlock detection (CRITICAL)
    MAX_CONSECUTIVE_VETOES = 25    # 0.5s at 50Hz
    BACKOFF_VELOCITY = -0.1        # Reverse 0.1 m/s
    BACKOFF_DURATION = 10          # 0.2s at 50Hz (10 cycles)
    
    def __init__(self):
        """Initialize safety layer."""
        # Statistics
        self.total_commands = 0
        self.vetoes = 0
        self.slowdowns = 0
        self.deadlocks_detected = 0
        
        # Deadlock state
        self.consecutive_vetoes = 0
        self.deadlock_active = False
        self.backoff_counter = 0
        
        # Last safe command (fallback)
        self.last_safe_command = {'velocity': 0.0, 'angular': 0.0}
    
    def filter(self, command: Optional[Dict], state: np.ndarray, 
               sensors: Dict) -> Tuple[Dict, bool]:
        """
        Filter command through safety constraints.
        
        Args:
            command: {'velocity': float, 'angular': float} or None
            state: Robot pose [x, y, θ]
            sensors: {'lidar_ranges': np.array, ...}
        
        Returns:
            (safe_command, hard_veto_signal)
            - safe_command: Filtered command
            - hard_veto_signal: True if deadlock detected (Brain must re-plan)
        
        Runtime: <2ms
        """
        
        self.total_commands += 1
        hard_veto_signal = False
        
        # Fallback if no command
        if command is None:
            return self.last_safe_command, False
        
        # Extract command
        v_desired = command.get('velocity', 0.0)
        omega_desired = command.get('angular', 0.0)
        
        # ==================== DEADLOCK HANDLING ====================
        
        # If in backoff maneuver, execute it
        if self.deadlock_active and self.backoff_counter > 0:
            self.backoff_counter -= 1
            backoff_command = {
                'velocity': self.BACKOFF_VELOCITY,
                'angular': 0.0
            }
            
            if self.backoff_counter == 0:
                # Backoff complete, reset deadlock state
                self.deadlock_active = False
                self.consecutive_vetoes = 0
                print("SafetyLayer: Backoff maneuver complete")
            
            self.last_safe_command = backoff_command
            return backoff_command, True  # Signal Brain with HARD_VETO
        
        # ==================== OBSTACLE-BASED SAFETY ====================
        
        # Get minimum obstacle distance
        lidar = sensors.get('lidar_ranges', [])
        if len(lidar) > 0:
            min_dist = np.min(lidar)
        else:
            min_dist = float('inf')  # No obstacles detected
        
        # Check 1: Emergency stop (collision imminent)
        was_vetoed = False
        
        if min_dist < self.MIN_OBSTACLE_DISTANCE:
            if v_desired > 0:  # Moving toward obstacle
                self.vetoes += 1
                v_safe = 0.0
                was_vetoed = True
            else:
                v_safe = v_desired  # Allow backing up
        # Check 2: Velocity scaling (caution zone)
        elif min_dist < self.CAUTION_DISTANCE:
            # Scale velocity: linear from CAUTION → MIN
            scale = (min_dist - self.MIN_OBSTACLE_DISTANCE) / (
                self.CAUTION_DISTANCE - self.MIN_OBSTACLE_DISTANCE
            )
            scale = np.clip(scale, 0.0, 1.0)
            
            v_safe = v_desired * scale
            if v_safe < v_desired * 0.9:  # Significant slowdown
                self.slowdowns += 1
        else:
            v_safe = v_desired
        
        # Check 3: Velocity limits (absolute constraints)
        v_safe = np.clip(v_safe, -self.MAX_VELOCITY, self.MAX_VELOCITY)
        omega_safe = np.clip(omega_desired, -self.MAX_ANGULAR, self.MAX_ANGULAR)
        
        # ==================== DEADLOCK DETECTION ====================
        
        if was_vetoed:
            self.consecutive_vetoes += 1
        else:
            self.consecutive_vetoes = 0  # Reset counter if movement allowed
        
        # Detect deadlock: too many consecutive vetoes
        if self.consecutive_vetoes >= self.MAX_CONSECUTIVE_VETOES:
            print(f"SafetyLayer: DEADLOCK DETECTED ({self.consecutive_vetoes} vetoes)")
            print("           Initiating backoff maneuver...")
            
            self.deadlock_active = True
            self.backoff_counter = self.BACKOFF_DURATION
            self.deadlocks_detected += 1
            hard_veto_signal = True
            
            # Start backoff immediately
            backoff_command = {
                'velocity': self.BACKOFF_VELOCITY,
                'angular': 0.0
            }
            self.last_safe_command = backoff_command
            return backoff_command, hard_veto_signal
        
        # ==================== RETURN SAFE COMMAND ====================
        
        safe_command = {
            'velocity': float(v_safe),
            'angular': float(omega_safe)
        }
        
        self.last_safe_command = safe_command
        return safe_command, hard_veto_signal
    
    def get_diagnostics(self) -> Dict:
        """Get safety statistics."""
        return {
            'total_commands': self.total_commands,
            'vetoes': self.vetoes,
            'slowdowns': self.slowdowns,
            'deadlocks_detected': self.deadlocks_detected,
            'veto_rate': self.vetoes / max(1, self.total_commands),
            'consecutive_vetoes': self.consecutive_vetoes,
            'deadlock_active': self.deadlock_active,
            'backoff_counter': self.backoff_counter,
        }
    
    def reset(self):
        """Reset safety layer state."""
        self.consecutive_vetoes = 0
        self.deadlock_active = False
        self.backoff_counter = 0

