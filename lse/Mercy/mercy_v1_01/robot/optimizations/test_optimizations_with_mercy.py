"""
Test Optimization Modules with Real Mercy v2.0 System

Compares performance:
1. Baseline Mercy (no optimizations)
2. Mercy + Transfer Optimizer
3. Mercy + Reward Shaping
4. Mercy + Both Optimizations

Run with: python test_optimizations_with_mercy.py
"""

import sys
import os
import numpy as np
import random
from typing import Dict, List

# Add parent directories to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

try:
    from patch.patch import EnhancedMercySystem
    from transferlearningoptimizer import TransferOptimizer
    from rewardshaping import OutcomeEnricher
    print("✅ All modules imported successfully")
except ImportError as e:
    print(f"❌ Import error: {e}")
    print("\nMake sure:")
    print("  1. patch.py is in mercy_v1_01/patch/")
    print("  2. You're running from the optimizations directory")
    sys.exit(1)


# ============================================================================
# SIMULATION FUNCTIONS
# ============================================================================

def simulate_outcome(context: Dict, action: int) -> Dict:
    """
    Simulate realistic outcome based on context and action
    
    Args:
        context: Context dictionary with 'location', 'energy_level', 'task'
        action: Action taken (0=slow, 1=medium, 2=fast)
    
    Returns:
        Outcome dictionary with 'success' and optional 'collision'
    """
    
    energy = context['energy_level']
    task = context['task']
    
    # Success probability based on energy-action matching
    if energy == 'low' and action == 0:  # Slow in low energy
        success_prob = 0.8
    elif energy == 'low' and action == 2:  # Fast in low energy
        success_prob = 0.2  # Risky!
    elif energy == 'high' and action == 2:  # Fast in high energy
        success_prob = 0.9
    elif energy == 'high' and action == 0:  # Slow in high energy
        success_prob = 0.6  # Wasteful but safe
    else:  # Medium cases
        success_prob = 0.7
    
    # Task modifiers
    if task == 'navigate':
        success_prob *= 1.0
    elif task == 'fetch':
        success_prob *= 0.9  # Slightly harder
    elif task == 'clean':
        success_prob *= 0.85  # Hardest
    
    success = np.random.random() < success_prob
    
    return {
        'success': success,
        'collision': not success and action == 2  # Fast failures are collisions
    }


# ============================================================================
# TEST SCENARIOS
# ============================================================================

def test_baseline(episodes: int = 100) -> Dict:
    """
    Test 1: Baseline Mercy (no optimizations)
    
    Args:
        episodes: Number of training episodes
    
    Returns:
        Dictionary with test results
    """
    
    print("\n" + "="*80)
    print("TEST 1: BASELINE MERCY (No Optimizations)")
    print("="*80)
    
    # Initialize Mercy
    mercy = EnhancedMercySystem()
    
    # Generate contexts
    all_contexts = [
        {'location': loc, 'energy_level': energy, 'task': task}
        for loc in range(5)
        for energy in ['low', 'medium', 'high']
        for task in ['navigate', 'fetch', 'clean']
    ]
    
    # Train on subset
    random.shuffle(all_contexts)
    train_contexts = all_contexts[:20]  # 44% of contexts
    
    print(f"\nTraining on {len(train_contexts)} contexts for {episodes} episodes...")
    
    results = {
        'successes': [],
        'rewards': [],
        'contexts_seen': set()
    }
    
    for episode in range(episodes):
        context = random.choice(train_contexts)
        action, _ = mercy.decide(context, frustration=0.0)
        outcome = simulate_outcome(context, action)
        
        # Standard learning
        mercy.learn(context, action, outcome, learning_type='experience')
        
        results['successes'].append(outcome['success'])
        results['rewards'].append(1.0 if outcome['success'] else -0.5)
        results['contexts_seen'].add(f"{context['location']}_{context['energy_level']}_{context['task']}")
        
        if (episode + 1) % 20 == 0:
            recent_success = np.mean(results['successes'][-20:])
            print(f"  Episode {episode+1}: Success rate = {recent_success:.1%}")
    
    # Calculate coverage
    total_contexts = 45
    covered = len(results['contexts_seen'])
    
    # Count contexts in memory
    memory_contexts = set()
    for ep in mercy.memory.episodes:
        ctx = ep['context']
        memory_contexts.add(f"{ctx['location']}_{ctx['energy_level']}_{ctx['task']}")
    
    print(f"\n📊 Results:")
    print(f"  Success Rate: {np.mean(results['successes']):.1%}")
    print(f"  Average Reward: {np.mean(results['rewards']):+.2f}")
    print(f"  Contexts Experienced: {covered}/{total_contexts} ({covered/total_contexts:.1%})")
    print(f"  Contexts in Memory: {len(memory_contexts)}/{total_contexts} ({len(memory_contexts)/total_contexts:.1%})")
    
    return {
        'name': 'Baseline',
        'success_rate': np.mean(results['successes']),
        'avg_reward': np.mean(results['rewards']),
        'contexts_experienced': covered,
        'contexts_in_memory': len(memory_contexts),
        'coverage': len(memory_contexts) / total_contexts
    }


