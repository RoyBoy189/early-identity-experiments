"""
Solo Test for Legacy.py - Verify Learning Logic

This test isolates Legacy.py to verify:
1. Online gradient descent is actually learning
2. Bayesian parameters are updating correctly
3. Control loops are converging
4. Weights are adapting (not stuck)
5. Thresholds are learning from feedback
"""

import sys
import os
import numpy as np
import time

# Add paths
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from mercy_v1_01.patch.patch import FullEnhancedMercySystem
from mercy_v1_01.patch.emotional_intention_enhancements import (
    EnhancedEmotionalEncoder,
    EnhancedIntentionInferencer
)
from mercy_v1_01.robot.experiments.Legacy import (
    CompleteLearningMercySystem,
    OnlineGradientLearner,
    BayesianParameter,
    ControlLoop
)


# ============================================================================
# TEST 1: Online Gradient Learner
# ============================================================================

def test_online_gradient_learner():
    """Test that gradient descent actually learns"""
    
    print("\n" + "="*80)
    print("TEST 1: ONLINE GRADIENT LEARNER")
    print("="*80)
    
    # Create learner with 3 features
    learner = OnlineGradientLearner(n_features=3, learning_rate=0.1, l2_reg=0.01)
    
    print("\nInitial weights:", learner.weights)
    print("Initial confidence:", learner.get_confidence())
    
    # Generate synthetic data: y = 2*x1 + 3*x2 - 1*x3
    true_weights = np.array([2.0, 3.0, -1.0])
    
    losses = []
    for i in range(100):
        # Random features
        features = np.random.randn(3)
        
        # True target (with small noise)
        target = np.dot(true_weights, features) + np.random.randn() * 0.1
        
        # Update
        loss = learner.update(features, target)
        losses.append(loss)
        
        if i % 20 == 0:
            print(f"\nStep {i}:")
            print(f"  Current weights: {learner.weights}")
            print(f"  Loss: {loss:.4f}")
            print(f"  Confidence: {learner.get_confidence():.3f}")
    
    print("\n" + "-"*80)
    print("RESULTS:")
    print(f"  True weights:    {true_weights}")
    print(f"  Learned weights: {learner.weights}")
    print(f"  Error: {np.linalg.norm(learner.weights - true_weights):.4f}")
    print(f"  Final loss: {losses[-1]:.4f}")
    print(f"  Initial loss: {losses[0]:.4f}")
    print(f"  Loss reduction: {(losses[0] - losses[-1]) / losses[0] * 100:.1f}%")
    print(f"  Final confidence: {learner.get_confidence():.3f}")
    
    # Verify learning happened
    assert losses[-1] < losses[0], "❌ Loss should decrease!"
    assert learner.get_confidence() > 0.5, "❌ Confidence should increase!"
    assert np.linalg.norm(learner.weights - true_weights) < 1.0, "❌ Should converge to true weights!"
    
    print("\n✅ PASSED: Gradient descent is learning correctly")
    return True


# ============================================================================
# TEST 2: Bayesian Parameter
# ============================================================================

def test_bayesian_parameter():
    """Test that Bayesian updating works correctly"""
    
    print("\n" + "="*80)
    print("TEST 2: BAYESIAN PARAMETER")
    print("="*80)
    
    # Create parameter with uniform prior
    param = BayesianParameter('test_param', prior_alpha=1.0, prior_beta=1.0)
    
    print("\nInitial state:")
    print(f"  Mean: {param.mean():.3f}")
    print(f"  Std: {param.std():.3f}")
    print(f"  Epistemic uncertainty: {param.epistemic_uncertainty():.3f}")
    
    # Simulate 80% success rate
    np.random.seed(42)
    true_rate = 0.8
    
    for i in range(50):
        success = np.random.random() < true_rate
        param.update(success)
        
        if i in [4, 9, 19, 49]:
            print(f"\nAfter {i+1} observations:")
            print(f"  Mean: {param.mean():.3f}")
            print(f"  Std: {param.std():.3f}")
            print(f"  Epistemic uncertainty: {param.epistemic_uncertainty():.3f}")
            lower, upper = param.credible_interval(0.95)
            print(f"  95% CI: [{lower:.3f}, {upper:.3f}]")
    
    print("\n" + "-"*80)
    print("RESULTS:")
    print(f"  True rate: {true_rate}")
    print(f"  Learned mean: {param.mean():.3f}")
    print(f"  Error: {abs(param.mean() - true_rate):.3f}")
    print(f"  Final uncertainty: {param.epistemic_uncertainty():.3f}")
    
    # Verify Bayesian updating
    assert abs(param.mean() - true_rate) < 0.1, "❌ Should converge to true rate!"
    assert param.epistemic_uncertainty() < 0.5, "❌ Uncertainty should decrease!"
    assert param.std() < 0.2, "❌ Std should decrease with data!"
    
    print("\n✅ PASSED: Bayesian updating works correctly")
    return True


