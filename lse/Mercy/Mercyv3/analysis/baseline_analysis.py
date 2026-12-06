"""
Baseline Analysis Script - Phase 2

Analyzes 3 baseline runs to compute statistics and generate plots.

Usage:
    python analysis/baseline_analysis.py

Expected files:
    - results/baseline_run1.csv
    - results/baseline_run2.csv
    - results/baseline_run3.csv
"""

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import os
from scipy import stats


def load_baseline_runs(filenames):
    """Load multiple baseline CSV files."""
    runs = []
    for fname in filenames:
        if os.path.exists(fname):
            df = pd.read_csv(fname)
            runs.append(df)
            print(f"[OK] Loaded {fname}: {len(df)} episodes")
        else:
            print(f"[WARNING] File not found: {fname}")
    return runs


def compute_improvement(df, early_eps=5, late_eps=5):
    """Compute performance improvement from early to late episodes."""
    early_distances = df.head(early_eps)['distance_to_goal'].values
    late_distances = df.tail(late_eps)['distance_to_goal'].values
    
    early_mean = np.mean(early_distances)
    late_mean = np.mean(late_distances)
    
    if early_mean > 0:
        improvement = (early_mean - late_mean) / early_mean
    else:
        improvement = 0.0
    
    return {
        'early_mean': early_mean,
        'late_mean': late_mean,
        'improvement': improvement,
        'early_distances': early_distances,
        'late_distances': late_distances
    }


def analyze_baselines(runs):
    """Compute statistics across baseline runs."""
    
    print("\n" + "="*70)
    print("BASELINE ANALYSIS - STATISTICAL SUMMARY")
    print("="*70)
    
    # Compute improvement for each run
    improvements = []
    for i, df in enumerate(runs, 1):
        result = compute_improvement(df)
        improvements.append(result['improvement'])
        print(f"\nRun {i}:")
        print(f"  Early episodes (1-5): {result['early_mean']:.2f}m avg")
        print(f"  Late episodes (last 5): {result['late_mean']:.2f}m avg")
        print(f"  Improvement: {result['improvement']:.1%}")
    
    # Overall statistics
    mean_improvement = np.mean(improvements)
    std_improvement = np.std(improvements)
    sem_improvement = stats.sem(improvements)
    
    print("\n" + "-"*70)
    print("ACROSS ALL RUNS:")
    print("-"*70)
    print(f"Mean improvement: {mean_improvement:.1%}")
    print(f"Std deviation: {std_improvement:.1%}")
    print(f"Std error: {sem_improvement:.1%}")
    print(f"95% CI: [{mean_improvement - 1.96*sem_improvement:.1%}, "
          f"{mean_improvement + 1.96*sem_improvement:.1%}]")
    
    # Statistical test (one-sample t-test vs 0)
    t_stat, p_value = stats.ttest_1samp(improvements, 0)
    print(f"\nOne-sample t-test (H0: improvement = 0):")
    print(f"  t-statistic: {t_stat:.3f}")
    print(f"  p-value: {p_value:.4f}")
    
    if p_value < 0.05:
        print(f"  [OK] Statistically significant (p < 0.05)")
    else:
        print(f"  [WARNING] Not significant (p >= 0.05)")
    
    # Success rate
    success_rates = [df['success'].mean() for df in runs]
    print(f"\nSuccess rates: {[f'{sr:.1%}' for sr in success_rates]}")
    print(f"Mean success rate: {np.mean(success_rates):.1%}")
    
    # LAP convergence
    lap_reductions = []
    for df in runs:
        if 'lap_value' in df.columns:
            laps = df['lap_value'].values
            if len(laps) > 10:
                early_lap = np.mean(laps[:10])
                late_lap = np.mean(laps[-10:])
                if early_lap > 0:
                    reduction = (early_lap - late_lap) / early_lap
                    lap_reductions.append(reduction)
    
    if lap_reductions:
        print(f"\nLAP reductions: {[f'{lr:.1%}' for lr in lap_reductions]}")
        print(f"Mean LAP reduction: {np.mean(lap_reductions):.1%}")
    
    return {
        'improvements': improvements,
        'mean_improvement': mean_improvement,
        'std_improvement': std_improvement,
        'sem_improvement': sem_improvement,
        'p_value': p_value,
        'success_rates': success_rates,
        'lap_reductions': lap_reductions if lap_reductions else None
    }


