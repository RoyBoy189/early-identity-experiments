"""
Enhanced Intention Inferencer - Theory of Mind for Mercy v1.01

Research Foundation:
- Andreas (2022): Language Models as Agent Models
- Baker et al. (2017): Rational quantitative attribution of beliefs, desires, and percepts
- Shafto et al. (2014): A rational account of pedagogical reasoning
- Jara-Ettinger et al. (2016): The Naïve Utility Calculus
- Ullman et al. (2009): Help or Hinder: Bayesian Models of Social Goal Inference

Key Enhancements over v1.0:
1. Bayesian belief updating (not just rule-based)
2. Confidence tracking per belief
3. Belief decay over time (recency)
4. Counterfactual reasoning (what if I had done X?)
5. Preemptive gap prediction with confidence
"""

import numpy as np
from typing import List, Dict, Optional, Tuple
from collections import defaultdict
import time

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from mercy_v1.decision.decision_types import Intention, CausalBelief, Desire


class BayesianBeliefModel:
    """
    Bayesian model of human's causal beliefs
    
    Research Foundation:
    - Baker et al. (2017): Rational quantitative attribution
    - Ullman et al. (2009): Bayesian goal inference
    
    Key Innovation: Track belief confidence and update with Bayes rule
    """
    
    def __init__(self, decay_rate: float = 0.05):
        # Beliefs with confidence scores
        self.beliefs: List[Dict] = []  # {belief, confidence, timestamp, evidence_count}
        
        # Prior probabilities for effects
        self.effect_priors = {
            'collision': 0.2,
            'task_failure': 0.3,
            'energy_waste': 0.2,
            'success': 0.5
        }
        
        # Decay rate (beliefs become less confident over time)
        self.decay_rate = decay_rate
    
    def add_belief(self, belief: CausalBelief, evidence_strength: float = 1.0):
        """
        Add or update belief with Bayesian updating
        
        Args:
            belief: CausalBelief to add
            evidence_strength: How strong is this evidence? (0-1)
        """
        
        # Check if similar belief exists
        existing = self._find_similar_belief(belief)
        
        if existing:
            # Update existing belief (Bayesian update)
            old_confidence = existing['confidence']
            
            # Bayesian update: P(H|E) ∝ P(E|H) * P(H)
            # Simplified: new_conf = old_conf + evidence * (1 - old_conf)
            new_confidence = old_confidence + evidence_strength * (1.0 - old_confidence)
            
            existing['confidence'] = min(0.99, new_confidence)
            existing['evidence_count'] += 1
            existing['timestamp'] = time.time()
        else:
            # New belief
            self.beliefs.append({
                'belief': belief,
                'confidence': belief.confidence * evidence_strength,
                'timestamp': time.time(),
                'evidence_count': 1
            })
    
    def query(self, context: Dict, action: int) -> Optional[Tuple[CausalBelief, float]]:
        """
        Query for relevant belief with confidence
        
        Returns: (belief, confidence) or None
        """
        
        # Apply temporal decay first
        self._apply_decay()
        
        # Find matching beliefs
        matches = []
        
        for belief_data in self.beliefs:
            belief = belief_data['belief']
            
            if self._matches_context(belief, context, action):
                matches.append((belief, belief_data['confidence']))
        
        if not matches:
            return None
        
        # Return highest confidence match
        return max(matches, key=lambda x: x[1])
    
    def _find_similar_belief(self, new_belief: CausalBelief) -> Optional[Dict]:
        """Find existing similar belief"""
        
        for belief_data in self.beliefs:
            existing = belief_data['belief']
            
            # Check if cause and effect match
            if (existing.cause == new_belief.cause and 
                existing.effect == new_belief.effect):
                return belief_data
        
        return None
    
    def _matches_context(self, belief: CausalBelief, context: Dict, action: int) -> bool:
        """Check if belief matches context"""
        
        cause_str = belief.cause.lower()
        
        # Check energy level
        energy = context.get('energy_level', '')
        if energy and energy in cause_str:
            # Check action type
            action_names = ['slow', 'medium', 'fast']
            if action < len(action_names) and action_names[action] in cause_str:
                return True
        
        # Check task
        task = context.get('task', '')
        if task and task in cause_str:
            return True
        
        return False
    
    def _apply_decay(self):
        """Apply temporal decay to belief confidence"""
        
        current_time = time.time()
        
        for belief_data in self.beliefs:
            age_days = (current_time - belief_data['timestamp']) / 86400
            
            # Exponential decay
            decay_factor = np.exp(-self.decay_rate * age_days)
            belief_data['confidence'] *= decay_factor
    
    def get_all_beliefs(self, min_confidence: float = 0.3) -> List[Tuple[CausalBelief, float]]:
        """Get all beliefs above confidence threshold"""
        
        self._apply_decay()
        
        return [
            (bd['belief'], bd['confidence'])
            for bd in self.beliefs
            if bd['confidence'] >= min_confidence
        ]


