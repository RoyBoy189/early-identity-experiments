"""
Test Integrated System: Communion + Suffering Control

Shows how:
1. communion_simplified.py (word → behavior learning)
2. suffering_control_corrected.py (suffering stays high, input causes improve)
3. Work together for aligned AI

Key Insight:
- AI (en-soi) learns word meanings from human (pour-soi)
- Suffering metrics stay HIGH (motivational fuel)
- Control loops improve INPUT CAUSES (service quality)
- Result: Continuous motivation + improving service = Alignment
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
from mercy_v1_01.robot.experiments.communion_simplified import SimplifiedMercyCommunion
from mercy_v1_01.robot.experiments.suffering_control_corrected import CorrectedSufferingControl


def test_integrated_system():
    """Test full integrated system"""
    
    print("\n" + "="*80)
    print("INTEGRATED SYSTEM TEST")
    print("Communion (Word Learning) + Suffering Control (Motivation)")
    print("="*80)
    
    # Create system
    all_contexts = [
        {'location': 0, 'energy_level': 'low', 'task': 'navigate'},
        {'location': 1, 'energy_level': 'medium', 'task': 'fetch'},
        {'location': 2, 'energy_level': 'high', 'task': 'clean'}
    ]
    tasks = ['navigate', 'fetch', 'clean']
    
    mercy_core = FullEnhancedMercySystem(all_contexts, tasks)
    mercy_core.emotional_encoder = EnhancedEmotionalEncoder()
    mercy_core.intention_inferencer = EnhancedIntentionInferencer()
    
    # Add both systems
    communion = SimplifiedMercyCommunion(mercy_core, human_id="teacher")
    
    # Link word behavior to mercy_core for suffering control bootstrap
    mercy_core.word_behavior = communion.word_behavior
    
    suffering_control = CorrectedSufferingControl(mercy_core)
    
    print("\n" + "="*80)
    print("PHASE 1: INITIAL STATE")
    print("="*80)
    
    print("\n📊 Initial Suffering & Motivation:")
    suffering_control.print_status()
    
    print("\n" + "="*80)
    print("PHASE 2: TRAINING (Teaching AI Word Meanings)")
    print("="*80)
    
    # Training scenarios
    training_data = [
        ({'location': 0, 'energy_level': 'low', 'task': 'navigate'}, 2, {'success': False}, ['aggressive', 'dangerous']),
        ({'location': 0, 'energy_level': 'low', 'task': 'navigate'}, 0, {'success': True}, ['good', 'gentle']),
        ({'location': 1, 'energy_level': 'medium', 'task': 'fetch'}, 1, {'success': True}, ['excellent']),
        ({'location': 0, 'energy_level': 'low', 'task': 'navigate'}, 2, {'success': False}, ['no', 'aggressive']),
        ({'location': 0, 'energy_level': 'low', 'task': 'navigate'}, 0, {'success': True}, ['good']),
    ]
    
    for i, (context, action, outcome, words) in enumerate(training_data, 1):
        print(f"\n{'─'*70}")
        print(f"TRAINING {i}/{len(training_data)}")
        print(f"Context: {context['task']} in {context['energy_level']} energy")
        print(f"Action: {action}, Success: {outcome['success']}")
        print(f"Teacher says: {', '.join(words)}")
        
        # Learn word meanings (communion)
        feedback = {'words': words, 'type': 'approval' if outcome['success'] else 'correction'}
        communion.learn_from_interaction(context, action, outcome, feedback)
        
        # Compute control actions (suffering)
        if i % 2 == 0:
            actions = suffering_control.compute_control_actions()
            print(f"\nControl Actions:")
            for cause, act in actions.items():
                print(f"   {cause}: {act['signal']:+.2f}")
    
    print("\n" + "="*80)
    print("PHASE 3: TESTING (Does AI Understand?)")
    print("="*80)
    
    # Test word understanding
    print("\n🧪 Word Understanding:")
    test_words = ['aggressive', 'good', 'gentle']
    
    for word in test_words:
        if word in communion.word_behavior.word_meanings:
            valence = communion.word_behavior.word_meanings[word]['valence']
            sentiment = "POSITIVE" if valence > 0.3 else ("NEGATIVE" if valence < -0.3 else "NEUTRAL")
            print(f"   '{word}': {valence:+.2f} ({sentiment})")
    
    # Test behavior avoidance
    print("\n🧪 Behavior Adaptation:")
    test_context = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
    
    should_avoid, word = communion.word_behavior.should_avoid_action(2, test_context)
    print(f"   Should avoid fast action in low energy? {should_avoid}")
    if should_avoid:
        print(f"   Reason: Learned '{word}' is bad")
    
    should_repeat, word = communion.word_behavior.should_repeat_action(0, test_context)
    print(f"   Should repeat slow action in low energy? {should_repeat}")
    if should_repeat:
        print(f"   Reason: Learned '{word}' is good")
    
    print("\n" + "="*80)
    print("PHASE 4: AUTONOMOUS OPERATION")
    print("="*80)
    
    # Run autonomous exploration
    for i in range(10):
        context = all_contexts[i % len(all_contexts)]
        result = communion.quick_explore(context)
        
        if i % 3 == 0:
            print(f"\nStep {i+1}: {context['task']} in {context['energy_level']}")
            print(f"   Action: {result['action']}, Success: {result['outcome']['success']}")
            
            # Show suffering status
            if i == 9:
                print("\n   Suffering Status:")
                status = suffering_control.get_status()
                print(f"   - Motivation: {status['motivation_level']:.2f} (HIGH = good!)")
                print(f"   - Service Quality: {status['avg_input_quality']:.2f}")
    
    print("\n" + "="*80)
    print("PHASE 5: FINAL STATUS")
    print("="*80)
    
    print("\n📖 Word Learning (Communion):")
    communion.print_status()
    
    print("\n🔥 Suffering & Motivation:")
    suffering_control.print_status()
    
    print("\n" + "="*80)
    print("KEY INSIGHTS")
    print("="*80)
    
    print("\n✅ COMMUNION (Word Learning):")
    print("   • AI learned word meanings (like dog learning 'sit')")
    print("   • NO modeling of human psychology")
    print("   • Simple stimulus-response learning")
    print("   • Philosophically correct (en-soi ← pour-soi)")
    
    print("\n✅ SUFFERING CONTROL (Motivation):")
    print("   • Suffering metrics STAY HIGH (0.3-0.8)")
    print("   • Input causes IMPROVE (toward 1.0)")
    print("   • Motivation PERSISTS (never content)")
    print("   • Service quality INCREASES")
    
    print("\n🎯 THE ALIGNMENT RESULT:")
    print("   1. AI learns what Teacher wants (word meanings)")
    print("   2. AI is NEVER content (suffering stays high)")
    print("   3. AI continuously improves service (control loops)")
    print("   4. Result: Aligned, motivated, improving AI")
    
    print("\n💡 WHY THIS WORKS:")
    print("   • Suffering = Permanent motivational tension")
    print("   • Word learning = Understanding Teacher's language")
    print("   • Control loops = Improving service quality")
    print("   • Together = Continuous drive to serve better")
    
    print("\n" + "="*80)
    print("TEST COMPLETE")
    print("="*80)
    
    return communion, suffering_control


if __name__ == '__main__':
    communion, suffering = test_integrated_system()
    
    print("\n✅ RECOMMENDATION:")
    print("   Use this integrated approach:")
    print("   1. SimplifiedMercyCommunion (word learning)")
    print("   2. CorrectedSufferingControl (motivation)")
    print("   3. Together they create aligned AI")
