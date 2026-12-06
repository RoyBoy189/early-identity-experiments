"""
Adaptive Transfer Engine - Hybrid Approach

Balances coverage (learning efficiency) with accuracy (avoiding negative transfer).

Research Foundation:
- Pan & Yang (2010): Transfer Learning Survey
- Taylor & Stone (2009): Transfer in Reinforcement Learning  
- Finn et al. (2017): MAML - Model-Agnostic Meta-Learning
- Yosinski et al. (2014): How transferable are features?

Key Innovation: 3-tier adaptive transfer with confidence-based expansion
"""

import numpy as np
from typing import Dict, List, Tuple
from collections import defaultdict

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from mercy_v1.memory.episodic_memory import EpisodicMemory
from mercy_v1.decision.decision_types import Episode


class TransferTier:
    """Transfer confidence tiers"""
    HIGH = "high"       # Same energy + task (safety-preserving)
    MEDIUM = "medium"   # Adjacent energy OR same location
    LOW = "low"         # Exploratory (requires validation)


class AdaptiveTransferEngine:
    """
    Adaptive transfer with 3-tier confidence system
    
    Key Innovation: Dynamically adjusts transfer coverage based on:
    1. Transfer success rate (meta-learning)
    2. Gap resolution confidence
    3. Context similarity
    4. Performance trends
    
    Target Coverage: 30-40% (14-18 contexts per gap)
    - Tier 1 (High): 4 contexts (always transfer)
    - Tier 2 (Medium): 6-8 contexts (transfer if confident)
    - Tier 3 (Low): 4-6 contexts (transfer if validated)
    """
    
    def __init__(self, episodic_memory: EpisodicMemory):
        self.episodic = episodic_memory
        
        # External components (set after initialization)
        self.meta_learner = None  # MetaLearner for transfer decisions
        self.transfer_validator = None  # TransferValidator for quality checks
        
        # Transfer configuration (adaptive)
        self.base_similarity_threshold = 0.85
        self.transfer_weight_multiplier = 0.6
        
        # Tier-specific parameters
        self.tier_configs = {
            TransferTier.HIGH: {
                'enabled': True,
                'weight_multiplier': 0.7,
                'min_confidence': 0.0,  # Always transfer
                'max_transfers': 4
            },
            TransferTier.MEDIUM: {
                'enabled': True,
                'weight_multiplier': 0.5,
                'min_confidence': 0.6,  # Transfer if somewhat confident
                'max_transfers': 8
            },
            TransferTier.LOW: {
                'enabled': True,
                'weight_multiplier': 0.3,
                'min_confidence': 0.8,  # Transfer only if very confident
                'max_transfers': 6
            }
        }
        
        # Meta-learning: Track transfer success rates
        self.transfer_validation = defaultdict(lambda: {
            'correct': 0,
            'total': 0,
            'success_rate': 0.5
        })
        
        # Performance tracking
        self.recent_performance = []
        self.performance_window = 20
        
        # Statistics
        self.stats = {
            'total_transfers': 0,
            'tier_high': 0,
            'tier_medium': 0,
            'tier_low': 0,
            'validated_transfers': 0,
            'rejected_transfers': 0,
            'avg_coverage': []
        }
    
    def transfer_gap_learning(self, 
                             gap_episode: Episode, 
                             source_context: Dict,
                             gap_confidence: float = 0.8) -> int:
        """
        Adaptive 3-tier transfer
        
        Args:
            gap_episode: Episode to transfer from
            source_context: Source context
            gap_confidence: Confidence in gap resolution (0-1)
        
        Returns:
            Number of contexts transferred to
        """
        
        transfer_count = 0
        
        # Tier 1: High confidence (always transfer)
        if self.tier_configs[TransferTier.HIGH]['enabled']:
            tier1_contexts = self._find_tier1_contexts(source_context)
            tier1_count = self._transfer_tier(
                gap_episode, source_context, tier1_contexts,
                TransferTier.HIGH, gap_confidence
            )
            transfer_count += tier1_count
            self.stats['tier_high'] += tier1_count
        
        # Tier 2: Medium confidence (transfer if gap confidence > threshold)
        if (self.tier_configs[TransferTier.MEDIUM]['enabled'] and
            gap_confidence >= self.tier_configs[TransferTier.MEDIUM]['min_confidence']):
            
            tier2_contexts = self._find_tier2_contexts(source_context)
            tier2_count = self._transfer_tier(
                gap_episode, source_context, tier2_contexts,
                TransferTier.MEDIUM, gap_confidence
            )
            transfer_count += tier2_count
            self.stats['tier_medium'] += tier2_count
        
        # Tier 3: Low confidence (transfer only if validated + high confidence)
        if (self.tier_configs[TransferTier.LOW]['enabled'] and
            gap_confidence >= self.tier_configs[TransferTier.LOW]['min_confidence'] and
            self._should_enable_exploratory_transfer()):
            
            tier3_contexts = self._find_tier3_contexts(source_context)
            tier3_count = self._transfer_tier(
                gap_episode, source_context, tier3_contexts,
                TransferTier.LOW, gap_confidence
            )
            transfer_count += tier3_count
            self.stats['tier_low'] += tier3_count
        
        # Update statistics
        self.stats['total_transfers'] += transfer_count
        self.stats['avg_coverage'].append(transfer_count)
        
        return transfer_count
    
    def _transfer_tier(self,
                      gap_episode: Episode,
                      source_context: Dict,
                      target_contexts: List[Dict],
                      tier: str,
                      gap_confidence: float) -> int:
        """Transfer to a specific tier of contexts"""
        
        tier_config = self.tier_configs[tier]
        transfer_count = 0
        
        # Limit by tier max
        target_contexts = target_contexts[:tier_config['max_transfers']]
        
        for target_ctx in target_contexts:
            # Skip if already has gap resolution
            if self.episodic.query_gap_resolutions(target_ctx):
                continue
            
            # Skip if already has transferred episode
            existing = self.episodic.query(target_ctx)
            if any(e.episode_type == 'transferred' for e in existing):
                continue
            
            # Check transfer validation (meta-learning)
            transfer_type = self._get_transfer_type(source_context, target_ctx)
            validation = self.transfer_validation[transfer_type]
            
            # Reject if this transfer type has low success rate
            if validation['total'] >= 5 and validation['success_rate'] < 0.4:
                self.stats['rejected_transfers'] += 1
                continue
            
            # Use MetaLearner if available (Phase 3 enhancement)
            if self.meta_learner:
                # Compute similarity
                sim_features = self.meta_learner.feature_extractor.extract_similarity_features(
                    source_context, target_ctx
                )
                similarity = sim_features['overall_similarity']
                
                # Ask MetaLearner if we should transfer
                should_transfer, ml_confidence, reason = self.meta_learner.should_transfer(
                    source_context, target_ctx, transfer_type, tier, gap_confidence, similarity
                )
                
                if not should_transfer:
                    self.stats['rejected_transfers'] += 1
                    continue
            
            # Use TransferValidator if available (Phase 3 enhancement)
            if self.transfer_validator:
                if not self.transfer_validator.should_allow_transfer(transfer_type):
                    self.stats['rejected_transfers'] += 1
                    continue
            
            # Compute transfer weight
            weight = (gap_episode.learning_weight * 
                     tier_config['weight_multiplier'] * 
                     gap_confidence)
            
            # Create transferred episode
            self.episodic.store(
                context=target_ctx,
                action=gap_episode.action,
                outcome=gap_episode.outcome,
                feedback={
                    'source': 'transferred',
                    'original_context': source_context,
                    'transfer_type': transfer_type,
                    'transfer_tier': tier,
                    'transfer_confidence': gap_confidence
                },
                intention=gap_episode.intention,
                episode_type='transferred',
                learning_weight=weight
            )
            
            gap_episode.transferred_to.append(target_ctx)
            transfer_count += 1
        
        return transfer_count
    
    def _find_tier1_contexts(self, context: Dict) -> List[Dict]:
        """
        Tier 1: High confidence (safety-preserving)
        
        Same energy + task, different location
        
        Reasoning: If action works at energy X for task Y in one place,
        it likely works in other places (safety constraints are preserved)
        
        Example: "Slow in low energy for navigation" → all locations
        
        Coverage: 4 contexts (5 locations - 1 source)
        """
        similar = []
        
        location = context.get('location', 0)
        energy = context.get('energy_level', 'medium')
        task = context.get('task', 'navigate')
        
        # Same energy + task, all other locations
        for loc in range(5):  # 0-4
            if loc != location:
                similar.append({
                    'location': loc,
                    'energy_level': energy,
                    'task': task
                })
        
        return similar  # 4 contexts
    
    def _find_tier2_contexts(self, context: Dict) -> List[Dict]:
        """
        Tier 2: Medium confidence (gradual generalization)
        
        Two strategies:
        1. Same task + location, adjacent energy (2 contexts)
        2. Same energy + location, different task (2 contexts)
        3. Same task, adjacent energy, different location (4 contexts)
        
        Reasoning: Adjacent energy or same location provides some safety
        
        Coverage: 6-8 contexts
        """
        similar = []
        
        location = context.get('location', 0)
        energy = context.get('energy_level', 'medium')
        task = context.get('task', 'navigate')
        
        all_tasks = ['navigate', 'fetch', 'clean']
        
        # Strategy 1: Same task + location, adjacent energy
        energy_adjacent = {
            'low': ['medium'],
            'medium': ['low', 'high'],
            'high': ['medium']
        }
        
        for adj_energy in energy_adjacent.get(energy, []):
            similar.append({
                'location': location,
                'energy_level': adj_energy,
                'task': task
            })
        
        # Strategy 2: Same energy + location, different task
        for other_task in all_tasks:
            if other_task != task:
                similar.append({
                    'location': location,
                    'energy_level': energy,
                    'task': other_task
                })
        
        # Strategy 3: Same task, adjacent energy, different location (selective)
        # Only transfer to 2 nearest locations
        for adj_energy in energy_adjacent.get(energy, []):
            for loc_offset in [-1, 1]:
                new_loc = (location + loc_offset) % 5
                similar.append({
                    'location': new_loc,
                    'energy_level': adj_energy,
                    'task': task
                })
        
        return similar  # 6-8 contexts
    
    def _find_tier3_contexts(self, context: Dict) -> List[Dict]:
        """
        Tier 3: Low confidence (exploratory)
        
        Cross-task, cross-energy transfers (high risk, high reward)
        
        Only enabled if:
        - Gap confidence is very high (>0.8)
        - Recent performance is good
        - Transfer validation shows this works
        
        Coverage: 4-6 contexts
        """
        similar = []
        
        location = context.get('location', 0)
        energy = context.get('energy_level', 'medium')
        task = context.get('task', 'navigate')
        
        all_tasks = ['navigate', 'fetch', 'clean']
        all_energy = ['low', 'medium', 'high']
        
        # Cross-task, same energy, different location (2 contexts)
        for other_task in all_tasks:
            if other_task != task:
                # Transfer to 1 other location
                new_loc = (location + 2) % 5
                similar.append({
                    'location': new_loc,
                    'energy_level': energy,
                    'task': other_task
                })
        
        # Cross-energy, same task, different location (2-4 contexts)
        for other_energy in all_energy:
            if other_energy != energy:
                # Transfer to 1 location per energy
                new_loc = (location + 1) % 5
                similar.append({
                    'location': new_loc,
                    'energy_level': other_energy,
                    'task': task
                })
        
        return similar[:6]  # Limit to 6
    
    def _should_enable_exploratory_transfer(self) -> bool:
        """
        Meta-learning: Should we enable Tier 3 (exploratory) transfer?
        
        Enable if:
        1. Recent performance is good (not degrading)
        2. Tier 1 & 2 transfers have high success rate
        3. We're not in early learning phase
        """
        
        # Check if we have enough data
        if len(self.recent_performance) < self.performance_window:
            return False  # Too early
        
        # Check if performance is stable/improving
        recent = self.recent_performance[-self.performance_window:]
        if len(recent) >= self.performance_window:
            early_half = recent[:self.performance_window//2]
            late_half = recent[self.performance_window//2:]
            
            if np.mean(late_half) < np.mean(early_half) * 0.9:
                return False  # Performance degrading
        
        # Check Tier 1 & 2 success rates
        tier1_success = self._get_tier_success_rate(TransferTier.HIGH)
        tier2_success = self._get_tier_success_rate(TransferTier.MEDIUM)
        
        if tier1_success < 0.6 or tier2_success < 0.5:
            return False  # Lower tiers not working well
        
        return True
    
    def _get_tier_success_rate(self, tier: str) -> float:
        """Get success rate for a specific tier"""
        
        tier_validations = [
            v for k, v in self.transfer_validation.items()
            if tier in k
        ]
        
        if not tier_validations:
            return 0.5  # Unknown
        
        total_correct = sum(v['correct'] for v in tier_validations)
        total_count = sum(v['total'] for v in tier_validations)
        
        if total_count == 0:
            return 0.5
        
        return total_correct / total_count
    
    def validate_transfer(self, context: Dict, real_outcome: Dict):
        """
        Validate if transfer was correct (meta-learning)
        
        Called after real experience in a transferred context
        """
        
        episodes = self.episodic.query(context)
        transferred = [e for e in episodes if e.episode_type == 'transferred']
        
        if not transferred:
            return
        
        transfer_episode = transferred[0]
        transfer_type = transfer_episode.feedback.get('transfer_type', 'unknown')
        transfer_tier = transfer_episode.feedback.get('transfer_tier', 'unknown')
        source_context = transfer_episode.feedback.get('original_context', {})
        gap_confidence = transfer_episode.feedback.get('transfer_confidence', 0.8)
        
        # Compare predicted vs actual outcome
        predicted_success = transfer_episode.outcome.get('success', False)
        actual_success = real_outcome.get('success', False)
        
        # Update validation statistics
        self.transfer_validation[transfer_type]['total'] += 1
        
        success = predicted_success == actual_success
        if success:
            self.transfer_validation[transfer_type]['correct'] += 1
            self.stats['validated_transfers'] += 1
        
        # Recompute success rate
        validation = self.transfer_validation[transfer_type]
        validation['success_rate'] = validation['correct'] / validation['total']
        
        # Update MetaLearner if available (Phase 3 enhancement)
        if self.meta_learner:
            # Compute similarity
            sim_features = self.meta_learner.feature_extractor.extract_similarity_features(
                source_context, context
            )
            similarity = sim_features['overall_similarity']
            
            # Compute outcome match
            outcome_match = 1.0 if success else 0.0
            
            # Learn from this transfer
            self.meta_learner.learn_from_transfer(
                source_context, context, transfer_type, transfer_tier,
                gap_confidence, similarity, success, outcome_match
            )
        
        # Update TransferValidator if available (Phase 3 enhancement)
        if self.transfer_validator:
            is_correct, confidence = self.transfer_validator.validate_transfer(
                transfer_episode, real_outcome
            )
    
    def update_performance(self, reward: float):
        """Track recent performance for meta-learning"""
        
        self.recent_performance.append(reward)
        
        if len(self.recent_performance) > self.performance_window * 2:
            self.recent_performance.pop(0)
    
    def _get_transfer_type(self, source: Dict, target: Dict) -> str:
        """Classify transfer type for validation tracking"""
        
        same_energy = source.get('energy_level') == target.get('energy_level')
        same_task = source.get('task') == target.get('task')
        same_location = source.get('location') == target.get('location')
        
        if same_energy and same_task:
            return f"{TransferTier.HIGH}_same_energy_task"
        elif same_task and same_location:
            return f"{TransferTier.MEDIUM}_same_task_location"
        elif same_energy and same_location:
            return f"{TransferTier.MEDIUM}_same_energy_location"
        elif same_task:
            return f"{TransferTier.MEDIUM}_same_task"
        else:
            return f"{TransferTier.LOW}_exploratory"
    
    def should_override_transfer(self, context: Dict, query_results: List[Episode]) -> bool:
        """
        Check if real experience contradicts transferred knowledge
        
        From Dudai (2004): Consolidation should be validated by experience.
        """
        
        transferred = [e for e in query_results 
                      if e.feedback.get('source') == 'transferred']
        real = [e for e in query_results 
               if e.feedback.get('source') != 'transferred']
        
        if not transferred or len(real) < 2:
            return False
        
        # Compare success rates
        trans_success_rate = sum(e.outcome.get('success', False) for e in transferred) / len(transferred)
        real_success_rate = sum(e.outcome.get('success', False) for e in real) / len(real)
        
        # Override if significantly different (>30% difference)
        difference = abs(trans_success_rate - real_success_rate)
        
        return difference > 0.3
    
    def get_statistics(self) -> Dict:
        """Get comprehensive transfer statistics"""
        
        avg_coverage = np.mean(self.stats['avg_coverage']) if self.stats['avg_coverage'] else 0
        
        return {
            'total_transfers': self.stats['total_transfers'],
            'avg_coverage_per_gap': avg_coverage,
            'coverage_percentage': (avg_coverage / 45) * 100,  # 45 total contexts
            'tier_breakdown': {
                'high': self.stats['tier_high'],
                'medium': self.stats['tier_medium'],
                'low': self.stats['tier_low']
            },
            'validation': {
                'validated': self.stats['validated_transfers'],
                'rejected': self.stats['rejected_transfers'],
                'tier_success_rates': {
                    'high': self._get_tier_success_rate(TransferTier.HIGH),
                    'medium': self._get_tier_success_rate(TransferTier.MEDIUM),
                    'low': self._get_tier_success_rate(TransferTier.LOW)
                }
            },
            'meta_learning': {
                'exploratory_enabled': self._should_enable_exploratory_transfer(),
                'transfer_types_tracked': len(self.transfer_validation)
            }
        }
