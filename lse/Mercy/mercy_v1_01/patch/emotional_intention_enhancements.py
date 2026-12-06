"""
Enhanced Emotional Encoder and Intention Inferencer

Additions to patch.py for complete Mercy v2.0 system

Research Foundation:
- Picard (1997): Affective Computing
- Russell (1980): Circumplex model of affect
- Baker et al. (2017): Rational quantitative attribution
- Shafto et al. (2014): Pedagogical reasoning
"""

import numpy as np
import time
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field


# ============================================================================
# ENHANCED EMOTIONAL ENCODER (Affective Computing)
# ============================================================================

class EnhancedEmotionalEncoder:
    """
    Enhanced emotional state tracking with temporal dynamics
    
    Research Foundation:
    - Picard (1997): Affective Computing
    - Russell (1980): Circumplex model of affect
    - Ekman (1992): Basic emotions theory
    - Gross (2015): Emotion regulation
    
    Key Enhancements:
    1. Multi-dimensional affect (valence + arousal + dominance)
    2. Temporal dynamics (momentum + volatility)
    3. Emotion regulation detection
    4. Predictive modeling
    """
    
    def __init__(self, decay_rate: float = 0.9):
        # Multi-dimensional state (Russell's circumplex + dominance)
        self.valence = 0.0      # Negative (-1) to Positive (+1)
        self.arousal = 0.0      # Calm (-1) to Excited (+1)
        self.dominance = 0.0    # Submissive (-1) to Dominant (+1)
        
        # Temporal dynamics
        self.momentum = np.zeros(3)  # Rate of change
        self.volatility = 0.0        # Emotional stability
        
        # History
        self.history: List[Dict] = []
        self.decay_rate = decay_rate
        
        # Emotion regulation detection
        self.regulation_detected = False
        self.regulation_type = None  # 'suppression', 'reappraisal', None
        
        # Predictive model
        self.predicted_next_state = np.zeros(3)
    
    def update(self, feedback: Dict, outcome: Dict):
        """
        Update emotional state with temporal dynamics
        
        Args:
            feedback: {words, emotional_intensity, valence}
            outcome: {success, collision, etc}
        """
        
        # Extract signals
        intensity = feedback.get('emotional_intensity', 0.5)
        valence_signal = self._infer_valence(feedback, outcome)
        arousal_signal = intensity  # High intensity = high arousal
        dominance_signal = self._infer_dominance(feedback, outcome)
        
        # Store old state for momentum
        old_state = np.array([self.valence, self.arousal, self.dominance])
        
        # Update with decay (temporal smoothing)
        self.valence = (1 - self.decay_rate) * self.valence + self.decay_rate * valence_signal
        self.arousal = (1 - self.decay_rate) * self.arousal + self.decay_rate * arousal_signal
        self.dominance = (1 - self.decay_rate) * self.dominance + self.decay_rate * dominance_signal
        
        # Compute momentum (rate of change)
        new_state = np.array([self.valence, self.arousal, self.dominance])
        self.momentum = new_state - old_state
        
        # Update volatility (emotional stability)
        self.volatility = 0.9 * self.volatility + 0.1 * np.linalg.norm(self.momentum)
        
        # Detect emotion regulation
        self._detect_regulation()
        
        # Predict next state
        self._predict_next_state()
        
        # Store history
        self.history.append({
            'valence': self.valence,
            'arousal': self.arousal,
            'dominance': self.dominance,
            'volatility': self.volatility,
            'timestamp': time.time()
        })
        
        if len(self.history) > 20:
            self.history.pop(0)
    
    def _infer_valence(self, feedback: Dict, outcome: Dict) -> float:
        """Infer valence from feedback and outcome"""
        
        # Outcome-based
        if outcome.get('success', False):
            base_valence = 0.5
        elif outcome.get('collision', False):
            base_valence = -0.8
        else:
            base_valence = -0.3
        
        # Word-based adjustment
        words = feedback.get('words', [])
        positive_words = ['good', 'excellent', 'gentle', 'nice', 'great']
        negative_words = ['aggressive', 'bad', 'dangerous', 'slow', 'wasteful']
        
        for word in words:
            if word.lower() in positive_words:
                base_valence += 0.3
            elif word.lower() in negative_words:
                base_valence -= 0.3
        
        return np.clip(base_valence, -1.0, 1.0)
    
    def _infer_dominance(self, feedback: Dict, outcome: Dict) -> float:
        """
        Infer dominance (control/power)
        
        High dominance: Human feels in control
        Low dominance: Human feels helpless
        """
        
        intensity = feedback.get('emotional_intensity', 0.5)
        
        # High intensity + negative = low dominance (frustrated, helpless)
        if intensity > 0.7 and self.valence < -0.3:
            return -0.6
        
        # Low intensity + positive = high dominance (satisfied, in control)
        elif intensity < 0.4 and self.valence > 0.3:
            return 0.6
        
        return 0.0
    
    def _detect_regulation(self):
        """
        Detect emotion regulation strategies (Gross 2015)
        
        Suppression: Hiding emotional response (intensity drops suddenly)
        Reappraisal: Changing interpretation (valence improves despite bad outcome)
        """
        
        if len(self.history) < 5:
            return
        
        # Check for suppression (arousal drops suddenly)
        recent_arousal = [h['arousal'] for h in self.history[-5:]]
        if len(recent_arousal) >= 3:
            if recent_arousal[-1] < recent_arousal[-3] - 0.4:
                self.regulation_detected = True
                self.regulation_type = 'suppression'
                return
        
        # Check for reappraisal (valence improves despite high arousal)
        recent_valence = [h['valence'] for h in self.history[-5:]]
        if len(recent_valence) >= 3:
            if recent_valence[-1] > recent_valence[-3] + 0.3 and self.arousal > 0.5:
                self.regulation_detected = True
                self.regulation_type = 'reappraisal'
                return
        
        self.regulation_detected = False
        self.regulation_type = None
    
    def _predict_next_state(self):
        """Predict next emotional state using momentum"""
        
        current = np.array([self.valence, self.arousal, self.dominance])
        
        # Simple linear prediction with momentum
        self.predicted_next_state = current + self.momentum * 0.5
        
        # Clip to valid range
        self.predicted_next_state = np.clip(self.predicted_next_state, -1.0, 1.0)
    
    def get_frustration_level(self) -> float:
        """
        Compute frustration (high arousal + negative valence + low dominance)
        
        Returns: 0-1 frustration level
        """
        
        # Frustration = high arousal + negative valence + low dominance
        frustration = (
            (self.arousal + 1) / 2 * 0.4 +           # High arousal
            (1 - (self.valence + 1) / 2) * 0.4 +     # Negative valence
            (1 - (self.dominance + 1) / 2) * 0.2     # Low dominance
        )
        
        return float(np.clip(frustration, 0.0, 1.0))
    
    def get_satisfaction_level(self) -> float:
        """
        Compute satisfaction (positive valence + calm + high dominance)
        
        Returns: 0-1 satisfaction level
        """
        
        satisfaction = (
            (self.valence + 1) / 2 * 0.5 +           # Positive valence
            (1 - (self.arousal + 1) / 2) * 0.3 +     # Calm
            (self.dominance + 1) / 2 * 0.2           # High dominance
        )
        
        return float(np.clip(satisfaction, 0.0, 1.0))
    
    def get_engagement_level(self) -> float:
        """
        Compute engagement (high arousal regardless of valence)
        
        Returns: 0-1 engagement level
        """
        return float((self.arousal + 1) / 2)
    
    def should_be_extra_cautious(self) -> bool:
        """Should we be more careful?"""
        return self.get_frustration_level() > 0.7 or self.volatility > 0.5
    
    def can_be_autonomous(self) -> bool:
        """Can we act without asking?"""
        return self.get_satisfaction_level() > 0.7 and self.volatility < 0.2
    
    def is_emotionally_stable(self) -> bool:
        """Is human's emotional state stable?"""
        return self.volatility < 0.3
    
    def predict_frustration_increase(self) -> bool:
        """Will frustration likely increase?"""
        
        # Check if predicted state shows increasing frustration
        predicted_valence = self.predicted_next_state[0]
        predicted_arousal = self.predicted_next_state[1]
        
        predicted_frustration = (
            (predicted_arousal + 1) / 2 * 0.5 +
            (1 - (predicted_valence + 1) / 2) * 0.5
        )
        
        current_frustration = self.get_frustration_level()
        
        return predicted_frustration > current_frustration + 0.1
    
    def get_statistics(self) -> Dict:
        """Get comprehensive emotional statistics"""
        
        return {
            'current_state': {
                'valence': float(self.valence),
                'arousal': float(self.arousal),
                'dominance': float(self.dominance)
            },
            'derived_metrics': {
                'frustration': self.get_frustration_level(),
                'satisfaction': self.get_satisfaction_level(),
                'engagement': self.get_engagement_level()
            },
            'dynamics': {
                'volatility': float(self.volatility),
                'momentum': self.momentum.tolist(),
                'is_stable': self.is_emotionally_stable()
            },
            'regulation': {
                'detected': self.regulation_detected,
                'type': self.regulation_type
            },
            'prediction': {
                'next_state': self.predicted_next_state.tolist(),
                'frustration_increasing': self.predict_frustration_increase()
            }
        }


