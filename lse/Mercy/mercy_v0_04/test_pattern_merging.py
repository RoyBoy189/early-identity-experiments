#!/usr/bin/env python3
"""Test pattern merging with similar patterns that should merge"""

import numpy as np
import sys
import os

# Add project root to path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from config.mercy_config import MercyV04Config
from components.mercy_v04_coordinator import MercyV04Coordinator

def test_pattern_merging():
    """Test pattern merging with similar patterns that should merge"""
    
    cfg = MercyV04Config()
    cfg.state_encoder.environment_dim = 10
    cfg.state_encoder.context_dimension = 16
    cfg.ppo.state_dim = 10
    cfg.ppo.action_dim = 4

    coord = MercyV04Coordinator(cfg)
    
    print("Testing Pattern Merging")
    print("=" * 50)
    print(f"Consolidation threshold: {coord.relational_engine.consolidation_threshold}")
    print(f"Merge window: {coord.relational_engine.merge_window}")
    print()
    
    # Create multiple similar patterns that should merge
    # All variations of the same basic scenario with similar responses
    
    base_context = np.array([1, 0, 0, 0, 0, 0, 0, 0, 0, 0])  # Navigation scenario
    base_response = {'action_0': 0.7, 'action_1': 0.1, 'action_2': 0.1, 'action_3': 0.1}
    
    print("Creating multiple similar navigation patterns...")
    
    # Create 5 different variations of the same navigation pattern
    variations = [
        # Variation 1: Slightly different context, similar response
        {
            'context_offset': [0.1, 0, 0, 0, 0, 0, 0, 0, 0, 0],
            'response': {'action_0': 0.75, 'action_1': 0.1, 'action_2': 0.05, 'action_3': 0.1},
            'reinforcements': 8
        },
        # Variation 2: Another slight variation
        {
            'context_offset': [0.05, 0.05, 0, 0, 0, 0, 0, 0, 0, 0],
            'response': {'action_0': 0.8, 'action_1': 0.05, 'action_2': 0.1, 'action_3': 0.05},
            'reinforcements': 6
        },
        # Variation 3: More variation but still similar
        {
            'context_offset': [0.15, 0, 0, 0, 0, 0, 0, 0, 0, 0],
            'response': {'action_0': 0.65, 'action_1': 0.15, 'action_2': 0.1, 'action_3': 0.1},
            'reinforcements': 7
        },
        # Variation 4: Different but related
        {
            'context_offset': [0.08, 0.02, 0, 0, 0, 0, 0, 0, 0, 0],
            'response': {'action_0': 0.7, 'action_1': 0.2, 'action_2': 0.05, 'action_3': 0.05},
            'reinforcements': 5
        },
        # Variation 5: Another similar one
        {
            'context_offset': [0.12, 0, 0, 0, 0, 0, 0, 0, 0, 0],
            'response': {'action_0': 0.72, 'action_1': 0.08, 'action_2': 0.1, 'action_3': 0.1},
            'reinforcements': 6
        }
    ]
    
    cycle = 0
    for i, variation in enumerate(variations):
        print(f"\nCreating variation {i+1}...")
        
        context_template = base_context + np.array(variation['context_offset'])
        response = variation['response'].copy()
        
        for reinforcement in range(variation['reinforcements']):
            cycle += 1
            
            # Add small random noise to context
            context = context_template + np.random.randn(10) * 0.02
            context = np.clip(context, 0, 1)
            
            # Consistent positive feedback
            feedback = True
            
            result = coord.step(context, feedback)
            
            if cycle % 10 == 0:
                stats = coord.relational_engine.get_statistics()
                print(f"  Cycle {cycle}: patterns={stats['total_patterns']}, "
                      f"core={stats['core_patterns']}, "
                      f"merges={stats['pattern_merges']}")
    
    # Check final results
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
    if final_stats['pattern_merges'] > 0:
        print(f"\n✅ SUCCESS: {final_stats['pattern_merges']} pattern merges occurred!")
    else:
        print(f"\n❌ ISSUE: No pattern merges occurred")
        print("This suggests the consolidation threshold may be too high for similar patterns")
    
    if final_stats['core_patterns'] > 0:
        print(f"✅ SUCCESS: {final_stats['core_patterns']} core patterns created!")
    else:
        print(f"❌ No core patterns created")

if __name__ == "__main__":
    test_pattern_merging()
