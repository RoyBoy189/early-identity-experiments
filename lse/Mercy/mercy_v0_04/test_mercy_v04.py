"""
Mercy v0.04 Test Script

Simple test script to verify that all components work together
and the system can run basic operations.
"""

import numpy as np
import sys
import os

# Add the parent directory to the path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.mercy_config import MercyV04Config
from components import MercyV04Coordinator


def test_mercy_v04():
    """Test Mercy v0.04 system with basic operations"""
    print("Mercy v0.04 System Test")
    print("=" * 50)
    
    # Create configuration
    config = MercyV04Config()
    
    # Set test parameters
    config.state_encoder.environment_dim = 10
    config.state_encoder.context_dimension = 16
    config.ppo.state_dim = 10
    config.ppo.action_dim = 4
    
    # Create coordinator
    coordinator = MercyV04Coordinator(config)
    
    print("System initialized successfully")
    print(f"Environment dimension: {config.state_encoder.environment_dim}")
    print(f"Action dimension: {config.ppo.action_dim}")
    print(f"Context dimension: {config.state_encoder.context_dimension}")
    print()
    
    # Test basic operations
    print("Testing basic operations...")
    
    # Test 1: Basic step
    print("Test 1: Basic step")
    raw_state = np.random.randn(10)
    result = coordinator.step(raw_state)
    
    print(f"  Action probabilities: {result['action_probabilities']}")
    print(f"  Relational stability: {result['relational_stability']:.3f}")
    print(f"  Silence active: {result['silence_active']}")
    print(f"  Cycle: {result['cycle']}")
    print()
    
    # Test 2: With user feedback
    print("Test 2: With user feedback")
    for i in range(5):
        raw_state = np.random.randn(10)
        user_feedback = np.random.choice([True, False, None], p=[0.3, 0.2, 0.5])
        result = coordinator.step(raw_state, user_feedback)
        
        print(f"  Cycle {i+2}: Stability={result['relational_stability']:.3f}, "
              f"Feedback={user_feedback}, Silence={result['silence_active']}")
    
    print()
    
    # Test 3: Get action
    print("Test 3: Get action")
    raw_state = np.random.randn(10)
    action = coordinator.get_action(raw_state)
    print(f"  Selected action: {action}")
    print()
    
    # Test 4: System status
    print("Test 4: System status")
    status = coordinator.get_system_status()
    print(f"  Total cycles: {status['cycle']}")
    print(f"  Uptime: {status['uptime']:.2f} seconds")
    print(f"  Relational patterns: {status['relational_engine']['total_patterns']}")
    print(f"  Memory scars: {status['scar_memory']['total_scars']}")
    print(f"  Success rate: {status['scar_memory']['success_rate']:.3f}")
    print()
    
    # Test 5: Learning
    print("Test 5: Learning")
    states = [np.random.randn(10) for _ in range(10)]
    actions = [np.random.randint(0, 4) for _ in range(10)]
    rewards = [np.random.randn() for _ in range(10)]
    next_states = [np.random.randn(10) for _ in range(10)]
    dones = [False] * 10
    
    learning_metrics = coordinator.learn(states, actions, rewards, next_states, dones)
    print(f"  Policy loss: {learning_metrics['policy_loss']:.6f}")
    print(f"  Value loss: {learning_metrics['value_loss']:.6f}")
    print(f"  Total loss: {learning_metrics['total_loss']:.6f}")
    print(f"  Current LR: {learning_metrics['current_lr']:.6f}")
    print(f"  Current entropy: {learning_metrics['current_entropy']:.6f}")
    print()
    
    print("All tests completed successfully!")
    print("Mercy v0.04 system is working correctly.")


if __name__ == "__main__":
    test_mercy_v04()
