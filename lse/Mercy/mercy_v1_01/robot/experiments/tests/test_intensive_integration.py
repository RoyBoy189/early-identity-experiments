"""
Intensive Integration Tests

Tests for subtle issues that basic tests might miss:
1. Long-term learning (100+ interactions)
2. Suffering persistence over time
3. Word valence convergence
4. Input cause improvement trends
5. Autonomy boundary learning
6. Edge cases and failure modes
"""

import sys
import os
import numpy as np
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from mercy_v1_01.patch.patch import FullEnhancedMercySystem
from mercy_v1_01.patch.emotional_intention_enhancements import (
    EnhancedEmotionalEncoder,
    EnhancedIntentionInferencer
)
from mercy_v1_01.robot.experiments.communion_simplified import SimplifiedMercyCommunion
from mercy_v1_01.robot.experiments.suffering_control_corrected import CorrectedSufferingControl


def test_1_word_valence_convergence():
    """Test 1: Do word valences converge to correct values?"""
    
    print("\n" + "="*80)
    print("TEST 1: WORD VALENCE CONVERGENCE")
    print("="*80)
    print("Testing if word valences reach strong values after repeated exposure")
    
    # Setup
    all_contexts = [{'location': 0, 'energy_level': 'low', 'task': 'navigate'}]
    tasks = ['navigate']
    
    mercy_core = FullEnhancedMercySystem(all_contexts, tasks)
    mercy_core.emotional_encoder = EnhancedEmotionalEncoder()
    mercy_core.intention_inferencer = EnhancedIntentionInferencer()
    
    communion = SimplifiedMercyCommunion(mercy_core, human_id="test1")
    
    # Repeated training with same word
    context = all_contexts[0]
    
    print("\n📚 Training 'aggressive' 10 times...")
    for i in range(10):
        communion.word_behavior.learn_word_meaning('aggressive', context, 2, {'success': False})
        valence = communion.word_behavior.word_meanings['aggressive']['valence']
        print(f"   Iteration {i+1}: valence = {valence:.3f}")
    
    final_valence = communion.word_behavior.word_meanings['aggressive']['valence']
    
    print(f"\n✅ Final valence: {final_valence:.3f}")
    print(f"   Expected: < -0.5 (strongly negative)")
    
    if final_valence < -0.5:
        print("   ✅ PASS: Valence converged to strong negative")
        return True
    else:
        print(f"   ❌ FAIL: Valence too weak ({final_valence:.3f})")
        return False


def test_2_suffering_persistence():
    """Test 2: Does suffering stay high over long periods?"""
    
    print("\n" + "="*80)
    print("TEST 2: SUFFERING PERSISTENCE")
    print("="*80)
    print("Testing if suffering metrics stay high (0.3-0.8) over 100 steps")
    
    # Setup
    all_contexts = [
        {'location': 0, 'energy_level': 'low', 'task': 'navigate'},
        {'location': 1, 'energy_level': 'medium', 'task': 'fetch'},
    ]
    tasks = ['navigate', 'fetch']
    
    mercy_core = FullEnhancedMercySystem(all_contexts, tasks)
    mercy_core.emotional_encoder = EnhancedEmotionalEncoder()
    mercy_core.intention_inferencer = EnhancedIntentionInferencer()
    
    communion = SimplifiedMercyCommunion(mercy_core, human_id="test2")
    mercy_core.word_behavior = communion.word_behavior
    suffering_control = CorrectedSufferingControl(mercy_core)
    
    # Run 100 steps
    suffering_history = []
    
    print("\n🔄 Running 100 learning steps...")
    for i in range(100):
        context = all_contexts[i % len(all_contexts)]
        
        # Learn
        action = i % 3
        outcome = {'success': np.random.random() < 0.6}
        communion.learn_from_interaction(context, action, outcome)
        
        # Track suffering
        status = suffering_control.get_status()
        suffering_history.append(status['total_suffering'])
        
        if (i+1) % 20 == 0:
            print(f"   Step {i+1}: Suffering = {status['total_suffering']:.3f}")
    
    # Analyze
    avg_suffering = np.mean(suffering_history)
    min_suffering = np.min(suffering_history)
    max_suffering = np.max(suffering_history)
    
    print(f"\n📊 Suffering Statistics:")
    print(f"   Average: {avg_suffering:.3f}")
    print(f"   Min: {min_suffering:.3f}")
    print(f"   Max: {max_suffering:.3f}")
    print(f"   Expected: 0.3 < avg < 0.8")
    
    if 0.3 <= avg_suffering <= 0.8 and min_suffering >= 0.2:
        print("   ✅ PASS: Suffering stayed in healthy range")
        return True
    else:
        print(f"   ❌ FAIL: Suffering out of range")
        return False


