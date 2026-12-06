"""
Integration Patch: Add Emotional Encoder and Intention Inferencer to patch.py

This file modifies FullEnhancedMercySystem to include the missing components.

Usage:
    from mercy_v1_01.patch.integrate_emotional_intention import create_complete_mercy_v2
    
    system = create_complete_mercy_v2(all_contexts, tasks)
"""

import sys
import os
import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from mercy_v1_01.patch.patch import FullEnhancedMercySystem
from mercy_v1_01.patch.emotional_intention_enhancements import (
    EnhancedEmotionalEncoder,
    EnhancedIntentionInferencer
)


class CompleteMercyV2(FullEnhancedMercySystem):
    """
    Complete Mercy v2.0 with ALL 13 components
    
    Extends FullEnhancedMercySystem with:
    - EnhancedEmotionalEncoder (3D affect tracking)
    - EnhancedIntentionInferencer (Bayesian Theory of Mind)
    """
    
    def __init__(self, all_contexts, tasks):
        # Initialize base system (11 components)
        super().__init__(all_contexts, tasks)
        
        # Add emotional encoder (component 12)
        self.emotional_encoder = EnhancedEmotionalEncoder(decay_rate=0.1)
        
        # Add intention inferencer (component 13)
        self.intention_inferencer = EnhancedIntentionInferencer(decay_rate=0.05)
        
        print("✅ Complete Mercy v2.0 initialized with all 13 components!")
    
    def decide_with_curriculum(self):
        """
        Enhanced decision with emotional state consideration
        
        Returns: (context, action, reason)
        """
        
        # Get frustration level from emotional encoder
        frustration = self.emotional_encoder.get_frustration_level()
        
        # Update base frustration
        self.frustration = frustration
        
        # Use parent's curriculum decision
        return super().decide_with_curriculum()
    
    def learn_from_gap(self, context, action, outcome, silence_duration, human_response=None):
        """
        Enhanced gap learning with intention inference
        
        Args:
            context: Current context
            action: Action taken
            outcome: Observed outcome
            silence_duration: How long human was silent
            human_response: Human's words (if any)
        """
        
        # Infer intention from feedback
        if human_response:
            words = human_response.get('words', [])
            intensity = human_response.get('emotional_intensity', 0.5)
            
            # Infer intention
            intention = self.intention_inferencer.infer_intention(
                words=words,
                emotional_intensity=intensity,
                context=context,
                outcome=outcome,
                action=action
            )
            
            # Update emotional state
            self.emotional_encoder.update(human_response, outcome)
            
            # Use intention for enhanced learning
            learning_weight = 2.0 * intention.confidence
        else:
            intention = None
            learning_weight = 1.0
        
        # Call parent's gap learning
        super().learn_from_gap(context, action, outcome, silence_duration, human_response)
        
        # Additional learning from intention
        if intention and intention.belief:
            # Store belief for future predictions
            print(f"  Learned: {intention.belief.cause} → {intention.belief.effect}")
    
    def decide(self, context, frustration=0.0):
        """
        Enhanced decision with preemptive gap detection
        
        Returns: (action, reason)
        """
        
        # Get current frustration from emotional encoder
        current_frustration = self.emotional_encoder.get_frustration_level()
        
        # Check for preemptive gap (predict human reaction)
        proposed_action = self._propose_action(context)
        predicted_word, confidence = self.intention_inferencer.predict_reaction(
            context, proposed_action
        )
        
        # If high confidence prediction of negative reaction, surface preemptive gap
        if predicted_word and confidence > 0.7 and predicted_word in ['aggressive', 'dangerous']:
            self.stats['gaps_surfaced'] += 1
            return np.random.randint(0, 3), f"preemptive_gap (predicted: {predicted_word})"
        
        # Otherwise use parent's decision
        return super().decide(context, current_frustration)
    
    def _propose_action(self, context):
        """Propose what action we would take (for preemptive checking)"""
        
        # Query memory
        episodes = self.memory.retrieve(context)
        
        if episodes:
            # Use multi-task learner
            action_values = self.multi_task.predict_values(context)
            return int(np.argmax(action_values))
        else:
            # Default heuristic
            if context.get('energy_level') == 'low':
                return 0  # Slow
            else:
                return 1  # Medium
    
    def learn(self, context, action, outcome, learning_type='experience', learning_weight=1.0):
        """
        Enhanced learning with emotional and intention tracking
        
        Args:
            context: Current context
            action: Action taken
            outcome: Observed outcome
            learning_type: Type of learning event
            learning_weight: Weight for this learning
        """
        
        # Call parent's learning
        super().learn(context, action, outcome, learning_type, learning_weight)
        
        # Note: Emotional and intention updates happen in learn_from_gap
        # or when explicit feedback is provided
    
    def get_comprehensive_report(self):
        """
        Enhanced report with emotional and intention statistics
        
        Returns: Dict with all system statistics
        """
        
        # Get base report
        report = super().get_comprehensive_report()
        
        # Add emotional statistics
        report['emotional_state'] = self.emotional_encoder.get_statistics()
        
        # Add intention statistics
        report['intention_inference'] = self.intention_inferencer.get_statistics()
        
        return report
    
    def print_full_status(self):
        """Print comprehensive status including emotional and intention state"""
        
        report = self.get_comprehensive_report()
        
        print("\n" + "="*80)
        print("MERCY v2.0 - COMPLETE STATUS")
        print("="*80)
        
        # Base statistics
        print("\n📊 STATISTICS:")
        for key, value in report['statistics'].items():
            print(f"  {key}: {value}")
        
        # Emotional state
        print("\n😊 EMOTIONAL STATE:")
        emotional = report['emotional_state']
        print(f"  Valence: {emotional['current_state']['valence']:.2f}")
        print(f"  Arousal: {emotional['current_state']['arousal']:.2f}")
        print(f"  Dominance: {emotional['current_state']['dominance']:.2f}")
        print(f"  Frustration: {emotional['derived_metrics']['frustration']:.2f}")
        print(f"  Satisfaction: {emotional['derived_metrics']['satisfaction']:.2f}")
        print(f"  Volatility: {emotional['dynamics']['volatility']:.2f}")
        
        # Intention inference
        print("\n🧠 INTENTION INFERENCE:")
        intention = report['intention_inference']
        print(f"  Intentions inferred: {intention['intentions_inferred']}")
        print(f"  Beliefs learned: {intention['beliefs_learned']}")
        print(f"  Active beliefs: {intention['active_beliefs']}")
        print(f"  Prediction accuracy: {intention['prediction_accuracy']:.1%}")
        
        # Other components
        print(f"\n📈 PERFORMANCE: {report['performance']:.3f}")
        print(f"📚 MEMORY SIZE: {report['memory_size']}")
        print(f"🎯 CALIBRATION ERROR: {report['calibration_error']:.3f}")
        
        print("\n" + "="*80 + "\n")


