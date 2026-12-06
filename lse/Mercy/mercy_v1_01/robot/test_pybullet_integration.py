"""
Test script for PyBullet Robot Integration with Enhanced Mercy System

Tests various scenarios:
1. Basic navigation
2. Multi-task learning
3. Transfer learning across contexts
4. Energy management
5. Uncertainty decomposition
"""

import sys
import os
import numpy as np

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from robot.pybullet_robot import (
        MercyRobotIntegration, RobotConfig, PYBULLET_AVAILABLE
    )
    from patch.patch import EnhancedMercySystem, FullEnhancedMercySystem
except ImportError as e:
    print(f"ERROR: Could not import required modules: {e}")
    print("Make sure patch.py is in the patch/ directory")
    sys.exit(1)


def test_basic_navigation():
    """Test 1: Basic navigation with UCB exploration"""
    print("\n" + "=" * 80)
    print("TEST 1: BASIC NAVIGATION WITH UCB EXPLORATION")
    print("=" * 80)
    
    if not PYBULLET_AVAILABLE:
        print("SKIPPED: PyBullet not available")
        return
    
    mercy = EnhancedMercySystem()
    integration = MercyRobotIntegration(mercy, gui=False)
    
    try:
        # Run single episode
        episode = integration.run_episode(task='navigate', max_steps=100, visualize=False)
        
        print(f"\nResults:")
        print(f"  Success: {episode['success']}")
        print(f"  Steps: {episode['total_steps']}")
        print(f"  Distance: {episode['distance_traveled']:.2f}m")
        print(f"  Collisions: {episode['collisions']}")
        
        # Check exploration stats
        print(f"\nExploration Stats:")
        print(f"  Total steps: {mercy.stats['steps']}")
        print(f"  Explorations: {mercy.stats['explorations']}")
        print(f"  Gaps surfaced: {mercy.stats['gaps_surfaced']}")
        
        assert episode['total_steps'] > 0, "Episode should have steps"
        print("\n✓ Test passed!")
        
    finally:
        integration.close()


def test_multi_task_learning():
    """Test 2: Multi-task learning across navigate, fetch, clean"""
    print("\n" + "=" * 80)
    print("TEST 2: MULTI-TASK LEARNING")
    print("=" * 80)
    
    if not PYBULLET_AVAILABLE:
        print("SKIPPED: PyBullet not available")
        return
    
    # Use full system with multi-task learner
    all_contexts = [
        {'location': loc, 'energy_level': energy, 'task': task}
        for loc in range(5)
        for energy in ['low', 'medium', 'high']
        for task in ['navigate', 'fetch', 'clean']
    ]
    
    mercy = FullEnhancedMercySystem(all_contexts, ['navigate', 'fetch', 'clean'])
    integration = MercyRobotIntegration(mercy, gui=False)
    
    try:
        # Run episodes for each task
        tasks = ['navigate', 'fetch', 'clean']
        results = []
        
        for task in tasks:
            print(f"\nTesting task: {task}")
            episode = integration.run_episode(task=task, max_steps=100, visualize=False)
            results.append(episode)
            print(f"  Success: {episode['success']}, Steps: {episode['total_steps']}")
        
        # Check multi-task stats
        print(f"\nMulti-Task Stats:")
        print(f"  Multi-task updates: {mercy.stats['multi_task_updates']}")
        print(f"  Transfers: {mercy.stats['transfers']}")
        
        # Analyze shared representations
        if hasattr(mercy, 'multi_task'):
            analysis = mercy.multi_task.get_shared_representation_analysis()
            print(f"\nShared Representation Analysis:")
            for key, value in analysis.items():
                print(f"  {key}: {value}")
        
        assert len(results) == 3, "Should complete all 3 tasks"
        print("\n✓ Test passed!")
        
    finally:
        integration.close()


def test_transfer_learning():
    """Test 3: Transfer learning across similar contexts"""
    print("\n" + "=" * 80)
    print("TEST 3: TRANSFER LEARNING")
    print("=" * 80)
    
    if not PYBULLET_AVAILABLE:
        print("SKIPPED: PyBullet not available")
        return
    
    mercy = EnhancedMercySystem()
    integration = MercyRobotIntegration(mercy, gui=False)
    
    try:
        # Learn in one context
        print("\nPhase 1: Learning in navigate task...")
        for i in range(3):
            episode = integration.run_episode(task='navigate', max_steps=50, visualize=False)
            print(f"  Episode {i+1}: Success={episode['success']}")
        
        initial_transfers = mercy.stats['transfers']
        
        # Try similar context (should transfer)
        print("\nPhase 2: Testing transfer to fetch task...")
        episode = integration.run_episode(task='fetch', max_steps=50, visualize=False)
        
        final_transfers = mercy.stats['transfers']
        transfers_made = final_transfers - initial_transfers
        
        print(f"\nTransfer Stats:")
        print(f"  Transfers made: {transfers_made}")
        print(f"  Transfer weights: {mercy.transfer_metrics.feature_weights}")
        
        print("\n✓ Test passed!")
        
    finally:
        integration.close()


