#!/usr/bin/env python3
"""Debug similarity detection to understand why patterns aren't being created separately"""

import numpy as np
import sys
import os

# Add project root to path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from config.mercy_config import MercyV04Config
from components.relational_consistency_engine import RelationalConsistencyEngine

def debug_similarity_detection():
    """Debug similarity detection to understand pattern creation"""
    
    cfg = MercyV04Config()
    cfg.relational.environment_dim = 10
    cfg.relational.context_dimension = 16
    
    engine = RelationalConsistencyEngine(cfg.relational)
    
    print("Debugging Similarity Detection")
    print("=" * 50)
    print(f"Similarity threshold: {engine.similarity_threshold}")
    print(f"Consolidation threshold: {engine.consolidation_threshold}")
    print()
    
    # Test the same variations as in the merging test
    base_context = np.array([1, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    
    variations = [
        {'name': 'Original', 'offset': [0, 0, 0, 0, 0, 0, 0, 0, 0, 0]},
        {'name': 'Var1', 'offset': [0.1, 0, 0, 0, 0, 0, 0, 0, 0, 0]},
        {'name': 'Var2', 'offset': [0.05, 0.05, 0, 0, 0, 0, 0, 0, 0, 0]},
        {'name': 'Var3', 'offset': [0.15, 0, 0, 0, 0, 0, 0, 0, 0, 0]},
        {'name': 'Var4', 'offset': [0.08, 0.02, 0, 0, 0, 0, 0, 0, 0, 0]},
        {'name': 'Var5', 'offset': [0.12, 0, 0, 0, 0, 0, 0, 0, 0, 0]},
    ]
    
    print("Testing similarity between variations:")
    
    # Create first pattern
    context1 = base_context + np.array(variations[0]['offset'])
    context1 = np.clip(context1, 0, 1)
    response1 = {'action_0': 0.7, 'action_1': 0.1, 'action_2': 0.1, 'action_3': 0.1}
    
    context_sig1 = engine._create_context_signature(context1)
    engine.update_patterns(context1, response1, feedback=0.5)
    
    print(f"Created pattern 1: {context_sig1[:8]}")
    print(f"Total patterns: {len(engine.contextual_patterns) + len(engine.core_patterns)}")
    
    # Test similarity with other variations
    for i, variation in enumerate(variations[1:], 2):
        context2 = base_context + np.array(variation['offset'])
        context2 = np.clip(context2, 0, 1)
        response2 = {'action_0': 0.7, 'action_1': 0.1, 'action_2': 0.1, 'action_3': 0.1}
        
        context_sig2 = engine._create_context_signature(context2)
        
        # Check similarity
        similar_patterns = engine._find_similar_patterns(context_sig2, context2)
        
        print(f"\nVariation {i} ({variation['name']}):")
        print(f"  Context signature: {context_sig2[:8]}")
        print(f"  Found {len(similar_patterns)} similar patterns")
        
        if similar_patterns:
            for pattern_id in similar_patterns:
                pattern = engine.contextual_patterns.get(pattern_id) or engine.core_patterns.get(pattern_id)
                if pattern:
                    similarity = engine._calculate_context_similarity(
                        context_sig2, pattern.context_signature, context2)
                    print(f"    Similarity with {pattern_id[:8]}: {similarity:.3f}")
                    print(f"    Will reinforce existing pattern")
        else:
            print(f"    Will create new pattern")
        
        # Update patterns
        engine.update_patterns(context2, response2, feedback=0.5)
        print(f"  Total patterns after: {len(engine.contextual_patterns) + len(engine.core_patterns)}")
    
    # Final analysis
    print(f"\nFinal Analysis:")
    print(f"Total patterns created: {len(engine.contextual_patterns) + len(engine.core_patterns)}")
    print(f"Expected patterns: {len(variations)}")
    
    if len(engine.contextual_patterns) + len(engine.core_patterns) == 1:
        print("✅ All variations were similar enough to reinforce the same pattern")
        print("This means the similarity threshold is working correctly")
    else:
        print("❌ Multiple patterns were created - similarity threshold may be too low")

if __name__ == "__main__":
    debug_similarity_detection()
