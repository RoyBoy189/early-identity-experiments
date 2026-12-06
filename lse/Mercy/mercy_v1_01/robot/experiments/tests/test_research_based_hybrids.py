"""
Research-Based Hybrid Experiments

Based on cognitive science and neuroscience research:
1. Child Machine + Interleaving (curriculum + variety)
2. Hebbian + Sleep (consolidation synergy)
3. Child Machine + Expanded Contexts (scaffolding + diversity)
4. Progressive Transfer (inspired by meta-learning)

Research foundations:
- Bengio et al. (2009): Curriculum learning
- Rohrer & Taylor (2007): Interleaving benefits
- Dudai (2004): Memory consolidation
- Finn et al. (2017): MAML meta-learning
"""

import sys
import os
import numpy as np
import random
from collections import defaultdict

parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, parent_dir)

from optimized_mercy import create_optimized_mercy
from neuroscience_inspired_experiments import (
    HebbianBooster, InterleavedLearner, ChildMachineLearner,
    SleepConsolidation, simulate_outcome
)


def simulate_outcome_expanded(context, action):
    """Simulate outcome with expanded context space"""
    energy = context['energy_level']
    task = context['task']
    speed_mode = context.get('speed_mode', 'normal')
    
    energy_action_match = {'low': 0, 'medium': 1, 'high': 2}
    optimal_action = energy_action_match[energy]
    
    if action == optimal_action:
        success_prob = 0.85
    elif abs(action - optimal_action) == 1:
        success_prob = 0.60
    else:
        success_prob = 0.25
    
    task_difficulty = {'navigate': 1.0, 'fetch': 0.9, 'clean': 0.85}
    success_prob *= task_difficulty[task]
    
    if speed_mode == 'careful':
        success_prob *= 1.1
        success_prob = min(success_prob, 0.95)
    elif speed_mode == 'fast':
        success_prob *= 0.9
    
    success = np.random.random() < success_prob
    return {'success': success, 'collision': not success and action == 2}


def generate_expanded_contexts():
    """Generate 180 contexts (10 locations × 3 energies × 3 tasks × 2 speeds)"""
    return [
        {
            'location': loc,
            'energy_level': energy,
            'task': task,
            'speed_mode': speed
        }
        for loc in range(10)
        for energy in ['low', 'medium', 'high']
        for task in ['navigate', 'fetch', 'clean']
        for speed in ['careful', 'fast']
    ]


def test_hybrid(name, train_fn, test_contexts, episodes=400, expanded=False):
    """Test a hybrid approach"""
    
    print(f"\n{'='*80}")
    print(f"HYBRID: {name}")
    print(f"{'='*80}")
    
    train_results = train_fn(episodes)
    
    # Test
    test_results = []
    mercy = train_results['mercy']
    
    sim_fn = simulate_outcome_expanded if expanded else simulate_outcome
    
    for ctx in test_contexts:
        action, _ = mercy.decide(ctx, 0.0)
        outcome = sim_fn(ctx, action)
        test_results.append(outcome['success'])
    
    train_success = train_results['train_success']
    test_success = np.mean(test_results)
    
    print(f"\nResults:")
    print(f"  Training: {train_success:.1%}")
    print(f"  Test: {test_success:.1%}")
    print(f"  Gap: {(train_success - test_success):.1%}")
    
    return {
        'name': name,
        'train': train_success,
        'test': test_success,
        'gap': train_success - test_success
    }


