#!/usr/bin/env python3
"""
Test script to verify the stability score calculation fix
"""

import numpy as np
import sys
import os

# Adjust path for local imports
project_root = os.path.dirname(os.path.abspath('.'))
sys.path.insert(0, project_root)

from config.mercy_config import MercyV04Config
from components.mercy_v04_coordinator import MercyV04Coordinator

def test_stability_fix():
    """Test if the stability score fix enables core pattern promotion"""
    print("Testing Stability Score Fix")
    print("=" * 50)
    
    cfg = MercyV04Config()
    cfg.state_encoder.environment_dim = 10
    cfg.state_encoder.context_dimension = 16
    cfg.ppo.state_dim = 10
    cfg.ppo.action_dim = 4
    
    coord = MercyV04Coordinator(cfg)
    relational_engine = coord.relational_engine
    
    print(f"Initial state: {relational_engine.get_pattern_count()} patterns")
    
    # Create a pattern and reinforce it multiple times
    test_context = np.array([1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
    
    print("\nReinforcing pattern multiple times...")
    
    # Reinforce the same pattern 10 times
    for i in range(10):
        coord.step(test_context, True)  # Positive feedback
        
        if i % 2 == 0:  # Check every 2 reinforcements
            stats = relational_engine.get_statistics()
            print(f"  Cycle {coord.current_cycle}: patterns={stats['total_patterns']}, "
                  f"core={stats['core_patterns']}, avg_stability={stats['avg_stability_score']:.3f}")
    
    # Force pattern promotion
    print("\nForcing pattern promotion...")
    relational_engine._promote_stable_patterns()
    
    final_stats = relational_engine.get_statistics()
    print(f"\nFinal Results:")
    print(f"Total patterns: {final_stats['total_patterns']}")
    print(f"Core patterns: {final_stats['core_patterns']}")
    print(f"Contextual patterns: {final_stats['contextual_patterns']}")
    print(f"Average stability: {final_stats['avg_stability_score']:.3f}")
    print(f"Relational stability: {final_stats['relational_stability']:.3f}")
    
    # Check individual pattern stability scores
    print(f"\nPattern Stability Scores:")
    for pattern_id, stability in relational_engine.pattern_stability_scores.items():
        pattern_type = "CORE" if pattern_id in relational_engine.core_patterns else "contextual"
        reinforcements = 0
        if pattern_id in relational_engine.core_patterns:
            reinforcements = relational_engine.core_patterns[pattern_id].reinforcement_count
        elif pattern_id in relational_engine.contextual_patterns:
            reinforcements = relational_engine.contextual_patterns[pattern_id].reinforcement_count
        
        print(f"  {pattern_id[:8]}... ({pattern_type}): stability={stability:.3f}, reinforcements={reinforcements}")
    
    if final_stats['core_patterns'] > 0:
        print("\n✅ SUCCESS: Core patterns created!")
        print("✅ Stability score fix is working correctly!")
    else:
        print("\n❌ ISSUE: No core patterns created")
        print("❌ Stability score fix may need further adjustment")
        
        # Debug: check what the highest stability score is
        if relational_engine.pattern_stability_scores:
            max_stability = max(relational_engine.pattern_stability_scores.values())
            print(f"   Highest stability score: {max_stability:.3f}")
            print(f"   Promotion threshold: 0.25")

if __name__ == "__main__":
    test_stability_fix()
