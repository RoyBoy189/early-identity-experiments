#!/usr/bin/env python3
"""Simple test to understand pattern merging behavior"""

import numpy as np
import sys
import os

# Add project root to path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from config.mercy_config import MercyV04Config
from components.relational_consistency_engine import RelationalConsistencyEngine

def simple_merge_test():
    """Simple test to understand pattern merging"""
    
    cfg = MercyV04Config()
    cfg.relational.environment_dim = 10
    cfg.relational.context_dimension = 16
    
    engine = RelationalConsistencyEngine(cfg.relational)
    
    print("Simple Pattern Merge Test")
    print("=" * 40)
    print(f"Similarity threshold: {engine.similarity_threshold}")
    print(f"Consolidation threshold: {engine.consolidation_threshold}")
    print()
    
    # Create two clearly different patterns that should NOT be similar
    print("Creating two different patterns...")
    
    # Pattern 1: Navigation
    context1 = np.array([1, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    response1 = {'action_0': 0.8, 'action_1': 0.1, 'action_2': 0.05, 'action_3': 0.05}
    
    for i in range(5):
        engine.update_patterns(context1, response1, feedback=0.5)
    
    print(f"After Pattern 1: {len(engine.contextual_patterns)} contextual, {len(engine.core_patterns)} core")
    
    # Pattern 2: Obstacle avoidance (clearly different)
    context2 = np.array([0, 1, 0, 0, 0, 0, 0, 0, 0, 0])
    response2 = {'action_0': 0.1, 'action_1': 0.1, 'action_2': 0.7, 'action_3': 0.1}
    
    for i in range(5):
        engine.update_patterns(context2, response2, feedback=0.5)
    
    print(f"After Pattern 2: {len(engine.contextual_patterns)} contextual, {len(engine.core_patterns)} core")
    
    # Check if they're similar enough to merge
    print(f"\nChecking if patterns should merge...")
    
    contextual_ids = list(engine.contextual_patterns.keys())
    if len(contextual_ids) >= 2:
        pattern1 = engine.contextual_patterns[contextual_ids[0]]
        pattern2 = engine.contextual_patterns[contextual_ids[1]]
        
        # Check response similarity
        response_similarity = engine._calculate_response_similarity(
            pattern1.response_tendency, pattern2.response_tendency)
        
        print(f"Response similarity: {response_similarity:.3f}")
        print(f"Consolidation threshold: {engine.consolidation_threshold}")
        
        if response_similarity >= engine.consolidation_threshold:
            print("✅ Patterns should merge!")
        else:
            print("❌ Patterns should NOT merge (they're too different)")
    
    # Force consolidation to see what happens
    print(f"\nForcing consolidation...")
    engine._consolidate_patterns()
    
    print(f"After consolidation: {len(engine.contextual_patterns)} contextual, {len(engine.core_patterns)} core")
    print(f"Pattern merges: {engine.pattern_merges}")

if __name__ == "__main__":
    simple_merge_test()