def run_research_hybrids(n_trials=3):
    """Test research-based hybrid combinations"""
    
    print("="*80)
    print("RESEARCH-BASED HYBRID EXPERIMENTS")
    print("="*80)
    
    results = []
    
    for trial in range(n_trials):
        print(f"\n{'='*80}")
        print(f"TRIAL {trial + 1}/{n_trials}")
        print(f"{'='*80}")
        
        # ====================================================================
        # SETUP 1: Original contexts (45)
        # ====================================================================
        random.seed(42)
        contexts_45 = [
            {'location': loc, 'energy_level': energy, 'task': task}
            for loc in range(5)
            for energy in ['low', 'medium', 'high']
            for task in ['navigate', 'fetch', 'clean']
        ]
        
        random.shuffle(contexts_45)
        split_45 = int(len(contexts_45) * 0.7)
        train_45 = contexts_45[:split_45]
        test_45 = contexts_45[split_45:]
        
        print(f"\nOriginal: {len(train_45)} train, {len(test_45)} test")
        
        # ====================================================================
        # SETUP 2: Expanded contexts (180)
        # ====================================================================
        contexts_180 = generate_expanded_contexts()
        random.shuffle(contexts_180)
        split_180 = int(len(contexts_180) * 0.7)
        train_180 = contexts_180[:split_180]
        test_180 = contexts_180[split_180:]
        
        print(f"Expanded: {len(train_180)} train, {len(test_180)} test")
        
        # ====================================================================
        # BASELINE (Original contexts)
        # ====================================================================
        def baseline_train(episodes):
            mercy = create_optimized_mercy()
            for ep in range(episodes):
                ctx = random.choice(train_45)
                action, _ = mercy.decide(ctx, 0.0)
                outcome = simulate_outcome(ctx, action)
                mercy.learn(ctx, action, outcome)
            stats = mercy.get_comprehensive_stats()
            return {'mercy': mercy, 'train_success': stats['training']['success_rate']}
        
        result = test_hybrid("Baseline (45 contexts)", baseline_train, test_45, expanded=False)
        results.append(result)
        
        # ====================================================================
        # HYBRID 1: Child Machine + Interleaving
        # Research: Curriculum learning + interleaved practice
        # ====================================================================
        def child_interleaved_train(episodes):
            mercy = create_optimized_mercy()
            child = ChildMachineLearner(train_45)
            
            last_task = None
            
            for ep in range(episodes):
                # Progressive difficulty
                ctx = child.select_context_progressive(ep, episodes)
                
                # Ensure task interleaving
                if last_task and ctx['task'] == last_task:
                    # Get different task at similar difficulty
                    progress = ep / episodes
                    max_diff = progress * 1.0
                    
                    # Find contexts with different task
                    available = [c for c in train_45 if c['task'] != last_task]
                    if available:
                        # Pick one closest to current difficulty
                        ctx = random.choice(available[:5])
                
                last_task = ctx['task']
                
                action, _ = mercy.decide(ctx, 0.0)
                outcome = simulate_outcome(ctx, action)
                mercy.learn(ctx, action, outcome)
            
            stats = mercy.get_comprehensive_stats()
            return {'mercy': mercy, 'train_success': stats['training']['success_rate']}
        
        result = test_hybrid("Child + Interleaving", child_interleaved_train, test_45, expanded=False)
        results.append(result)
        
        # ====================================================================
        # HYBRID 2: Hebbian + Sleep Consolidation
        # Research: Synaptic consolidation theory
        # ====================================================================
        def hebbian_sleep_train(episodes):
            mercy = create_optimized_mercy()
            hebbian = HebbianBooster(mercy)
            sleep = SleepConsolidation(mercy)
            
            for ep in range(episodes):
                ctx = random.choice(train_45)
                action, _ = hebbian.decide_with_hebbian(ctx)
                outcome = simulate_outcome(ctx, action)
                hebbian.learn_with_hebbian(ctx, action, outcome)
                sleep.store_experience(ctx, action, outcome)
                
                # Consolidate every 50 episodes
                if (ep + 1) % 50 == 0:
                    sleep.consolidate(n_replays=20)
            
            stats = mercy.get_comprehensive_stats()
            return {'mercy': mercy, 'train_success': stats['training']['success_rate']}
        
        result = test_hybrid("Hebbian + Sleep", hebbian_sleep_train, test_45, expanded=False)
        results.append(result)
        
        # ====================================================================
        # HYBRID 3: Child Machine + Expanded Contexts
        # Research: Scaffolding + diversity
        # ====================================================================
        def child_expanded_train(episodes):
            mercy = create_optimized_mercy()
            child = ChildMachineLearner(train_180)
            
            for ep in range(episodes):
                ctx = child.select_context_progressive(ep, episodes)
                action, _ = mercy.decide(ctx, 0.0)
                outcome = simulate_outcome_expanded(ctx, action)
                mercy.learn(ctx, action, outcome)
            
            stats = mercy.get_comprehensive_stats()
            return {'mercy': mercy, 'train_success': stats['training']['success_rate']}
        
        result = test_hybrid("Child + Expanded (180)", child_expanded_train, test_180, expanded=True)
        results.append(result)
        
        # ====================================================================
        # HYBRID 4: Interleaving + Expanded Contexts
        # Research: Discrimination learning in rich environment
        # ====================================================================
        def interleave_expanded_train(episodes):
            mercy = create_optimized_mercy()
            interleaved = InterleavedLearner(train_180)
            
            for ep in range(episodes):
                ctx = interleaved.select_context_interleaved()
                action, _ = mercy.decide(ctx, 0.0)
                outcome = simulate_outcome_expanded(ctx, action)
                mercy.learn(ctx, action, outcome)
            
            stats = mercy.get_comprehensive_stats()
            return {'mercy': mercy, 'train_success': stats['training']['success_rate']}
        
        result = test_hybrid("Interleaving + Expanded (180)", interleave_expanded_train, test_180, expanded=True)
        results.append(result)
        
        # ====================================================================
        # HYBRID 5: ALL THREE - Child + Interleaving + Expanded
        # Research: Complete curriculum design
        # ====================================================================
        def triple_hybrid_train(episodes):
            mercy = create_optimized_mercy()
            child = ChildMachineLearner(train_180)
            
            last_task = None
            
            for ep in range(episodes):
                # Progressive difficulty
                ctx = child.select_context_progressive(ep, episodes)
                
                # Interleaving
                if last_task and ctx['task'] == last_task:
                    available = [c for c in train_180 if c['task'] != last_task]
                    if available:
                        ctx = random.choice(available[:10])
                
                last_task = ctx['task']
                
                action, _ = mercy.decide(ctx, 0.0)
                outcome = simulate_outcome_expanded(ctx, action)
                mercy.learn(ctx, action, outcome)
            
            stats = mercy.get_comprehensive_stats()
            return {'mercy': mercy, 'train_success': stats['training']['success_rate']}
        
        result = test_hybrid("Child + Interleave + Expanded", triple_hybrid_train, test_180, expanded=True)
        results.append(result)
        
        # ====================================================================
        # HYBRID 6: Expanded Contexts ONLY (for comparison)
        # ====================================================================
        def expanded_only_train(episodes):
            mercy = create_optimized_mercy()
            for ep in range(episodes):
                ctx = random.choice(train_180)
                action, _ = mercy.decide(ctx, 0.0)
                outcome = simulate_outcome_expanded(ctx, action)
                mercy.learn(ctx, action, outcome)
            stats = mercy.get_comprehensive_stats()
            return {'mercy': mercy, 'train_success': stats['training']['success_rate']}
        
        result = test_hybrid("Expanded Only (180)", expanded_only_train, test_180, expanded=True)
        results.append(result)
    
    # ========================================================================
    # ANALYSIS
    # ========================================================================
    print("\n" + "="*80)
    print("COMPARATIVE ANALYSIS")
    print("="*80)
    
    hybrid_names = [
        "Baseline (45 contexts)",
        "Child + Interleaving",
        "Hebbian + Sleep",
        "Child + Expanded (180)",
        "Interleaving + Expanded (180)",
        "Child + Interleave + Expanded",
        "Expanded Only (180)"
    ]
    
    print(f"\n{'Approach':<35} {'Train':<10} {'Test':<15} {'Gap':<10} {'Variance':<10}")
    print("-"*85)
    
    for name in hybrid_names:
        hybrid_results = [r for r in results if r['name'] == name]
        train_mean = np.mean([r['train'] for r in hybrid_results])
        test_mean = np.mean([r['test'] for r in hybrid_results])
        test_std = np.std([r['test'] for r in hybrid_results])
        gap_mean = np.mean([r['gap'] for r in hybrid_results])
        
        print(f"{name:<35} {train_mean:>6.1%}  {test_mean:>6.1%}±{test_std*100:>4.1f}%  "
              f"{gap_mean:>+6.1%}  {test_std*100:>6.1f}%")
    
    # Find best
    best = max(hybrid_names, key=lambda n: np.mean([r['test'] for r in results if r['name'] == n]))
    best_test = np.mean([r['test'] for r in results if r['name'] == best])
    best_var = np.std([r['test'] for r in results if r['name'] == best])
    
    print(f"\n🏆 BEST: {best}")
    print(f"   Test: {best_test:.1%} ± {best_var*100:.1f}%")
    
    # Synergy analysis
    print("\n" + "="*80)
    print("SYNERGY ANALYSIS")
    print("="*80)
    
    baseline = np.mean([r['test'] for r in results if r['name'] == 'Baseline (45 contexts)'])
    child_interleave = np.mean([r['test'] for r in results if r['name'] == 'Child + Interleaving'])
    expanded_only = np.mean([r['test'] for r in results if r['name'] == 'Expanded Only (180)'])
    triple = np.mean([r['test'] for r in results if r['name'] == 'Child + Interleave + Expanded'])
    
    print(f"\n1. Does Child + Interleaving show synergy?")
    print(f"   Combined: {child_interleave:.1%}")
    print(f"   Baseline: {baseline:.1%}")
    print(f"   Improvement: {(child_interleave - baseline)*100:+.1f} percentage points")
    
    if child_interleave > baseline * 1.1:
        print("   ✅ STRONG SYNERGY")
    elif child_interleave > baseline:
        print("   ✓ MODEST SYNERGY")
    else:
        print("   ❌ NO SYNERGY")
    
    print(f"\n2. Does adding curriculum to expanded contexts help?")
    print(f"   Expanded Only: {expanded_only:.1%}")
    print(f"   Triple Hybrid: {triple:.1%}")
    print(f"   Difference: {(triple - expanded_only)*100:+.1f} percentage points")
    
    if triple > expanded_only * 1.05:
        print("   ✅ YES - Curriculum adds value")
    elif triple > expanded_only:
        print("   ✓ SLIGHT - Minor improvement")
    else:
        print("   ❌ NO - Expanded contexts alone are sufficient")
    
    # Final recommendation
    print("\n" + "="*80)
    print("FINAL RECOMMENDATION")
    print("="*80)
    
    if best_test > 0.70 and best_var < 0.10:
        print(f"\n✅ RECOMMENDED: {best}")
        print(f"   Performance: {best_test:.1%}")
        print(f"   Variance: {best_var*100:.1f}%")
        print(f"   Improvement over baseline: {(best_test - baseline)*100:+.1f} percentage points")
    else:
        print(f"\n⚠️ BEST FOUND: {best} ({best_test:.1%})")
        print(f"   But may need further optimization")
        
        if best_var > 0.15:
            print(f"   Issue: High variance ({best_var*100:.1f}%)")
        if best_test < 0.70:
            print(f"   Issue: Below 70% target")
    
    return results


if __name__ == '__main__':
    run_research_hybrids(n_trials=3)