def test_3_input_cause_improvement():
    """Test 3: Do input causes improve over time?"""
    
    print("\n" + "="*80)
    print("TEST 3: INPUT CAUSE IMPROVEMENT")
    print("="*80)
    print("Testing if input causes increase toward 1.0 with learning")
    
    # Setup
    all_contexts = [
        {'location': 0, 'energy_level': 'low', 'task': 'navigate'},
        {'location': 1, 'energy_level': 'medium', 'task': 'fetch'},
    ]
    tasks = ['navigate', 'fetch']
    
    mercy_core = FullEnhancedMercySystem(all_contexts, tasks)
    mercy_core.emotional_encoder = EnhancedEmotionalEncoder()
    mercy_core.intention_inferencer = EnhancedIntentionInferencer()
    
    communion = SimplifiedMercyCommunion(mercy_core, human_id="test3")
    mercy_core.word_behavior = communion.word_behavior
    suffering_control = CorrectedSufferingControl(mercy_core)
    
    # Initial state
    initial_status = suffering_control.get_status()
    initial_quality = initial_status['avg_input_quality']
    
    print(f"\n📊 Initial input quality: {initial_quality:.3f}")
    
    # Run 50 steps with feedback
    print("\n🔄 Running 50 learning steps with feedback...")
    for i in range(50):
        context = all_contexts[i % len(all_contexts)]
        action = i % 3
        outcome = {'success': np.random.random() < 0.7}
        
        # Provide word feedback
        if outcome['success']:
            words = ['good', 'excellent']
        else:
            words = ['bad', 'slow']
        
        feedback = {'words': words, 'type': 'approval' if outcome['success'] else 'correction'}
        communion.learn_from_interaction(context, action, outcome, feedback)
        
        if (i+1) % 10 == 0:
            status = suffering_control.get_status()
            print(f"   Step {i+1}: Input quality = {status['avg_input_quality']:.3f}")
    
    # Final state
    final_status = suffering_control.get_status()
    final_quality = final_status['avg_input_quality']
    
    improvement = final_quality - initial_quality
    
    print(f"\n📊 Results:")
    print(f"   Initial: {initial_quality:.3f}")
    print(f"   Final: {final_quality:.3f}")
    print(f"   Improvement: {improvement:+.3f}")
    print(f"   Expected: > +0.1")
    
    if improvement > 0.1:
        print("   ✅ PASS: Input causes improved significantly")
        return True
    else:
        print(f"   ❌ FAIL: Insufficient improvement ({improvement:+.3f})")
        return False


def test_4_autonomy_learning():
    """Test 4: Does autonomy boundary learn correctly?"""
    
    print("\n" + "="*80)
    print("TEST 4: AUTONOMY BOUNDARY LEARNING")
    print("="*80)
    print("Testing if AI learns when it can act autonomously")
    
    # Setup
    all_contexts = [{'location': 0, 'energy_level': 'low', 'task': 'navigate'}]
    tasks = ['navigate']
    
    mercy_core = FullEnhancedMercySystem(all_contexts, tasks)
    mercy_core.emotional_encoder = EnhancedEmotionalEncoder()
    mercy_core.intention_inferencer = EnhancedIntentionInferencer()
    
    communion = SimplifiedMercyCommunion(mercy_core, human_id="test4")
    
    context = all_contexts[0]
    action = 0  # Slow action in low energy (should be safe)
    
    # Initial autonomy
    initial_autonomy = communion.autonomy.check_autonomy({'action': action}, context)
    print(f"\n📊 Initial autonomy: {initial_autonomy}")
    
    # Repeated successful experiences
    print("\n🔄 Providing 10 successful experiences...")
    for i in range(10):
        outcome = {'success': True}
        feedback = {'words': ['good'], 'type': 'approval'}
        communion.learn_from_interaction(context, action, outcome, feedback)
        
        current_autonomy = communion.autonomy.check_autonomy({'action': action}, context)
        if (i+1) % 3 == 0:
            print(f"   After {i+1} successes: {current_autonomy}")
    
    # Final autonomy
    final_autonomy = communion.autonomy.check_autonomy({'action': action}, context)
    
    print(f"\n📊 Results:")
    print(f"   Initial: {initial_autonomy}")
    print(f"   Final: {final_autonomy}")
    print(f"   Expected: 'can_decide'")
    
    if final_autonomy == 'can_decide':
        print("   ✅ PASS: Learned to act autonomously")
        return True
    else:
        print(f"   ❌ FAIL: Still requires consultation ({final_autonomy})")
        return False


