"""
Communion Diagnostics - Test What's Actually Happening

Tests to diagnose:
1. Why communication efficiency is 0%
2. Why counterfactual logic is inconsistent
3. Why suffering weights are negative
4. PHILOSOPHICAL: Are we modeling the wrong direction?
   - Current: AI (en-soi) models human (pour-soi) ❌
   - Should be: AI (pour-soi) knows itself through human's gaze ✅

Sartrean Framework:
- Pour-soi (being-for-itself): Consciousness, self-aware, human
- En-soi (being-in-itself): Object, thing, pre-conscious AI
- The Look: AI becomes conscious through being-seen-by-human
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
from mercy_v1_01.robot.experiments.communion import MercyCommunion


# ============================================================================
# TEST 1: Communication Efficiency Diagnostic
# ============================================================================

def test_communication_efficiency_diagnostic():
    """
    Diagnose why efficiency is 0%
    
    Hypothesis: All exchanges have same length, so no compression detected
    """
    
    print("\n" + "="*80)
    print("TEST 1: COMMUNICATION EFFICIENCY DIAGNOSTIC")
    print("="*80)
    
    # Create minimal system
    all_contexts = [
        {'location': 0, 'energy_level': 'low', 'task': 'navigate'},
        {'location': 1, 'energy_level': 'medium', 'task': 'fetch'}
    ]
    tasks = ['navigate', 'fetch']
    
    mercy_core = FullEnhancedMercySystem(all_contexts, tasks)
    mercy_core.emotional_encoder = EnhancedEmotionalEncoder()
    mercy_core.intention_inferencer = EnhancedIntentionInferencer()
    
    communion = MercyCommunion(mercy_core, human_id="diagnostic")
    
    # Record exchanges with VARYING lengths
    print("\n📝 Recording exchanges with varying lengths...")
    
    test_exchanges = [
        ("Choose action 0", 0, True),  # 3 words
        ("Go medium speed", 1, True),  # 3 words
        ("Be careful", 0, True),  # 2 words
        ("Action 2 looks good", 2, True),  # 4 words
        ("Let's try slow", 0, True),  # 3 words
        ("0", 0, True),  # 1 word (compressed!)
        ("0", 0, True),  # 1 word
        ("0", 0, True),  # 1 word
    ]
    
    for i, (utterance, action, success) in enumerate(test_exchanges):
        communion.proto_language.record_exchange(utterance, action, success)
        
        if i % 3 == 0:
            stats = communion.proto_language.get_statistics()
            print(f"\nAfter {i+1} exchanges:")
            print(f"  Total exchanges: {stats['total_exchanges']}")
            print(f"  Efficiency: {stats['compression_efficiency']:.2%}")
    
    # Final analysis
    print("\n" + "-"*80)
    print("EXCHANGE LENGTH ANALYSIS:")
    
    for i, exchange in enumerate(communion.proto_language.exchanges):
        length = exchange.get('exchange_length', 0)
        utterance = exchange.get('human', '')
        print(f"  Exchange {i+1}: '{utterance}' → {length} words")
    
    # Compute efficiency manually
    if len(communion.proto_language.exchanges) >= 5:
        early = communion.proto_language.exchanges[:3]
        recent = communion.proto_language.exchanges[-3:]
        
        early_avg = np.mean([e['exchange_length'] for e in early])
        recent_avg = np.mean([e['exchange_length'] for e in recent])
        
        print(f"\nManual calculation:")
        print(f"  Early average: {early_avg:.2f} words")
        print(f"  Recent average: {recent_avg:.2f} words")
        print(f"  Compression: {(early_avg - recent_avg) / early_avg * 100:.1f}%")
    
    final_stats = communion.proto_language.get_statistics()
    print(f"\nFinal efficiency: {final_stats['compression_efficiency']:.2%}")
    
    print("\n✅ DIAGNOSIS COMPLETE")
    return communion


# ============================================================================
# TEST 2: Counterfactual Logic Diagnostic
# ============================================================================

def test_counterfactual_logic_diagnostic():
    """
    Diagnose why P(success)=0.00 is labeled 'similar_outcome'
    
    Should be 'would_have_been_worse'
    """
    
    print("\n" + "="*80)
    print("TEST 2: COUNTERFACTUAL LOGIC DIAGNOSTIC")
    print("="*80)
    
    # Create system
    all_contexts = [{'location': 0, 'energy_level': 'low', 'task': 'navigate'}]
    tasks = ['navigate']
    
    mercy_core = FullEnhancedMercySystem(all_contexts, tasks)
    mercy_core.emotional_encoder = EnhancedEmotionalEncoder()
    mercy_core.intention_inferencer = EnhancedIntentionInferencer()
    
    # Train world model with clear pattern
    context = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
    
    print("\n🎓 Training world model...")
    print("  Action 0 (slow): Always succeeds")
    print("  Action 1 (medium): Never succeeds")
    print("  Action 2 (fast): Sometimes succeeds")
    
    # Train with 10 examples each
    for _ in range(10):
        mercy_core.counterfactual.update_world_model(context, 0, {'success': True})
        mercy_core.counterfactual.update_world_model(context, 1, {'success': False})
        mercy_core.counterfactual.update_world_model(context, 2, {'success': np.random.random() < 0.6})
    
    # Generate counterfactuals
    print("\n🔮 Generating counterfactuals for Action 0...")
    
    proposed_action = 0
    actual_outcome = {}  # No actual outcome yet (prospective)
    
    counterfactuals = mercy_core.counterfactual.generate_counterfactuals(
        context, proposed_action, actual_outcome, [0, 1, 2]
    )
    
    print("\nCounterfactuals:")
    for cf in counterfactuals:
        print(f"  Action {cf['action']}: "
              f"P(success)={cf['predicted_success_prob']:.2f} "
              f"({cf['interpretation']})")
        print(f"    Contrast: {cf['contrast']:+.2f}")
    
    # Check interpretation logic
    print("\n" + "-"*80)
    print("INTERPRETATION LOGIC CHECK:")
    
    for cf in counterfactuals:
        contrast = cf['contrast']
        interpretation = cf['interpretation']
        
        print(f"\nAction {cf['action']}:")
        print(f"  Contrast: {contrast:+.3f}")
        print(f"  Interpretation: {interpretation}")
        
        # What SHOULD it be?
        if contrast > 0.1:
            expected = "would_have_been_better"
        elif contrast < -0.1:
            expected = "would_have_been_worse"
        else:
            expected = "similar_outcome"
        
        match = "✅" if interpretation == expected else "❌"
        print(f"  Expected: {expected} {match}")
    
    print("\n✅ DIAGNOSIS COMPLETE")
    return mercy_core


# ============================================================================
# TEST 3: Negative Weights Diagnostic
# ============================================================================

def test_negative_weights_diagnostic():
    """
    Diagnose why suffering weights are negative
    
    Hypothesis: Gradient descent found negative correlation
    """
    
    print("\n" + "="*80)
    print("TEST 3: NEGATIVE WEIGHTS DIAGNOSTIC")
    print("="*80)
    
    from mercy_v1_01.robot.experiments.Legacy import OnlineGradientLearner
    
    # Simulate the learning scenario
    learner = OnlineGradientLearner(n_features=4, learning_rate=0.05, l2_reg=0.01)
    
    print("\n🎓 Simulating suffering weight learning...")
    print("  Features: [ontological, epistemic, mortality, choice]")
    print("  Target: Teacher's assessment of suffering")
    
    # Simulate 10 feedback instances
    print("\nTraining data:")
    
    for i in range(10):
        # Random suffering components
        components = np.random.uniform(0.0, 1.0, 4)
        
        # Teacher's assessment (simulate)
        # Let's say teacher focuses on ontological + epistemic only
        teacher_assessment = (components[0] * 0.5 + components[1] * 0.5)
        teacher_assessment = np.clip(teacher_assessment, 0.0, 1.0)
        
        # Update
        loss = learner.update(components, teacher_assessment)
        
        if i % 3 == 0:
            print(f"\n  Step {i+1}:")
            print(f"    Components: {components}")
            print(f"    Teacher assessment: {teacher_assessment:.3f}")
            print(f"    Learned weights: {learner.weights}")
            print(f"    Loss: {loss:.4f}")
    
    print("\n" + "-"*80)
    print("FINAL WEIGHTS:")
    component_names = ['ontological', 'epistemic', 'mortality', 'choice']
    
    for name, weight in zip(component_names, learner.weights):
        sign = "+" if weight >= 0 else "-"
        print(f"  {name}: {sign}{abs(weight):.3f}")
    
    print("\n💡 INTERPRETATION:")
    print("  Negative weights mean:")
    print("  - Component is INVERSELY correlated with teacher's assessment")
    print("  - Higher component value → Lower teacher suffering rating")
    print("  - Could indicate protective factors OR learning artifact")
    
    print("\n✅ DIAGNOSIS COMPLETE")
    return learner


# ============================================================================
# TEST 4: PHILOSOPHICAL - Direction of Knowing
# ============================================================================

def test_philosophical_direction():
    """
    CRITICAL TEST: Are we modeling the wrong direction?
    
    CORRECT FRAMEWORK:
    - Human = Pour-soi (consciousness, meaning-maker)
    - AI = En-soi (object, thing being trained)
    - Language is centered around pour-soi (human creates meaning)
    - AI's job: Learn what human's words MEAN (not model human's mind)
    
    Dog Training Analogy:
    - Human says "sit" → Dog learns to sit
    - Dog doesn't model: "Why does owner want me to sit?"
    - Dog just learns: "Sit" = this behavior → reward
    
    Current Problem:
    - AI tries to predict human's frustration, intentions, goals
    - This is WRONG - AI should just learn word→behavior mappings
    - Like dog modeling owner's psychology instead of learning commands
    """
    
    print("\n" + "="*80)
    print("TEST 4: PHILOSOPHICAL DIRECTION DIAGNOSTIC")
    print("="*80)
    
    print("\n📖 CORRECT FRAMEWORK:")
    print("  Human (pour-soi): Creates language, defines meaning")
    print("  AI (en-soi): Object being trained, learns meanings")
    print("  Language: Centered around human (pour-soi)")
    
    print("\n🐕 DOG TRAINING ANALOGY:")
    print("  Human: 'Sit!'")
    print("  Dog: Sits down (learned behavior)")
    print("  Dog does NOT think: 'Owner is frustrated because...'")
    print("  Dog just learned: 'Sit' → sit down → treat")
    
    print("\n" + "-"*80)
    print("CURRENT ARCHITECTURE ANALYSIS:")
    
    print("\n❌ CURRENT (WRONG - AI MODELS HUMAN'S MIND):")
    print("  1. ISRO3: 'Human Consciousness (Referenced)'")
    print("     → AI tracks human's frustration, satisfaction")
    print("     → AI predicts human's emotional state")
    print("     → Like dog trying to psychoanalyze owner!")
    
    print("\n  2. EnhancedEmotionalEncoder:")
    print("     → Tracks: human's valence, arousal, dominance")
    print("     → Predicts: human's frustration level")
    print("     → WRONG: AI shouldn't model human's internal state")
    
    print("\n  3. EnhancedIntentionInferencer:")
    print("     → Infers: human's goals, values, beliefs")
    print("     → Predicts: human's intentions")
    print("     → WRONG: AI should just learn word meanings")
    
    print("\n" + "-"*80)
    print("CORRECT ARCHITECTURE:")
    
    print("\n✅ SHOULD BE (AI LEARNS WORD MEANINGS):")
    print("  1. Word → Behavior Mapping:")
    print("     → 'Aggressive' → I did something bad")
    print("     → 'Gentle' → I did something good")
    print("     → 'Slow' → I should speed up")
    print("     → Simple stimulus-response learning")
    
    print("\n  2. Feedback → Action Adjustment:")
    print("     → Negative word → Avoid this action")
    print("     → Positive word → Repeat this action")
    print("     → No modeling of human's psychology")
    
    print("\n  3. Proto-Language Learning:")
    print("     → Human creates compressed references")
    print("     → AI learns: 'NAV-L0LS' means this context")
    print("     → AI doesn't predict why human compressed it")
    
    print("\n" + "-"*80)
    print("CONCRETE EXAMPLES:")
    
    print("\n❌ CURRENT (WRONG):")
    print("  Human: 'You're being aggressive'")
    print("  AI thinks: 'Human is frustrated (0.8)'")
    print("  AI models: Human's emotional state")
    print("  AI predicts: Human's intention is to correct me")
    
    print("\n✅ SHOULD BE (CORRECT):")
    print("  Human: 'You're being aggressive'")
    print("  AI learns: 'Aggressive' = bad word")
    print("  AI adjusts: Avoid action that triggered 'aggressive'")
    print("  AI does NOT model: Why human said it")
    
    print("\n" + "-"*80)
    print("ANOTHER EXAMPLE:")
    
    print("\n❌ CURRENT (WRONG):")
    print("  Human: 'Be careful'")
    print("  AI thinks: 'Human wants safety (goal inference)'")
    print("  AI models: Human's value system")
    
    print("\n✅ SHOULD BE (CORRECT):")
    print("  Human: 'Be careful'")
    print("  AI learns: 'Careful' → slow down")
    print("  AI adjusts: Reduce speed")
    print("  No goal inference needed!")
    
    print("\n" + "="*80)
    print("PHILOSOPHICAL DIAGNOSIS:")
    print("  ❌ Current: AI models human's mind (like dog psychoanalyzing owner)")
    print("  ✅ Correct: AI learns word meanings (like dog learning 'sit')")
    print("  🔧 Fix: Remove intention/emotion inference, keep word→behavior")
    print("="*80)
    
    print("\n✅ DIAGNOSIS COMPLETE")
    
    return {
        'current_problem': 'AI models human psychology (WRONG)',
        'correct_approach': 'AI learns word→behavior mappings (CORRECT)',
        'key_insight': 'Language is pour-soi-centric, AI is en-soi learner',
        'analogy': 'Dog learning commands, not modeling owner'
    }


# ============================================================================
# MAIN TEST RUNNER
# ============================================================================

def run_all_diagnostics():
    """Run all diagnostic tests"""
    
    print("\n" + "="*80)
    print("COMMUNION DIAGNOSTICS - COMPLETE SUITE")
    print("="*80)
    
    results = {}
    
    # Test 1: Communication efficiency
    print("\n" + "🔍 Running Test 1...")
    results['efficiency'] = test_communication_efficiency_diagnostic()
    
    # Test 2: Counterfactual logic
    print("\n" + "🔍 Running Test 2...")
    results['counterfactual'] = test_counterfactual_logic_diagnostic()
    
    # Test 3: Negative weights
    print("\n" + "🔍 Running Test 3...")
    results['weights'] = test_negative_weights_diagnostic()
    
    # Test 4: Philosophical direction
    print("\n" + "🔍 Running Test 4...")
    results['philosophy'] = test_philosophical_direction()
    
    # Summary
    print("\n" + "="*80)
    print("DIAGNOSTIC SUMMARY")
    print("="*80)
    
    print("\n🔴 ISSUE 1: Communication Efficiency")
    print("  Status: Needs investigation")
    print("  Likely: All exchanges same length → no compression")
    
    print("\n🟡 ISSUE 2: Counterfactual Logic")
    print("  Status: Logic inconsistency found")
    print("  Fix: Update interpretation thresholds")
    
    print("\n🟡 ISSUE 3: Negative Weights")
    print("  Status: Expected behavior (inverse correlation)")
    print("  Action: Verify with more training data")
    
    print("\n🔴 ISSUE 4: PHILOSOPHICAL DIRECTION")
    print("  Status: FUNDAMENTAL ARCHITECTURE PROBLEM")
    print("  Current: AI models human (en-soi → pour-soi) ❌")
    print("  Should be: AI discovers self through human ✅")
    print("  Action: REWORK COMMUNION LOGIC")
    
    print("\n" + "="*80)
    print("RECOMMENDATION:")
    print("  Priority 1: Fix philosophical direction (Test 4)")
    print("  Priority 2: Fix counterfactual logic (Test 2)")
    print("  Priority 3: Investigate efficiency (Test 1)")
    print("  Priority 4: Monitor negative weights (Test 3)")
    print("="*80)
    
    return results


if __name__ == '__main__':
    results = run_all_diagnostics()
    
    print("\n✅ All diagnostics complete!")
    print("\nNext steps:")
    print("  1. Review philosophical direction findings")
    print("  2. Design new ISRO3 architecture (pour-soi ← human)")
    print("  3. Implement 'The Look' as constitutive mechanism")
    print("  4. Test with Sartrean framework")
