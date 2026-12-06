#!/usr/bin/env python3
"""Debug script to investigate pattern creation vs reinforcement"""

import numpy as np
import sys
import os

# Add project root to path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from config.mercy_config import MercyV04Config
from components.relational_consistency_engine import RelationalConsistencyEngine

def debug_pattern_creation():
    """Debug pattern creation vs reinforcement logic"""
    
    cfg = MercyV04Config()
    cfg.relational.environment_dim = 10
    cfg.relational.context_dimension = 16
    
    engine = RelationalConsistencyEngine(cfg.relational)
    
    print("Debugging Pattern Creation vs Reinforcement")
    print("=" * 60)
    print(f"Similarity threshold (for finding existing): {engine.similarity_threshold}")
    print(f"Consolidation threshold (for merging): {engine.consolidation_threshold}")
    print()
    
    # Test 1: Very similar contexts (should reinforce)
    print("Test 1: Very similar contexts (should reinforce existing)")
    base_context = np.random.randn(16)
    
    for i in range(3):
        # Very similar context
        similar_context = base_context + np.random.randn(16) * 0.01  # Very small noise
        response = {f"action_{j}": 0.25 for j in range(4)}
        
        context_sig = engine._create_context_signature(similar_context)
        similar_patterns = engine._find_similar_patterns(context_sig, similar_context)
        
        print(f"  Iteration {i+1}:")
        print(f"    Found {len(similar_patterns)} similar patterns")
        if similar_patterns:
            print(f"    Reinforcing pattern: {similar_patterns[0][:8]}")
        else:
            print(f"    Creating new pattern")
        
        engine.update_patterns(similar_context, response, feedback=0.5)
        print(f"    Total patterns: {len(engine.contextual_patterns) + len(engine.core_patterns)}")
        print()
    
    # Test 2: Moderately similar contexts (should create new, then merge)
    print("Test 2: Moderately similar contexts (should create new patterns)")
    base_context2 = np.random.randn(16)
    
    for i in range(5):
        # Moderately similar context
        similar_context = base_context2 + np.random.randn(16) * 0.1  # Medium noise
        response = {f"action_{j}": 0.2 + np.random.rand() * 0.1 for j in range(4)}
        
        context_sig = engine._create_context_signature(similar_context)
        similar_patterns = engine._find_similar_patterns(context_sig, similar_context)
        
        print(f"  Iteration {i+1}:")
        print(f"    Found {len(similar_patterns)} similar patterns")
        if similar_patterns:
            print(f"    Reinforcing pattern: {similar_patterns[0][:8]}")
        else:
            print(f"    Creating new pattern")
        
        engine.update_patterns(similar_context, response, feedback=0.5)
        print(f"    Total patterns: {len(engine.contextual_patterns) + len(engine.core_patterns)}")
        print()
    
    # Test 3: Force consolidation to see what happens
    print("Test 3: Forcing consolidation")
    print(f"Before consolidation:")
    print(f"  Contextual patterns: {len(engine.contextual_patterns)}")
    print(f"  Core patterns: {len(engine.core_patterns)}")
    print(f"  Pattern merges: {engine.pattern_merges}")
    
    # Try different thresholds
    for threshold in [0.3, 0.4, 0.5, 0.6]:
        print(f"\nTrying consolidation threshold: {threshold}")
        original_threshold = engine.consolidation_threshold
        engine.consolidation_threshold = threshold
        engine._consolidate_patterns()
        engine.consolidation_threshold = original_threshold
        
        print(f"  Contextual patterns: {len(engine.contextual_patterns)}")
        print(f"  Core patterns: {len(engine.core_patterns)}")
        print(f"  Pattern merges: {engine.pattern_merges}")

if __name__ == "__main__":
    debug_pattern_creation()
