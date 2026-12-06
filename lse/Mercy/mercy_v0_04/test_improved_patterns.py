#!/usr/bin/env python3
"""Test with improved pattern consolidation and promotion"""

import numpy as np
import sys
import os

# Add project root to path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from config.mercy_config import MercyV04Config
from components.mercy_v04_coordinator import MercyV04Coordinator

def test_improved_patterns():
    """Test with improved pattern consolidation and promotion"""
    
    cfg = MercyV04Config()
    cfg.state_encoder.environment_dim = 10
    cfg.state_encoder.context_dimension = 16
    cfg.ppo.state_dim = 10
    cfg.ppo.action_dim = 4

    coord = MercyV04Coordinator(cfg)
    
    print("Testing Improved Pattern Consolidation and Promotion")
    print("=" * 60)
    
    # Create scenarios with more reinforcements per pattern
    scenarios = [
        # Scenario 1: Navigation task (many reinforcements)
        {
            'name': 'Navigation',
            'context_template': [1, 0, 0, 0, 0, 0, 0, 0, 0, 0],
            'response_template': {'action_0': 0.8, 'action_1': 0.1, 'action_2': 0.05, 'action_3': 0.05},
            'reinforcements': 15,  # More reinforcements
            'feedback_prob': 0.8
        },
        # Scenario 2: Obstacle avoidance (many reinforcements)
        {
            'name': 'Obstacle Avoidance', 
            'context_template': [0, 1, 0, 0, 0, 0, 0, 0, 0, 0],
            'response_template': {'action_0': 0.1, 'action_1': 0.1, 'action_2': 0.7, 'action_3': 0.1},
            'reinforcements': 12,  # More reinforcements
            'feedback_prob': 0.7
        }
    ]
    
    cycle = 0
    for scenario in scenarios:
        print(f"\nRunning {scenario['name']} scenario with {scenario['reinforcements']} reinforcements...")
        
        base_context = np.array(scenario['context_template'])
        response = scenario['response_template'].copy()
        
        for reinforcement in range(scenario['reinforcements']):
            cycle += 1
            
            # Slight variation in context
            context = base_context + np.random.randn(10) * 0.05  # Small variation
            context = np.clip(context, 0, 1)
            
            # Consistent feedback
            feedback = True if np.random.rand() < scenario['feedback_prob'] else False
            
            result = coord.step(context, feedback)
            
            if cycle % 10 == 0:
                stats = coord.relational_engine.get_statistics()
                print(f"  Cycle {cycle}: stability={result['relational_stability']:.3f}, "
                      f"patterns={stats['total_patterns']}, "
                      f"core={stats['core_patterns']}, "
                      f"merges={stats['pattern_merges']}")
    
    # Final results
    final_stats = coord.relational_engine.get_statistics()
    print(f"\nFinal Results:")
    print(f"Total interactions: {final_stats['total_interactions']}")
    print(f"Total patterns: {final_stats['total_patterns']}")
    print(f"Core patterns: {final_stats['core_patterns']}")
    print(f"Contextual patterns: {final_stats['contextual_patterns']}")
    print(f"Pattern merges: {final_stats['pattern_merges']}")
    print(f"Relational stability: {final_stats['relational_stability']:.3f}")
    
    # Check individual patterns
    print(f"\nPattern Details:")
    for pattern_id, pattern in coord.relational_engine.contextual_patterns.items():
        stability = coord.relational_engine.pattern_stability_scores.get(pattern_id, 0)
        print(f"  {pattern_id[:8]} (contextual): reinforcements={pattern.reinforcement_count}, "
              f"stability={stability:.3f}")
    
    for pattern_id, pattern in coord.relational_engine.core_patterns.items():
        stability = coord.relational_engine.pattern_stability_scores.get(pattern_id, 0)
        print(f"  {pattern_id[:8]} (CORE): reinforcements={pattern.reinforcement_count}, "
              f"stability={stability:.3f}")
    
    # Summary
    if final_stats['core_patterns'] > 0:
        print(f"\n✅ SUCCESS: {final_stats['core_patterns']} core patterns created!")
    else:
        print(f"\n❌ No core patterns created")
    
    if final_stats['pattern_merges'] > 0:
        print(f"✅ SUCCESS: {final_stats['pattern_merges']} pattern merges occurred!")
    else:
        print(f"❌ No pattern merges occurred (expected with different scenarios)")

if __name__ == "__main__":
    test_improved_patterns()