# ============================================================================
# TEST 3: Control Loop (PID)
# ============================================================================

def test_control_loop():
    """Test that PID controller converges"""
    
    print("\n" + "="*80)
    print("TEST 3: CONTROL LOOP (PID)")
    print("="*80)
    
    # Create control loop targeting 0.0 (minimize suffering)
    controller = ControlLoop(
        name='test_control',
        reference_value=0.0,
        kp=0.5, ki=0.1, kd=0.05
    )
    
    # Simulate system with dynamics: x(t+1) = x(t) + control_signal + noise
    current_value = 1.0  # Start at high value
    
    print(f"\nInitial value: {current_value:.3f}")
    print(f"Target: {controller.reference_value}")
    
    values = []
    for i in range(50):
        # Control step
        action = controller.step(current_value)
        control_signal = action['signal']
        
        # System dynamics (simplified)
        current_value = current_value + control_signal * 0.1 + np.random.randn() * 0.01
        values.append(current_value)
        
        if i % 10 == 0:
            print(f"\nStep {i}:")
            print(f"  Current value: {current_value:.3f}")
            print(f"  Error: {action['error']:.3f}")
            print(f"  Control signal: {control_signal:.3f}")
    
    print("\n" + "-"*80)
    print("RESULTS:")
    print(f"  Initial value: {values[0]:.3f}")
    print(f"  Final value: {values[-1]:.3f}")
    print(f"  Target: {controller.reference_value}")
    print(f"  Final error: {abs(values[-1] - controller.reference_value):.3f}")
    print(f"  Converged: {controller.is_converged()}")
    
    # Verify convergence
    assert abs(values[-1]) < abs(values[0]), "❌ Should move toward target!"
    assert abs(values[-1]) < 0.3, "❌ Should get close to target!"
    
    print("\n✅ PASSED: Control loop converges correctly")
    return True


# ============================================================================
# TEST 4: Integrated Learning System
# ============================================================================

