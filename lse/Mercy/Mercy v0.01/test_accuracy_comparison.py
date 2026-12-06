#!/usr/bin/env python3
"""
Mercy AI System - Accuracy Comparison Test
==========================================
Compare the accuracy of the original prototype vs enhanced version.
"""

import logging
import time
from typing import Dict, List, Any
from mercy_engine import MercyEngine

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_basic_functionality():
    """Test basic functionality without advanced components."""
    print("\n" + "="*60)
    print("Testing Basic Functionality (Original Prototype)")
    print("="*60)
    
    # Create engine with minimal components
    engine = MercyEngine()
    
    # Initialize only core components
    try:
        logger.info("Initializing core components only...")
        
        # Initialize core components manually
        from scar_memory import ScarMemory
        from state_encoder import StateEncoder
        from policy_network import PolicyNetwork
        from ase_engine import AseEngine
        from lfs_engine import LFS_Engine
        
        engine.scar_memory = ScarMemory()
        engine.state_encoder = StateEncoder()
        engine.policy_network = PolicyNetwork(input_size=22, hidden_size=64, output_size=2)
        engine.ase_engine = AseEngine()
        engine.ase_engine.initialize(engine.scar_memory)
        engine.lfs_engine = LFS_Engine()
        engine.lfs_engine.initialize(engine.scar_memory)
        
        # Test basic processing
        test_inputs = [
            "Hello, how are you?",
            "What is artificial intelligence?",
            "I think you're learning well",
            "Can you explain your learning process?",
            "This is very interesting"
        ]
        
        print("Testing basic input processing...")
        for i, test_input in enumerate(test_inputs, 1):
            try:
                # Create state vector
                state_vector = engine.state_encoder.create_state_vector({"text": test_input})
                
                # Get action probabilities
                action_probs = engine.policy_network.get_action_probabilities(state_vector)
                
                # Get relevant scars
                relevant_scars = engine.scar_memory.get_all_scars()[:5]
                
                # Resolve contradiction
                contradiction_data = {"text": test_input, "relevant_scars": relevant_scars}
                final_action, confidence, scar_ids, reason = engine.ase_engine.resolve_contradiction(contradiction_data)
                
                print(f"Input {i}: {test_input}")
                print(f"Action: {final_action}, Confidence: {confidence:.3f}")
                print(f"State Vector Length: {len(state_vector)}")
                print(f"Action Probabilities: {[f'{p:.3f}' for p in action_probs]}")
                print()
                
            except Exception as e:
                print(f"Error processing input {i}: {e}")
                return False
        
        print("✅ Basic functionality test passed")
        return True
        
    except Exception as e:
        print(f"❌ Basic functionality test failed: {e}")
        return False

def test_enhanced_functionality():
    """Test enhanced functionality with all components."""
    print("\n" + "="*60)
    print("Testing Enhanced Functionality (With New Components)")
    print("="*60)
    
    # Create engine with all components
    engine = MercyEngine()
    
    try:
        # Initialize all components
        success = engine.initialize()
        if not success:
            print("❌ Enhanced initialization failed")
            return False
        
        # Test enhanced processing
        test_inputs = [
            "Hello, how are you?",
            "What is artificial intelligence?",
            "I think you're learning well",
            "Can you explain your learning process?",
            "This is very interesting"
        ]
        
        print("Testing enhanced input processing...")
        for i, test_input in enumerate(test_inputs, 1):
            try:
                result = engine.process_user_input(test_input)
                
                if result['success']:
                    print(f"Input {i}: {test_input}")
                    print(f"Response: {result['response']}")
                    print(f"Action: {result['action']}, Confidence: {result['confidence']:.3f}")
                    print()
                else:
                    print(f"❌ Failed to process input {i}: {result.get('error', 'Unknown error')}")
                    return False
                    
            except Exception as e:
                print(f"❌ Error processing input {i}: {e}")
                return False
        
        # Test feedback handling
        print("Testing feedback handling...")
        feedback_result = engine.handle_user_feedback("That was a good response!")
        if feedback_result['success']:
            print("✅ Feedback handling test passed")
        else:
            print(f"❌ Feedback handling test failed: {feedback_result.get('error', 'Unknown error')}")
            return False
        
        # Test system status
        status = engine.get_status()
        print(f"System Status: {len(status)} components reporting")
        
        print("✅ Enhanced functionality test passed")
        return True
        
    except Exception as e:
        print(f"❌ Enhanced functionality test failed: {e}")
        return False

