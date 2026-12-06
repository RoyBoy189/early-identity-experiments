"""
Residue Framework Analysis Scripts
Statistical analysis with anti-bias enforcement
"""

import numpy as np
import pandas as pd
from scipy import stats
import json
from typing import Dict, List
import matplotlib.pyplot as plt

class StatisticalAnalyzer:
    """Statistical analysis with bias prevention"""
    
    def __init__(self, alpha: float = 0.05):
        self.alpha = alpha
        self.results = {}
        
    def load_results(self, file_path: str):
        """Load experiment results - all data, no filtering"""
        with open(file_path, 'r') as f:
            data = json.load(f)
        
        # Convert to DataFrame for analysis
        df = pd.DataFrame(data['results'])
        self.results = df
        return df
    
    def compute_descriptive_stats(self, df: pd.DataFrame) -> Dict:
        """Compute descriptive statistics - no data exclusion"""
        stats = {}
        
        for column in df.columns:
            if pd.api.types.is_numeric_dtype(df[column]):
                stats[column] = {
                    'mean': df[column].mean(),
                    'std': df[column].std(),
                    'min': df[column].min(),
                    'max': df[column].max(),
                    'n': len(df[column])
                }
        
        return stats
    
    def compare_variants(self, df: pd.DataFrame, variant_col: str, metric: str) -> Dict:
        """Compare variants with proper multiple testing correction"""
        variants = df[variant_col].unique()
        comparisons = []
        
        # Compare all pairs of variants
        for i in range(len(variants)):
            for j in range(i + 1, len(variants)):
                var1, var2 = variants[i], variants[j]
                
                data1 = df[df[variant_col] == var1][metric]
                data2 = df[df[variant_col] == var2][metric]
                
                # T-test with equal variance assumption
                t_stat, p_value = stats.ttest_ind(data1, data2, equal_var=True)
                
                # Effect size (Cohen's d)
                pooled_std = np.sqrt((data1.std()**2 + data2.std()**2) / 2)
                cohens_d = (data1.mean() - data2.mean()) / pooled_std
                
                comparisons.append({
                    'comparison': f"{var1}_vs_{var2}",
                    't_statistic': t_stat,
                    'p_value': p_value,
                    'cohens_d': cohens_d,
                    'significant': p_value < self.alpha,
                    'n1': len(data1),
                    'n2': len(data2)
                })
        
        # Apply Bonferroni correction
        num_comparisons = len(comparisons)
        for comp in comparisons:
            comp['p_value_corrected'] = min(1.0, comp['p_value'] * num_comparisons)
            comp['significant_corrected'] = comp['p_value_corrected'] < self.alpha
        
        return comparisons
    
    def compute_power_analysis(self, df: pd.DataFrame, variant_col: str, metric: str) -> Dict:
        """Compute statistical power for detected effects"""
        variants = df[variant_col].unique()
        power_results = {}
        
        for i in range(len(variants)):
            for j in range(i + 1, len(variants)):
                var1, var2 = variants[i], variants[j]
                
                data1 = df[df[variant_col] == var1][metric]
                data2 = df[df[variant_col] == var2][metric]
                
                # Effect size
                pooled_std = np.sqrt((data1.std()**2 + data2.std()**2) / 2)
                effect_size = abs(data1.mean() - data2.mean()) / pooled_std
                
                # Power analysis
                power = stats.power.ttest_power(
                    effect_size=effect_size,
                    nobs1=len(data1),
                    nobs2=len(data2),
                    alpha=self.alpha
                )
                
                key = f"{var1}_vs_{var2}"
                power_results[key] = {
                    'effect_size': effect_size,
                    'power': power,
                    'adequate_power': power >= 0.8  # 80% power threshold
                }
        
        return power_results
    
    def create_visualizations(self, df: pd.DataFrame, output_dir: str):
        """Create analysis visualizations - all data included"""
        
        # Regret distribution by variant
        plt.figure(figsize=(10, 6))
        for variant in df['variant'].unique():
            variant_data = df[df['variant'] == variant]['regret']
            plt.hist(variant_data, alpha=0.5, label=variant, bins=20)
        
        plt.xlabel('Regret')
        plt.ylabel('Frequency')
        plt.title('Regret Distribution by Experimental Variant')
        plt.legend()
        plt.savefig(f"{output_dir}/regret_distribution.png")
        plt.close()
        
        # Mean regret with confidence intervals
        plt.figure(figsize=(8, 6))
        variants = df['variant'].unique()
        means = []
        cis = []
        
        for variant in variants:
            data = df[df['variant'] == variant]['regret']
            mean = data.mean()
            ci = stats.t.interval(0.95, len(data)-1, loc=mean, scale=stats.sem(data))
            
            means.append(mean)
            cis.append(ci)
        
        plt.bar(variants, means, yerr=[(ci[1]-ci[0])/2 for ci in cis], capsize=5)
        plt.xlabel('Variant')
        plt.ylabel('Mean Regret')
        plt.title('Mean Regret with 95% Confidence Intervals')
        plt.savefig(f"{output_dir}/mean_regret_ci.png")
        plt.close()

class AuditValidator:
    """Validate experiment integrity from audit logs"""
    
    def __init__(self):
        self.violations = []
    
    def validate_audit_log(self, audit_log: List[Dict]) -> Dict:
        """Validate experiment integrity"""
        
        # Check for early termination
        start_events = [e for e in audit_log if e['type'] == 'experiment_start']
        end_events = [e for e in audit_log if e['type'] == 'experiment_complete']
        
        if len(start_events) != len(end_events):
            self.violations.append('Experiment terminated early')
        
        # Check trial completion
        trial_events = [e for e in audit_log if e['type'] == 'trial_complete']
        expected_trials = start_events[0]['data']['num_trials'] if start_events else 0
        
        if len(trial_events) != expected_trials:
            self.violations.append(f'Missing trials: expected {expected_trials}, got {len(trial_events)}')
        
        # Check parameter consistency
        parameter_changes = self.check_parameter_consistency(audit_log)
        if parameter_changes:
            self.violations.append('Parameter changes detected during run')
        
        return {
            'total_violations': len(self.violations),
            'violations': self.violations,
            'integrity_score': 1.0 - (len(self.violations) / 10)  # Scale 0-1
        }
    
    def check_parameter_consistency(self, audit_log: List[Dict]) -> List[str]:
        """Check for mid-run parameter changes"""
        changes = []
        # Implementation would check for parameter drift in audit events
        return changes

def main():
    """Main analysis workflow"""
    # Load results
    analyzer = StatisticalAnalyzer(alpha=0.05)
    
    try:
        df = analyzer.load_results("../synthetic_tests/synthetic_results.json")
        
        # Compute descriptive statistics
        stats = analyzer.compute_descriptive_stats(df)
        print("Descriptive Statistics:")
        print(json.dumps(stats, indent=2))
        
        # Compare variants
        comparisons = analyzer.compare_variants(df, 'variant', 'regret')
        print("\nStatistical Comparisons:")
        for comp in comparisons:
            print(f"{comp['comparison']}: p={comp['p_value_corrected']:.4f}, d={comp['cohens_d']:.3f}")
        
        # Power analysis
        power = analyzer.compute_power_analysis(df, 'variant', 'regret')
        print("\nPower Analysis:")
        print(json.dumps(power, indent=2))
        
        # Create visualizations
        analyzer.create_visualizations(df, "./")
        
    except FileNotFoundError:
        print("Results file not found. Run experiments first.")

if __name__ == "__main__":
    main()
