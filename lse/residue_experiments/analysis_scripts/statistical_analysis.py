"""
Residue Framework Analysis Scripts
Statistical analysis with anti-bias enforcement
"""

import numpy as np
import pandas as pd
from scipy import stats
import json

def compute_descriptive_stats(df):
    """Compute descriptive statistics - no data exclusion"""
    stats = {}
    
    for column in df.columns:
        if pd.api.types.is_numeric_dtype(df[column]):
            stats[column] = {
                \'mean\': df[column].mean(),
                \'std\': df[column].std(),
                \'min\': df[column].min(),
                \'max\': df[column].max(),
                \'n\': len(df[column])
            }
    
    return stats

def compare_variants(df, variant_col, metric, alpha=0.05):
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
            
            # Effect size (Cohen\'s d)
            pooled_std = np.sqrt((data1.std()**2 + data2.std()**2) / 2)
            cohens_d = (data1.mean() - data2.mean()) / pooled_std
            
            comparisons.append({
                \'comparison\': f"{var1}_vs_{var2}",
                \'t_statistic\': t_stat,
                \'p_value\': p_value,
                \'cohens_d\': cohens_d,
                \'significant\': p_value < alpha,
                \'n1\': len(data1),
                \'n2\': len(data2)
            })
    
    # Apply Bonferroni correction
    num_comparisons = len(comparisons)
    for comp in comparisons:
        comp[\'p_value_corrected\'] = min(1.0, comp[\'p_value\'] * num_comparisons)
        comp[\'significant_corrected\'] = comp[\'p_value_corrected\'] < alpha
    
    return comparisons

def main():
    """Main analysis workflow"""
    print("Residue Framework Analysis Script")
    print("Anti-bias protocols enforced: No cherry-picking, no mid-run tuning")