def test_with_transfer(episodes: int = 100) -> Dict:
    """
    Test 2: Mercy + Transfer Optimizer
    
    Args:
        episodes: Number of training episodes
    
    Returns:
        Dictionary with test results
    """
    
    print("\n" + "="*80)
    print("TEST 2: MERCY + TRANSFER OPTIMIZER")
    print("="*80)
    
    # Initialize Mercy and optimizer
    mercy = EnhancedMercySystem()
    transfer_opt = TransferOptimizer(mercy)
    
    # Generate contexts
    all_contexts = [
        {'location': loc, 'energy_level': energy, 'task': task}
        for loc in range(5)
        for energy in ['low', 'medium', 'high']
        for task in ['navigate', 'fetch', 'clean']
    ]
    
    # Train on same subset as baseline
    random.shuffle(all_contexts)
    train_contexts = all_contexts[:20]
    
    print(f"\nTraining on {len(train_contexts)} contexts for {episodes} episodes...")
    
    results = {
        'successes': [],
        'rewards': [],
        'contexts_seen': set()
    }
    
    for episode in range(episodes):
        context = random.choice(train_contexts)
        action, _ = mercy.decide(context, frustration=0.0)
        outcome = simulate_outcome(context, action)
        
        # Learning with transfer
        transfer_opt.optimized_learn(context, action, outcome)
        
        results['successes'].append(outcome['success'])
        results['rewards'].append(1.0 if outcome['success'] else -0.5)
        results['contexts_seen'].add(f"{context['location']}_{context['energy_level']}_{context['task']}")
        
        if (episode + 1) % 20 == 0:
            recent_success = np.mean(results['successes'][-20:])
            transfer_stats = transfer_opt.get_transfer_stats()
            print(f"  Episode {episode+1}: Success = {recent_success:.1%}, "
                  f"Transfers = {transfer_stats['total_transfers']}")
    
    # Get statistics
    transfer_stats = transfer_opt.get_transfer_stats()
    coverage = transfer_opt.get_coverage_analysis()
    
    print(f"\n📊 Results:")
    print(f"  Success Rate: {np.mean(results['successes']):.1%}")
    print(f"  Average Reward: {np.mean(results['rewards']):+.2f}")
    print(f"  Contexts Experienced: {len(results['contexts_seen'])}/45")
    print(f"  Contexts in Memory: {coverage['covered_contexts']}/45 ({coverage['coverage_fraction']:.1%})")
    print(f"  Total Transfers: {transfer_stats['total_transfers']}")
    print(f"  Transfers per Success: {transfer_stats['transfers_per_success']:.1f}")
    
    return {
        'name': 'Transfer Optimizer',
        'success_rate': np.mean(results['successes']),
        'avg_reward': np.mean(results['rewards']),
        'contexts_experienced': len(results['contexts_seen']),
        'contexts_in_memory': coverage['covered_contexts'],
        'coverage': coverage['coverage_fraction'],
        'total_transfers': transfer_stats['total_transfers']
    }


