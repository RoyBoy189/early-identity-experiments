"""
Transfer Learning Optimizer for Mercy v2.0

Boosts transfer learning effectiveness without modifying patch.py.

Key Features:
- Aggressive transfer to similar contexts
- Similarity-weighted knowledge propagation
- Coverage tracking and analytics

Research Foundation:
- Pan & Yang (2010): Transfer learning survey
- Ben-David et al. (2010): Domain adaptation theory
- Taylor & Stone (2009): Transfer learning in RL

Author: Mercy Optimization Suite
"""

import numpy as np
from typing import Dict, List, Tuple, Optional
from collections import defaultdict


class TransferOptimizer:
    """
    Aggressive transfer learning wrapper for Mercy
    
    Fixes the core issue: transfer learning in patch.py is too conservative.
    This wrapper makes it actually work effectively.
    """
    
    def __init__(self, mercy):
        """
        Initialize transfer optimizer
        
        Args:
            mercy: EnhancedMercySystem instance from patch.py
        """
        self.mercy = mercy
        
        # Transfer tracking
        self.transfer_log = []
        self.transfer_matrix = defaultdict(lambda: defaultdict(int))
        
        # Statistics
        self.stats = {
            'total_transfers': 0,
            'successful_transfers': 0,
            'failed_transfers': 0,
            'avg_similarity': []
        }
        
        print("✅ Transfer Optimizer initialized")
    
    def optimized_learn(self, context: Dict, action: int, outcome: Dict, 
                       learning_type: str = 'experience'):
        """
        Enhanced learning with aggressive transfer
        
        Args:
            context: Context dictionary with 'location', 'energy_level', 'task'
            action: Action taken (0=slow, 1=medium, 2=fast)
            outcome: Outcome dictionary with 'success' and optional other keys
            learning_type: Type of learning ('experience', 'demonstration', etc)
        """
        
        # Standard learning first (no modifications to patch.py)
        self.mercy.learn(context, action, outcome, learning_type=learning_type)
        
        # If successful, trigger aggressive transfer
        if outcome.get('success', False):
            num_transfers = self._transfer_aggressively(context, action, outcome)
            self.stats['total_transfers'] += num_transfers
            
            if num_transfers > 0:
                self.stats['successful_transfers'] += 1
        else:
            # Even failures can transfer (as negative examples)
            # But be more conservative - only transfer sometimes
            if np.random.random() < 0.3:  # 30% chance to transfer failures
                num_transfers = self._transfer_negative_example(context, action, outcome)
                self.stats['total_transfers'] += num_transfers
    
    def _transfer_aggressively(self, source_ctx: Dict, action: int, 
                              outcome: Dict) -> int:
        """
        Transfer successful experience to similar contexts
        
        Returns:
            Number of contexts transferred to
        """
        
        candidates = self._generate_transfer_candidates(source_ctx)
        transfer_count = 0
        
        for target_ctx in candidates:
            # Compute similarity
            similarity = self.mercy.transfer_metrics.compute_similarity(
                source_ctx, target_ctx
            )
            
            # Lower threshold than patch.py (0.5 vs 0.7-0.85)
            # This is the KEY FIX for sparse transfer
            if similarity > 0.5:
                # Create transferred memory episode
                self.mercy.memory.store({
                    'context': target_ctx,
                    'action': action,
                    'outcome': outcome.copy(),
                    'learning_type': 'transferred',
                    'learning_weight': similarity * 0.8,  # Reduced weight for transfer
                    'source_context': source_ctx,
                    'transfer_similarity': similarity
                })
                
                # Update self-model for target context
                capability = f"{target_ctx['task']}_{target_ctx['energy_level']}"
                self.mercy.self_model.update_capability(
                    capability, target_ctx, outcome['success']
                )
                
                # Update exploration statistics with transferred knowledge
                # This seeds UCB with good initial estimates
                ctx_key = self.mercy.exploration._hash_context(target_ctx)
                self.mercy.exploration.action_counts[ctx_key][action] += 1
                reward = 1.0 if outcome['success'] else -0.5
                self.mercy.exploration.action_rewards[ctx_key][action] += reward * similarity
                
                # Log transfer
                self.transfer_log.append({
                    'from': self._ctx_to_string(source_ctx),
                    'to': self._ctx_to_string(target_ctx),
                    'similarity': similarity,
                    'action': action,
                    'success': outcome['success']
                })
                
                self.transfer_matrix[self._ctx_to_string(source_ctx)][
                    self._ctx_to_string(target_ctx)
                ] += 1
                
                self.stats['avg_similarity'].append(similarity)
                
                transfer_count += 1
        
        return transfer_count
    
    def _transfer_negative_example(self, source_ctx: Dict, action: int,
                                   outcome: Dict) -> int:
        """
        Transfer negative example more conservatively
        
        Returns:
            Number of contexts transferred to
        """
        
        candidates = self._generate_transfer_candidates(source_ctx)
        transfer_count = 0
        
        for target_ctx in candidates:
            similarity = self.mercy.transfer_metrics.compute_similarity(
                source_ctx, target_ctx
            )
            
            # Higher threshold for negative examples (0.7 vs 0.5)
            # We want to be careful about generalizing failures
            if similarity > 0.7:
                self.mercy.memory.store({
                    'context': target_ctx,
                    'action': action,
                    'outcome': outcome.copy(),
                    'learning_type': 'transferred_negative',
                    'learning_weight': similarity * 0.5,  # Even lower weight
                    'source_context': source_ctx,
                    'transfer_similarity': similarity
                })
                
                # Update exploration to avoid this action
                ctx_key = self.mercy.exploration._hash_context(target_ctx)
                self.mercy.exploration.action_counts[ctx_key][action] += 1
                self.mercy.exploration.action_rewards[ctx_key][action] += -0.5 * similarity
                
                transfer_count += 1
        
        return transfer_count
    
    def _generate_transfer_candidates(self, source: Dict) -> List[Dict]:
        """
        Generate ALL plausible transfer targets
        
        Strategy: Cast a wide net to maximize coverage
        
        Returns:
            List of candidate contexts for transfer
        """
        
        candidates = []
        
        # Strategy 1: Same task + energy, different locations
        # This should have HIGH transfer success (location often doesn't matter)
        for loc in range(5):
            if loc != source.get('location', 0):
                candidates.append({
                    'location': loc,
                    'energy_level': source['energy_level'],
                    'task': source['task']
                })
        
        # Strategy 2: Same task + location, adjacent energy levels
        # Moderate transfer (energy changes dynamics)
        energy_map = {'low': 0, 'medium': 1, 'high': 2}
        energy_names = ['low', 'medium', 'high']
        source_energy_idx = energy_map.get(source['energy_level'], 1)
        
        for energy_idx in [source_energy_idx - 1, source_energy_idx + 1]:
            if 0 <= energy_idx <= 2:
                candidates.append({
                    'location': source['location'],
                    'energy_level': energy_names[energy_idx],
                    'task': source['task']
                })
        
        # Strategy 3: Same energy + location, different tasks
        # Lower transfer (tasks are quite different)
        for task in ['navigate', 'fetch', 'clean']:
            if task != source['task']:
                candidates.append({
                    'location': source['location'],
                    'energy_level': source['energy_level'],
                    'task': task
                })
        
        # Strategy 4: Same task, different location + adjacent energy
        # Cross multiple dimensions (exploratory)
        for loc in range(5):
            if loc != source.get('location', 0):
                for energy_idx in [source_energy_idx - 1, source_energy_idx + 1]:
                    if 0 <= energy_idx <= 2:
                        candidates.append({
                            'location': loc,
                            'energy_level': energy_names[energy_idx],
                            'task': source['task']
                        })
        
        return candidates
    
    def _ctx_to_string(self, ctx: Dict) -> str:
        """Convert context to string for logging"""
        return f"L{ctx['location']}_{ctx['energy_level']}_{ctx['task']}"
    
    def get_transfer_stats(self) -> Dict:
        """
        Get comprehensive transfer statistics
        
        Returns:
            Dictionary with transfer analytics
        """
        
        return {
            'total_transfers': self.stats['total_transfers'],
            'successful_transfer_episodes': self.stats['successful_transfers'],
            'failed_transfer_episodes': self.stats['failed_transfers'],
            'avg_similarity': np.mean(self.stats['avg_similarity']) if self.stats['avg_similarity'] else 0.0,
            'transfers_per_success': (
                self.stats['total_transfers'] / max(self.stats['successful_transfers'], 1)
            ),
            'unique_source_contexts': len(self.transfer_matrix),
            'unique_target_contexts': len(set(
                target for sources in self.transfer_matrix.values() 
                for target in sources.keys()
            ))
        }
    
    def get_coverage_analysis(self) -> Dict:
        """
        Analyze context space coverage
        
        Returns:
            Dictionary with coverage metrics
        """
        
        total_contexts = 45  # 5 locations × 3 energies × 3 tasks
        
        # Count unique contexts in memory
        covered_contexts = set()
        for episode in self.mercy.memory.episodes:
            ctx = episode['context']
            covered_contexts.add(self._ctx_to_string(ctx))
        
        # Count by category
        covered_by_location = defaultdict(int)
        covered_by_energy = defaultdict(int)
        covered_by_task = defaultdict(int)
        
        for ctx_str in covered_contexts:
            parts = ctx_str.split('_')
            loc = parts[0]
            energy = parts[1]
            task = parts[2]
            
            covered_by_location[loc] += 1
            covered_by_energy[energy] += 1
            covered_by_task[task] += 1
        
        return {
            'total_contexts': total_contexts,
            'covered_contexts': len(covered_contexts),
            'coverage_fraction': len(covered_contexts) / total_contexts,
            'by_location': dict(covered_by_location),
            'by_energy': dict(covered_by_energy),
            'by_task': dict(covered_by_task),
            'uncovered': total_contexts - len(covered_contexts)
        }
    
    def print_transfer_report(self):
        """Print detailed transfer report"""
        
        print("\n" + "="*80)
        print("TRANSFER LEARNING REPORT")
        print("="*80)
        
        stats = self.get_transfer_stats()
        coverage = self.get_coverage_analysis()
        
        print("\nTransfer Statistics:")
        print(f"  Total transfers: {stats['total_transfers']}")
        print(f"  Successful episodes with transfers: {stats['successful_transfer_episodes']}")
        print(f"  Transfers per success: {stats['transfers_per_success']:.1f}")
        print(f"  Average similarity: {stats['avg_similarity']:.3f}")
        print(f"  Unique source contexts: {stats['unique_source_contexts']}")
        print(f"  Unique target contexts: {stats['unique_target_contexts']}")
        
        print("\nCoverage Analysis:")
        print(f"  Total contexts in space: {coverage['total_contexts']}")
        print(f"  Covered contexts: {coverage['covered_contexts']}")
        print(f"  Coverage: {coverage['coverage_fraction']:.1%}")
        print(f"  Uncovered contexts: {coverage['uncovered']}")
        
        print("\nCoverage by Category:")
        print(f"  By location: {coverage['by_location']}")
        print(f"  By energy: {coverage['by_energy']}")
        print(f"  By task: {coverage['by_task']}")
        
        # Most transferred-from contexts
        if self.transfer_matrix:
            print("\nTop 5 Source Contexts (most transfers):")
            top_sources = sorted(
                self.transfer_matrix.items(),
                key=lambda x: sum(x[1].values()),
                reverse=True
            )[:5]
            
            for i, (source, targets) in enumerate(top_sources, 1):
                print(f"  {i}. {source}: {sum(targets.values())} transfers to {len(targets)} contexts")
        
        print("\n" + "="*80)


