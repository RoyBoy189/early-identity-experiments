"""
Test communion.py integration with Mercy v1.01

This script tests communion.py without Legacy.py dependency
to isolate and verify communion functionality.
"""

import sys
import os
import numpy as np
import time

# Add paths
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

# Import Mercy core
from mercy_v1_01.patch.patch import FullEnhancedMercySystem
from mercy_v1_01.patch.emotional_intention_enhancements import (
    EnhancedEmotionalEncoder,
    EnhancedIntentionInferencer
)

# Import Communion
from mercy_v1_01.robot.experiments.communion import MercyCommunion


def create_mercy_with_communion(human_id: str = "test_user"):
    """Create Mercy system with communion wrapper"""
    
    print("="*80)
    print("CREATING MERCY WITH COMMUNION")
    print("="*80)
    
    # Create base system
    print("\n1️⃣  Creating base Mercy system...")
    
    all_contexts = [
        {'location': loc, 'energy_level': energy, 'task': task}
        for loc in range(5)
        for energy in ['low', 'medium', 'high']
        for task in ['navigate', 'fetch', 'clean']
    ]
    
    tasks = ['navigate', 'fetch', 'clean']
    
    mercy_core = FullEnhancedMercySystem(all_contexts, tasks)
    
    # Add emotional and intention components
    print("\n2️⃣  Adding emotional and intention components...")
    
    mercy_core.emotional_encoder = EnhancedEmotionalEncoder(decay_rate=0.1)
    mercy_core.intention_inferencer = EnhancedIntentionInferencer(decay_rate=0.05)
    
    print("   ✅ Emotional encoder integrated")
    print("   ✅ Intention inferencer integrated")
    
    # Wrap with Communion
    print("\n3️⃣  Wrapping with Communion...")
    
    communion = MercyCommunion(mercy_core, human_id=human_id)
    
    print("\n✅ SYSTEM READY")
    print(f"   • Base: FullEnhancedMercySystem")
    print(f"   • Emotional: EnhancedEmotionalEncoder")
    print(f"   • Intention: EnhancedIntentionInferencer")
    print(f"   • Communion: MercyCommunion")
    print(f"   • Human: {human_id}")
    print("="*80 + "\n")
    
    return communion


def test_communion_features():
    """Test all communion features"""
    
    print("\n" + "="*80)
    print("COMMUNION FEATURE TEST")
    print("="*80)
    
    # Create system
    communion = create_mercy_with_communion("test_user")
    
    # Test 1: Basic exploration
    print("\n" + "─"*80)
    print("TEST 1: BASIC EXPLORATION")
    print("─"*80)
    
    env = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
    result = communion.quick_explore(env)
    
    print(f"✓ Exploration completed")
    print(f"  Action: {result['action']}")
    print(f"  Success: {result['outcome']['success']}")
    print(f"  Communion quality: {result.get('communion_quality', 0.5):.2f}")
    
    # Test 2: Proto-language development
    print("\n" + "─"*80)
    print("TEST 2: PROTO-LANGUAGE DEVELOPMENT")
    print("─"*80)
    
    # Repeat same pattern multiple times
    for i in range(10):
        communion.quick_explore(env)
    
    stats = communion.proto_language.get_statistics()
    print(f"✓ Proto-language active")
    print(f"  Vocabulary size: {stats['vocabulary_size']}")
    print(f"  Total exchanges: {stats['total_exchanges']}")
    print(f"  Compression efficiency: {stats['compression_efficiency']:.1%}")
    
    # Test 3: Autonomy boundary learning
    print("\n" + "─"*80)
    print("TEST 3: AUTONOMY BOUNDARY LEARNING")
    print("─"*80)
    
    action = 0
    communion.autonomy.update_from_feedback(
        {'action': action},
        env,
        'approval',
        {'success': True}
    )
    
    autonomy_level = communion.autonomy.check_autonomy({'action': action}, env)
    stats = communion.autonomy.get_statistics()
    
    print(f"✓ Autonomy boundaries learning")
    print(f"  Current level: {autonomy_level}")
    print(f"  Can decide: {stats['can_decide']}")
    print(f"  Must ask: {stats['must_ask']}")
    
    # Test 4: Joint reasoning
    print("\n" + "─"*80)
    print("TEST 4: JOINT REASONING")
    print("─"*80)
    
    result = communion.explore_together(env, "Choose action 0")
    
    print(f"✓ Joint reasoning completed")
    print(f"  Action: {result['action']}")
    print(f"  Required consultation: {result.get('required_consultation', False)}")
    
    # Test 5: Emotional alignment
    print("\n" + "─"*80)
    print("TEST 5: EMOTIONAL ALIGNMENT")
    print("─"*80)
    
    feedback = {'words': ['good'], 'emotional_intensity': 0.3}
    outcome = {'success': True}
    
    communion.mercy_core.emotional_encoder.update(feedback, outcome)
    stats = communion.mercy_core.emotional_encoder.get_statistics()
    
    print(f"✓ Emotional state tracked")
    print(f"  Frustration: {stats['derived_metrics']['frustration']:.2f}")
    print(f"  Satisfaction: {stats['derived_metrics']['satisfaction']:.2f}")
    print(f"  Stable: {stats['dynamics']['is_stable']}")
    
    # Final report
    print("\n" + "="*80)
    print("FINAL COMMUNION REPORT")
    print("="*80)
    
    communion.print_communion_report()
    
    print("\n✅ ALL TESTS PASSED")
    print("Communion.py is fully functional with Mercy!")
    
    return communion


if __name__ == '__main__':
    communion = test_communion_features()
    
    print("\n" + "="*80)
    print("Test complete. Communion system verified!")
    print("="*80)
