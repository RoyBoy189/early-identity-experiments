"""
Gap-Surfacing Actor

Unlike conventional RL which ALWAYS returns an action,
this actor can return a GAP when contradictions exist.

Gap = uncertainty that must be resolved by human.
"""

import numpy as np
from typing import Dict, List, Any, Optional


class Gap:
    """
    Represents uncertainty/contradiction that requires human input
    
    NOT an error or failure
    BUT a structured way to say "I need help understanding this"
    """
    
    def __init__(self,
                 gap_type: str,  # 'contradiction', 'novel', 'uncertain'
                 context: Dict[str, Any],
                 contradictory_scars: List[Any] = None,
                 parrot_word: Optional[Dict[str, Any]] = None,
                 explanation: str = ""):
        self.gap_type = gap_type
        self.context = context
        self.contradictory_scars = contradictory_scars or []
        self.parrot_word = parrot_word
        self.explanation = explanation
    
    def to_human_query(self) -> str:
        """
        Convert gap to human-readable question
        
        If we have a traumatic word, parrot it
        Otherwise, explain the contradiction
        """
        if self.parrot_word:
            # Parrot back as query (dog checking)
            word = self.parrot_word['word']
            return f"{word.capitalize()}?"
        else:
            # Explain contradiction
            if self.gap_type == 'contradiction':
                return ("I've seen this situation before with different results. "
                       f"Should I try again? {self.explanation}")
            elif self.gap_type == 'novel':
                return "I haven't experienced this situation before. What should I do?"
            else:
                return "I'm uncertain. Can you help?"
    
    def __repr__(self):
        return f"Gap({self.gap_type}, parrot={self.parrot_word['word'] if self.parrot_word else None})"


class GapSurfacingActor:
    """
    Actor that returns Gap when contradictions exist
    
    Decision logic:
    1. Query memory for relevant scars
    2. Check for contradictions
    3. If contradiction â†’ surface gap (with parrot word if available)
    4. If no contradiction â†’ choose action from consistent history
    5. If no history â†’ explore (but signal uncertainty)
    """
    
    def __init__(self,
                 scar_memory,
                 word_memory,
                 causal_participation):
        self.scar_memory = scar_memory
        self.word_memory = word_memory
        self.causal_participation = causal_participation
        
        # Statistics
        self.gaps_surfaced = 0
        self.actions_taken = 0
        self.parrot_queries = 0
    
    def decide(self, current_state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Main decision function
        
        Returns either:
        - Gap (when contradictions exist)
        - Action (when consistent history exists)
        """
        # 1. Query memory for relevant scars
        relevant_scars = self.scar_memory.query(current_state)
        
        # 2. Check for contradictions
        if self.scar_memory.has_contradiction(relevant_scars):
            # Contradiction exists â†’ surface gap
            return self._surface_gap(current_state, relevant_scars)
        
        # 3. No contradiction â†’ act from consistent history
        if len(relevant_scars) > 0:
            return self._choose_from_consistent_history(relevant_scars)
        
        # 4. No history â†’ explore (but signal uncertainty)
        return self._explore_novel_situation(current_state)
    
    def _surface_gap(self, 
                     current_state: Dict[str, Any], 
                     contradictory_scars: List[Any]) -> Dict[str, Any]:
        """
        Surface gap to human
        
        Try to parrot traumatic word if available
        """
        self.gaps_surfaced += 1
        
        # Try to find traumatic word for this context
        parrot_word = self.word_memory.find_relevant_word(current_state)
        
        if parrot_word:
            self.parrot_queries += 1
        
        # Get contradiction details
        details = self.scar_memory.get_contradiction_details(contradictory_scars)
        
        gap = Gap(
            gap_type='contradiction',
            context=current_state,
            contradictory_scars=contradictory_scars,
            parrot_word=parrot_word,
            explanation=f"Success rate: {details['success_rate']:.0%}, "
                       f"seen {details['scar_count']} times"
        )
        
        return {
            'type': 'gap',
            'gap': gap,
            'query': gap.to_human_query()
        }
    
    def _choose_from_consistent_history(self, scars: List[Any]) -> Dict[str, Any]:
        """
        Choose action when history is consistent
        
        Pick action that worked best in past
        """
        self.actions_taken += 1
        
        # Group scars by action
        by_action = {}
        for scar in scars:
            action = scar.action
            if action not in by_action:
                by_action[action] = []
            by_action[action].append(scar)
        
        # Pick action with best success rate
        best_action = None
        best_score = -float('inf')
        
        for action, action_scars in by_action.items():
            successes = sum(1 for s in action_scars 
                          if s.causal_effects.get('success', False))
            score = successes / len(action_scars)
            
            if score > best_score:
                best_score = score
                best_action = action
        
        return {
            'type': 'action',
            'action': best_action,
            'confidence': best_score,
            'reason': f'consistent_history (success_rate={best_score:.0%})'
        }
    
    def _explore_novel_situation(self, current_state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Novel situation â†’ explore, but signal uncertainty
        """
        self.actions_taken += 1
        
        # Random exploration
        action = np.random.randint(0, 3)  # 0=slow, 1=medium, 2=fast
        
        return {
            'type': 'action',
            'action': action,
            'confidence': 0.0,
            'reason': 'exploration (novel_situation)'
        }
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get actor statistics"""
        total_decisions = self.gaps_surfaced + self.actions_taken
        
        return {
            'total_decisions': total_decisions,
            'gaps_surfaced': self.gaps_surfaced,
            'actions_taken': self.actions_taken,
            'parrot_queries': self.parrot_queries,
            'gap_rate': self.gaps_surfaced / max(1, total_decisions),
            'parrot_rate': self.parrot_queries / max(1, self.gaps_surfaced)
        }
    
    def __repr__(self):
        stats = self.get_statistics()
        return (f"GapSurfacingActor(gaps={stats['gaps_surfaced']}, "
                f"actions={stats['actions_taken']}, "
                f"parrots={stats['parrot_queries']})")