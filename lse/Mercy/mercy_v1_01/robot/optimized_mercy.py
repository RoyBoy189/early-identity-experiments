"""
Optimized Mercy Wrapper

Combines all optimizations into a single easy-to-use interface.

Features:
- Transfer learning optimizer
- Outcome enrichment (reward shaping)
- Smart exploration (UCB)
- Comprehensive statistics

Author: Mercy Optimization Suite
"""

import sys
import os
import numpy as np
from typing import Dict, Tuple, Optional

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from patch.patch import EnhancedMercySystem
    from optimizations.transferlearningoptimizer import TransferOptimizer
    from optimizations.rewardshaping import OutcomeEnricher
except ImportError as e:
    print(f"ERROR: Could not import required modules: {e}")
    print("\nMake sure:")
    print("  1. patch.py is in mercy_v1_01/patch/")
    print("  2. transferlearningoptimizer.py is in mercy_v1_01/robot/optimizations/")
    print("  3. rewardshaping.py is in mercy_v1_01/robot/optimizations/")
    raise


class OptimizedMercy:
    """
    Optimized Mercy system with all enhancements
    
    This wrapper combines:
    - Base Mercy v2.0 (EnhancedMercySystem)
    - Transfer learning optimizer
    - Outcome enrichment (reward shaping)
    - Smart exploration (already in base)
    """
    
    def __init__(self, 
                 enable_transfer: bool = True,
                 enable_smart_exploration: bool = True,
                 enable_outcome_enrichment: bool = True):
        """
        Initialize optimized Mercy
        
        Args:
            enable_transfer: Enable transfer learning optimizer
            enable_smart_exploration: Enable smart exploration (UCB)
            enable_outcome_enrichment: Enable outcome enrichment
        """
        
        # Base Mercy system
        self.mercy = EnhancedMercySystem()
        
        # Optimization flags
        self.enable_transfer = enable_transfer
        self.enable_smart_exploration = enable_smart_exploration
        self.enable_outcome_enrichment = enable_outcome_enrichment
        
        # Initialize optimizers
        self.transfer_optimizer = TransferOptimizer(self.mercy) if enable_transfer else None
        self.outcome_enricher = OutcomeEnricher() if enable_outcome_enrichment else None
        
        # Training statistics
        self.training_stats = {
            'episodes': 0,
            'successes': [],
            'rewards': [],
            'actions': []
        }
        
        print(f"✅ OptimizedMercy initialized:")
        print(f"   Transfer learning: {'ON' if enable_transfer else 'OFF'}")
        print(f"   Smart exploration: {'ON' if enable_smart_exploration else 'OFF'}")
        print(f"   Outcome enrichment: {'ON' if enable_outcome_enrichment else 'OFF'}")
    
    def decide(self, context: Dict, frustration: float = 0.0) -> Tuple[int, str]:
        """
        Make decision
        
        Args:
            context: Context dictionary
            frustration: Frustration level (0-1)
        
        Returns:
            (action, reason) tuple
        """
        
        # Use base Mercy's decision (already has UCB exploration)
        action, reason = self.mercy.decide(context, frustration)
        
        return action, reason
    
    def learn(self, context: Dict, action: int, outcome: Dict, 
             learning_type: str = 'experience', learning_weight: float = 1.0):
        """
        Learn from experience with all optimizations
        
        Args:
            context: Context dictionary
            action: Action taken
            outcome: Outcome dictionary
            learning_type: Type of learning
            learning_weight: Weight for this learning instance
        """
        
        self.training_stats['episodes'] += 1
        self.training_stats['successes'].append(outcome.get('success', False))
        self.training_stats['actions'].append(action)
        
        # Apply outcome enrichment if enabled
        if self.enable_outcome_enrichment and self.outcome_enricher:
            enriched_outcome = self.outcome_enricher.enrich_outcome(context, action, outcome)
            shaped_reward = self.outcome_enricher.compute_shaped_reward(context, action, enriched_outcome)
            self.training_stats['rewards'].append(shaped_reward)
        else:
            enriched_outcome = outcome
            reward = 1.0 if outcome.get('success', False) else -0.5
            self.training_stats['rewards'].append(reward)
        
        # Learn with transfer if enabled
        if self.enable_transfer and self.transfer_optimizer:
            self.transfer_optimizer.optimized_learn(context, action, enriched_outcome, learning_type)
        else:
            # Standard learning
            self.mercy.learn(context, action, enriched_outcome, learning_type)
    
    def reset_training_stats(self):
        """Reset training statistics"""
        self.training_stats = {
            'episodes': 0,
            'successes': [],
            'rewards': [],
            'actions': []
        }
    
    def get_comprehensive_stats(self) -> Dict:
        """
        Get comprehensive statistics
        
        Returns:
            Dictionary with all statistics
        """
        
        stats = {
            'training': {
                'episodes': self.training_stats['episodes'],
                'success_rate': np.mean(self.training_stats['successes']) if self.training_stats['successes'] else 0.0,
                'avg_reward': np.mean(self.training_stats['rewards']) if self.training_stats['rewards'] else 0.0,
            },
            'mercy': self.mercy.stats.copy()
        }
        
        # Add transfer stats if enabled
        if self.enable_transfer and self.transfer_optimizer:
            stats['transfer'] = self.transfer_optimizer.get_transfer_stats()
            stats['coverage'] = self.transfer_optimizer.get_coverage_analysis()
        
        # Add enrichment stats if enabled
        if self.enable_outcome_enrichment and self.outcome_enricher:
            stats['enrichment'] = self.outcome_enricher.get_statistics()
        
        return stats
    
    def print_summary(self):
        """Print comprehensive summary"""
        
        stats = self.get_comprehensive_stats()
        
        print("\n" + "="*80)
        print("OPTIMIZED MERCY - SUMMARY")
        print("="*80)
        
        print("\nTraining Statistics:")
        print(f"  Episodes: {stats['training']['episodes']}")
        print(f"  Success Rate: {stats['training']['success_rate']:.1%}")
        print(f"  Average Reward: {stats['training']['avg_reward']:.3f}")
        
        print("\nMercy Core Statistics:")
        for key, value in stats['mercy'].items():
            print(f"  {key}: {value}")
        
        if 'transfer' in stats:
            print("\nTransfer Learning:")
            print(f"  Total transfers: {stats['transfer']['total_transfers']}")
            print(f"  Transfers per success: {stats['transfer']['transfers_per_success']:.1f}")
            print(f"  Average similarity: {stats['transfer']['avg_similarity']:.3f}")
        
        if 'coverage' in stats:
            print("\nCoverage:")
            print(f"  Covered contexts: {stats['coverage']['covered_contexts']}/{stats['coverage']['total_contexts']}")
            print(f"  Coverage fraction: {stats['coverage']['coverage_fraction']:.1%}")
        
        if 'enrichment' in stats:
            print("\nOutcome Enrichment:")
            print(f"  Energy efficient: {stats['enrichment']['energy_efficient_rate']:.1%}")
            print(f"  Safe actions: {stats['enrichment']['safe_action_rate']:.1%}")
            print(f"  Appropriate speed: {stats['enrichment']['appropriate_speed_rate']:.1%}")
        
        print("\n" + "="*80)


