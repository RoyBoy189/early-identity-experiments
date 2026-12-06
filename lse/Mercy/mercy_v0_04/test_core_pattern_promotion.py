#!/usr/bin/env python3
"""Test core pattern promotion with more reinforcement"""

import numpy as np
import sys
import os

# Add project root to path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from config.mercy_config import MercyV04Config
from components.mercy_v04_coordinator import MercyV04Coordinator

def test_core_pattern_promotion():
    """Test core pattern promotion with sufficient reinforcement"""
    
    cfg = MercyV04Config()
    cfg.state_encoder.environment_dim = 10
    cfg.state_encoder.context_dimension = 16
    cfg.ppo.state_dim = 10
    cfg.ppo.action_dim = 4

    coord = MercyV04Coordinator(cfg)
    
    print("Testing Core Pattern Promotion")
    print("=" * 50)
    
    # Create one stable pattern with lots of reinforcement
    base_context = np.array([1, 0, 0, 0, 0, 0, 0, 0, 0, 0])  # Navigation
    response = {'action_0': 0.7, 'action_1': 0.1, 'action_2': 0.1, 'action_3': 0.1}
    
    print("Reinforcing navigation pattern many times...")
    
    for i in range(20):  # 20 reinforcements
        # Slight variation in context
        context = base_context + np.random.randn(10) * 0.05  # Small variation
        context = np.clip(context, 0, 1)
        
        # Consistent positive feedback
        feedback = True
        
        result = coord.step(context, feedback)
        
        if i % 5 == 0:
            stats = coord.relational_engine.get_statistics()
            print(f"  Reinforcement {i+1}: {stats['contextual_patterns']} contextual, "
                  f"{stats['core_patterns']} core, "
                  f"merges={stats['pattern_merges']}")
    
    # Check final state
    final_stats = coord.relational_engine.get_statistics()
    print(f"\nFinal Results:")
    print(f"Total interactions: {final_stats['total_interactions']}")
    print(f"Total patterns: {final_stats['total_patterns']}")
    print(f"Core patterns: {final_stats['core_patterns']}")
    print(f"Contextual patterns: {final_stats['contextual_patterns']}")
    print(f"Pattern merges: {final_stats['pattern_merges']}")
    print(f"Relational stability: {final_stats['relational_stability']:.3f}")
    
    # Check individual pattern details
    print(f"\nPattern Details:")
    for pattern_id, pattern in coord.relational_engine.contextual_patterns.items():
        stability = coord.relational_engine.pattern_stability_scores.get(pattern_id, 0)
        print(f"  {pattern_id[:8]}: reinforcements={pattern.reinforcement_count}, "
              f"stability={stability:.3f}")
    
    for pattern_id, pattern in coord.relational_engine.core_patterns.items():
        stability = coord.relational_engine.pattern_stability_scores.get(pattern_id, 0)
        print(f"  {pattern_id[:8]} (CORE): reinforcements={pattern.reinforcement_count}, "
              f"stability={stability:.3f}")
    
    # Check promotion criteria
    print(f"\nPromotion Criteria Check:")
    print(f"Required: reinforcements >= 5, stability >= 0.5")
    
    if final_stats['core_patterns'] > 0:
        print("✅ SUCCESS: Core patterns created!")
    else:
        print("❌ ISSUE: No core patterns created")
        print("This suggests the promotion criteria are still too strict")

if __name__ == "__main__":
    test_core_pattern_promotion()
