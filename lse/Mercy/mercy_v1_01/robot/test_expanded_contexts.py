"""
Test with Expanded Context Space

Tests whether more contexts improve stability and performance.

Original: 45 contexts (5 locations × 3 energies × 3 tasks)
Expanded: 180 contexts (10 locations × 3 energies × 3 tasks × 2 speeds)
"""

import sys
import os
import numpy as np
import random

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from optimized_mercy import OptimizedMercy, create_optimized_mercy



def simulate_outcome_expanded(context, action):
    """Simulate outcome with expanded context space"""
    energy = context['energy_level']
    task = context['task']
    speed_mode = context.get('speed_mode', 'normal')
    
    # Energy-action matching
    energy_action_match = {'low': 0, 'medium': 1, 'high': 2}
    optimal_action = energy_action_match[energy]
    
    # Base success probability
    if action == optimal_action:
        success_prob = 0.85
    elif abs(action - optimal_action) == 1:
        success_prob = 0.60
    else:
        success_prob = 0.25
    
    # Task modifiers
    task_difficulty = {'navigate': 1.0, 'fetch': 0.9, 'clean': 0.85}
    success_prob *= task_difficulty[task]
    
    # Speed mode modifiers
    if speed_mode == 'careful':
        success_prob *= 1.1  # Bonus for being careful
        success_prob = min(success_prob, 0.95)
    elif speed_mode == 'fast':
        success_prob *= 0.9  # Penalty for rushing
    
    success = np.random.random() < success_prob
    
    return {'success': success, 'collision': not success and action == 2}


def generate_contexts(expanded=False):
    """Generate context space"""
    
    if expanded:
        # Expanded: 180 contexts
        contexts = [
            {
                'location': loc,
                'energy_level': energy,
                'task': task,
                'speed_mode': speed
            }
            for loc in range(10)  # 10 locations (was 5)
            for energy in ['low', 'medium', 'high']
            for task in ['navigate', 'fetch', 'clean']
            for speed in ['careful', 'fast']  # New dimension
        ]
        print(f"Generated {len(contexts)} contexts (EXPANDED)")
    else:
        # Original: 45 contexts
        contexts = [
            {
                'location': loc,
                'energy_level': energy,
                'task': task,
                'speed_mode': 'normal'
            }
            for loc in range(5)
            for energy in ['low', 'medium', 'high']
            for task in ['navigate', 'fetch', 'clean']
        ]
        print(f"Generated {len(contexts)} contexts (ORIGINAL)")
    
    return contexts


def test_configuration(contexts, use_stabilization, episodes=400):
    """Test a specific configuration"""
    
    # Split train/test
    random.seed(42)
    random.shuffle(contexts)
    split_idx = int(len(contexts) * 0.7)
    train_contexts = contexts[:split_idx]
    test_contexts = contexts[split_idx:]
    
    print(f"  Train: {len(train_contexts)}, Test: {len(test_contexts)}")
    
    mercy = create_optimized_mercy()
    mercy.reset_training_stats()
    
    if use_stabilization:
        stable_mercy = StabilityWrapper(mercy, train_contexts)
        
        # Training with stabilization
        for episode in range(episodes):
            context = stable_mercy.curriculum_sample_context(episode, episodes)
            action, reason, confidence = stable_mercy.decide_with_confidence_gating(context, 0.0)
            outcome = simulate_outcome_expanded(context, action)
            stable_mercy.learn_with_replay(context, action, outcome)
    else:
        # Training without stabilization
        for episode in range(episodes):
            context = random.choice(train_contexts)
            action, _ = mercy.decide(context, 0.0)
            outcome = simulate_outcome_expanded(context, action)
            mercy.learn(context, action, outcome)
    
    # Testing
    test_results = []
    for context in test_contexts:
        action, _ = mercy.decide(context, 0.0)
        outcome = simulate_outcome_expanded(context, action)
        test_results.append(outcome['success'])
    
    train_stats = mercy.get_comprehensive_stats()
    train_success = train_stats['training']['success_rate']
    test_success = np.mean(test_results)
    
    return {
        'train': train_success,
        'test': test_success,
        'gap': train_success - test_success
    }


