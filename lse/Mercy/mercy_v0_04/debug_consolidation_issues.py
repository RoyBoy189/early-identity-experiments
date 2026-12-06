#!/usr/bin/env python3
"""Debug consolidation and core pattern promotion issues"""

import numpy as np
import sys
import os

# Add project root to path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from config.mercy_config import MercyV04Config
from components.relational_consistency_engine import RelationalConsistencyEngine

def debug_consolidation_issues():
    """Debug why consolidation and core promotion aren't working"""
    
    cfg = MercyV04Config()
    cfg.relational.environment_dim = 10
    cfg.relational.context_dimension = 16
    
    engine = RelationalConsistencyEngine(cfg.relational)
    
    print("Debugging Consolidation Issues")
    print("=" * 50)
    print(f"Merge window: {engine.merge_window}")
    print(f"Min patterns for consolidation: 10")
    print()
    
    # Create the same patterns as in the test
    print("Creating Navigation pattern (15 reinforcements)...")
    nav_context = np.array([1, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    nav_response = {'action_0': 0.8, 'action_1': 0.1, 'action_2': 0.05, 'action_3': 0.05}
    
    for i in range(15):
        context = nav_context + np.random.randn(10) * 0.05
        context = np.clip(context, 0, 1)
        engine.update_patterns(context, nav_response, feedback=0.8)
    
    print(f"After Navigation: {len(engine.contextual_patterns)} contextual, {len(engine.core_patterns)} core")
    
    print("\nCreating Obstacle pattern (12 reinforcements)...")
    obs_context = np.array([0, 1, 0, 0, 0, 0, 0, 0, 0, 0])
    obs_response = {'action_0': 0.1, 'action_1': 0.1, 'action_2': 0.7, 'action_3': 0.1}
    
    for i in range(12):
        context = obs_context + np.random.randn(10) * 0.05
        context = np.clip(context, 0, 1)
        engine.update_patterns(context, obs_response, feedback=0.7)
    
    print(f"After Obstacle: {len(engine.contextual_patterns)} contextual, {len(engine.core_patterns)} core")
    
    # Check pattern details
    print(f"\nPattern Details:")
    for pattern_id, pattern in engine.contextual_patterns.items():
        stability = engine.pattern_stability_scores.get(pattern_id, 0)
        print(f"  {pattern_id[:8]}: reinforcements={pattern.reinforcement_count}, "
              f"stability={stability:.3f}")
    
    # Check consolidation requirements
    print(f"\nConsolidation Check:")
    print(f"Total interactions: {engine.total_interactions}")
    print(f"Contextual patterns: {len(engine.contextual_patterns)}")
    print(f"Merge window: {engine.merge_window}")
    print(f"Should consolidate: {engine.total_interactions % engine.merge_window == 0}")
    print(f"Has enough patterns: {len(engine.contextual_patterns) >= 10}")
    
    # Force promotion manually
    print(f"\nForcing core pattern promotion...")
    engine._promote_stable_patterns()
    
    print(f"After forced promotion:")
    print(f"Contextual patterns: {len(engine.contextual_patterns)}")
    print(f"Core patterns: {len(engine.core_patterns)}")
    
    # Force consolidation manually (bypass the 10-pattern requirement)
    print(f"\nForcing consolidation (bypassing 10-pattern requirement)...")
    original_consolidate = engine._safe_consolidate_patterns
    engine._safe_consolidate_patterns = engine._consolidate_patterns
    engine._consolidate_patterns()
    engine._safe_consolidate_patterns = original_consolidate
    
    print(f"After forced consolidation:")
    print(f"Contextual patterns: {len(engine.contextual_patterns)}")
    print(f"Core patterns: {len(engine.core_patterns)}")
    print(f"Pattern merges: {engine.pattern_merges}")

if __name__ == "__main__":
    debug_consolidation_issues()