class DesireHierarchy:
    """
    Hierarchical model of human desires
    
    Research Foundation:
    - Jara-Ettinger et al. (2016): Naïve Utility Calculus
    - Shafto et al. (2014): Pedagogical reasoning
    
    Key Innovation: Track desire priorities and conflicts
    """
    
    def __init__(self):
        # Desires with priorities and timestamps
        self.desires: List[Dict] = []  # {desire, priority_score, timestamp}
        
        # Desire type priorities (learned from experience)
        self.type_priorities = {
            'safety': 1.0,        # Highest
            'task_completion': 0.7,
            'efficiency': 0.5,
            'approval': 0.3       # Lowest
        }
    
    def add_desire(self, desire: Desire, context: Dict):
        """Add desire with context-aware priority"""
        
        # Compute priority score
        base_priority = self.type_priorities.get(desire.type, 0.5)
        
        # Adjust based on priority string
        if desire.priority == 'high':
            priority_score = base_priority * 1.5
        elif desire.priority == 'low':
            priority_score = base_priority * 0.5
        else:
            priority_score = base_priority
        
        # Clamp to [0, 1]
        priority_score = min(1.0, max(0.0, priority_score))
        
        self.desires.append({
            'desire': desire,
            'priority_score': priority_score,
            'timestamp': time.time(),
            'context': context
        })
        
        # Keep only recent desires (last 50)
        if len(self.desires) > 50:
            self.desires.pop(0)
    
    def get_primary_desire(self) -> Optional[Tuple[Desire, float]]:
        """Get highest priority desire with score"""
        
        if not self.desires:
            return None
        
        # Sort by priority score
        sorted_desires = sorted(
            self.desires,
            key=lambda d: d['priority_score'],
            reverse=True
        )
        
        top = sorted_desires[0]
        return (top['desire'], top['priority_score'])
    
    def get_conflicting_desires(self) -> List[Tuple[Desire, Desire]]:
        """Identify conflicting desires (e.g., safety vs efficiency)"""
        
        conflicts = []
        
        # Check for safety vs efficiency conflicts
        safety_desires = [d for d in self.desires if d['desire'].type == 'safety']
        efficiency_desires = [d for d in self.desires if d['desire'].type == 'efficiency']
        
        if safety_desires and efficiency_desires:
            conflicts.append((
                safety_desires[-1]['desire'],
                efficiency_desires[-1]['desire']
            ))
        
        return conflicts