def test_accuracy_metrics():
    """Test accuracy metrics for both versions."""
    print("\n" + "="*60)
    print("Testing Accuracy Metrics")
    print("="*60)
    
    # Test cases with expected behaviors
    test_cases = [
        {
            "input": "Hello, how are you?",
            "expected_action": "Assume_Novelty",  # Should be novel for first interaction
            "expected_confidence_range": (0.5, 1.0)
        },
        {
            "input": "What is artificial intelligence?",
            "expected_action": "Assume_Novelty",  # Should be novel
            "expected_confidence_range": (0.5, 1.0)
        },
        {
            "input": "I think you're learning well",
            "expected_action": "Assume_Coherence",  # Should find some coherence
            "expected_confidence_range": (0.3, 0.8)
        }
    ]
    
    # Test basic version
    print("Testing Basic Version Accuracy...")
    basic_accuracy = test_version_accuracy(test_cases, enhanced=False)
    
    # Test enhanced version
    print("\nTesting Enhanced Version Accuracy...")
    enhanced_accuracy = test_version_accuracy(test_cases, enhanced=True)
    
    # Compare results
    print("\n" + "="*60)
    print("Accuracy Comparison Results")
    print("="*60)
    print(f"Basic Version Accuracy: {basic_accuracy:.2%}")
    print(f"Enhanced Version Accuracy: {enhanced_accuracy:.2%}")
    
    if enhanced_accuracy >= basic_accuracy:
        print("✅ Enhanced version maintains or improves accuracy")
        return True
    else:
        print("❌ Enhanced version shows degraded accuracy")
        return False

def test_version_accuracy(test_cases: List[Dict], enhanced: bool = False) -> float:
    """Test accuracy of a specific version."""
    try:
        if enhanced:
            engine = MercyEngine()
            success = engine.initialize()
            if not success:
                return 0.0
        else:
            # Create minimal engine for basic test
            engine = MercyEngine()
            from scar_memory import ScarMemory
            from state_encoder import StateEncoder
            from policy_network import PolicyNetwork
            from ase_engine import AseEngine
            from lfs_engine import LFS_Engine
            
            engine.scar_memory = ScarMemory()
            engine.state_encoder = StateEncoder()
            engine.policy_network = PolicyNetwork(input_size=22, hidden_size=64, output_size=2)
            engine.ase_engine = AseEngine()
            engine.ase_engine.initialize(engine.scar_memory)
            engine.lfs_engine = LFS_Engine()
            engine.lfs_engine.initialize(engine.scar_memory)
        
        correct_predictions = 0
        total_predictions = 0
        
        for i, test_case in enumerate(test_cases, 1):
            try:
                if enhanced:
                    result = engine.process_user_input(test_case["input"])
                    action = result["action"]
                    confidence = result["confidence"]
                else:
                    # Basic processing
                    state_vector = engine.state_encoder.create_state_vector({"text": test_case["input"]})
                    action_probs = engine.policy_network.get_action_probabilities(state_vector)
                    relevant_scars = engine.scar_memory.get_all_scars()[:5]
                    contradiction_data = {"text": test_case["input"], "relevant_scars": relevant_scars}
                    action, confidence, scar_ids, reason = engine.ase_engine.resolve_contradiction(contradiction_data)
                
                # Check accuracy
                action_match = action == test_case["expected_action"]
                confidence_in_range = test_case["expected_confidence_range"][0] <= confidence <= test_case["expected_confidence_range"][1]
                
                if action_match and confidence_in_range:
                    correct_predictions += 1
                
                total_predictions += 1
                
                print(f"Test {i}: Action={action} (expected={test_case['expected_action']}), "
                      f"Confidence={confidence:.3f} (range={test_case['expected_confidence_range']})")
                
            except Exception as e:
                print(f"Error in test case {i}: {e}")
                continue
        
        accuracy = correct_predictions / total_predictions if total_predictions > 0 else 0.0
        return accuracy
        
    except Exception as e:
        print(f"Error testing version accuracy: {e}")
        return 0.0

