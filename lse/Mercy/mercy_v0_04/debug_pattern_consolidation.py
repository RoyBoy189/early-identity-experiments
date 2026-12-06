#!/usr/bin/env python3
"""Debug script to investigate pattern consolidation issues"""

import numpy as np
import sys
import os

# Add project root to path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from config.mercy_config import MercyV04Config
from components.relational_consistency_engine import RelationalConsistencyEngine

def debug_pattern_consolidation():
    """Debug pattern consolidation and core pattern promotion"""
    
    cfg = MercyV04Config()
    cfg.relational.environment_dim = 10
    cfg.relational.context_dimension = 16
    
    engine = RelationalConsistencyEngine(cfg.relational)
    
    print("Debugging Pattern Consolidation")
    print("=" * 50)
    print(f"Consolidation threshold: {engine.consolidation_threshold}")
    print(f"Merge window: {engine.merge_window}")
    print(f"Max patterns: {engine.max_patterns}")
    print()
    
    # Simulate some interactions with similar contexts
    print("Creating patterns with similar contexts...")
    
    # Create some similar contexts (closer than random)
    base_context = np.random.randn(16)
    contexts = []
    for i in range(10):
        # Add small variations to base context
        noise = np.random.randn(16) * 0.1  # Small noise
        contexts.append(base_context + noise)
    
    # Add some responses
    for i, context in enumerate(contexts):
        # Create similar responses
        response = {
            f"action_{j}": 0.1 + np.random.rand() * 0.1 for j in range(4)
        }
        # Make one action more likely
        response[f"action_{i % 4}"] = 0.4 + np.random.rand() * 0.2
        
        engine.update_patterns(context, response, feedback=0.5)
        print(f"Pattern {i+1}: {len(engine.contextual_patterns)} contextual, {len(engine.core_patterns)} core")
    
    print(f"\nAfter creating similar patterns:")
    print(f"Contextual patterns: {len(engine.contextual_patterns)}")
    print(f"Core patterns: {len(engine.core_patterns)}")
    print(f"Pattern merges: {engine.pattern_merges}")
    
    # Check pattern similarities
    print("\nChecking pattern similarities...")
    contextual_ids = list(engine.contextual_patterns.keys())
    similarities = []
    
    for i, pattern_id1 in enumerate(contextual_ids):
        for pattern_id2 in contextual_ids[i+1:]:
            pattern1 = engine.contextual_patterns[pattern_id1]
            pattern2 = engine.contextual_patterns[pattern_id2]
            
            similarity = engine._calculate_response_similarity(
                pattern1.response_tendency, pattern2.response_tendency)
            similarities.append(similarity)
            
            if similarity >= engine.consolidation_threshold:
                print(f"MERGEABLE: {pattern_id1[:8]} <-> {pattern_id2[:8]} = {similarity:.3f}")
            else:
                print(f"Not mergeable: {pattern_id1[:8]} <-> {pattern_id2[:8]} = {similarity:.3f}")
    
    if similarities:
        print(f"\nSimilarity statistics:")
        print(f"Max similarity: {max(similarities):.3f}")
        print(f"Min similarity: {min(similarities):.3f}")
        print(f"Avg similarity: {np.mean(similarities):.3f}")
        print(f"Threshold: {engine.consolidation_threshold:.3f}")
    
    # Force consolidation
    print(f"\nForcing consolidation...")
    original_threshold = engine.consolidation_threshold
    engine.consolidation_threshold = 0.3  # Lower threshold
    engine._consolidate_patterns()
    engine.consolidation_threshold = original_threshold
    
    print(f"After forced consolidation:")
    print(f"Contextual patterns: {len(engine.contextual_patterns)}")
    print(f"Core patterns: {len(engine.core_patterns)}")
    print(f"Pattern merges: {engine.pattern_merges}")
    
    # Check stability scores
    print(f"\nStability scores:")
    for pattern_id, stability in engine.pattern_stability_scores.items():
        pattern = engine.contextual_patterns.get(pattern_id) or engine.core_patterns.get(pattern_id)
        if pattern:
            print(f"  {pattern_id[:8]}: stability={stability:.3f}, reinforcements={pattern.reinforcement_count}")

if __name__ == "__main__":
    debug_pattern_consolidation()