def run_comparison(n_trials=5, episodes=400):
    """Compare original vs expanded context space"""
    
    print("="*80)
    print(f"CONTEXT SPACE COMPARISON - {n_trials} TRIALS")
    print("="*80)
    print(f"Episodes per trial: {episodes}\n")
    
    results = {
        'original_without': {'train': [], 'test': [], 'gap': []},
        'original_with': {'train': [], 'test': [], 'gap': []},
        'expanded_without': {'train': [], 'test': [], 'gap': []},
        'expanded_with': {'train': [], 'test': [], 'gap': []}
    }
    
    for trial in range(n_trials):
        print(f"\n{'='*80}")
        print(f"TRIAL {trial + 1}/{n_trials}")
        print(f"{'='*80}")
        
        # Test 1: Original contexts WITHOUT stabilization
        print("\n1. ORIGINAL (45 contexts) WITHOUT Stabilization")
        contexts_orig = generate_contexts(expanded=False)
        result = test_configuration(contexts_orig, use_stabilization=False, episodes=episodes)
        results['original_without']['train'].append(result['train'])
        results['original_without']['test'].append(result['test'])
        results['original_without']['gap'].append(result['gap'])
        print(f"   Train: {result['train']:.1%}, Test: {result['test']:.1%}, Gap: {result['gap']:.1%}")
        
        # Test 2: Original contexts WITH stabilization
        print("\n2. ORIGINAL (45 contexts) WITH Stabilization")
        contexts_orig = generate_contexts(expanded=False)
        result = test_configuration(contexts_orig, use_stabilization=True, episodes=episodes)
        results['original_with']['train'].append(result['train'])
        results['original_with']['test'].append(result['test'])
        results['original_with']['gap'].append(result['gap'])
        print(f"   Train: {result['train']:.1%}, Test: {result['test']:.1%}, Gap: {result['gap']:.1%}")
        
        # Test 3: Expanded contexts WITHOUT stabilization
        print("\n3. EXPANDED (180 contexts) WITHOUT Stabilization")
        contexts_exp = generate_contexts(expanded=True)
        result = test_configuration(contexts_exp, use_stabilization=False, episodes=episodes)
        results['expanded_without']['train'].append(result['train'])
        results['expanded_without']['test'].append(result['test'])
        results['expanded_without']['gap'].append(result['gap'])
        print(f"   Train: {result['train']:.1%}, Test: {result['test']:.1%}, Gap: {result['gap']:.1%}")
        
        # Test 4: Expanded contexts WITH stabilization
        print("\n4. EXPANDED (180 contexts) WITH Stabilization")
        contexts_exp = generate_contexts(expanded=True)
        result = test_configuration(contexts_exp, use_stabilization=True, episodes=episodes)
        results['expanded_with']['train'].append(result['train'])
        results['expanded_with']['test'].append(result['test'])
        results['expanded_with']['gap'].append(result['gap'])
        print(f"   Train: {result['train']:.1%}, Test: {result['test']:.1%}, Gap: {result['gap']:.1%}")
    
    # Compute statistics
    print("\n" + "="*80)
    print("FINAL COMPARISON")
    print("="*80)
    
    configs = [
        ('ORIGINAL (45) WITHOUT Stab', results['original_without']),
        ('ORIGINAL (45) WITH Stab', results['original_with']),
        ('EXPANDED (180) WITHOUT Stab', results['expanded_without']),
        ('EXPANDED (180) WITH Stab', results['expanded_with'])
    ]
    
    print(f"\n{'Configuration':<30} {'Train':<15} {'Test':<15} {'Gap':<15} {'Test Var':<10}")
    print("-"*90)
    
    for name, data in configs:
        train_mean = np.mean(data['train'])
        train_std = np.std(data['train'])
        test_mean = np.mean(data['test'])
        test_std = np.std(data['test'])
        gap_mean = np.mean(data['gap'])
        
        print(f"{name:<30} {train_mean:.1%}±{train_std*100:.1f}%  {test_mean:.1%}±{test_std*100:.1f}%  "
              f"{gap_mean:+.1%}±{np.std(data['gap'])*100:.1f}%  {test_std*100:.1f}%")
    
    # Analysis
    print("\n" + "="*80)
    print("ANALYSIS")
    print("="*80)
    
    # Compare original with/without stabilization
    orig_without_test = np.mean(results['original_without']['test'])
    orig_with_test = np.mean(results['original_with']['test'])
    orig_without_var = np.std(results['original_without']['test'])
    orig_with_var = np.std(results['original_with']['test'])
    
    print("\n1. ORIGINAL CONTEXTS (45):")
    print(f"   WITHOUT Stab: {orig_without_test:.1%} (var: {orig_without_var*100:.1f}%)")
    print(f"   WITH Stab:    {orig_with_test:.1%} (var: {orig_with_var*100:.1f}%)")
    print(f"   Difference:   {(orig_with_test - orig_without_test)*100:+.1f}% performance, "
          f"{(orig_with_var - orig_without_var)*100:+.1f}% variance")
    
    if orig_with_test > orig_without_test and orig_with_var < orig_without_var:
        print("   ✅ Stabilization HELPS (better performance AND lower variance)")
    elif orig_with_test > orig_without_test:
        print("   ✓ Stabilization helps performance")
    elif orig_with_var < orig_without_var:
        print("   ✓ Stabilization reduces variance")
    else:
        print("   ⚠️ Stabilization doesn't help much")
    
    # Compare expanded with/without stabilization
    exp_without_test = np.mean(results['expanded_without']['test'])
    exp_with_test = np.mean(results['expanded_with']['test'])
    exp_without_var = np.std(results['expanded_without']['test'])
    exp_with_var = np.std(results['expanded_with']['test'])
    
    print("\n2. EXPANDED CONTEXTS (180):")
    print(f"   WITHOUT Stab: {exp_without_test:.1%} (var: {exp_without_var*100:.1f}%)")
    print(f"   WITH Stab:    {exp_with_test:.1%} (var: {exp_with_var*100:.1f}%)")
    print(f"   Difference:   {(exp_with_test - exp_without_test)*100:+.1f}% performance, "
          f"{(exp_with_var - exp_without_var)*100:+.1f}% variance")
    
    if exp_with_test > exp_without_test and exp_with_var < exp_without_var:
        print("   ✅ Stabilization HELPS (better performance AND lower variance)")
    elif exp_with_test > exp_without_test:
        print("   ✓ Stabilization helps performance")
    elif exp_with_var < exp_without_var:
        print("   ✓ Stabilization reduces variance")
    else:
        print("   ⚠️ Stabilization doesn't help much")
    
    # Compare original vs expanded
    print("\n3. CONTEXT SPACE SIZE IMPACT:")
    print(f"   Original (45):  {orig_with_test:.1%} (var: {orig_with_var*100:.1f}%)")
    print(f"   Expanded (180): {exp_with_test:.1%} (var: {exp_with_var*100:.1f}%)")
    print(f"   Difference:     {(exp_with_test - orig_with_test)*100:+.1f}% performance, "
          f"{(exp_with_var - orig_with_var)*100:+.1f}% variance")
    
    if exp_with_test > orig_with_test and exp_with_var < orig_with_var:
        print("   ✅ More contexts HELP (better performance AND lower variance)")
    elif exp_with_var < orig_with_var:
        print("   ✅ More contexts reduce variance")
    elif exp_with_test > orig_with_test:
        print("   ✓ More contexts improve performance")
    else:
        print("   ⚠️ More contexts don't help much")
    
    # Final recommendation
    print("\n" + "="*80)
    print("RECOMMENDATION")
    print("="*80)
    
    best_config = max(configs, key=lambda x: np.mean(x[1]['test']))
    best_name = best_config[0]
    best_test = np.mean(best_config[1]['test'])
    best_var = np.std(best_config[1]['test'])
    
    print(f"\n🏆 BEST CONFIGURATION: {best_name}")
    print(f"   Test Performance: {best_test:.1%}")
    print(f"   Test Variance: {best_var*100:.1f}%")
    
    return results


if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description="Test expanded context space")
    parser.add_argument('--trials', type=int, default=5, help='Number of trials')
    parser.add_argument('--episodes', type=int, default=400, help='Episodes per trial')
    
    args = parser.parse_args()
    
    results = run_comparison(n_trials=args.trials, episodes=args.episodes)