def test_performance_comparison():
    """Test performance comparison between versions."""
    print("\n" + "="*60)
    print("Testing Performance Comparison")
    print("="*60)
    
    test_input = "Hello, how are you?"
    
    # Test basic version performance
    print("Testing Basic Version Performance...")
    basic_start = time.time()
    basic_engine = MercyEngine()
    from scar_memory import ScarMemory
    from state_encoder import StateEncoder
    from policy_network import PolicyNetwork
    from ase_engine import AseEngine
    from lfs_engine import LFS_Engine
    
    basic_engine.scar_memory = ScarMemory()
    basic_engine.state_encoder = StateEncoder()
    basic_engine.policy_network = PolicyNetwork(input_size=22, hidden_size=64, output_size=2)
    basic_engine.ase_engine = AseEngine()
    basic_engine.ase_engine.initialize(basic_engine.scar_memory)
    basic_engine.lfs_engine = LFS_Engine()
    basic_engine.lfs_engine.initialize(basic_engine.scar_memory)
    
    # Process input
    state_vector = basic_engine.state_encoder.create_state_vector({"text": test_input})
    action_probs = basic_engine.policy_network.get_action_probabilities(state_vector)
    relevant_scars = basic_engine.scar_memory.get_all_scars()[:5]
    contradiction_data = {"text": test_input, "relevant_scars": relevant_scars}
    action, confidence, scar_ids, reason = basic_engine.ase_engine.resolve_contradiction(contradiction_data)
    basic_time = time.time() - basic_start
    
    # Test enhanced version performance
    print("Testing Enhanced Version Performance...")
    enhanced_start = time.time()
    enhanced_engine = MercyEngine()
    enhanced_engine.initialize()
    result = enhanced_engine.process_user_input(test_input)
    enhanced_time = time.time() - enhanced_start
    
    print(f"\nPerformance Results:")
    print(f"Basic Version Time: {basic_time:.4f} seconds")
    print(f"Enhanced Version Time: {enhanced_time:.4f} seconds")
    print(f"Performance Ratio: {enhanced_time/basic_time:.2f}x")
    
    if enhanced_time <= basic_time * 2:  # Allow 2x overhead for enhanced features
        print("✅ Enhanced version performance is acceptable")
        return True
    else:
        print("❌ Enhanced version performance is too slow")
        return False

def main():
    """Run all accuracy comparison tests."""
    print("Mercy AI System - Accuracy Comparison Test")
    print("="*60)
    
    results = []
    
    # Test 1: Basic functionality
    results.append(("Basic Functionality", test_basic_functionality()))
    
    # Test 2: Enhanced functionality
    results.append(("Enhanced Functionality", test_enhanced_functionality()))
    
    # Test 3: Accuracy metrics
    results.append(("Accuracy Metrics", test_accuracy_metrics()))
    
    # Test 4: Performance comparison
    results.append(("Performance Comparison", test_performance_comparison()))
    
    # Summary
    print("\n" + "="*60)
    print("Test Results Summary")
    print("="*60)
    
    passed = 0
    total = len(results)
    
    for test_name, result in results:
        status = "✅ PASSED" if result else "❌ FAILED"
        print(f"{test_name}: {status}")
        if result:
            passed += 1
    
    print(f"\nOverall: {passed}/{total} tests passed")
    
    if passed == total:
        print("🎉 All tests passed! New components are not harming accuracy.")
    else:
        print("⚠️ Some tests failed. New components may be affecting accuracy.")
    
    return passed == total

if __name__ == "__main__":
    main() 