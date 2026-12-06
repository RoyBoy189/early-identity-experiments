"""
Causal Participation Engine

From Mercy v0.07: Physics-grounded context similarity.
Two contexts are similar if they produce similar CAUSAL EFFECTS in the world.

Not abstract vector similarity (cosine), but real physical outcomes.
"""

import numpy as np
from typing import Dict, Any


class CausalEffects:
    """
    Records what actually HAPPENED in physics simulation
    
    Unlike abstract reward signal, this captures:
    - Position changes
    - Energy consumed
    - Collisions
    - Task completion
    - Physical state changes
    """
    
    def __init__(self,
                 position_delta: np.ndarray,
                 energy_consumed: float,
                 collision_occurred: bool,
                 task_success: bool,
                 velocity_change: float = 0.0,
                 objects_moved: int = 0):
        self.position_delta = position_delta
        self.energy_consumed = energy_consumed
        self.collision_occurred = collision_occurred
        self.task_success = task_success
        self.velocity_change = velocity_change
        self.objects_moved = objects_moved
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for storage"""
        return {
            'position_delta': self.position_delta.tolist() if isinstance(self.position_delta, np.ndarray) else self.position_delta,
            'energy_consumed': float(self.energy_consumed),
            'collision': bool(self.collision_occurred),
            'success': bool(self.task_success),
            'velocity_change': float(self.velocity_change),
            'objects_moved': int(self.objects_moved)
        }
    
    @staticmethod
    def from_dict(data: Dict[str, Any]) -> 'CausalEffects':
        """Create from dictionary"""
        return CausalEffects(
            position_delta=np.array(data.get('position_delta', [0, 0, 0])),
            energy_consumed=data.get('energy_consumed', 0),
            collision_occurred=data.get('collision', False),
            task_success=data.get('success', False),
            velocity_change=data.get('velocity_change', 0),
            objects_moved=data.get('objects_moved', 0)
        )


class CausalParticipationEngine:
    """
    Compares contexts based on CAUSAL EFFECTS
    
    Philosophy: Two situations are similar if acting in them
    produces similar outcomes in the world (Aquinas: causal participation)
    
    Not: Similar vectors
    But: Similar physical consequences
    """
    
    def __init__(self):
        self.similarity_weights = {
            'position': 0.3,
            'energy': 0.2,
            'collision': 0.3,
            'success': 0.2
        }
    
    def compute_causal_similarity(self, 
                                   effects1: Dict[str, Any],
                                   effects2: Dict[str, Any]) -> float:
        """
        How similar are two causal effect profiles?
        
        Returns 0.0-1.0 where 1.0 = identical effects
        """
        # Convert to CausalEffects if needed
        if not isinstance(effects1, CausalEffects):
            effects1 = CausalEffects.from_dict(effects1)
        if not isinstance(effects2, CausalEffects):
            effects2 = CausalEffects.from_dict(effects2)
        
        # Position similarity
        pos1 = effects1.position_delta if isinstance(effects1.position_delta, np.ndarray) else np.array(effects1.position_delta)
        pos2 = effects2.position_delta if isinstance(effects2.position_delta, np.ndarray) else np.array(effects2.position_delta)
        
        position_distance = np.linalg.norm(pos1 - pos2)
        position_similarity = 1.0 / (1.0 + position_distance)
        
        # Energy similarity
        energy_diff = abs(effects1.energy_consumed - effects2.energy_consumed)
        energy_similarity = 1.0 / (1.0 + energy_diff)
        
        # Collision similarity (binary)
        collision_similarity = 1.0 if (effects1.collision_occurred == effects2.collision_occurred) else 0.0
        
        # Success similarity (binary)
        success_similarity = 1.0 if (effects1.task_success == effects2.task_success) else 0.0
        
        # Weighted combination
        similarity = (
            position_similarity * self.similarity_weights['position'] +
            energy_similarity * self.similarity_weights['energy'] +
            collision_similarity * self.similarity_weights['collision'] +
            success_similarity * self.similarity_weights['success']
        )
        
        return similarity
    
    def are_causally_similar(self,
                            effects1: Dict[str, Any],
                            effects2: Dict[str, Any],
                            threshold: float = 0.7) -> bool:
        """
        Quick check: are these effects similar enough?
        """
        similarity = self.compute_causal_similarity(effects1, effects2)
        return similarity >= threshold
    
    def explain_difference(self,
                          effects1: Dict[str, Any],
                          effects2: Dict[str, Any]) -> str:
        """
        Human-readable explanation of why effects differ
        """
        if not isinstance(effects1, CausalEffects):
            effects1 = CausalEffects.from_dict(effects1)
        if not isinstance(effects2, CausalEffects):
            effects2 = CausalEffects.from_dict(effects2)
        
        differences = []
        
        # Success difference
        if effects1.task_success != effects2.task_success:
            differences.append("success vs failure")
        
        # Collision difference
        if effects1.collision_occurred != effects2.collision_occurred:
            differences.append("collision occurred in one but not other")
        
        # Energy difference
        energy_diff = abs(effects1.energy_consumed - effects2.energy_consumed)
        if energy_diff > 5.0:
            differences.append(f"energy difference: {energy_diff:.1f}")
        
        # Position difference
        pos1 = effects1.position_delta if isinstance(effects1.position_delta, np.ndarray) else np.array(effects1.position_delta)
        pos2 = effects2.position_delta if isinstance(effects2.position_delta, np.ndarray) else np.array(effects2.position_delta)
        pos_diff = np.linalg.norm(pos1 - pos2)
        if pos_diff > 0.5:
            differences.append(f"position difference: {pos_diff:.2f}m")
        
        if not differences:
            return "effects are very similar"
        
        return ", ".join(differences)