class EnhancedIntentionInferencer:
    """
    Enhanced intention inference with Bayesian updating and confidence tracking
    
    Key Enhancements:
    1. Bayesian belief updating (not just storage)
    2. Confidence tracking for predictions
    3. Counterfactual reasoning
    4. Desire hierarchy with conflict detection
    5. Temporal decay of beliefs
    """
    
    def __init__(self, decay_rate: float = 0.05):
        # Enhanced models
        self.human_beliefs = BayesianBeliefModel(decay_rate=decay_rate)
        self.human_desires = DesireHierarchy()
        
        # History
        self.intention_history = []
        
        # Statistics
        self.stats = {
            'intentions_inferred': 0,
            'predictions_made': 0,
            'predictions_correct': 0,
            'beliefs_learned': 0
        }
    
    def infer_intention(self,
                       words: List[str],
                       emotional_intensity: float,
                       context: Dict,
                       outcome: Dict,
                       action: Optional[int] = None) -> Intention:
        """
        Enhanced intention inference with confidence
        
        Args:
            words: Words from human feedback
            emotional_intensity: 0-1 intensity
            context: Current context
            outcome: Observed outcome
            action: Action that was taken (for belief inference)
        
        Returns:
            Intention with enhanced metadata
        """
        
        self.stats['intentions_inferred'] += 1
        
        # 1. Infer causal belief with evidence strength
        belief, evidence_strength = self._infer_causal_belief_enhanced(
            words, context, outcome, action
        )
        
        if belief:
            self.human_beliefs.add_belief(belief, evidence_strength)
            self.stats['beliefs_learned'] += 1
        
        # 2. Infer desire with context
        desire = self._infer_desire_enhanced(words, outcome, emotional_intensity, context)
        
        if desire:
            self.human_desires.add_desire(desire, context)
        
        # 3. Construct intention with confidence
        intention = Intention(
            belief=belief,
            desire=desire,
            goal=self._infer_goal(belief, desire),
            urgency=emotional_intensity,
            words=words,
            context=context
        )
        
        # Add confidence metadata
        intention.confidence = self._compute_intention_confidence(
            belief, desire, emotional_intensity
        )
        
        # Store
        self.intention_history.append({
            'intention': intention,
            'timestamp': time.time(),
            'context': context,
            'outcome': outcome
        })
        
        return intention
    
    def _infer_causal_belief_enhanced(self,
                                     words: List[str],
                                     context: Dict,
                                     outcome: Dict,
                                     action: Optional[int]) -> Tuple[Optional[CausalBelief], float]:
        """
        Enhanced belief inference with evidence strength
        
        Returns: (belief, evidence_strength)
        """
        
        words_lower = [w.lower() for w in words]
        
        # Strong evidence (explicit causal language)
        if 'aggressive' in words_lower and outcome.get('collision'):
            energy = context.get('energy_level', 'unknown')
            action_name = ['slow', 'medium', 'fast'][action] if action is not None else 'unknown'
            
            belief = CausalBelief(
                cause=f"{action_name}_action AND {energy}_energy",
                effect="collision",
                confidence=0.9
            )
            return belief, 1.0  # Strong evidence
        
        elif 'slow' in words_lower and not outcome.get('success'):
            belief = CausalBelief(
                cause="slow_action",
                effect="task_failure",
                confidence=0.8
            )
            return belief, 0.8  # Medium-strong evidence
        
        elif 'wasteful' in words_lower:
            energy = context.get('energy_level', 'unknown')
            action_name = ['slow', 'medium', 'fast'][action] if action is not None else 'current'
            
            belief = CausalBelief(
                cause=f"{action_name}_action AND {energy}_energy",
                effect="energy_waste",
                confidence=0.7
            )
            return belief, 0.7  # Medium evidence
        
        elif 'gentle' in words_lower or 'good' in words_lower:
            energy = context.get('energy_level', 'unknown')
            task = context.get('task', 'unknown')
            action_name = ['slow', 'medium', 'fast'][action] if action is not None else 'current'
            
            belief = CausalBelief(
                cause=f"{action_name}_action AND {energy}_energy AND {task}",
                effect="success",
                confidence=0.8
            )
            return belief, 0.6  # Medium evidence (positive feedback is less specific)
        
        return None, 0.0
    
    def _infer_desire_enhanced(self,
                              words: List[str],
                              outcome: Dict,
                              intensity: float,
                              context: Dict) -> Optional[Desire]:
        """Enhanced desire inference with context"""
        
        words_lower = [w.lower() for w in words]
        
        # Safety desire (highest priority)
        if outcome.get('collision') or 'aggressive' in words_lower or 'dangerous' in words_lower:
            return Desire(
                type='safety',
                priority='high',
                target='avoid_physical_damage'
            )
        
        # Task completion desire
        elif not outcome.get('success') or 'slow' in words_lower or 'inefficient' in words_lower:
            # Priority depends on intensity
            priority = 'high' if intensity > 0.7 else 'medium'
            return Desire(
                type='task_completion',
                priority=priority,
                target='complete_task_successfully'
            )
        
        # Efficiency desire
        elif 'wasteful' in words_lower or context.get('energy_level') == 'low':
            return Desire(
                type='efficiency',
                priority='medium',
                target='minimize_energy_consumption'
            )
        
        # Approval desire (positive feedback)
        elif 'gentle' in words_lower or 'good' in words_lower or 'excellent' in words_lower:
            return Desire(
                type='approval',
                priority='low',
                target='maintain_current_behavior'
            )
        
        return None
    
    def _infer_goal(self, belief: Optional[CausalBelief], desire: Optional[Desire]) -> str:
        """Infer communicative goal"""
        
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
    
    def _compute_intention_confidence(self,
                                     belief: Optional[CausalBelief],
                                     desire: Optional[Desire],
                                     intensity: float) -> float:
        """
        Compute confidence in intention inference
        
        Higher confidence if:
        - Strong belief (high confidence)
        - Clear desire (high priority)
        - High emotional intensity
        """
        
        confidence = 0.5  # Base
        
        if belief:
            confidence += belief.confidence * 0.3
        
        if desire:
            priority_map = {'high': 0.3, 'medium': 0.2, 'low': 0.1}
            confidence += priority_map.get(desire.priority, 0.1)
        
        confidence += intensity * 0.2
        
        return min(1.0, confidence)
    
    def predict_reaction(self,
                        context: Dict,
                        proposed_action: int) -> Tuple[Optional[str], float]:
        """
        Enhanced preemptive gap prediction with confidence
        
        Returns: (predicted_word, confidence)
        """
        
        self.stats['predictions_made'] += 1
        
        # Query belief model
        result = self.human_beliefs.query(context, proposed_action)
        
        if not result:
            return None, 0.0
        
        belief, confidence = result
        
        # Map effect to predicted word
        effect_to_word = {
            'collision': 'aggressive',
            'task_failure': 'slow',
            'energy_waste': 'wasteful',
            'success': 'good'
        }
        
        predicted_word = effect_to_word.get(belief.effect)
        
        return predicted_word, confidence
    
    def validate_prediction(self, predicted_word: str, actual_words: List[str]):
        """
        Validate if prediction was correct
        
        Used for tracking prediction accuracy
        """
        
        if predicted_word and predicted_word.lower() in [w.lower() for w in actual_words]:
            self.stats['predictions_correct'] += 1
    
    def get_counterfactual(self,
                          context: Dict,
                          actual_action: int,
                          counterfactual_action: int) -> Optional[str]:
        """
        Counterfactual reasoning: What would human say if I had done X?
        
        Research Foundation: Baker et al. (2017) - Counterfactual reasoning in ToM
        
        Args:
            context: Current context
            actual_action: What we actually did
            counterfactual_action: What we could have done
        
        Returns: Predicted reaction to counterfactual action
        """
        
        # Query belief for counterfactual
        result = self.human_beliefs.query(context, counterfactual_action)
        
        if not result:
            return None
        
        belief, confidence = result
        
        # Only return if confident
        if confidence < 0.5:
            return None
        
        effect_to_word = {
            'collision': 'aggressive',
            'task_failure': 'slow',
            'energy_waste': 'wasteful',
            'success': 'good'
        }
        
        return effect_to_word.get(belief.effect)
    
    def get_statistics(self) -> Dict:
        """Get comprehensive statistics"""
        
        prediction_accuracy = (
            self.stats['predictions_correct'] / max(self.stats['predictions_made'], 1)
        )
        
        # Get belief statistics
        all_beliefs = self.human_beliefs.get_all_beliefs(min_confidence=0.3)
        
        return {
            'intentions_inferred': self.stats['intentions_inferred'],
            'beliefs_learned': self.stats['beliefs_learned'],
            'active_beliefs': len(all_beliefs),
            'predictions_made': self.stats['predictions_made'],
            'prediction_accuracy': prediction_accuracy,
            'avg_belief_confidence': np.mean([conf for _, conf in all_beliefs]) if all_beliefs else 0.0,
            'desire_conflicts': len(self.human_desires.get_conflicting_desires())
        }
