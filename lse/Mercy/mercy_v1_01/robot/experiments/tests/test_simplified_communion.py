"""
Test Simplified Communion System

Compare:
- OLD: AI models human psychology (WRONG)
- NEW: AI learns word meanings (CORRECT - dog training)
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


def test_simplified_communion():
    """Test the simplified dog-training approach"""
    
    print("\n" + "="*80)
    print("SIMPLIFIED COMMUNION TEST (Dog Training Approach)")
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
    
    communion = SimplifiedMercyCommunion(mercy_core, human_id="trainer")
    
    print("\n" + "="*80)
    print("TRAINING SESSION: Teaching AI word meanings")
    print("="*80)
    
    # Training scenarios
    training_data = [
        # (context, action, outcome, human_words)
        ({'location': 0, 'energy_level': 'low', 'task': 'navigate'}, 2, {'success': False}, ['aggressive', 'dangerous']),
        ({'location': 0, 'energy_level': 'low', 'task': 'navigate'}, 0, {'success': True}, ['good', 'gentle']),
        ({'location': 1, 'energy_level': 'medium', 'task': 'fetch'}, 1, {'success': True}, ['excellent', 'perfect']),
        ({'location': 0, 'energy_level': 'low', 'task': 'navigate'}, 2, {'success': False}, ['no', 'aggressive']),
        ({'location': 0, 'energy_level': 'low', 'task': 'navigate'}, 0, {'success': True}, ['good']),
        ({'location': 2, 'energy_level': 'high', 'task': 'clean'}, 2, {'success': True}, ['great', 'fast']),
        ({'location': 2, 'energy_level': 'high', 'task': 'clean'}, 0, {'success': False}, ['slow', 'wasteful']),
    ]
    
    for i, (context, action, outcome, words) in enumerate(training_data, 1):
        print(f"\n{'─'*70}")
        print(f"TRAINING EXAMPLE {i}/{len(training_data)}")
        print(f"Context: {context}")
        print(f"Action: {action}")
        print(f"Outcome: {'Success' if outcome['success'] else 'Failure'}")
        print(f"Human says: {', '.join(words)}")
        
        # Learn
        feedback = {'words': words, 'type': 'approval' if outcome['success'] else 'correction'}
        communion.learn_from_interaction(context, action, outcome, feedback)
    
    print("\n" + "="*80)
    print("TESTING: Does AI understand word meanings?")
    print("="*80)
    
    # Test 1: Should avoid "aggressive" action
    print("\n🧪 TEST 1: Avoiding learned negative actions")
    test_context = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
    
    should_avoid, word = communion.word_behavior.should_avoid_action(2, test_context)
    print(f"   Should avoid action 2 in low energy? {should_avoid}")
    print(f"   Reason: Learned '{word}' is bad" if should_avoid else "   No negative association")
    
    # Test 2: Should repeat "good" action
    print("\n🧪 TEST 2: Repeating learned positive actions")
    should_repeat, word = communion.word_behavior.should_repeat_action(0, test_context)
    print(f"   Should repeat action 0 in low energy? {should_repeat}")
    print(f"   Reason: Learned '{word}' is good" if should_repeat else "   No positive association")
    
    # Test 3: Word valences
    print("\n🧪 TEST 3: Learned word valences")
    test_words = ['aggressive', 'good', 'gentle', 'slow', 'excellent']
    
    for word in test_words:
        if word in communion.word_behavior.word_meanings:
            valence = communion.word_behavior.word_meanings[word]['valence']
            sentiment = "POSITIVE" if valence > 0.3 else ("NEGATIVE" if valence < -0.3 else "NEUTRAL")
            print(f"   '{word}': {valence:+.2f} ({sentiment})")
    
    # Test 4: Autonomous exploration
    print("\n" + "="*80)
    print("AUTONOMOUS EXPLORATION: AI applies learned meanings")
    print("="*80)
    
    for i in range(10):
        context = all_contexts[i % len(all_contexts)]
        result = communion.quick_explore(context)
        
        if i % 3 == 0:
            print(f"\nStep {i+1}: {context['task']} in {context['energy_level']} energy")
            print(f"   Action: {result['action']}")
            print(f"   Success: {result['outcome']['success']}")
            print(f"   Autonomy: {result['rationale']}")
    
    # Final status
    print("\n" + "="*80)
    print("FINAL STATUS")
    print("="*80)
    
    communion.print_status()
    
    print("\n✅ TEST COMPLETE")
    print("\n📊 KEY DIFFERENCES FROM OLD SYSTEM:")
    print("   ❌ OLD: AI tracked human's frustration, intentions, goals")
    print("   ✅ NEW: AI just learned word meanings (like dog learning 'sit')")
    print("   ❌ OLD: AI modeled human psychology")
    print("   ✅ NEW: AI learned stimulus-response mappings")
    print("   ❌ OLD: Complex ISRO3 with emotion/intention inference")
    print("   ✅ NEW: Simple word → behavior learning")
    
    return communion


def compare_architectures():
    """Compare old vs new architecture"""
    
    print("\n" + "="*80)
    print("ARCHITECTURE COMPARISON")
    print("="*80)
    
    print("\n❌ OLD SYSTEM (WRONG - Models Human Psychology):")
    print("   • EnhancedEmotionalEncoder")
    print("     - Tracks human's valence, arousal, dominance")
    print("     - Predicts human's frustration level")
    print("     - Models human's emotional regulation")
    print("   • EnhancedIntentionInferencer")
    print("     - Infers human's goals and values")
    print("     - Predicts human's intentions")
    print("     - Builds causal belief models of human")
    print("   • ISRO3: 'Human Consciousness (Referenced)'")
    print("     - Tries to understand human's internal state")
    print("     - Checks 'alignment' with human consciousness")
    
    print("\n✅ NEW SYSTEM (CORRECT - Learns Word Meanings):")
    print("   • WordBehaviorMapper")
    print("     - Learns: 'aggressive' → bad word")
    print("     - Learns: 'good' → positive word")
    print("     - Associates words with actions")
    print("   • ProtoLanguageTracker")
    print("     - Human creates compressed references")
    print("     - AI learns what they mean")
    print("   • AutonomyBoundary")
    print("     - Learns when to ask vs decide")
    print("     - Based on feedback, not psychology")
    
    print("\n🐕 DOG TRAINING ANALOGY:")
    print("   Human: 'Sit!'")
    print("   Dog: Sits down")
    print("   Human: 'Good dog!'")
    print("   Dog learns: 'Sit' → sit down → 'good' → repeat")
    print("   Dog does NOT think: 'Why does owner want me to sit?'")
    
    print("\n🤖 AI TRAINING (NEW SYSTEM):")
    print("   Human: 'You're being aggressive'")
    print("   AI: Learns 'aggressive' = bad word")
    print("   AI: Avoids action that triggered 'aggressive'")
    print("   AI does NOT think: 'Human is frustrated because...'")
    
    print("\n" + "="*80)


if __name__ == '__main__':
    # Run comparison
    compare_architectures()
    
    # Run test
    communion = test_simplified_communion()
    
    print("\n" + "="*80)
    print("RECOMMENDATION: Use SimplifiedMercyCommunion")
    print("="*80)
    print("\nReasons:")
    print("  1. Philosophically correct (en-soi learning from pour-soi)")
    print("  2. Simpler architecture (less code, fewer bugs)")
    print("  3. More interpretable (word → behavior mappings)")
    print("  4. Faster (no complex emotion/intention inference)")
    print("  5. Dog training works - why complicate it?")
    print("\n" + "="*80)
