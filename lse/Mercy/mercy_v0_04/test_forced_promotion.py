#!/usr/bin/env python3
"""Test forced promotion after consolidation"""

import numpy as np
import sys
import os

# Add project root to path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from config.mercy_config import MercyV04Config
from components.relational_consistency_engine import RelationalConsistencyEngine

def test_forced_promotion():
    """Test forced promotion after consolidation"""
    
    cfg = MercyV04Config()
    cfg.relational.environment_dim = 10
    cfg.relational.context_dimension = 16
    
    engine = RelationalConsistencyEngine(cfg.relational)
    
    print("Testing Forced Pattern Promotion")
    print("=" * 50)
    
    # Create and reinforce a pattern
    base_context = np.array([1, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    response = {'action_0': 0.7, 'action_1': 0.1, 'action_2': 0.1, 'action_3': 0.1}
    
    print("Creating and reinforcing pattern...")
    for i in range(20):
        context = base_context + np.random.randn(10) * 0.05
        context = np.clip(context, 0, 1)
        engine.update_patterns(context, response, feedback=0.5)
    
    # Check before promotion
    print(f"\nBefore promotion:")
    print(f"Contextual patterns: {len(engine.contextual_patterns)}")
    print(f"Core patterns: {len(engine.core_patterns)}")
    
    for pattern_id, pattern in engine.contextual_patterns.items():
        stability = engine.pattern_stability_scores.get(pattern_id, 0)
        print(f"  {pattern_id[:8]}: reinforcements={pattern.reinforcement_count}, "
              f"stability={stability:.3f}")
    
    # Force promotion
    print(f"\nForcing promotion...")
    engine._promote_stable_patterns()
    
    # Check after promotion
    print(f"\nAfter promotion:")
    print(f"Contextual patterns: {len(engine.contextual_patterns)}")
    print(f"Core patterns: {len(engine.core_patterns)}")
    
    for pattern_id, pattern in engine.contextual_patterns.items():
        stability = engine.pattern_stability_scores.get(pattern_id, 0)
        print(f"  {pattern_id[:8]}: reinforcements={pattern.reinforcement_count}, "
              f"stability={stability:.3f}")
    
    for pattern_id, pattern in engine.core_patterns.items():
        stability = engine.pattern_stability_scores.get(pattern_id, 0)
        print(f"  {pattern_id[:8]} (CORE): reinforcements={pattern.reinforcement_count}, "
              f"stability={stability:.3f}")
    
    if len(engine.core_patterns) > 0:
        print("✅ SUCCESS: Pattern promoted to core!")
    else:
        print("❌ ISSUE: Pattern not promoted")

if __name__ == "__main__":
    test_forced_promotion()