# ============================================================================
# ENHANCED INTENTION INFERENCER (Theory of Mind)
# ============================================================================

@dataclass
class EnhancedIntention:
    """Enhanced intention with uncertainty and temporal info"""
    belief: Optional['CausalBelief']
    desire: Optional['Desire']
    goal: str
    urgency: float
    words: List[str]
    context: Dict
    confidence: float
    timestamp: float
    causal_chain: List[str] = field(default_factory=list)


@dataclass  
class CausalBelief:
    """Causal belief with confidence"""
    cause: str
    effect: str
    confidence: float
    evidence_count: int = 1
    timestamp: float = field(default_factory=time.time)


@dataclass
class Desire:
    """Desire with priority"""
    type: str  # 'safety', 'efficiency', 'task_completion', 'approval'
    priority: str  # 'high', 'medium', 'low'
    target: str
    intensity: float = 0.5


class EnhancedIntentionInferencer:
    """
    Enhanced Theory of Mind with Bayesian belief updating
    
    Research Foundation:
    - Baker et al. (2017): Rational quantitative attribution
    - Ullman et al. (2009): Bayesian goal inference
    - Shafto et al. (2014): Pedagogical reasoning
    - Jara-Ettinger et al. (2016): Naïve Utility Calculus
    
    Key Enhancements:
    1. Bayesian belief updating (not just storage)
    2. Hierarchical desire model
    3. Causal chain inference
    4. Confidence tracking
    5. Temporal decay
    """
    
    def __init__(self, decay_rate: float = 0.05):
        # Belief model with Bayesian updating
        self.beliefs: Dict[str, CausalBelief] = {}
        
        # Hierarchical desire model
        self.desire_hierarchy = {
            'safety': 1.0,
            'task_completion': 0.7,
            'efficiency': 0.5,
            'approval': 0.3
        }
        
        # Intention history
        self.intention_history: List[EnhancedIntention] = []
        
        # Decay rate for beliefs
        self.decay_rate = decay_rate
        
        # Statistics
        self.stats = {
            'intentions_inferred': 0,
            'beliefs_learned': 0,
            'predictions_made': 0,
            'predictions_correct': 0
        }
    
    def infer_intention(self, words: List[str], emotional_intensity: float,
                       context: Dict, outcome: Dict, action: Optional[int] = None) -> EnhancedIntention:
        """
        Infer human's intention with full Theory of Mind
        
        Returns: EnhancedIntention with confidence
        """
        
        self.stats['intentions_inferred'] += 1
        
        # 1. Infer causal belief
        belief = self._infer_causal_belief(words, context, outcome, action)
        
        if belief:
            self._update_belief_bayesian(belief)
            self.stats['beliefs_learned'] += 1
        
        # 2. Infer desire
        desire = self._infer_desire(words, outcome, emotional_intensity, context)
        
        # 3. Infer goal
        goal = self._infer_goal(belief, desire)
        
        # 4. Build causal chain
        causal_chain = self._build_causal_chain(belief, desire)
        
        # 5. Compute confidence
        confidence = self._compute_confidence(belief, desire, emotional_intensity)
        
        # Create intention
        intention = EnhancedIntention(
            belief=belief,
            desire=desire,
            goal=goal,
            urgency=emotional_intensity,
            words=words,
            context=context,
            confidence=confidence,
            timestamp=time.time(),
            causal_chain=causal_chain
        )
        
        self.intention_history.append(intention)
        
        return intention
    
    def _infer_causal_belief(self, words: List[str], context: Dict,
                            outcome: Dict, action: Optional[int]) -> Optional[CausalBelief]:
        """Infer causal belief from evidence"""
        
        words_lower = [w.lower() for w in words]
        
        # Strong causal language
        if 'aggressive' in words_lower and outcome.get('collision'):
            energy = context.get('energy_level', 'unknown')
            action_name = ['slow', 'medium', 'fast'][action] if action is not None else 'unknown'
            
            return CausalBelief(
                cause=f"{action_name}_action_AND_{energy}_energy",
                effect="collision",
                confidence=0.9,
                evidence_count=1
            )
        
        elif 'slow' in words_lower and not outcome.get('success'):
            return CausalBelief(
                cause="slow_action",
                effect="task_failure",
                confidence=0.8,
                evidence_count=1
            )
        
        elif 'wasteful' in words_lower:
            energy = context.get('energy_level', 'unknown')
            return CausalBelief(
                cause=f"current_action_AND_{energy}_energy",
                effect="energy_waste",
                confidence=0.7,
                evidence_count=1
            )
        
        elif 'good' in words_lower or 'gentle' in words_lower:
            energy = context.get('energy_level', 'unknown')
            task = context.get('task', 'unknown')
            action_name = ['slow', 'medium', 'fast'][action] if action is not None else 'current'
            
            return CausalBelief(
                cause=f"{action_name}_action_AND_{energy}_energy_AND_{task}",
                effect="success",
                confidence=0.8,
                evidence_count=1
            )
        
        return None
    
    def _update_belief_bayesian(self, new_belief: CausalBelief):
        """
        Update belief with Bayesian updating
        
        P(H|E) ∝ P(E|H) * P(H)
        """
        
        belief_key = f"{new_belief.cause}→{new_belief.effect}"
        
        if belief_key in self.beliefs:
            # Update existing belief
            old_belief = self.beliefs[belief_key]
            
            # Bayesian update (simplified)
            old_conf = old_belief.confidence
            new_conf = new_belief.confidence
            
            # Weighted average with evidence count
            total_evidence = old_belief.evidence_count + 1
            updated_conf = (old_conf * old_belief.evidence_count + new_conf) / total_evidence
            
            old_belief.confidence = min(0.99, updated_conf)
            old_belief.evidence_count += 1
            old_belief.timestamp = time.time()
        else:
            # New belief
            self.beliefs[belief_key] = new_belief
    
    def _infer_desire(self, words: List[str], outcome: Dict,
                     intensity: float, context: Dict) -> Optional[Desire]:
        """Infer desire with intensity"""
        
        words_lower = [w.lower() for w in words]
        
        # Safety desire (highest priority)
        if outcome.get('collision') or 'aggressive' in words_lower or 'dangerous' in words_lower:
            return Desire(
                type='safety',
                priority='high',
                target='avoid_physical_damage',
                intensity=intensity
            )
        
        # Task completion
        elif not outcome.get('success') or 'slow' in words_lower:
            priority = 'high' if intensity > 0.7 else 'medium'
            return Desire(
                type='task_completion',
                priority=priority,
                target='complete_task_successfully',
                intensity=intensity
            )
        
        # Efficiency
        elif 'wasteful' in words_lower or context.get('energy_level') == 'low':
            return Desire(
                type='efficiency',
                priority='medium',
                target='minimize_energy_consumption',
                intensity=intensity
            )
        
        # Approval
        elif 'good' in words_lower or 'gentle' in words_lower:
            return Desire(
                type='approval',
                priority='low',
                target='maintain_current_behavior',
                intensity=intensity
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
    
    def _build_causal_chain(self, belief: Optional[CausalBelief],
                           desire: Optional[Desire]) -> List[str]:
        """Build causal reasoning chain"""
        
        chain = []
        
        if belief:
            chain.append(f"Believes: {belief.cause} causes {belief.effect}")
        
        if desire:
            chain.append(f"Wants: {desire.target}")
        
        if belief and desire:
            chain.append(f"Therefore: Teaching to avoid {belief.effect}")
        
        return chain
    
    def _compute_confidence(self, belief: Optional[CausalBelief],
                           desire: Optional[Desire], intensity: float) -> float:
        """Compute confidence in intention inference"""
        
        confidence = 0.5  # Base
        
        if belief:
            confidence += belief.confidence * 0.3
        
        if desire:
            priority_weight = {'high': 0.3, 'medium': 0.2, 'low': 0.1}
            confidence += priority_weight.get(desire.priority, 0.1)
        
        confidence += intensity * 0.2
        
        return min(1.0, confidence)
    
    def predict_reaction(self, context: Dict, proposed_action: int) -> Tuple[Optional[str], float]:
        """
        Predict human's reaction to proposed action
        
        Returns: (predicted_word, confidence)
        """
        
        self.stats['predictions_made'] += 1
        
        # Apply temporal decay to beliefs
        self._apply_decay()
        
        # Query beliefs for this context + action
        action_name = ['slow', 'medium', 'fast'][proposed_action]
        energy = context.get('energy_level', 'unknown')
        
        # Check for matching beliefs
        for belief_key, belief in self.beliefs.items():
            if action_name in belief.cause and energy in belief.cause:
                # Found relevant belief
                
                # Map effect to predicted word
                effect_to_word = {
                    'collision': 'aggressive',
                    'task_failure': 'slow',
                    'energy_waste': 'wasteful',
                    'success': 'good'
                }
                
                predicted_word = effect_to_word.get(belief.effect)
                
                if predicted_word:
                    return predicted_word, belief.confidence
        
        return None, 0.0
    
    def _apply_decay(self):
        """Apply temporal decay to belief confidence"""
        
        current_time = time.time()
        
        for belief in self.beliefs.values():
            age_days = (current_time - belief.timestamp) / 86400
            decay_factor = np.exp(-self.decay_rate * age_days)
            belief.confidence *= decay_factor
    
    def validate_prediction(self, predicted_word: str, actual_words: List[str]):
        """Validate prediction accuracy"""
        
        if predicted_word and predicted_word.lower() in [w.lower() for w in actual_words]:
            self.stats['predictions_correct'] += 1
    
    def get_statistics(self) -> Dict:
        """Get comprehensive statistics"""
        
        prediction_accuracy = (
            self.stats['predictions_correct'] / max(self.stats['predictions_made'], 1)
        )
        
        return {
            'intentions_inferred': self.stats['intentions_inferred'],
            'beliefs_learned': self.stats['beliefs_learned'],
            'active_beliefs': len(self.beliefs),
            'predictions_made': self.stats['predictions_made'],
            'prediction_accuracy': prediction_accuracy,
            'avg_belief_confidence': np.mean([b.confidence for b in self.beliefs.values()]) if self.beliefs else 0.0
        }


# ============================================================================
# INTEGRATION WITH FULL SYSTEM
# ============================================================================

def integrate_emotional_intention_components(system):
    """
    Integrate enhanced emotional and intention components into existing system
    
    Args:
        system: EnhancedMercySystem or FullEnhancedMercySystem instance
    
    Returns:
        Enhanced system with new components
    """
    
    # Add emotional encoder
    system.emotional_encoder = EnhancedEmotionalEncoder(decay_rate=0.1)
    
    # Add intention inferencer
    system.intention_inferencer = EnhancedIntentionInferencer(decay_rate=0.05)
    
    print("✅ Enhanced Emotional Encoder and Intention Inferencer integrated!")
    
    return system


# ============================================================================
# DEMO
# ============================================================================

if __name__ == '__main__':
    print("="*80)
    print("ENHANCED EMOTIONAL & INTENTION COMPONENTS - DEMO")
    print("="*80)
    
    # Test Emotional Encoder
    print("\n1. EMOTIONAL ENCODER TEST")
    print("-"*80)
    
    encoder = EnhancedEmotionalEncoder()
    
    # Simulate interactions
    interactions = [
        ({'words': ['aggressive'], 'emotional_intensity': 0.9}, {'success': False, 'collision': True}),
        ({'words': ['bad'], 'emotional_intensity': 0.8}, {'success': False}),
        ({'words': ['slow'], 'emotional_intensity': 0.6}, {'success': False}),
        ({'words': ['good'], 'emotional_intensity': 0.4}, {'success': True}),
        ({'words': ['excellent'], 'emotional_intensity': 0.3}, {'success': True}),
    ]
    
    for i, (feedback, outcome) in enumerate(interactions):
        encoder.update(feedback, outcome)
        stats = encoder.get_statistics()
        
        print(f"\nStep {i+1}: {feedback['words'][0]}")
        print(f"  Frustration: {stats['derived_metrics']['frustration']:.3f}")
        print(f"  Satisfaction: {stats['derived_metrics']['satisfaction']:.3f}")
        print(f"  Volatility: {stats['dynamics']['volatility']:.3f}")
        print(f"  Regulation: {stats['regulation']['type']}")
    
    # Test Intention Inferencer
    print("\n\n2. INTENTION INFERENCER TEST")
    print("-"*80)
    
    inferencer = EnhancedIntentionInferencer()
    
    # Simulate intention inference
    context = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
    
    intention = inferencer.infer_intention(
        words=['aggressive'],
        emotional_intensity=0.9,
        context=context,
        outcome={'success': False, 'collision': True},
        action=2  # Fast
    )
    
    print(f"\nInferred Intention:")
    print(f"  Goal: {intention.goal}")
    print(f"  Confidence: {intention.confidence:.3f}")
    print(f"  Causal Chain:")
    for step in intention.causal_chain:
        print(f"    - {step}")
    
    # Test prediction
    print("\n\n3. REACTION PREDICTION TEST")
    print("-"*80)
    
    test_context = {'location': 1, 'energy_level': 'low', 'task': 'navigate'}
    predicted_word, confidence = inferencer.predict_reaction(test_context, proposed_action=2)
    
    print(f"\nProposed: Fast action in low energy")
    print(f"Predicted reaction: '{predicted_word}' (confidence: {confidence:.3f})")
    
    # Get statistics
    print("\n\n4. STATISTICS")
    print("-"*80)
    
    print("\nEmotional Encoder:")
    for key, value in encoder.get_statistics().items():
        print(f"  {key}: {value}")
    
    print("\nIntention Inferencer:")
    for key, value in inferencer.get_statistics().items():
        print(f"  {key}: {value}")
    
    print("\n" + "="*80)
    print("DEMO COMPLETE")
    print("="*80)
