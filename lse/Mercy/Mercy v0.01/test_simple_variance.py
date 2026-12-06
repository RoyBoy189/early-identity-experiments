#!/usr/bin/env python3
"""
Test Simple Variance
===================
Test the variance of the original, simpler components without enhanced features.
"""

import logging
import numpy as np
from mercy_engine import MercyEngine

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_simple_variance():
    """Test variance with simplified components."""
    print("Testing Simple Variance (Original Components)")
    print("="*50)
    
    # Create engine
    engine = MercyEngine()
    engine.initialize()
    
    # Test inputs with very different content
    test_inputs = [
        "Hello, how are you?",
        "What is quantum physics?",
        "Tell me about your childhood",
        "What is the meaning of life?",
        "How do you make coffee?",
        "What is artificial intelligence?",
        "Tell me a joke",
        "What is the weather like?",
        "How do you learn?",
        "What is your favorite color?"
    ]
    
    print("Testing for variance patterns:")
    print("-" * 50)
    
    policy_probs = []
    state_vectors = []
    ase_decisions = []
    
    for i, test_input in enumerate(test_inputs, 1):
        try:
            # Get state vector
            state_vector = engine.state_encoder.create_state_vector({"text": test_input})
            state_vectors.append(state_vector)
            
            # Get policy probabilities
            action_probs = engine.policy_network.get_action_probabilities(state_vector)
            policy_probs.append(action_probs)
            
            # Get ASE decision
            result = engine.process_user_input(test_input)
            ase_decisions.append(result['action'])
            
            print(f"Input {i}: {test_input}")
            print(f"  State Vector: {state_vector[:5]}... (length: {len(state_vector)})")
            print(f"  Policy Probs: {[f'{p:.3f}' for p in action_probs]}")
            print(f"  ASE Decision: {result['action']} (confidence: {result['confidence']:.3f})")
            print()
            
        except Exception as e:
            print(f"❌ Error processing input {i}: {e}")
    
    # Analyze variance
    print("Variance Analysis:")
    print("-" * 50)
    
    # Check policy network variation
    policy_variations = []
    for i in range(len(policy_probs) - 1):
        variation = np.mean(np.abs(np.array(policy_probs[i]) - np.array(policy_probs[i+1])))
        policy_variations.append(variation)
    
    avg_policy_variation = np.mean(policy_variations)
    print(f"Average Policy Network Variation: {avg_policy_variation:.4f}")
    
    if avg_policy_variation > 0.01:
        print("✅ Policy Network shows reasonable variation")
    else:
        print("❌ Policy Network is too static (variation < 0.01)")
    
    # Check state vector variation
    state_variations = []
    for i in range(len(state_vectors) - 1):
        variation = np.mean(np.abs(np.array(state_vectors[i]) - np.array(state_vectors[i+1])))
        state_variations.append(variation)
    
    avg_state_variation = np.mean(state_variations)
    print(f"Average State Vector Variation: {avg_state_variation:.4f}")
    
    if avg_state_variation > 0.1:
        print("✅ State Encoder shows reasonable variation")
    else:
        print("❌ State Encoder is too static (variation < 0.1)")
    
    # Check ASE decision distribution
    coherence_count = ase_decisions.count('Assume_Coherence')
    novelty_count = ase_decisions.count('Assume_Novelty')
    question_count = ase_decisions.count('Question_User')
    
    print(f"ASE Decision Distribution:")
    print(f"  Assume_Coherence: {coherence_count}/{len(ase_decisions)} ({coherence_count/len(ase_decisions)*100:.1f}%)")
    print(f"  Assume_Novelty: {novelty_count}/{len(ase_decisions)} ({novelty_count/len(ase_decisions)*100:.1f}%)")
    print(f"  Question_User: {question_count}/{len(ase_decisions)} ({question_count/len(ase_decisions)*100:.1f}%)")
    
    if novelty_count < len(ase_decisions) * 0.8:
        print("✅ ASE Engine shows balanced decision-making")
    else:
        print("❌ ASE Engine is too biased toward novelty (>80%)")
    
    # Check for identical patterns
    print("\nPattern Analysis:")
    print("-" * 50)
    
    # Check if policy probabilities are identical
    unique_policy_probs = set(tuple(probs) for probs in policy_probs)
    print(f"Unique Policy Probability Patterns: {len(unique_policy_probs)}/{len(policy_probs)}")
    
    if len(unique_policy_probs) > len(policy_probs) * 0.5:
        print("✅ Policy Network shows diverse patterns")
    else:
        print("❌ Policy Network shows too many identical patterns")
    
    # Check if state vectors are identical
    unique_state_vectors = set(tuple(vec) for vec in state_vectors)
    print(f"Unique State Vector Patterns: {len(unique_state_vectors)}/{len(state_vectors)}")
    
    if len(unique_state_vectors) > len(state_vectors) * 0.5:
        print("✅ State Encoder shows diverse patterns")
    else:
        print("❌ State Encoder shows too many identical patterns")
    
    return {
        'policy_variation': avg_policy_variation,
        'state_variation': avg_state_variation,
        'unique_policy_patterns': len(unique_policy_probs),
        'unique_state_patterns': len(unique_state_vectors),
        'coherence_ratio': coherence_count/len(ase_decisions),
        'novelty_ratio': novelty_count/len(ase_decisions)
    }