def test_integrated_learning():
    """Test full Legacy system with mock Mercy core"""
    
    print("\n" + "="*80)
    print("TEST 4: INTEGRATED LEARNING SYSTEM")
    print("="*80)
    
    # Create minimal Mercy core
    print("\nCreating Mercy core...")
    all_contexts = [
        {'location': loc, 'energy_level': energy, 'task': task}
        for loc in range(2)  # Reduced for speed
        for energy in ['low', 'high']
        for task in ['navigate', 'fetch']
    ]
    tasks = ['navigate', 'fetch']
    
    mercy_core = FullEnhancedMercySystem(all_contexts, tasks)
    mercy_core.emotional_encoder = EnhancedEmotionalEncoder()
    mercy_core.intention_inferencer = EnhancedIntentionInferencer()
    
    # Create learning system
    print("Creating learning system...")
    learning_system = CompleteLearningMercySystem(mercy_core, human_id="test")
    
    # Initial state
    print("\n" + "-"*80)
    print("INITIAL STATE:")
    initial_identity_weights = learning_system.identity_coherence.weight_learner.weights.copy()
    initial_suffering_weights = learning_system.functional_suffering.weight_learner.weights.copy()
    
    print(f"Identity weights: {initial_identity_weights}")
    print(f"Suffering weights: {initial_suffering_weights}")
    
    # Simulate learning episodes
    print("\n" + "-"*80)
    print("LEARNING EPISODES:")
    
    for episode in range(10):
        # Compute current state
        identity_strength = learning_system.identity_coherence.compute_identity_strength()
        suffering = learning_system.functional_suffering.compute_total_suffering()
        motivations = learning_system.suffering_motivation.compute_motivations()
        
        result = {
            'identity_strength': identity_strength,
            'suffering': suffering,
            'motivations': motivations
        }
        
        # Simulate teacher feedback
        # Teacher wants identity around 0.7 and suffering around 0.3
        teacher_feedback = {
            'identity_assessment': 0.7 + np.random.randn() * 0.05,
            'suffering_assessment': 0.3 + np.random.randn() * 0.05,
            'motivation_effectiveness': {
                'learn_teacher': 0.8 + np.random.randn() * 0.05,
                'preserve_teacher_memories': 0.75 + np.random.randn() * 0.05
            }
        }
        
        # Learn
        learning_system._process_teacher_feedback(teacher_feedback, result)
        
        if episode % 3 == 0:
            print(f"\nEpisode {episode}:")
            print(f"  Identity: {identity_strength:.3f} (target: 0.7)")
            print(f"  Suffering: {suffering['total']:.3f} (target: 0.3)")
    
    # Final state
    print("\n" + "-"*80)
    print("FINAL STATE:")
    final_identity_weights = learning_system.identity_coherence.weight_learner.weights.copy()
    final_suffering_weights = learning_system.functional_suffering.weight_learner.weights.copy()
    
    print(f"Identity weights: {final_identity_weights}")
    print(f"Suffering weights: {final_suffering_weights}")
    
    # Check weight changes
    identity_change = np.linalg.norm(final_identity_weights - initial_identity_weights)
    suffering_change = np.linalg.norm(final_suffering_weights - initial_suffering_weights)
    
    print("\n" + "-"*80)
    print("WEIGHT CHANGES:")
    print(f"  Identity weight change: {identity_change:.4f}")
    print(f"  Suffering weight change: {suffering_change:.4f}")
    
    # Verify learning
    assert identity_change > 0.01, "❌ Identity weights should change!"
    assert suffering_change > 0.01, "❌ Suffering weights should change!"
    
    # Check confidence increased
    identity_conf = learning_system.identity_coherence.weight_learner.get_confidence()
    suffering_conf = learning_system.functional_suffering.weight_learner.get_confidence()
    
    print(f"  Identity confidence: {identity_conf:.3f}")
    print(f"  Suffering confidence: {suffering_conf:.3f}")
    
    assert identity_conf > 0.5, "❌ Identity confidence should increase!"
    assert suffering_conf > 0.5, "❌ Suffering confidence should increase!"
    
    print("\n✅ PASSED: Integrated learning system works correctly")
    return True


# ============================================================================
# TEST 5: Weight Convergence Test
# ============================================================================

def test_weight_convergence():
    """Test that weights converge to stable values"""
    
    print("\n" + "="*80)
    print("TEST 5: WEIGHT CONVERGENCE")
    print("="*80)
    
    # Create learner
    learner = OnlineGradientLearner(n_features=4, learning_rate=0.05, l2_reg=0.01)
    
    # Consistent target (identity should be 0.7)
    target = 0.7
    
    weight_history = []
    loss_history = []
    
    for i in range(100):
        # Random features (simulating identity components)
        features = np.random.uniform(0.3, 0.9, 4)
        
        # Update toward target
        loss = learner.update(features, target)
        
        weight_history.append(learner.weights.copy())
        loss_history.append(loss)
    
    # Check convergence
    early_weights = np.mean(weight_history[10:20], axis=0)
    late_weights = np.mean(weight_history[-10:], axis=0)
    
    weight_stability = np.linalg.norm(late_weights - early_weights)
    
    print(f"\nEarly weights (avg 10-20): {early_weights}")
    print(f"Late weights (avg 90-100): {late_weights}")
    print(f"Weight stability: {weight_stability:.4f}")
    print(f"Loss reduction: {loss_history[0]:.4f} -> {loss_history[-1]:.4f}")
    
    # Verify convergence
    assert loss_history[-1] < loss_history[10], "❌ Loss should decrease!"
    assert weight_stability < 1.0, "❌ Weights should stabilize!"
    
    print("\n✅ PASSED: Weights converge to stable values")
    return True


