#!/usr/bin/env python3
"""Debug similarity threshold with structured patterns"""

import numpy as np
import sys
import os

# Add project root to path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from config.mercy_config import MercyV04Config
from components.relational_consistency_engine import RelationalConsistencyEngine

def debug_similarity_threshold():
    """Debug similarity threshold with structured patterns"""
    
    cfg = MercyV04Config()
    cfg.relational.environment_dim = 10
    cfg.relational.context_dimension = 16
    
    engine = RelationalConsistencyEngine(cfg.relational)
    
    print("Debugging Similarity Threshold")
    print("=" * 50)
    print(f"Current similarity threshold: {engine.similarity_threshold}")
    print()
    
    # Create structured contexts like in the test
    base_contexts = [
        np.array([1, 0, 0, 0, 0, 0, 0, 0, 0, 0]),  # Navigation
        np.array([0, 1, 0, 0, 0, 0, 0, 0, 0, 0]),  # Obstacle
        np.array([0, 0, 1, 0, 0, 0, 0, 0, 0, 0]),  # Exploration
    ]
    
    # Test each scenario
    for i, base_context in enumerate(base_contexts):
        scenario_name = ['Navigation', 'Obstacle', 'Exploration'][i]
        print(f"Testing {scenario_name} scenario:")
        
        for variation in range(5):
            # Create slightly varied context
            context = base_context + np.random.randn(10) * 0.1
            context = np.clip(context, 0, 1)
            
            # Create response
            response = {f"action_{j}": 0.25 for j in range(4)}
            response[f"action_{i}"] = 0.7  # Make one action more likely
            
            # Check what happens
            context_sig = engine._create_context_signature(context)
            similar_patterns = engine._find_similar_patterns(context_sig, context)
            
            print(f"  Variation {variation+1}: Found {len(similar_patterns)} similar patterns")
            
            if similar_patterns:
                # Check similarity scores
                for pattern_id in similar_patterns:
                    pattern = engine.contextual_patterns.get(pattern_id) or engine.core_patterns.get(pattern_id)
                    if pattern:
                        similarity = engine._calculate_context_similarity(
                            context_sig, pattern.context_signature, context)
                        print(f"    Similarity with {pattern_id[:8]}: {similarity:.3f}")
            
            # Update patterns
            engine.update_patterns(context, response, feedback=0.5)
            print(f"    Total patterns after: {len(engine.contextual_patterns) + len(engine.core_patterns)}")
        
        print()
    
    # Test different similarity thresholds
    print("Testing different similarity thresholds:")
    for threshold in [0.5, 0.6, 0.7, 0.8, 0.9]:
        print(f"\nThreshold {threshold}:")
        
        # Reset engine
        engine2 = RelationalConsistencyEngine(cfg.relational)
        engine2.similarity_threshold = threshold
        
        # Test with navigation scenario
        base_context = np.array([1, 0, 0, 0, 0, 0, 0, 0, 0, 0])
        patterns_created = 0
        
        for variation in range(10):
            context = base_context + np.random.randn(10) * 0.1
            context = np.clip(context, 0, 1)
            response = {'action_0': 0.7, 'action_1': 0.1, 'action_2': 0.1, 'action_3': 0.1}
            
            context_sig = engine2._create_context_signature(context)
            similar_patterns = engine2._find_similar_patterns(context_sig, context)
            
            if not similar_patterns:
                patterns_created += 1
            
            engine2.update_patterns(context, response, feedback=0.5)
        
        print(f"  Patterns created: {patterns_created}/10")
        print(f"  Total patterns: {len(engine2.contextual_patterns) + len(engine2.core_patterns)}")

if __name__ == "__main__":
    debug_similarity_threshold()