def test_energy_management():
    """Test 4: Energy management and action selection"""
    print("\n" + "=" * 80)
    print("TEST 4: ENERGY MANAGEMENT")
    print("=" * 80)
    
    if not PYBULLET_AVAILABLE:
        print("SKIPPED: PyBullet not available")
        return
    
    mercy = EnhancedMercySystem()
    
    # Custom config with faster energy drain
    config = RobotConfig()
    config.energy_drain_fast = 2.0  # Drain faster
    
    integration = MercyRobotIntegration(mercy, gui=False, robot_config=config)
    
    try:
        # Run episode and track energy
        episode = integration.run_episode(task='navigate', max_steps=150, visualize=False)
        
        print(f"\nEnergy Management:")
        print(f"  Energy used: {episode['energy_used']*100:.1f}%")
        print(f"  Distance traveled: {episode['distance_traveled']:.2f}m")
        print(f"  Efficiency: {episode['distance_traveled']/max(episode['energy_used'], 0.01):.2f} m/energy")
        
        # Check if system learned to conserve energy
        low_energy_contexts = [s for s in episode['steps'] 
                              if s['context']['energy_level'] == 'low']
        
        if low_energy_contexts:
            slow_actions = sum(1 for s in low_energy_contexts if s['action'] == 0)
            print(f"\nLow Energy Behavior:")
            print(f"  Low energy steps: {len(low_energy_contexts)}")
            print(f"  Slow actions taken: {slow_actions}")
            print(f"  Slow action rate: {slow_actions/len(low_energy_contexts)*100:.1f}%")
        
        print("\n✓ Test passed!")
        
    finally:
        integration.close()


def test_uncertainty_decomposition():
    """Test 5: Uncertainty decomposition in self-model"""
    print("\n" + "=" * 80)
    print("TEST 5: UNCERTAINTY DECOMPOSITION")
    print("=" * 80)
    
    if not PYBULLET_AVAILABLE:
        print("SKIPPED: PyBullet not available")
        return
    
    mercy = EnhancedMercySystem()
    integration = MercyRobotIntegration(mercy, gui=False)
    
    try:
        # Run multiple episodes to build capability beliefs
        print("\nBuilding capability beliefs...")
        for i in range(5):
            episode = integration.run_episode(task='navigate', max_steps=50, visualize=False)
            print(f"  Episode {i+1}: Success={episode['success']}")
        
        # Analyze uncertainty
        print("\nCapability Analysis:")
        
        for capability_name, belief in list(mercy.self_model.capabilities.items())[:5]:
            print(f"\n  {capability_name}:")
            print(f"    Success rate: {belief.success_rate:.3f}")
            print(f"    Sample count: {belief.sample_count}")
            print(f"    Epistemic uncertainty: {belief.epistemic_uncertainty:.3f}")
            print(f"    Aleatoric uncertainty: {belief.aleatoric_uncertainty:.3f}")
            print(f"    Total uncertainty: {belief.total_uncertainty:.3f}")
            print(f"    Confidence: {belief.confidence:.3f}")
        
        # Check calibration
        ece = mercy.self_model.compute_ece()
        print(f"\nExpected Calibration Error (ECE): {ece:.3f}")
        print("  (Lower is better, <0.1 is well-calibrated)")
        
        print("\n✓ Test passed!")
        
    finally:
        integration.close()


def test_narrative_identity():
    """Test 6: Narrative identity construction"""
    print("\n" + "=" * 80)
    print("TEST 6: NARRATIVE IDENTITY CONSTRUCTION")
    print("=" * 80)
    
    if not PYBULLET_AVAILABLE:
        print("SKIPPED: PyBullet not available")
        return
    
    mercy = EnhancedMercySystem()
    integration = MercyRobotIntegration(mercy, gui=False)
    
    try:
        # Run episodes to build narrative
        print("\nBuilding narrative through experience...")
        for i in range(3):
            episode = integration.run_episode(task='navigate', max_steps=50, visualize=False)
            print(f"  Episode {i+1}: Success={episode['success']}, Steps={episode['total_steps']}")
        
        # Get narrative report
        print("\n" + "-" * 80)
        print("NARRATIVE IDENTITY REPORT:")
        print("-" * 80)
        narrative = mercy.identity.get_self_report()
        print(narrative)
        
        print("\n✓ Test passed!")
        
    finally:
        integration.close()


def run_all_tests():
    """Run all tests"""
    print("\n" + "=" * 80)
    print("PYBULLET ROBOT INTEGRATION - COMPREHENSIVE TEST SUITE")
    print("=" * 80)
    
    if not PYBULLET_AVAILABLE:
        print("\nERROR: PyBullet not installed")
        print("Install with: pip install pybullet")
        return
    
    tests = [
        ("Basic Navigation", test_basic_navigation),
        ("Multi-Task Learning", test_multi_task_learning),
        ("Transfer Learning", test_transfer_learning),
        ("Energy Management", test_energy_management),
        ("Uncertainty Decomposition", test_uncertainty_decomposition),
        ("Narrative Identity", test_narrative_identity)
    ]
    
    passed = 0
    failed = 0
    
    for test_name, test_func in tests:
        try:
            test_func()
            passed += 1
        except Exception as e:
            print(f"\n✗ Test failed: {e}")
            import traceback
            traceback.print_exc()
            failed += 1
    
    print("\n" + "=" * 80)
    print("TEST SUMMARY")
    print("=" * 80)
    print(f"Passed: {passed}/{len(tests)}")
    print(f"Failed: {failed}/{len(tests)}")
    
    if failed == 0:
        print("\n✓ All tests passed!")
    else:
        print(f"\n✗ {failed} test(s) failed")


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Test PyBullet Robot Integration")
    parser.add_argument('--test', type=str, choices=[
        'all', 'navigation', 'multitask', 'transfer', 'energy', 'uncertainty', 'narrative'
    ], default='all', help='Which test to run')
    
    args = parser.parse_args()
    
    if args.test == 'all':
        run_all_tests()
    elif args.test == 'navigation':
        test_basic_navigation()
    elif args.test == 'multitask':
        test_multi_task_learning()
    elif args.test == 'transfer':
        test_transfer_learning()
    elif args.test == 'energy':
        test_energy_management()
    elif args.test == 'uncertainty':
        test_uncertainty_decomposition()
    elif args.test == 'narrative':
        test_narrative_identity()
