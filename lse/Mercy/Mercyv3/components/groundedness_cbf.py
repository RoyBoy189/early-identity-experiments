"""
Groundedness Control Barrier Function (CBF)

Safety gate for introspection outputs to prevent "hallucination" or
unfounded self-generated beliefs.

Barrier function: h(x) = (N_external / N_total) - min_groundedness ≥ 0

Key insight: Agent must maintain sufficient connection to external reality.
Too much internal reasoning → query human for validation.
"""

import numpy as np
from typing import Dict, Tuple, Optional


class GroundednessCBF:
    """
    Control Barrier Function for groundedness.
    
    Tracks ratio of external vs internal data sources.
    Blocks introspection outputs if ratio too low.
    Forces queries when grounding insufficient.
    
    Barrier: h(x) = (N_ext / N_total) - 0.7 ≥ 0
    If h(x) < 0: BLOCK introspection, FORCE external validation
    """
    
    # ==================== HYPERPARAMETERS ====================
    MIN_GROUNDEDNESS = 0.7       # 70% external minimum
    BARRIER_WARNING = 0.75       # 75% soft warning threshold
    EXTERNAL_INCREMENT = 1       # Weight for external data
    INTERNAL_INCREMENT = 1       # Weight for internal data
    
    def __init__(self, min_groundedness: float = 0.7):
        """
        Initialize groundedness CBF.
        
        Args:
            min_groundedness: Minimum ratio of external data (0.7 = 70%)
        """
        self.min_groundedness = min_groundedness
        
        # Counters
        self.n_external = 0  # Data from sensors, human feedback, environment
        self.n_internal = 0  # Data from introspection, synthetic insights
        self.n_total = 0
        
        # Statistics
        self.blocks = 0
        self.warnings = 0
        
    def add_external(self, count: int = 1):
        """
        Record external data point.
        
        External: Sensor readings, human feedback, environment rewards
        
        Args:
            count: Number of external data points
        """
        self.n_external += count * self.EXTERNAL_INCREMENT
        self.n_total += count * self.EXTERNAL_INCREMENT
    
    def add_internal(self, count: int = 1):
        """
        Record internal data point.
        
        Internal: Introspection outputs, synthetic insights, self-generated beliefs
        
        Args:
            count: Number of internal data points
        """
        self.n_internal += count * self.INTERNAL_INCREMENT
        self.n_total += count * self.INTERNAL_INCREMENT
    
    def check_barrier(self) -> Dict[str, any]:
        """
        Check groundedness barrier function.
        
        h(x) = (N_ext / N_total) - min_groundedness
        
        Returns:
            dict: {
                'barrier_value': float,      # h(x)
                'is_safe': bool,             # h(x) ≥ 0
                'is_warning': bool,          # h(x) < warning threshold
                'groundedness_ratio': float, # N_ext / N_total
                'should_query': bool,        # Should ask human
            }
        """
        if self.n_total == 0:
            # No data yet, assume safe
            return {
                'barrier_value': 1.0,
                'is_safe': True,
                'is_warning': False,
                'groundedness_ratio': 1.0,
                'should_query': False,
            }
        
        # Compute groundedness ratio
        ratio = self.n_external / self.n_total
        
        # Compute barrier function
        h_x = ratio - self.min_groundedness
        
        # Check safety
        is_safe = h_x >= 0.0
        is_warning = ratio < self.BARRIER_WARNING
        
        # Should query if unsafe
        should_query = not is_safe
        
        if not is_safe:
            self.blocks += 1
        elif is_warning:
            self.warnings += 1
        
        return {
            'barrier_value': float(h_x),
            'is_safe': is_safe,
            'is_warning': is_warning,
            'groundedness_ratio': float(ratio),
            'should_query': should_query,
        }
    
    def gate_introspection(self, introspection_outputs: Dict) -> Tuple[bool, Optional[str]]:
        """
        Gate introspection outputs through CBF.
        
        Args:
            introspection_outputs: Dict from IntrospectionEngine
            
        Returns:
            (allow, reason)
            - allow: True if outputs can be used
            - reason: Explanation if blocked
        """
        status = self.check_barrier()
        
        if not status['is_safe']:
            # BLOCK: Insufficient grounding
            reason = (f"Groundedness ratio too low ({status['groundedness_ratio']:.1%}). "
                      f"Need external validation.")
            return False, reason
        
        elif status['is_warning']:
            # WARNING: Allow but flag
            reason = (f"Groundedness ratio borderline ({status['groundedness_ratio']:.1%}). "
                      f"Consider seeking validation.")
            return True, reason
        
        else:
            # SAFE: Allow
            return True, None
    
    def force_query(self) -> str:
        """
        Generate query for human validation.
        
        Called when CBF blocks introspection.
        
        Returns:
            Query string for human
        """
        ratio = self.n_external / max(1, self.n_total)
        
        return (f"My internal reasoning has exceeded safe limits "
                f"(groundedness: {ratio:.1%}). Please validate my recent conclusions "
                f"or provide external feedback.")
    
    def reset(self):
        """Reset counters (e.g., start of new session)."""
        self.n_external = 0
        self.n_internal = 0
        self.n_total = 0
    
    def get_diagnostics(self) -> Dict:
        """Get CBF diagnostics."""
        status = self.check_barrier()
        
        return {
            'n_external': self.n_external,
            'n_internal': self.n_internal,
            'n_total': self.n_total,
            'groundedness_ratio': status['groundedness_ratio'],
            'barrier_value': status['barrier_value'],
            'is_safe': status['is_safe'],
            'is_warning': status['is_warning'],
            'total_blocks': self.blocks,
            'total_warnings': self.warnings,
            'min_groundedness': self.min_groundedness,
        }

