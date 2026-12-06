#!/usr/bin/env python3
"""Test with structured patterns instead of random input"""

import numpy as np
import sys
import os

# Add project root to path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from config.mercy_config import MercyV04Config
from components.mercy_v04_coordinator import MercyV04Coordinator

def test_structured_patterns():
    """Test with structured patterns that should merge and promote"""
    
    cfg = MercyV04Config()
    cfg.state_encoder.environment_dim = 10
    cfg.state_encoder.context_dimension = 16
    cfg.ppo.state_dim = 10
    cfg.ppo.action_dim = 4

    coord = MercyV04Coordinator(cfg)
    
    print("Testing with Structured Patterns")
    print("=" * 50)
    
    # Create structured scenarios instead of random input
    scenarios = [
        # Scenario 1: Navigation task (similar contexts, similar responses)
        {
            'name': 'Navigation',
            'context_template': [1, 0, 0, 0, 0, 0, 0, 0, 0, 0],  # Moving forward
            'response_template': {'action_0': 0.8, 'action_1': 0.1, 'action_2': 0.05, 'action_3': 0.05},
            'variations': 10,
            'feedback_prob': 0.8  # High positive feedback for navigation
        },
        # Scenario 2: Obstacle avoidance (similar contexts, similar responses)
        {
            'name': 'Obstacle Avoidance', 
            'context_template': [0, 1, 0, 0, 0, 0, 0, 0, 0, 0],  # Obstacle detected
            'response_template': {'action_0': 0.1, 'action_1': 0.1, 'action_2': 0.7, 'action_3': 0.1},
            'variations': 8,
            'feedback_prob': 0.7  # Good feedback for avoidance
        },
        # Scenario 3: Exploration (similar contexts, similar responses)
        {
            'name': 'Exploration',
            'context_template': [0, 0, 1, 0, 0, 0, 0, 0, 0, 0],  # Exploring
            'response_template': {'action_0': 0.2, 'action_1': 0.3, 'action_2': 0.2, 'action_3': 0.3},
            'variations': 6,
            'feedback_prob': 0.6  # Moderate feedback for exploration
        }
    ]
    
    cycle = 0
    for scenario in scenarios:
        print(f"\nRunning {scenario['name']} scenario...")
        
        for variation in range(scenario['variations']):
            cycle += 1
            
            # Create slightly varied context
            context = np.array(scenario['context_template']) + np.random.randn(10) * 0.1
            context = np.clip(context, 0, 1)  # Keep in valid range
            
            # Create slightly varied response
            response = scenario['response_template'].copy()
            for action in response:
                response[action] += np.random.randn() * 0.05
                response[action] = max(0.01, min(0.9, response[action]))  # Keep in valid range
            
            # Normalize response
            total = sum(response.values())
            response = {k: v/total for k, v in response.items()}
            
            # Determine feedback based on scenario success rate
            feedback = True if np.random.rand() < scenario['feedback_prob'] else False
            
            result = coord.step(context, feedback)
            
            if cycle % 20 == 0:
                print(f"  Cycle {cycle}: stability={result['relational_stability']:.3f}, "
                      f"patterns={coord.relational_engine.get_statistics()['total_patterns']}, "
                      f"merges={coord.relational_engine.get_statistics()['pattern_merges']}")
    
    # Final results
    final_stats = coord.relational_engine.get_statistics()
    print(f"\nFinal Results:")
    print(f"Total interactions: {final_stats['total_interactions']}")
    print(f"Total patterns: {final_stats['total_patterns']}")
    print(f"Core patterns: {final_stats['core_patterns']}")
    print(f"Contextual patterns: {final_stats['contextual_patterns']}")
    print(f"Pattern merges: {final_stats['pattern_merges']}")
    print(f"Relational stability: {final_stats['relational_stability']:.3f}")
    
    # Check if we got core patterns
    if final_stats['core_patterns'] > 0:
        print("✅ SUCCESS: Core patterns created!")
    else:
        print("❌ ISSUE: No core patterns created")
    
    # Check if we got pattern merges
    if final_stats['pattern_merges'] > 0:
        print("✅ SUCCESS: Pattern merging working!")
    else:
        print("❌ ISSUE: No pattern merging occurred")

if __name__ == "__main__":
    test_structured_patterns()