def test_with_reward_shaping(episodes: int = 100) -> Dict:
    """
    Test 3: Mercy + Reward Shaping
    
    Args:
        episodes: Number of training episodes
    
    Returns:
        Dictionary with test results
    """
    
    print("\n" + "="*80)
    print("TEST 3: MERCY + REWARD SHAPING")
    print("="*80)
    
    # Initialize Mercy and enricher
    mercy = EnhancedMercySystem()
    enricher = OutcomeEnricher()
    
    # Generate contexts
    all_contexts = [
        {'location': loc, 'energy_level': energy, 'task': task}
        for loc in range(5)
        for energy in ['low', 'medium', 'high']
        for task in ['navigate', 'fetch', 'clean']
    ]
    
    # Train on same subset
    random.shuffle(all_contexts)
    train_contexts = all_contexts[:20]
    
    print(f"\nTraining on {len(train_contexts)} contexts for {episodes} episodes...")
    
    results = {
        'successes': [],
        'shaped_rewards': [],
        'contexts_seen': set()
    }
    
    for episode in range(episodes):
        context = random.choice(train_contexts)
        action, _ = mercy.decide(context, frustration=0.0)
        base_outcome = simulate_outcome(context, action)
        
        # Enrich outcome
        enriched_outcome = enricher.enrich_outcome(context, action, base_outcome)
        
        # Compute shaped reward
        shaped_reward = enricher.compute_shaped_reward(context, action, enriched_outcome)
        
        # Learn with enriched outcome
        mercy.learn(context, action, enriched_outcome, learning_type='experience')
        
        results['successes'].append(enriched_outcome['success'])
        results['shaped_rewards'].append(shaped_reward)
        results['contexts_seen'].add(f"{context['location']}_{context['energy_level']}_{context['task']}")
        
        if (episode + 1) % 20 == 0:
            recent_success = np.mean(results['successes'][-20:])
            recent_reward = np.mean(results['shaped_rewards'][-20:])
            print(f"  Episode {episode+1}: Success = {recent_success:.1%}, "
                  f"Shaped Reward = {recent_reward:+.2f}")
    
    # Get statistics
    enrich_stats = enricher.get_statistics()
    
    # Count memory contexts
    memory_contexts = set()
    for ep in mercy.memory.episodes:
        ctx = ep['context']
        memory_contexts.add(f"{ctx['location']}_{ctx['energy_level']}_{ctx['task']}")
    
    print(f"\n📊 Results:")
    print(f"  Success Rate: {np.mean(results['successes']):.1%}")
    print(f"  Average Shaped Reward: {np.mean(results['shaped_rewards']):+.2f}")
    print(f"  Contexts Experienced: {len(results['contexts_seen'])}/45")
    print(f"  Contexts in Memory: {len(memory_contexts)}/45 ({len(memory_contexts)/45:.1%})")
    print(f"  Energy Efficient Actions: {enrich_stats['energy_efficient_rate']:.1%}")
    print(f"  Safe Actions: {enrich_stats['safe_action_rate']:.1%}")
    
    return {
        'name': 'Reward Shaping',
        'success_rate': np.mean(results['successes']),
        'avg_reward': np.mean(results['shaped_rewards']),
        'contexts_experienced': len(results['contexts_seen']),
        'contexts_in_memory': len(memory_contexts),
        'coverage': len(memory_contexts) / 45,
        'energy_efficient_rate': enrich_stats['energy_efficient_rate'],
        'safe_action_rate': enrich_stats['safe_action_rate']
    }


