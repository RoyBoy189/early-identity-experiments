"""
Intention Inferencer - Andreas (2022)

Infers human's beliefs, desires, and communicative intentions from feedback
"""

from typing import List, Dict, Optional
from mercy_v1.decision.decision_types import Intention, CausalBelief, Desire


class CausalBeliefModel:
    """Track human's causal beliefs about the world"""
    
    def __init__(self):
        self.beliefs = []
    
    def add_belief(self, belief: CausalBelief):
        """Store a causal belief"""
        self.beliefs.append(belief)
    
    def query(self, context: Dict, action: int) -> Optional[CausalBelief]:
        """Query for relevant belief"""
        # Find beliefs matching this context and action
        for belief in reversed(self.beliefs):  # Most recent first
            if self._matches_context(belief, context, action):
                return belief
        return None
    
    def _matches_context(self, belief: CausalBelief, context: Dict, action: int) -> bool:
        """Check if belief matches context"""
        # Simple matching - check if context features appear in cause
        cause_str = belief.cause.lower()
        
        # Check energy level
        if context.get('energy_level', '') in cause_str:
            # Check action type
            action_names = ['slow', 'medium', 'fast']
            if action < len(action_names) and action_names[action] in cause_str:
                return True
        
        return False


class DesireModel:
    """Track human's desires/goals"""
    
    def __init__(self):
        self.desires = []
    
    def add_desire(self, desire: Desire):
        """Store a desire"""
        self.desires.append(desire)
    
    def get_primary_desire(self) -> Optional[Desire]:
        """Get most important current desire"""
        if not self.desires:
            return None
        
        # Return highest priority desire
        high_priority = [d for d in self.desires if d.priority == 'high']
        if high_priority:
            return high_priority[-1]
        
        return self.desires[-1]


class IntentionInferencer:
    """
    Infer human's mental state from feedback
    
    Three aspects (Belief-Desire-Intention model):
    1. Beliefs: What human thinks is true about world
    2. Desires: What human wants to achieve
    3. Intentions: What human wants to communicate
    """
    
    def __init__(self):
        # Track human's causal beliefs
        self.human_beliefs = CausalBeliefModel()
        
        # Track human's desires (goal hierarchy)
        self.human_desires = DesireModel()
        
        # History of inferred intentions
        self.intention_history = []
    
    def infer_intention(self, 
                       words: List[str],
                       emotional_intensity: float,
                       context: Dict,
                       outcome: Dict) -> Intention:
        """
        Core inference: What is human trying to communicate?
        
        Example:
        - Word: "aggressive"
        - Context: low energy, fast action
        - Outcome: collision
        
        Inference:
        - Belief: "fast action in low energy causes collision"
        - Desire: "avoid physical damage (safety)"
        - Intention: "teach robot to be cautious in low energy"
        """
        
        # 1. Infer causal belief
        belief = self._infer_causal_belief(words, context, outcome)
        if belief:
            self.human_beliefs.add_belief(belief)
        
        # 2. Infer desire
        desire = self._infer_desire(words, outcome, emotional_intensity)
        if desire:
            self.human_desires.add_desire(desire)
        
        # 3. Construct communicative intention
        intention = Intention(
            belief=belief,
            desire=desire,
            goal=self._infer_goal(belief, desire),
            urgency=emotional_intensity,
            words=words,
            context=context
        )
        
        # Store for future prediction
        self.intention_history.append(intention)
        
        return intention
    
    def _infer_causal_belief(self, words: List[str], context: Dict, outcome: Dict) -> Optional[CausalBelief]:
        """
        What does human believe caused the outcome?
        
        Uses contrast: Look at what differs between success/failure
        """
        words_lower = [w.lower() for w in words]
        
        if 'aggressive' in words_lower and outcome.get('collision'):
            # Infer: fast action in this energy level causes collision
            energy = context.get('energy_level', 'unknown')
            return CausalBelief(
                cause=f"fast_action AND {energy}_energy",
                effect="collision",
                confidence=0.9
            )
        
        elif 'slow' in words_lower and not outcome.get('success'):
            return CausalBelief(
                cause="slow_action",
                effect="task_failure",
                confidence=0.8
            )
        
        elif 'wasteful' in words_lower:
            return CausalBelief(
                cause=f"current_action",
                effect="energy_waste",
                confidence=0.7
            )
        
        elif 'gentle' in words_lower or 'good' in words_lower:
            # Positive feedback - current action is good
            energy = context.get('energy_level', 'unknown')
            task = context.get('task', 'unknown')
            return CausalBelief(
                cause=f"current_action AND {energy}_energy AND {task}",
                effect="success",
                confidence=0.8
            )
        
        return None
    
    def _infer_desire(self, words: List[str], outcome: Dict, intensity: float) -> Optional[Desire]:
        """
        What does human want?
        
        From valence and outcome type
        """
        words_lower = [w.lower() for w in words]
        
        if outcome.get('collision') or 'aggressive' in words_lower:
            return Desire(
                type='safety',
                priority='high',
                target='avoid_physical_damage'
            )
        
        elif not outcome.get('success') or 'slow' in words_lower:
            return Desire(
                type='task_completion',
                priority='medium',
                target='complete_task_successfully'
            )
        
        elif 'wasteful' in words_lower:
            return Desire(
                type='efficiency',
                priority='medium',
                target='minimize_energy_consumption'
            )
        
        elif 'gentle' in words_lower or 'good' in words_lower:
            return Desire(
                type='approval',
                priority='low',
                target='maintain_current_behavior'
            )
        
        return None
    
    def _infer_goal(self, belief: Optional[CausalBelief], desire: Optional[Desire]) -> str:
        """
        What is human trying to achieve by communicating?
        """
        if desire:
            if desire.type == 'safety':
                return 'correct_dangerous_behavior'
            elif desire.type == 'task_completion':
                return 'improve_effectiveness'
            elif desire.type == 'efficiency':
                return 'optimize_resource_usage'
            elif desire.type == 'approval':
                return 'reinforce_good_behavior'
        
        return 'general_guidance'
    
    def predict_reaction(self, context: Dict, proposed_action: int) -> Optional[str]:
        """
        PREEMPTIVE GAP: Predict what human would say
        
        Based on their known beliefs and desires
        """
        # Query belief model
        belief = self.human_beliefs.query(context, proposed_action)
        
        if belief and belief.effect == 'collision':
            # Human believes this action will cause collision
            # Predict they'll say "aggressive"
            return 'aggressive'
        
        elif belief and belief.effect == 'task_failure':
            # Human believes this will fail
            # Predict they'll say "slow" or "wasteful"
            return 'slow'
        
        elif belief and belief.effect == 'energy_waste':
            return 'wasteful'
        
        return None  # No strong prediction