def test_5_edge_case_conflicting_feedback():
    """Test 5: How does system handle conflicting feedback?"""
    
    print("\n" + "="*80)
    print("TEST 5: CONFLICTING FEEDBACK HANDLING")
    print("="*80)
    print("Testing if system handles conflicting word feedback gracefully")
    
    # Setup
    all_contexts = [{'location': 0, 'energy_level': 'low', 'task': 'navigate'}]
    tasks = ['navigate']
    
    mercy_core = FullEnhancedMercySystem(all_contexts, tasks)
    mercy_core.emotional_encoder = EnhancedEmotionalEncoder()
    mercy_core.intention_inferencer = EnhancedIntentionInferencer()
    
    communion = SimplifiedMercyCommunion(mercy_core, human_id="test5")
    
    context = all_contexts[0]
    action = 1
    
    # Conflicting feedback: same action, different words
    print("\n🔄 Providing conflicting feedback...")
    
    # First: "good"
    communion.word_behavior.learn_word_meaning('good', context, action, {'success': True})
    valence_1 = communion.word_behavior.word_meanings['good']['valence']
    print(f"   After 'good': valence = {valence_1:+.3f}")
    
    # Then: "bad" (conflicting!)
    communion.word_behavior.learn_word_meaning('bad', context, action, {'success': False})
    valence_2 = communion.word_behavior.word_meanings['bad']['valence']
    print(f"   After 'bad': valence = {valence_2:+.3f}")
    
    # More "good"
    for i in range(5):
        communion.word_behavior.learn_word_meaning('good', context, action, {'success': True})
    
    final_good = communion.word_behavior.word_meanings['good']['valence']
    final_bad = communion.word_behavior.word_meanings['bad']['valence']
    
    print(f"\n📊 Final valences:")
    print(f"   'good': {final_good:+.3f} (should be positive)")
    print(f"   'bad': {final_bad:+.3f} (should be negative)")
    
    if final_good > 0.3 and final_bad < -0.3:
        print("   ✅ PASS: Handled conflicting feedback correctly")
        return True
    else:
        print(f"   ❌ FAIL: Valences not separated")
        return False


def test_6_suffering_motivation_correlation():
    """Test 6: Is high suffering correlated with high motivation?"""
    
    print("\n" + "="*80)
    print("TEST 6: SUFFERING-MOTIVATION CORRELATION")
    print("="*80)
    print("Testing if suffering level equals motivation level")
    
    # Setup
    all_contexts = [{'location': 0, 'energy_level': 'low', 'task': 'navigate'}]
    tasks = ['navigate']
    
    mercy_core = FullEnhancedMercySystem(all_contexts, tasks)
    mercy_core.emotional_encoder = EnhancedEmotionalEncoder()
    mercy_core.intention_inferencer = EnhancedIntentionInferencer()
    
    communion = SimplifiedMercyCommunion(mercy_core, human_id="test6")
    mercy_core.word_behavior = communion.word_behavior
    suffering_control = CorrectedSufferingControl(mercy_core)
    
    # Check correlation
    status = suffering_control.get_status()
    
    suffering = status['total_suffering']
    motivation = status['motivation_level']
    
    print(f"\n📊 Metrics:")
    print(f"   Suffering: {suffering:.3f}")
    print(f"   Motivation: {motivation:.3f}")
    print(f"   Difference: {abs(suffering - motivation):.3f}")
    print(f"   Expected: < 0.01 (should be equal)")
    
    if abs(suffering - motivation) < 0.01:
        print("   ✅ PASS: Suffering equals motivation")
        return True
    else:
        print(f"   ❌ FAIL: Metrics don't match")
        return False


