#!/usr/bin/env python3
"""Test script to verify silence engine state synchronization fix"""

import numpy as np
import sys
import os

# Add project root to path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from config.mercy_config import MercyV04Config
from components.mercy_v04_coordinator import MercyV04Coordinator

def test_silence_state_sync():
    """Test that silence state is properly synchronized"""
    
    cfg = MercyV04Config()
    cfg.state_encoder.environment_dim = 10
    cfg.state_encoder.context_dimension = 16
    cfg.ppo.state_dim = 10
    cfg.ppo.action_dim = 4

    coord = MercyV04Coordinator(cfg)
    
    print("Testing silence state synchronization...")
    print("=" * 50)
    
    for c in range(1, 501):
        s = np.random.randn(10)
        # 10% chance of feedback, 5% positive, 5% negative
        fb = (True if np.random.rand() < 0.05 else False) if np.random.rand() < 0.10 else None
        res = coord.step(s, fb)
        
        if c % 50 == 0:
            print(f"Cycle {c}: stability={res['relational_stability']:.3f}, "
                  f"silence={res['silence_active']}, "
                  f"lr={coord.ppo_policy.current_lr:.6f}, "
                  f"entropy={coord.ppo_policy.current_entropy:.6f}")
    
    print("\nFinal system status:")
    final_status = coord.get_system_status()['relational_engine']
    print(f"Total interactions: {final_status['total_interactions']}")
    print(f"Total patterns: {final_status['total_patterns']}")
    print(f"Relational stability: {final_status['relational_stability']:.3f}")
    print(f"Pattern merges: {final_status['pattern_merges']}")

if __name__ == "__main__":
    test_silence_state_sync()