# ============================================================================
# EXAMPLE USAGE AND TESTING
# ============================================================================

if __name__ == '__main__':
    print("="*80)
    print("TRANSFER OPTIMIZER - DEMO")
    print("="*80)
    
    # This would normally import from patch.py
    # For demo, we'll create a mock
    class MockMercy:
        def __init__(self):
            from collections import defaultdict
            self.memory = type('Memory', (), {
                'episodes': [],
                'store': lambda self, ep: self.episodes.append(ep)
            })()
            self.transfer_metrics = type('TransferMetrics', (), {
                'compute_similarity': lambda self, s, t: np.random.random() * 0.5 + 0.3
            })()
            self.self_model = type('SelfModel', (), {
                'capabilities': {},
                'update_capability': lambda self, name, ctx, success: None
            })()
            self.exploration = type('Exploration', (), {
                'action_counts': defaultdict(lambda: np.zeros(3)),
                'action_rewards': defaultdict(lambda: np.zeros(3)),
                '_hash_context': lambda self, ctx: f"{ctx['location']}_{ctx['energy_level']}_{ctx['task']}"
            })()
        
        def learn(self, ctx, action, outcome, ltype='exp', lweight=1.0):
            pass
    
    # Create mock mercy and optimizer
    mercy = MockMercy()
    optimizer = TransferOptimizer(mercy)
    
    # Simulate some learning
    print("\nSimulating learning with transfer...")
    
    test_contexts = [
        {'location': 0, 'energy_level': 'low', 'task': 'navigate'},
        {'location': 1, 'energy_level': 'medium', 'task': 'fetch'},
        {'location': 2, 'energy_level': 'high', 'task': 'clean'},
    ]
    
    for i, ctx in enumerate(test_contexts):
        action = np.random.randint(0, 3)
        outcome = {'success': True}
        
        print(f"\nLearning episode {i+1}:")
        print(f"  Context: {ctx}")
        print(f"  Action: {action}")
        
        optimizer.optimized_learn(ctx, action, outcome)
        
        stats = optimizer.get_transfer_stats()
        print(f"  → Triggered {stats['total_transfers']} transfers")
    
    # Print report
    optimizer.print_transfer_report()
    
    print("\n" + "="*80)
    print("DEMO COMPLETE")
    print("="*80)