def plot_learning_curves(runs, output_file='results/baseline_learning_curves.png'):
    """Plot learning curves for all runs."""
    
    fig, axes = plt.subplots(2, 2, figsize=(12, 10))
    
    # Plot 1: Distance to goal over time
    ax = axes[0, 0]
    for i, df in enumerate(runs, 1):
        episodes = df['episode'].values
        distances = df['distance_to_goal'].values
        
        # Smooth with rolling average
        window = 10
        smoothed = pd.Series(distances).rolling(window, min_periods=1).mean()
        
        ax.plot(episodes, distances, alpha=0.3, linewidth=0.5)
        ax.plot(episodes, smoothed, label=f'Run {i}', linewidth=2)
    
    ax.set_xlabel('Episode')
    ax.set_ylabel('Distance to Goal (m)')
    ax.set_title('Learning Curves: Distance to Goal')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    # Plot 2: Success rate over time
    ax = axes[0, 1]
    for i, df in enumerate(runs, 1):
        episodes = df['episode'].values
        success = df['success'].values
        
        # Cumulative success rate
        cumulative_success = np.cumsum(success) / np.arange(1, len(success) + 1)
        
        ax.plot(episodes, cumulative_success * 100, label=f'Run {i}', linewidth=2)
    
    ax.set_xlabel('Episode')
    ax.set_ylabel('Success Rate (%)')
    ax.set_title('Cumulative Success Rate')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    # Plot 3: LAP trajectory
    ax = axes[1, 0]
    for i, df in enumerate(runs, 1):
        if 'lap_value' in df.columns:
            episodes = df['episode'].values
            laps = df['lap_value'].values
            
            ax.plot(episodes, laps, label=f'Run {i}', linewidth=2, alpha=0.7)
    
    ax.set_xlabel('Episode')
    ax.set_ylabel('LAP Value')
    ax.set_title('LAP Convergence Over Time')
    ax.legend()
    ax.grid(True, alpha=0.3)
    ax.set_yscale('log')
    
    # Plot 4: Reward distribution
    ax = axes[1, 1]
    for i, df in enumerate(runs, 1):
        if 'reward_total' in df.columns:
            rewards = df['reward_total'].values
            ax.hist(rewards, bins=30, alpha=0.5, label=f'Run {i}')
    
    ax.set_xlabel('Episode Reward')
    ax.set_ylabel('Frequency')
    ax.set_title('Reward Distribution')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(output_file, dpi=150)
    print(f"\n[OK] Learning curves saved to {output_file}")
    plt.close()