def test_with_both(episodes: int = 100) -> Dict:
    """
    Test 4: Mercy + Both Optimizations
    
    Args:
        episodes: Number of training episodes
    
    Returns:
        Dictionary with test results
    """
    
    print("\n" + "="*80)
    print("TEST 4: MERCY + BOTH OPTIMIZATIONS")
    print("="*80)
    
    # Initialize Mercy and both optimizers
    mercy = EnhancedMercySystem()
    transfer_opt = TransferOptimizer(mercy)
    enricher = OutcomeEnricher()
    
    # Generate contexts
    all_contexts = [
        {'location': loc, 'energy_level': energy, 'task': task}
        for loc in range(5)
        for energy in ['low', 'medium', 'high']
        for task in ['navigate', 'fetch', 'clean']
    ]
    
    # Train on same subset
    random.shuffle(all_contexts)
    train_contexts = all_contexts[:20]
    
    print(f"\nTraining on {len(train_contexts)} contexts for {episodes} episodes...")
    
    results = {
        'successes': [],
        'shaped_rewards': [],
        'contexts_seen': set()
    }
    
    for episode in range(episodes):
        context = random.choice(train_contexts)
        action, _ = mercy.decide(context, frustration=0.0)
        base_outcome = simulate_outcome(context, action)
        
        # Enrich outcome
        enriched_outcome = enricher.enrich_outcome(context, action, base_outcome)
        
        # Compute shaped reward
        shaped_reward = enricher.compute_shaped_reward(context, action, enriched_outcome)
        
        # Learn with transfer and enriched outcome
        transfer_opt.optimized_learn(context, action, enriched_outcome)
        
        results['successes'].append(enriched_outcome['success'])
        results['shaped_rewards'].append(shaped_reward)
        results['contexts_seen'].add(f"{context['location']}_{context['energy_level']}_{context['task']}")
        
        if (episode + 1) % 20 == 0:
            recent_success = np.mean(results['successes'][-20:])
            recent_reward = np.mean(results['shaped_rewards'][-20:])
            transfer_stats = transfer_opt.get_transfer_stats()
            print(f"  Episode {episode+1}: Success = {recent_success:.1%}, "
                  f"Reward = {recent_reward:+.2f}, Transfers = {transfer_stats['total_transfers']}")
    
    # Get statistics
    transfer_stats = transfer_opt.get_transfer_stats()
    coverage = transfer_opt.get_coverage_analysis()
    enrich_stats = enricher.get_statistics()
    
    print(f"\n📊 Results:")
    print(f"  Success Rate: {np.mean(results['successes']):.1%}")
    print(f"  Average Shaped Reward: {np.mean(results['shaped_rewards']):+.2f}")
    print(f"  Contexts Experienced: {len(results['contexts_seen'])}/45")
    print(f"  Contexts in Memory: {coverage['covered_contexts']}/45 ({coverage['coverage_fraction']:.1%})")
    print(f"  Total Transfers: {transfer_stats['total_transfers']}")
    print(f"  Energy Efficient: {enrich_stats['energy_efficient_rate']:.1%}")
    print(f"  Safe Actions: {enrich_stats['safe_action_rate']:.1%}")
    
    return {
        'name': 'Both Optimizations',
        'success_rate': np.mean(results['successes']),
        'avg_reward': np.mean(results['shaped_rewards']),
        'contexts_experienced': len(results['contexts_seen']),
        'contexts_in_memory': coverage['covered_contexts'],
        'coverage': coverage['coverage_fraction'],
        'total_transfers': transfer_stats['total_transfers'],
        'energy_efficient_rate': enrich_stats['energy_efficient_rate'],
        'safe_action_rate': enrich_stats['safe_action_rate']
    }


# ============================================================================
# MAIN COMPARISON
# ============================================================================

