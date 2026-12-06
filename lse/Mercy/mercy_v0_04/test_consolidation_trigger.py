#!/usr/bin/env python3
"""Test consolidation trigger with merge_window cycles"""

import numpy as np
import sys
import os

# Add project root to path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from config.mercy_config import MercyV04Config
from components.mercy_v04_coordinator import MercyV04Coordinator

def test_consolidation_trigger():
    """Test consolidation trigger with merge_window cycles"""
    
    cfg = MercyV04Config()
    cfg.state_encoder.environment_dim = 10
    cfg.state_encoder.context_dimension = 16
    cfg.ppo.state_dim = 10
    cfg.ppo.action_dim = 4

    coord = MercyV04Coordinator(cfg)
    
    print("Testing Consolidation Trigger")
    print("=" * 50)
    print(f"Merge window: {coord.relational_engine.merge_window}")
    print()
    
    # Run enough cycles to trigger consolidation
    print("Running 40 cycles to trigger consolidation...")
    
    for c in range(40):
        s = np.random.randn(10)
        fb = True if c % 3 == 0 else None  # Some feedback
        coord.step(s, fb)
        
        if c % 10 == 0:
            stats = coord.relational_engine.get_statistics()
            print(f"Cycle {c}: patterns={stats['total_patterns']}, "
                  f"core={stats['core_patterns']}, "
                  f"merges={stats['pattern_merges']}")
    
    final_stats = coord.relational_engine.get_statistics()
    print(f"\nFinal Results:")
    print(f"Total interactions: {final_stats['total_interactions']}")
    print(f"Total patterns: {final_stats['total_patterns']}")
    print(f"Core patterns: {final_stats['core_patterns']}")
    print(f"Contextual patterns: {final_stats['contextual_patterns']}")
    print(f"Pattern merges: {final_stats['pattern_merges']}")
    print(f"Relational stability: {final_stats['relational_stability']:.3f}")
    
    # Check if consolidation happened
    if final_stats['pattern_merges'] > 0:
        print("✅ SUCCESS: Pattern merging occurred!")
    else:
        print("❌ No pattern merging occurred")
    
    if final_stats['core_patterns'] > 0:
        print("✅ SUCCESS: Core patterns created!")
    else:
        print("❌ No core patterns created")

if __name__ == "__main__":
    test_consolidation_trigger()