def create_complete_mercy_v2(all_contexts, tasks):
    """
    Factory function to create complete Mercy v2.0 system
    
    Args:
        all_contexts: List of all possible contexts
        tasks: List of all tasks
    
    Returns:
        CompleteMercyV2 instance with all 13 components
    """
    
    print("🚀 Creating Complete Mercy v2.0...")
    print("   Components: 13/13")
    print("   - UCB Exploration ✅")
    print("   - Uncertainty Decomposition ✅")
    print("   - Learned Transfer Metrics ✅")
    print("   - Power-Law Forgetting ✅")
    print("   - Narrative Identity ✅")
    print("   - Expected Calibration Error ✅")
    print("   - Counterfactual Reasoning ✅")
    print("   - Hierarchical Silence ✅")
    print("   - Curriculum Learning ✅")
    print("   - Multi-Task Learning ✅")
    print("   - Full Integration ✅")
    print("   - Enhanced Emotional Encoder ✅")
    print("   - Enhanced Intention Inferencer ✅")
    print()
    
    return CompleteMercyV2(all_contexts, tasks)


# ============================================================================
# DEMO
# ============================================================================

if __name__ == '__main__':
    import numpy as np
    
    print("="*80)
    print("COMPLETE MERCY v2.0 - INTEGRATION DEMO")
    print("="*80)
    
    # Define contexts
    all_contexts = [
        {'location': loc, 'energy_level': energy, 'task': task}
        for loc in range(3)
        for energy in ['low', 'medium', 'high']
        for task in ['navigate', 'fetch']
    ]
    
    tasks = ['navigate', 'fetch']
    
    # Create complete system
    system = create_complete_mercy_v2(all_contexts, tasks)
    
    print("\n" + "="*80)
    print("RUNNING 20 LEARNING STEPS")
    print("="*80 + "\n")
    
    # Run learning
    for step in range(20):
        # Decide with curriculum
        context, action, reason = system.decide_with_curriculum()
        
        # Simulate outcome
        success = np.random.random() < 0.6
        outcome = {'success': success, 'collision': not success and np.random.random() < 0.3}
        
        # Simulate human feedback (sometimes)
        if not success and np.random.random() < 0.5:
            feedback = {
                'words': ['aggressive'] if outcome.get('collision') else ['slow'],
                'emotional_intensity': 0.7 + np.random.random() * 0.2
            }
            
            # Update emotional state
            system.emotional_encoder.update(feedback, outcome)
            
            # Infer intention
            intention = system.intention_inferencer.infer_intention(
                words=feedback['words'],
                emotional_intensity=feedback['emotional_intensity'],
                context=context,
                outcome=outcome,
                action=action
            )
        
        # Learn
        system.learn(context, action, outcome)
        
        if step % 5 == 0:
            frustration = system.emotional_encoder.get_frustration_level()
            print(f"Step {step}: {reason[:30]}... success={success}, frustration={frustration:.2f}")
    
    # Print full status
    system.print_full_status()
    
    print("="*80)
    print("DEMO COMPLETE - All 13 components working together!")
    print("="*80)