def generate_report(stats, output_file='results/BASELINE_REPORT.md'):
    """Generate markdown report."""
    
    report = f"""# Baseline Validation Report

## Methodology

**Configuration:**
- System: Mercy V3.1 "Kairos"
- Reward: Intrinsic only (no human feedback)
- Episodes per run: 100
- Number of runs: {len(stats['improvements'])}
- Robot: Husky URDF in PyBullet
- Task: Goal-reaching navigation

**Metrics:**
- Primary: Performance improvement (early vs late episodes)
- Secondary: Success rate, LAP convergence, reward accumulation

---

## Results

### Performance Improvement

| Run | Early Distance | Late Distance | Improvement |
|-----|----------------|---------------|-------------|
"""
    
    # Add individual runs
    for i, imp in enumerate(stats['improvements'], 1):
        report += f"| {i} | - | - | {imp:.1%} |\n"
    
    report += f"""
**Aggregate Statistics:**
- Mean improvement: **{stats['mean_improvement']:.1%}**
- Standard deviation: {stats['std_improvement']:.1%}
- 95% Confidence interval: [{stats['mean_improvement'] - 1.96*stats['sem_improvement']:.1%}, {stats['mean_improvement'] + 1.96*stats['sem_improvement']:.1%}]

### Statistical Significance

**One-sample t-test** (H₀: improvement = 0):
- p-value: **{stats['p_value']:.4f}**
- Result: {'✅ Statistically significant (p < 0.05)' if stats['p_value'] < 0.05 else '❌ Not significant'}

### Success Rate

| Run | Success Rate |
|-----|--------------|
"""
    
    for i, sr in enumerate(stats['success_rates'], 1):
        report += f"| {i} | {sr:.1%} |\n"
    
    report += f"""
**Mean success rate:** {np.mean(stats['success_rates']):.1%}

### LAP Convergence

"""
    
    if stats['lap_reductions']:
        report += "| Run | LAP Reduction |\n|-----|---------------|\n"
        for i, lr in enumerate(stats['lap_reductions'], 1):
            report += f"| {i} | {lr:.1%} |\n"
        report += f"\n**Mean LAP reduction:** {np.mean(stats['lap_reductions']):.1%}\n"
    else:
        report += "LAP data not available in CSV files.\n"
    
    report += """
---

## Interpretation

"""
    
    if stats['mean_improvement'] > 0.30:
        report += "✅ **BASELINE VALIDATED:** Performance improvement exceeds 30% target.\n\n"
        report += "The intrinsic reward system successfully drives learning without external task rewards. "
        report += "The robot learns navigation through curiosity (novelty), information gain, coherence, and competence drives.\n"
    elif stats['mean_improvement'] > 0.20:
        report += "⚠️ **MODERATE PERFORMANCE:** Improvement is 20-30%, close to target.\n\n"
        report += "Consider longer training runs or hyperparameter tuning.\n"
    else:
        report += "❌ **BELOW TARGET:** Improvement < 20%, investigation needed.\n\n"
    
    if stats['p_value'] < 0.05:
        report += "\n✅ Statistical significance confirmed (p < 0.05). Results are reproducible.\n"
    
    if stats['lap_reductions'] and np.mean(stats['lap_reductions']) > 0.50:
        report += "\n✅ LAP convergence > 50% indicates identity formation (beliefs stabilizing).\n"
    
    report += """
---

## Next Steps

With baseline validated:

1. **Phase 3:** Implement human feedback system
2. Test hypothesis: Human engagement → 60-100% improvement
3. Run engagement validation suite (12 experiments)
4. Statistical comparison: baseline vs engagement

---

*Generated by: baseline_analysis.py*
*Date: {date}*
"""
    
    with open(output_file, 'w') as f:
        f.write(report)
    
    print(f"[OK] Report saved to {output_file}")


def main():
    """Main analysis pipeline."""
    
    print("="*70)
    print("BASELINE ANALYSIS PIPELINE")
    print("="*70)
    
    # Create results directory
    os.makedirs('results', exist_ok=True)
    
    # Load baseline runs
    filenames = [
        'results/baseline_run1.csv',
        'results/baseline_run2.csv',
        'results/baseline_run3.csv'
    ]
    
    runs = load_baseline_runs(filenames)
    
    if not runs:
        print("\n[ERROR] No baseline files found!")
        print("Expected files:")
        for fname in filenames:
            print(f"  - {fname}")
        print("\nRun baseline validation tests first:")
        print("  python tests/test_baseline_validation.py")
        return
    
    # Analyze
    stats = analyze_baselines(runs)
    
    # Plot
    plot_learning_curves(runs)
    
    # Generate report
    generate_report(stats)
    
    print("\n" + "="*70)
    print("ANALYSIS COMPLETE")
    print("="*70)
    print("\nGenerated files:")
    print("  - results/baseline_learning_curves.png")
    print("  - results/BASELINE_REPORT.md")
    print("\n" + "="*70)


if __name__ == '__main__':
    main()