def main():
    print("="*80)
    print("OPTIMIZATION PERFORMANCE TEST")
    print("Testing with Real Mercy v2.0 System")
    print("="*80)
    
    print("\nThis test compares 4 configurations:")
    print("  1. Baseline Mercy (no optimizations)")
    print("  2. Mercy + Transfer Optimizer")
    print("  3. Mercy + Reward Shaping")
    print("  4. Mercy + Both Optimizations")
    
    print("\nEach test:")
    print("  • Trains on 20/45 contexts (44.4%)")
    print("  • Runs 100 episodes")
    print("  • Uses same simulation")
    
    input("\nPress Enter to start tests...")
    
    # Run all tests
    results = []
    
    results.append(test_baseline(episodes=100))
    results.append(test_with_transfer(episodes=100))
    results.append(test_with_reward_shaping(episodes=100))
    results.append(test_with_both(episodes=100))
    
    # Comparison report
    print("\n" + "="*80)
    print("COMPARATIVE ANALYSIS")
    print("="*80)
    
    print("\n📊 Performance Comparison:")
    print("-"*80)
    print(f"{'Configuration':<25} | {'Success':<10} | {'Reward':<10} | {'Coverage':<10}")
    print("-"*80)
    
    for r in results:
        print(f"{r['name']:<25} | {r['success_rate']*100:>8.1f}% | "
              f"{r['avg_reward']:>+8.2f}  | {r['coverage']*100:>8.1f}%")
    
    print("\n📈 Coverage Analysis:")
    print("-"*80)
    print(f"{'Configuration':<25} | {'Experienced':<15} | {'In Memory':<15}")
    print("-"*80)
    
    for r in results:
        print(f"{r['name']:<25} | {r['contexts_experienced']:>6}/45 ({r['contexts_experienced']/45*100:>5.1f}%) | "
              f"{r['contexts_in_memory']:>6}/45 ({r['coverage']*100:>5.1f}%)")
    
    # Calculate improvements
    baseline = results[0]
    
    print("\n📊 Improvement Over Baseline:")
    print("-"*80)
    
    for r in results[1:]:
        success_improvement = (r['success_rate'] - baseline['success_rate']) * 100
        coverage_improvement = (r['coverage'] - baseline['coverage']) * 100
        
        print(f"\n{r['name']}:")
        print(f"  Success Rate: {success_improvement:+.1f} percentage points")
        print(f"  Coverage: {coverage_improvement:+.1f} percentage points")
        
        if 'total_transfers' in r:
            print(f"  Total Transfers: {r['total_transfers']}")
        
        if 'energy_efficient_rate' in r:
            print(f"  Energy Efficient: {r['energy_efficient_rate']:.1%}")
            print(f"  Safe Actions: {r['safe_action_rate']:.1%}")
    
    # Best configuration
    print("\n" + "="*80)
    print("RECOMMENDATIONS")
    print("="*80)
    
    best_success = max(results, key=lambda x: x['success_rate'])
    best_coverage = max(results, key=lambda x: x['coverage'])
    
    print(f"\n🏆 Best Success Rate: {best_success['name']} ({best_success['success_rate']:.1%})")
    print(f"🏆 Best Coverage: {best_coverage['name']} ({best_coverage['coverage']:.1%})")
    
    # Overall recommendation
    both_opt = results[3]
    
    print("\n💡 Overall Assessment:")
    
    if both_opt['coverage'] > baseline['coverage'] * 1.5:
        print("  ✅ EXCELLENT: Both optimizations provide significant improvement")
        print(f"     Coverage improved by {(both_opt['coverage'] - baseline['coverage'])*100:.1f} percentage points")
    elif both_opt['coverage'] > baseline['coverage'] * 1.2:
        print("  ✓ GOOD: Both optimizations provide moderate improvement")
    else:
        print("  ⚠️  MODEST: Improvements are present but modest")
    
    print("\n📝 Recommendations:")
    
    if both_opt['coverage'] > 0.7:
        print("  • Use both optimizations for maximum coverage")
    
    if 'total_transfers' in results[1] and results[1]['total_transfers'] > 100:
        print("  • Transfer optimizer is working effectively")
    
    if 'energy_efficient_rate' in results[2] and results[2]['energy_efficient_rate'] > 0.5:
        print("  • Reward shaping is improving action quality")
    
    print("\n" + "="*80)
    print("TEST COMPLETE")
    print("="*80)


if __name__ == '__main__':
    main()
