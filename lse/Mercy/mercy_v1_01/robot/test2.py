"""
Validation Suite for Optimized Mercy v2.0

Tests that optimizations improve performance without causing overfitting.

Includes:
- Train/test validation
- Ablation studies (test each optimization)
- Performance comparison
- Overfitting detection

Author: Mercy Optimization Suite
"""

import sys
import os
import numpy as np
import random
from typing import Dict, List, Tuple

# Add parent directory for imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from optimized_mercy import OptimizedMercy, create_optimized_mercy, create_baseline_mercy
except ImportError as e:
    print(f"ERROR: Could not import required modules: {e}")
    sys.exit(1)


class OptimizedMercyValidator:
    """Validation suite for optimized Mercy"""
    
    def __init__(self, train_ratio: float = 0.7):
        """
        Initialize validator
        
        Args:
            train_ratio: Fraction of contexts for training (default 0.7)
        """
        
        # Define all contexts
        all_contexts = [
            {'location': loc, 'energy_level': energy, 'task': task}
            for loc in range(5)
            for energy in ['low', 'medium', 'high']
            for task in ['navigate', 'fetch', 'clean']
        ]
        
        # Split train/test (fixed seed for reproducibility)
        random.seed(42)  # Fixed seed reduces variance across runs
        random.shuffle(all_contexts)
        split_idx = int(len(all_contexts) * train_ratio)
        
        self.train_contexts = all_contexts[:split_idx]
        self.test_contexts = all_contexts[split_idx:]
        
        print(f"✅ Validator initialized:")
        print(f"   Train contexts: {len(self.train_contexts)}")
        print(f"   Test contexts: {len(self.test_contexts)}")
    
    def simulate_outcome(self, context: Dict, action: int) -> Dict:
        """
        Simulate outcome based on context and action
        
        This is the ground truth physics model.
        
        Args:
            context: Context dictionary
            action: Action taken (0=slow, 1=medium, 2=fast)
        
        Returns:
            Outcome dictionary
        """
        
        energy = context['energy_level']
        task = context['task']
        
        # Energy-action matching is key to success
        energy_action_match = {'low': 0, 'medium': 1, 'high': 2}
        optimal_action = energy_action_match[energy]
        
        # Base success probability
        if action == optimal_action:
            success_prob = 0.85  # Optimal
        elif abs(action - optimal_action) == 1:
            success_prob = 0.60  # Suboptimal but OK
        else:
            success_prob = 0.25  # Poor match
        
        # Task modifiers
        task_difficulty = {'navigate': 1.0, 'fetch': 0.9, 'clean': 0.85}
        success_prob *= task_difficulty[task]
        
        # Add some randomness
        success = np.random.random() < success_prob
        
        # Collision happens when fast action fails
        collision = not success and action == 2
        
        return {
            'success': success,
            'collision': collision
        }
    
    def train_phase(self, mercy: OptimizedMercy, episodes: int = 250) -> Dict:
        """
        Training phase (simple random sampling)
        
        Args:
            mercy: Optimized Mercy instance
            episodes: Number of training episodes
        
        Returns:
            Training statistics
        """
        
        print("\n" + "="*80)
        print("TRAINING PHASE")
        print("="*80)
        print(f"Training for {episodes} episodes on {len(self.train_contexts)} contexts...")
        
        mercy.reset_training_stats()
        
        for episode in range(episodes):
            # Random sampling
            context = random.choice(self.train_contexts)
            
            # Decide
            action, reason = mercy.decide(context, 0.0)
            
            # Simulate outcome
            outcome = self.simulate_outcome(context, action)
            
            # Learn
            mercy.learn(context, action, outcome)
            
            # Progress updates
            if (episode + 1) % 50 == 0:
                stats = mercy.get_comprehensive_stats()
                train_stats = stats['training']
                print(f"  Episode {episode+1}/{episodes}: "
                      f"Success rate = {train_stats['success_rate']:.1%}, "
                      f"Avg reward = {train_stats['avg_reward']:.3f}")
        
        final_stats = mercy.get_comprehensive_stats()
        
        print(f"\nTraining Complete:")
        print(f"  Final success rate: {final_stats['training']['success_rate']:.1%}")
        
        return final_stats
    
    def test_phase(self, mercy: OptimizedMercy) -> Dict:
        """
        Testing phase on held-out contexts
        
        Args:
            mercy: Trained Mercy instance
        
        Returns:
            Test statistics
        """
        
        print("\n" + "="*80)
        print("TESTING PHASE (HELD-OUT CONTEXTS)")
        print("="*80)
        print(f"Testing on {len(self.test_contexts)} unseen contexts...")
        
        test_results = []
        epistemic_uncertainties = []
        
        for i, context in enumerate(self.test_contexts):
            # Get action (NO LEARNING)
            action, reason = mercy.decide(context, frustration=0.0)
            
            # Simulate outcome
            outcome = self.simulate_outcome(context, action)
            
            test_results.append(outcome['success'])
            
            # Measure epistemic uncertainty
            capability = f"{context['task']}_{context['energy_level']}"
            if capability in mercy.mercy.self_model.capabilities:
                cap = mercy.mercy.self_model.capabilities[capability]
                epistemic_uncertainties.append(cap.epistemic_uncertainty)
            else:
                epistemic_uncertainties.append(1.0)
            
            if (i + 1) % 5 == 0:
                recent_success = np.mean(test_results[-5:])
                print(f"  Progress: {i+1}/{len(self.test_contexts)}, "
                      f"recent success = {recent_success:.1%}")
        
        success_rate = np.mean(test_results)
        avg_epistemic = np.mean(epistemic_uncertainties)
        
        print(f"\nTest Results:")
        print(f"  Success rate: {success_rate:.1%}")
        print(f"  Avg epistemic uncertainty: {avg_epistemic:.3f}")
        
        return {
            'success_rate': success_rate,
            'avg_epistemic_uncertainty': avg_epistemic,
            'results': test_results
        }
    
    def validate_full_system(self, episodes: int = 250) -> Dict:
        """
        Run complete validation
        
        Args:
            episodes: Training episodes
        
        Returns:
            Complete validation results
        """
        
        print("\n" + "="*80)
        print("OPTIMIZED MERCY - FULL VALIDATION")
        print("="*80)
        
        # Create optimized system
        mercy = create_optimized_mercy()
        
        # Train
        train_stats = self.train_phase(mercy, episodes)
        
        # Test
        test_stats = self.test_phase(mercy)
        
        # Analyze generalization
        train_success = train_stats['training']['success_rate']
        test_success = test_stats['success_rate']
        gap = train_success - test_success
        
        print("\n" + "="*80)
        print("VALIDATION RESULTS")
        print("="*80)
        print(f"\nPerformance:")
        print(f"  Training success: {train_success:.1%}")
        print(f"  Test success: {test_success:.1%}")
        print(f"  Generalization gap: {gap:.1%}")
        
        # Interpretation
        if test_success >= 0.85:
            if gap < 0.10:
                verdict = "✅ EXCELLENT - Target achieved with good generalization!"
            else:
                verdict = "⚠️ GOOD - Target achieved but some overfitting detected"
        else:
            if gap < 0.10:
                verdict = f"⚠️ NEEDS MORE TRAINING - No overfitting but only {test_success:.1%} success"
            else:
                verdict = "❌ POOR - Both low performance and overfitting"
        
        print(f"\nVerdict: {verdict}")
        
        # Coverage analysis
        if 'coverage' in train_stats:
            coverage = train_stats['coverage']
            print(f"\nCoverage Analysis:")
            print(f"  Context coverage: {coverage['coverage_fraction']:.1%}")
            print(f"  Uncovered contexts: {coverage['uncovered']}")
        
        return {
            'train_success': train_success,
            'test_success': test_success,
            'generalization_gap': gap,
            'verdict': verdict,
            'target_achieved': test_success >= 0.85 and gap < 0.10
        }
    
    def ablation_study(self, episodes: int = 700) -> Dict:
        """
        Ablation study: test each optimization independently
        
        Args:
            episodes: Training episodes per configuration
        
        Returns:
            Ablation results
        """
        
        print("\n" + "="*80)
        print("ABLATION STUDY")
        print("="*80)
        print("\nTesting each optimization independently...")
        
        configurations = [
            {
                'name': 'Baseline (no optimizations)',
                'transfer': False,
                'exploration': False,
                'enrichment': False
            },
            {
                'name': 'Transfer only',
                'transfer': True,
                'exploration': False,
                'enrichment': False
            },
            {
                'name': 'Smart exploration only',
                'transfer': False,
                'exploration': True,
                'enrichment': False
            },
            {
                'name': 'Outcome enrichment only',
                'transfer': False,
                'exploration': False,
                'enrichment': True
            },
            {
                'name': 'All optimizations',
                'transfer': True,
                'exploration': True,
                'enrichment': True
            }
        ]
        
        results = {}
        
        for i, config in enumerate(configurations, 1):
            print(f"\n{'-'*80}")
            print(f"Configuration {i}/{len(configurations)}: {config['name']}")
            print(f"{'-'*80}")
            
            # Create mercy with this configuration
            mercy = OptimizedMercy(
                enable_transfer=config['transfer'],
                enable_smart_exploration=config['exploration'],
                enable_outcome_enrichment=config['enrichment']
            )
            
            # Train
            mercy.reset_training_stats()
            for episode in range(episodes):
                context = random.choice(self.train_contexts)
                action, _ = mercy.decide(context, 0.0)
                outcome = self.simulate_outcome(context, action)
                mercy.learn(context, action, outcome)
            
            # Test
            test_results = []
            for context in self.test_contexts:
                action, _ = mercy.decide(context, 0.0)
                outcome = self.simulate_outcome(context, action)
                test_results.append(outcome['success'])
            
            stats = mercy.get_comprehensive_stats()
            train_success = stats['training']['success_rate']
            test_success = np.mean(test_results)
            
            results[config['name']] = {
                'train_success': train_success,
                'test_success': test_success,
                'gap': train_success - test_success
            }
            
            print(f"  Train: {train_success:.1%}")
            print(f"  Test: {test_success:.1%}")
            print(f"  Gap: {results[config['name']]['gap']:.1%}")
        
        # Print comparison
        print("\n" + "="*80)
        print("ABLATION STUDY RESULTS")
        print("="*80)
        
        print("\nConfiguration Comparison:")
        print(f"{'Configuration':<30} {'Train':<8} {'Test':<8} {'Gap':<8} {'Gain':<8}")
        print("-"*80)
        
        baseline_test = results['Baseline (no optimizations)']['test_success']
        
        for config in configurations:
            name = config['name']
            res = results[name]
            gain = res['test_success'] - baseline_test
            
            print(f"{name:<30} {res['train_success']:>6.1%} {res['test_success']:>6.1%} "
                  f"{res['gap']:>+6.1%} {gain:>+6.1%}")
        
        return results