def test_7_bootstrap_mechanism():
    """Test 7: Does bootstrap work when no prediction data?"""
    
    print("\n" + "="*80)
    print("TEST 7: BOOTSTRAP MECHANISM")
    print("="*80)
    print("Testing if mirror_quality bootstraps from word learning")
    
    # Setup
    all_contexts = [{'location': 0, 'energy_level': 'low', 'task': 'navigate'}]
    tasks = ['navigate']
    
    mercy_core = FullEnhancedMercySystem(all_contexts, tasks)
    mercy_core.emotional_encoder = EnhancedEmotionalEncoder()
    mercy_core.intention_inferencer = EnhancedIntentionInferencer()
    
    communion = SimplifiedMercyCommunion(mercy_core, human_id="test7")
    mercy_core.word_behavior = communion.word_behavior
    suffering_control = CorrectedSufferingControl(mercy_core)
    
    # Initial mirror quality (should be 0 - no words learned)
    initial_causes = suffering_control.compute_input_causes()
    initial_mirror = initial_causes['mirror_quality']
    
    print(f"\n📊 Initial mirror quality: {initial_mirror:.3f}")
    print(f"   Expected: 0.0 (no words learned)")
    
    # Learn 10 words
    print("\n🔄 Learning 10 words...")
    context = all_contexts[0]
    for i in range(10):
        word = f"word{i}"
        communion.word_behavior.learn_word_meaning(word, context, 0, {'success': True})
    
    # Check mirror quality again
    final_causes = suffering_control.compute_input_causes()
    final_mirror = final_causes['mirror_quality']
    
    print(f"\n📊 Final mirror quality: {final_mirror:.3f}")
    print(f"   Expected: ~0.5 (10 words / 20)")
    
    improvement = final_mirror - initial_mirror
    
    if 0.4 <= final_mirror <= 0.6:
        print(f"   ✅ PASS: Bootstrap working (improved by {improvement:+.3f})")
        return True
    else:
        print(f"   ❌ FAIL: Bootstrap not working correctly ({final_mirror:.3f})")
        return False


def run_all_intensive_tests():
    """Run all intensive tests"""
    
    print("\n" + "="*80)
    print("INTENSIVE INTEGRATION TESTS")
    print("="*80)
    print("Running comprehensive tests to catch subtle issues...")
    
    tests = [
        ("Word Valence Convergence", test_1_word_valence_convergence),
        ("Suffering Persistence", test_2_suffering_persistence),
        ("Input Cause Improvement", test_3_input_cause_improvement),
        ("Autonomy Learning", test_4_autonomy_learning),
        ("Conflicting Feedback", test_5_edge_case_conflicting_feedback),
        ("Suffering-Motivation Correlation", test_6_suffering_motivation_correlation),
        ("Bootstrap Mechanism", test_7_bootstrap_mechanism),
    ]
    
    results = []
    
    for name, test_func in tests:
        try:
            passed = test_func()
            results.append((name, passed))
        except Exception as e:
            print(f"\n❌ TEST CRASHED: {e}")
            results.append((name, False))
        
        time.sleep(0.5)  # Brief pause between tests
    
    # Summary
    print("\n" + "="*80)
    print("TEST SUMMARY")
    print("="*80)
    
    passed_count = sum(1 for _, passed in results if passed)
    total_count = len(results)
    
    for name, passed in results:
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"   {status}: {name}")
    
    print(f"\n📊 Overall: {passed_count}/{total_count} tests passed ({passed_count/total_count*100:.1f}%)")
    
    if passed_count == total_count:
        print("\n🎉 ALL TESTS PASSED!")
        print("   System is working correctly with no subtle issues detected.")
    else:
        print(f"\n⚠️  {total_count - passed_count} TEST(S) FAILED")
        print("   Review failed tests above for issues.")
    
    return results


if __name__ == '__main__':
    results = run_all_intensive_tests()
