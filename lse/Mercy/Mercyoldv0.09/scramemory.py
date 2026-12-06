"""
Scar Memory: Contradiction-Preserving Memory System

Core principle: NEVER average, NEVER resolve contradictions.
Store ALL experiences as scars in a graph structure.
"""

import numpy as np
from collections import defaultdict
from typing import Dict, List, Any, Optional


class Scar:
    """
    A single experience/memory (scar)
    
    Unlike conventional RL which averages experiences,
    each scar is preserved individually with full context.
    """
    
    def __init__(self, 
                 scar_id: int,
                 state_before: Dict[str, Any],
                 action: Any,
                 state_after: Dict[str, Any],
                 causal_effects: Dict[str, Any],
                 human_feedback: Optional[Dict[str, Any]] = None,
                 traumatic_words: List[str] = None):
        self.id = scar_id
        self.state_before = state_before
        self.action = action
        self.state_after = state_after
        self.causal_effects = causal_effects
        self.human_feedback = human_feedback or {}
        self.traumatic_words = traumatic_words or []
        self.timestamp = None
        
        # Links to other scars (graph structure)
        self.similar_scars = []  # Causally similar
        self.contradictory_scars = []  # Contradicts this one
    
    def __repr__(self):
        return f"Scar({self.id}, action={self.action}, outcome={self.causal_effects.get('success')})"


class ScarMemory:
    """
    Graph-based memory that preserves ALL experiences
    
    Key properties:
    - Never averages (preserves contradictions)
    - Causal similarity-based retrieval
    - Graph structure for navigation
    - All scars kept forever (no forgetting)
    """
    
    def __init__(self):
        self.scars: List[Scar] = []
        self.next_scar_id = 0
        
        # Index for fast lookup
        self.scars_by_context = defaultdict(list)
        self.scars_by_action = defaultdict(list)
        
        # Statistics
        self.contradiction_count = 0
        self.total_queries = 0
    
    def add_scar(self,
                 state_before: Dict[str, Any],
                 action: Any,
                 state_after: Dict[str, Any],
                 causal_effects: Dict[str, Any],
                 human_feedback: Optional[Dict[str, Any]] = None,
                 traumatic_words: List[str] = None) -> Scar:
        """
        Add new scar to memory
        
        NEVER checks if similar scar exists
        NEVER averages with existing scars
        Just adds it (preserves contradiction)
        """
        scar = Scar(
            scar_id=self.next_scar_id,
            state_before=state_before,
            action=action,
            state_after=state_after,
            causal_effects=causal_effects,
            human_feedback=human_feedback,
            traumatic_words=traumatic_words
        )
        
        self.next_scar_id += 1
        self.scars.append(scar)
        
        # Index by context for faster retrieval
        context_key = self._context_to_key(state_before)
        self.scars_by_context[context_key].append(scar)
        self.scars_by_action[action].append(scar)
        
        # Link to similar/contradictory scars
        self._link_scar(scar)
        
        return scar
    
    def query(self, current_state: Dict[str, Any], 
              action: Optional[Any] = None,
              causal_similarity_threshold: float = 0.7) -> List[Scar]:
        """
        Find relevant scars based on causal similarity
        
        Returns ALL relevant scars (not averaged)
        """
        self.total_queries += 1
        
        # Get scars in similar contexts
        context_key = self._context_to_key(current_state)
        candidate_scars = self.scars_by_context.get(context_key, [])
        
        # If action specified, filter
        if action is not None:
            candidate_scars = [s for s in candidate_scars if s.action == action]
        
        return candidate_scars
    
    def has_contradiction(self, scars: List[Scar]) -> bool:
        """
        Check if a set of scars contains contradictions
        
        Contradiction = same context, same action, different outcomes
        """
        if len(scars) < 2:
            return False
        
        # Check outcomes
        outcomes = [s.causal_effects.get('success', False) for s in scars]
        
        # If we have both successes and failures, that's a contradiction
        has_success = any(outcomes)
        has_failure = not all(outcomes)
        
        if has_success and has_failure:
            return True
        
        # Check reward variance
        rewards = [s.human_feedback.get('reward', 0) for s in scars 
                  if 'reward' in s.human_feedback]
        
        if len(rewards) >= 2:
            if np.std(rewards) > 0.5:
                return True
        
        return False
    
    def get_contradiction_details(self, scars: List[Scar]) -> Dict[str, Any]:
        """
        Analyze contradiction in detail
        """
        if not self.has_contradiction(scars):
            return None
        
        outcomes = [s.causal_effects.get('success') for s in scars]
        rewards = [s.human_feedback.get('reward', 0) for s in scars]
        
        return {
            'scar_count': len(scars),
            'success_rate': sum(outcomes) / len(outcomes),
            'reward_mean': np.mean(rewards) if rewards else 0,
            'reward_std': np.std(rewards) if len(rewards) > 1 else 0,
            'scars': scars,
            'contradictory': True
        }
    
    def _context_to_key(self, state: Dict[str, Any]) -> tuple:
        """
        Convert state to hashable key for indexing
        
        Uses discrete state representation for guaranteed revisitation
        """
        # Extract key features (discrete)
        location = state.get('location', 0)
        energy = state.get('energy_level', 'medium')
        task = state.get('task', 'none')
        
        return (location, energy, task)
    
    def _link_scar(self, new_scar: Scar):
        """
        Link scar to similar/contradictory existing scars
        Creates graph structure
        """
        context_key = self._context_to_key(new_scar.state_before)
        
        # Find scars in same context
        same_context_scars = [
            s for s in self.scars_by_context[context_key]
            if s.id != new_scar.id
        ]
        
        for existing_scar in same_context_scars:
            # If same action but different outcome â†’ contradiction
            if (existing_scar.action == new_scar.action and
                existing_scar.causal_effects.get('success') != 
                new_scar.causal_effects.get('success')):
                
                new_scar.contradictory_scars.append(existing_scar)
                existing_scar.contradictory_scars.append(new_scar)
                self.contradiction_count += 1
            else:
                # Similar context â†’ similar scar
                new_scar.similar_scars.append(existing_scar)
                existing_scar.similar_scars.append(new_scar)
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get memory statistics"""
        return {
            'total_scars': len(self.scars),
            'unique_contexts': len(self.scars_by_context),
            'contradictions': self.contradiction_count,
            'contradiction_rate': self.contradiction_count / max(1, len(self.scars)),
            'total_queries': self.total_queries,
            'avg_scars_per_context': len(self.scars) / max(1, len(self.scars_by_context))
        }
    
    def __len__(self):
        return len(self.scars)
    
    def __repr__(self):
        stats = self.get_statistics()
        return (f"ScarMemory(scars={stats['total_scars']}, "
                f"contexts={stats['unique_contexts']}, "
                f"contradictions={stats['contradictions']})")