def create_optimized_mercy() -> OptimizedMercy:
    """
    Create fully optimized Mercy with all features enabled
    
    Returns:
        OptimizedMercy instance with all optimizations
    """
    return OptimizedMercy(
        enable_transfer=True,
        enable_smart_exploration=True,
        enable_outcome_enrichment=True
    )


def create_baseline_mercy() -> OptimizedMercy:
    """
    Create baseline Mercy with no optimizations
    
    Returns:
        OptimizedMercy instance with all optimizations disabled
    """
    return OptimizedMercy(
        enable_transfer=False,
        enable_smart_exploration=False,
        enable_outcome_enrichment=False
    )


# ============================================================================
# DEMO
# ============================================================================

if __name__ == '__main__':
    print("="*80)
    print("OPTIMIZED MERCY - DEMO")
    print("="*80)
    
    # Create optimized system
    mercy = create_optimized_mercy()
    
    # Simulate some learning
    print("\nSimulating 50 episodes...")
    
    contexts = [
        {'location': 0, 'energy_level': 'low', 'task': 'navigate'},
        {'location': 1, 'energy_level': 'medium', 'task': 'fetch'},
        {'location': 2, 'energy_level': 'high', 'task': 'clean'},
        {'location': 3, 'energy_level': 'low', 'task': 'navigate'},
        {'location': 4, 'energy_level': 'medium', 'task': 'fetch'},
    ]
    
    for episode in range(50):
        context = contexts[episode % len(contexts)]
        
        # Decide
        action, reason = mercy.decide(context, frustration=0.0)
        
        # Simulate outcome
        energy_action_match = {'low': 0, 'medium': 1, 'high': 2}
        optimal = energy_action_match[context['energy_level']]
        success_prob = 0.8 if action == optimal else 0.4
        success = np.random.random() < success_prob
        
        outcome = {'success': success, 'collision': not success and action == 2}
        
        # Learn
        mercy.learn(context, action, outcome)
        
        if (episode + 1) % 10 == 0:
            stats = mercy.get_comprehensive_stats()
            print(f"  Episode {episode+1}: Success rate = {stats['training']['success_rate']:.1%}")
    
    # Print summary
    mercy.print_summary()
    
    print("\n" + "="*80)
    print("DEMO COMPLETE")
    print("="*80)