def test_learning_with_simple_components():
    """Test learning with simplified components."""
    print("\n" + "="*50)
    print("Testing Learning with Simple Components")
    print("="*50)
    
    # Create engine
    engine = MercyEngine()
    engine.initialize()
    
    # Test the same input multiple times with feedback
    test_input = "Hello, how are you?"
    
    print(f"Testing learning with repeated input: '{test_input}'")
    print("-" * 50)
    
    # First interaction - no feedback (should not train)
    print("Interaction 1 (no feedback):")
    result1 = engine.process_user_input(test_input)
    print(f"  Action: {result1['action']} (confidence: {result1['confidence']:.3f})")
    
    # Check training stats before feedback
    status1 = engine.get_status()
    training_count1 = status1.get('training_stats', {}).get('training_count', 0)
    print(f"  Training Count: {training_count1}")
    
    # Second interaction - with positive feedback (should train)
    print("\nInteraction 2 (with positive feedback):")
    result2 = engine.process_user_input(test_input, "That was good!")
    print(f"  Action: {result2['action']} (confidence: {result2['confidence']:.3f})")
    
    # Check training stats after feedback
    status2 = engine.get_status()
    training_count2 = status2.get('training_stats', {}).get('training_count', 0)
    print(f"  Training Count: {training_count2}")
    
    # Third interaction - with negative feedback (should train)
    print("\nInteraction 3 (with negative feedback):")
    result3 = engine.process_user_input(test_input, "That was wrong!")
    print(f"  Action: {result3['action']} (confidence: {result3['confidence']:.3f})")
    
    # Check training stats after feedback
    status3 = engine.get_status()
    training_count3 = status3.get('training_stats', {}).get('training_count', 0)
    print(f"  Training Count: {training_count3}")
    
    # Fourth interaction - no feedback (should not train)
    print("\nInteraction 4 (no feedback):")
    result4 = engine.process_user_input(test_input)
    print(f"  Action: {result4['action']} (confidence: {result4['confidence']:.3f})")
    
    # Check training stats
    status4 = engine.get_status()
    training_count4 = status4.get('training_stats', {}).get('training_count', 0)
    print(f"  Training Count: {training_count4}")
    
    # Analysis
    print("\n" + "="*50)
    print("Learning Analysis:")
    print("-" * 50)
    
    # Check if training count increased
    if training_count4 > training_count1:
        print("✅ Training count increased - Learning loop is working!")
        print(f"  Training count: {training_count1} → {training_count4}")
    else:
        print("❌ Training count did not increase - Learning loop may not be working")
        print(f"  Training count: {training_count1} → {training_count4}")
    
    # Check if policy network is changing
    policy_probs1 = engine.policy_network.get_action_probabilities(engine.last_state)
    policy_probs4 = engine.policy_network.get_action_probabilities(engine.last_state)
    
    variation = np.mean(np.abs(np.array(policy_probs1) - np.array(policy_probs4)))
    print(f"Policy Network Variation: {variation:.4f}")
    
    if variation > 0.01:
        print("✅ Policy network is changing - Learning is working!")
    else:
        print("❌ Policy network is static - Learning may not be working")
    
    # Check scar memory growth
    scar_count = status4.get('scar_memory_status', {}).get('scar_count', 0)
    print(f"Scar Count: {scar_count}")
    
    if scar_count >= 4:
        print("✅ Scar memory is growing properly")
    else:
        print("❌ Scar memory growth may be insufficient")

if __name__ == "__main__":
    variance_results = test_simple_variance()
    test_learning_with_simple_components()
    
    print("\n" + "="*50)
    print("Summary:")
    print("-" * 50)
    print(f"Policy Network Variation: {variance_results['policy_variation']:.4f}")
    print(f"State Vector Variation: {variance_results['state_variation']:.4f}")
    print(f"Unique Policy Patterns: {variance_results['unique_policy_patterns']}/10")
    print(f"Unique State Patterns: {variance_results['unique_state_patterns']}/10")
    print(f"Coherence Ratio: {variance_results['coherence_ratio']:.1%}")
    print(f"Novelty Ratio: {variance_results['novelty_ratio']:.1%}") 