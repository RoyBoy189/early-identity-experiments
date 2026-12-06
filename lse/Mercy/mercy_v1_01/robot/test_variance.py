"""
Variance Test for Mercy v2.0

Runs multiple trials to measure performance variance and stability.

Target: <5% standard deviation across runs
"""

import sys
import os
import numpy as np

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from test2 import OptimizedMercyValidator

def run_variance_test(n_trials: int = 5, episodes: int = 500):
    """
    Run multiple trials to measure variance
    
    Args:
        n_trials: Number of trials to run
        episodes: Episodes per trial
    """
    
    print("="*80)
    print(f"VARIANCE TEST - {n_trials} TRIALS")
    print("="*80)
    print(f"Episodes per trial: {episodes}")
    print(f"Target: <5% standard deviation\n")
    
    results = {
        'train_success': [],
        'test_success': [],
        'gap': []
    }
    
    for trial in range(n_trials):
        print(f"\n{'='*80}")
        print(f"TRIAL {trial + 1}/{n_trials}")
        print(f"{'='*80}")
        
        # Create fresh validator
        validator = OptimizedMercyValidator(train_ratio=0.7)
        
        # Run validation
        result = validator.validate_full_system(episodes=episodes)
        
        # Store results
        results['train_success'].append(result['train_success'])
        results['test_success'].append(result['test_success'])
        results['gap'].append(result['generalization_gap'])
        
        print(f"\nTrial {trial + 1} Results:")
        print(f"  Train: {result['train_success']:.1%}")
        print(f"  Test: {result['test_success']:.1%}")
        print(f"  Gap: {result['generalization_gap']:.1%}")
    
    # Compute statistics
    print("\n" + "="*80)
    print("VARIANCE ANALYSIS")
    print("="*80)
    
    train_mean = np.mean(results['train_success'])
    train_std = np.std(results['train_success'])
    train_min = np.min(results['train_success'])
    train_max = np.max(results['train_success'])
    
    test_mean = np.mean(results['test_success'])
    test_std = np.std(results['test_success'])
    test_min = np.min(results['test_success'])
    test_max = np.max(results['test_success'])
    
    gap_mean = np.mean(results['gap'])
    gap_std = np.std(results['gap'])
    
    print(f"\nTraining Success:")
    print(f"  Mean: {train_mean:.1%}")
    print(f"  Std Dev: {train_std:.3f} ({train_std*100:.1f} percentage points)")
    print(f"  Range: {train_min:.1%} - {train_max:.1%}")
    print(f"  Variance: {train_std*100:.1f}%")
    
    print(f"\nTest Success:")
    print(f"  Mean: {test_mean:.1%}")
    print(f"  Std Dev: {test_std:.3f} ({test_std*100:.1f} percentage points)")
    print(f"  Range: {test_min:.1%} - {test_max:.1%}")
    print(f"  Variance: {test_std*100:.1f}%")
    
    print(f"\nGeneralization Gap:")
    print(f"  Mean: {gap_mean:.1%}")
    print(f"  Std Dev: {gap_std:.3f}")
    
    # Verdict
    print("\n" + "="*80)
    print("VERDICT")
    print("="*80)
    
    if test_std < 0.05:
        print(f"✅ EXCELLENT: Variance {test_std*100:.1f}% < 5% target")
    elif test_std < 0.10:
        print(f"✓ GOOD: Variance {test_std*100:.1f}% < 10%")
    elif test_std < 0.15:
        print(f"⚠️ MODERATE: Variance {test_std*100:.1f}% < 15%")
    else:
        print(f"❌ HIGH: Variance {test_std*100:.1f}% > 15%")
    
    # Performance assessment
    if test_mean >= 0.75:
        print(f"✅ PERFORMANCE: Mean {test_mean:.1%} >= 75% target")
    else:
        print(f"⚠️ PERFORMANCE: Mean {test_mean:.1%} < 75% target (need {(0.75-test_mean)*100:.1f}% more)")
    
    # Overall
    if test_std < 0.05 and test_mean >= 0.75:
        print("\n🎉 SUCCESS: Both variance and performance targets met!")
    elif test_std < 0.10 and test_mean >= 0.70:
        print("\n✓ GOOD: Close to targets, minor tuning needed")
    else:
        print("\n⚠️ NEEDS IMPROVEMENT: Increase episodes or tune parameters")
    
    return results


if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description="Test performance variance")
    parser.add_argument('--trials', type=int, default=5, help='Number of trials')
    parser.add_argument('--episodes', type=int, default=500, help='Episodes per trial')
    
    args = parser.parse_args()
    
    results = run_variance_test(n_trials=args.trials, episodes=args.episodes)