# ============================================================================
# MAIN ENTRY POINT
# ============================================================================

def main():
    """Main validation script"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Validate Optimized Mercy system"
    )
    parser.add_argument(
        '--episodes',
        type=int,
        default=250,
        help='Number of training episodes (default: 250)'
    )
    parser.add_argument(
        '--ablation',
        action='store_true',
        help='Run ablation study'
    )
    parser.add_argument(
        '--quick',
        action='store_true',
        help='Quick mode (fewer episodes)'
    )
    
    args = parser.parse_args()
    
    # Adjust episodes for quick mode
    if args.quick:
        episodes = 300
        print("⚡ QUICK MODE: Using 300 episodes")
    else:
        episodes = args.episodes
    
    # Create validator
    validator = OptimizedMercyValidator(train_ratio=0.7)
    
    if args.ablation:
        # Run ablation study
        results = validator.ablation_study(episodes=episodes)
    else:
        # Run full validation
        results = validator.validate_full_system(episodes=episodes)
    
    # Final summary
    print("\n" + "="*80)
    print("VALIDATION COMPLETE")
    print("="*80)
    
    if not args.ablation:
        if results['target_achieved']:
            print("\n🎉 SUCCESS! Optimized Mercy achieves 85%+ with good generalization!")
            print("\nNext steps:")
            print("  1. Run ablation study: python test2.py --ablation")
            print("  2. Test on real robot simulation")
            print("  3. Prepare for humanoid integration")
        else:
            print(f"\n⚠️  Target not fully met:")
            print(f"  Test success: {results['test_success']:.1%} (target: 85%)")
            print(f"  Generalization gap: {results['generalization_gap']:.1%} (target: <10%)")
            print("\nTuning suggestions:")
            print(f"  - Increase episodes (current: {episodes})")
            print("  - Adjust reward shaping weights")
            print("  - Tune transfer similarity threshold")


if __name__ == '__main__':
    main()