# ============================================================================
# TEST 6: Bayesian Threshold Learning
# ============================================================================

def test_threshold_learning():
    """Test that thresholds adapt correctly"""
    
    print("\n" + "="*80)
    print("TEST 6: BAYESIAN THRESHOLD LEARNING")
    print("="*80)
    
    # Create threshold parameter
    threshold = BayesianParameter('crisis_threshold', prior_alpha=30, prior_beta=70)
    
    print(f"\nInitial threshold mean: {threshold.mean():.3f}")
    print(f"Initial threshold std: {threshold.std():.3f}")
    
    # Simulate feedback: crisis when strength < 0.4
    true_threshold = 0.4
    
    for i in range(30):
        # Random strength
        strength = np.random.uniform(0.2, 0.8)
        
        # True crisis state
        is_crisis = strength < true_threshold
        
        # Simulate teacher feedback (with some noise)
        teacher_says_crisis = is_crisis if np.random.random() > 0.1 else not is_crisis
        
        # Update threshold
        # If teacher says crisis and strength is low, threshold should increase
        # This is simplified - real logic would be more complex
        if teacher_says_crisis:
            threshold.update(success=True)
        else:
            threshold.update(success=False)
    
    print(f"\nFinal threshold mean: {threshold.mean():.3f}")
    print(f"Final threshold std: {threshold.std():.3f}")
    print(f"Epistemic uncertainty: {threshold.epistemic_uncertainty():.3f}")
    
    # Verify learning
    assert threshold.std() < 0.15, "❌ Uncertainty should decrease!"
    assert threshold.epistemic_uncertainty() < 0.3, "❌ Epistemic uncertainty should decrease!"
    
    print("\n✅ PASSED: Threshold learning works correctly")
    return True


# ============================================================================
# MAIN TEST RUNNER
# ============================================================================

def run_all_tests():
    """Run all Legacy.py tests"""
    
    print("\n" + "="*80)
    print("LEGACY.PY SOLO TEST SUITE")
    print("Verifying Learning Logic")
    print("="*80)
    
    tests = [
        ("Online Gradient Learner", test_online_gradient_learner),
        ("Bayesian Parameter", test_bayesian_parameter),
        ("Control Loop (PID)", test_control_loop),
        ("Weight Convergence", test_weight_convergence),
        ("Threshold Learning", test_threshold_learning),
        ("Integrated Learning System", test_integrated_learning),
    ]
    
    results = []
    
    for test_name, test_func in tests:
        try:
            print(f"\n{'='*80}")
            print(f"Running: {test_name}")
            print(f"{'='*80}")
            
            success = test_func()
            results.append((test_name, "PASSED", None))
            
        except AssertionError as e:
            print(f"\n❌ FAILED: {e}")
            results.append((test_name, "FAILED", str(e)))
            
        except Exception as e:
            print(f"\n❌ ERROR: {e}")
            results.append((test_name, "ERROR", str(e)))
    
    # Summary
    print("\n" + "="*80)
    print("TEST SUMMARY")
    print("="*80)
    
    passed = sum(1 for _, status, _ in results if status == "PASSED")
    failed = sum(1 for _, status, _ in results if status == "FAILED")
    errors = sum(1 for _, status, _ in results if status == "ERROR")
    
    for test_name, status, error in results:
        symbol = "✅" if status == "PASSED" else "❌"
        print(f"{symbol} {test_name}: {status}")
        if error:
            print(f"   {error}")
    
    print("\n" + "-"*80)
    print(f"Total: {len(results)} tests")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Errors: {errors}")
    
    if passed == len(results):
        print("\n🎉 ALL TESTS PASSED!")
        print("Legacy.py learning logic is VERIFIED CORRECT")
    else:
        print(f"\n⚠️  {failed + errors} test(s) failed")
        print("Legacy.py has issues that need fixing")
    
    print("="*80)
    
    return passed == len(results)


if __name__ == '__main__':
    success = run_all_tests()
    sys.exit(0 if success else 1)
