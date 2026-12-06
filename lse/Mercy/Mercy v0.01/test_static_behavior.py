#!/usr/bin/env python3
"""
Test Static Behavior Issue
==========================
Demonstrate and validate the static behavior problems in the enhanced components.
"""

import logging
from mercy_engine import MercyEngine
import numpy as np

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_static_behavior():
    """Test for static behavior patterns."""
    print("Testing Static Behavior Issues")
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
    
    print("Testing for static behavior patterns:")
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
    
    # Analyze static behavior
    print("Static Behavior Analysis:")
    print("-" * 50)
    
    # Check policy network variation
    policy_variations = []
    for i in range(len(policy_probs) - 1):
        variation = np.mean(np.abs(np.array(policy_probs[i]) - np.array(policy_probs[i+1])))
        policy_variations.append(variation)
    
    avg_policy_variation = np.mean(policy_variations)
    print(f"Average Policy Network Variation: {avg_policy_variation:.4f}")
    
    if avg_policy_variation < 0.01:
        print("❌ Policy Network is too static (variation < 0.01)")
    else:
        print("✅ Policy Network shows reasonable variation")
    
    # Check state vector variation
    state_variations = []
    for i in range(len(state_vectors) - 1):
        variation = np.mean(np.abs(np.array(state_vectors[i]) - np.array(state_vectors[i+1])))
        state_variations.append(variation)
    
    avg_state_variation = np.mean(state_variations)
    print(f"Average State Vector Variation: {avg_state_variation:.4f}")
    
    if avg_state_variation < 0.1:
        print("❌ State Encoder is too static (variation < 0.1)")
    else:
        print("✅ State Encoder shows reasonable variation")
    
    # Check ASE decision distribution
    coherence_count = ase_decisions.count('Assume_Coherence')
    novelty_count = ase_decisions.count('Assume_Novelty')
    question_count = ase_decisions.count('Question_User')
    
    print(f"ASE Decision Distribution:")
    print(f"  Assume_Coherence: {coherence_count}/{len(ase_decisions)} ({coherence_count/len(ase_decisions)*100:.1f}%)")
    print(f"  Assume_Novelty: {novelty_count}/{len(ase_decisions)} ({novelty_count/len(ase_decisions)*100:.1f}%)")
    print(f"  Question_User: {question_count}/{len(ase_decisions)} ({question_count/len(ase_decisions)*100:.1f}%)")
    
    if novelty_count > len(ase_decisions) * 0.8:
        print("❌ ASE Engine is too biased toward novelty (>80%)")
    else:
        print("✅ ASE Engine shows balanced decision-making")
    
    # Check for identical patterns
    print("\nPattern Analysis:")
    print("-" * 50)
    
    # Check if policy probabilities are identical
    unique_policy_probs = set(tuple(probs) for probs in policy_probs)
    print(f"Unique Policy Probability Patterns: {len(unique_policy_probs)}/{len(policy_probs)}")
    
    if len(unique_policy_probs) < len(policy_probs) * 0.5:
        print("❌ Policy Network shows too many identical patterns")
    else:
        print("✅ Policy Network shows diverse patterns")
    
    # Check if state vectors are identical
    unique_state_vectors = set(tuple(vec) for vec in state_vectors)
    print(f"Unique State Vector Patterns: {len(unique_state_vectors)}/{len(state_vectors)}")
    
    if len(unique_state_vectors) < len(state_vectors) * 0.5:
        print("❌ State Encoder shows too many identical patterns")
    else:
        print("✅ State Encoder shows diverse patterns")

def test_learning_capability():
    """Test if the system is actually learning."""
    print("\n" + "="*50)
    print("Testing Learning Capability")
    print("="*50)
    
    # Create engine
    engine = MercyEngine()
    engine.initialize()
    
    # Test same input multiple times to see if behavior changes
    test_input = "Hello, how are you?"
    
    print(f"Testing learning with repeated input: '{test_input}'")
    print("-" * 50)
    
    for i in range(5):
        result = engine.process_user_input(test_input)
        print(f"Interaction {i+1}: {result['action']} (confidence: {result['confidence']:.3f})")
    
    # Check if the system learned anything
    status = engine.get_status()
    if 'training_stats' in status:
        training_stats = status['training_stats']
        print(f"\nTraining Statistics:")
        print(f"  Training Count: {training_stats.get('training_count', 0)}")
        print(f"  Recent Rewards: {training_stats.get('recent_rewards', [])}")
        print(f"  Recent Advantages: {training_stats.get('recent_advantages', [])}")
    
    # Check scar memory growth
    if 'scar_memory_status' in status:
        scar_status = status['scar_memory_status']
        print(f"\nMemory Growth:")
        print(f"  Scar Count: {scar_status.get('scar_count', 0)}")
        print(f"  Memory Usage: {scar_status.get('memory_usage_percent', 0):.2f}%")

if __name__ == "__main__":
    test_static_behavior()
    test_learning_capability() 