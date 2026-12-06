"""
Transfer Validator - Quality Assurance for Transfer Learning

Validates transfer quality and prevents negative transfer.

Research Foundation:
- Pan & Yang (2010): Transfer Learning Survey - negative transfer
- Rosenstein et al. (2005): To transfer or not to transfer
- Taylor & Stone (2009): Transfer learning for RL
- Yosinski et al. (2014): How transferable are features?
"""

import numpy as np
from typing import Dict, List, Tuple, Optional
from collections import defaultdict
from enum import Enum

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from mercy_v1.decision.decision_types import Episode


class TransferQuality(Enum):
    """Transfer quality levels"""
    EXCELLENT = "excellent"  # >80% accuracy
    GOOD = "good"            # 60-80% accuracy
    FAIR = "fair"            # 40-60% accuracy
    POOR = "poor"            # 20-40% accuracy
    NEGATIVE = "negative"    # <20% accuracy (harmful)


class TransferValidator:
    """
    Validate transfer learning quality
    
    Key Innovation: Real-time validation prevents negative transfer
    
    Research Insight: Negative transfer occurs when source and target
    are too dissimilar (Pan & Yang 2010). We validate transfers and
    reject those that consistently fail.
    
    Validation Methods:
    1. Outcome matching: Does transferred prediction match reality?
    2. Success rate tracking: Per transfer type
    3. Similarity validation: Are contexts actually similar?
    4. Temporal validation: Does transfer degrade over time?
    """
    
    def __init__(self, min_samples=5, quality_threshold=0.6):
        """
        Initialize transfer validator
        
        Args:
            min_samples: Minimum samples before making quality judgment
            quality_threshold: Minimum success rate for "good" transfer
        """
        self.min_samples = min_samples
        self.quality_threshold = quality_threshold
        
        # Track validation per transfer type
        self.validations = defaultdict(lambda: {
            'predictions': [],  # List of (predicted, actual) tuples
            'correct': 0,
            'total': 0,
            'success_rate': 0.5,
            'quality': TransferQuality.FAIR
        })
        
        # Track validation per tier
        self.tier_validations = defaultdict(lambda: {
            'correct': 0,
            'total': 0,
            'success_rate': 0.5
        })
        
        # Blacklist: transfer types that consistently fail
        self.blacklist = set()
        
        # Statistics
        self.stats = {
            'total_validations': 0,
            'correct_predictions': 0,
            'negative_transfers_detected': 0,
            'blacklisted_types': 0
        }
    
    def validate_transfer(self,
                         transferred_episode: Episode,
                         real_outcome: Dict) -> Tuple[bool, float]:
        """
        Validate a transfer against real outcome
        
        Args:
            transferred_episode: Episode that was transferred
            real_outcome: Actual outcome from real experience
        
        Returns:
            (is_correct, confidence) tuple
        """
        
        self.stats['total_validations'] += 1
        
        # Extract transfer info
        transfer_type = transferred_episode.feedback.get('transfer_type', 'unknown')
        transfer_tier = transferred_episode.feedback.get('transfer_tier', 'unknown')
        
        # Get predicted outcome
        predicted_success = transferred_episode.outcome.get('success', False)
        actual_success = real_outcome.get('success', False)
        
        # Check if prediction was correct
        is_correct = (predicted_success == actual_success)
        
        if is_correct:
            self.stats['correct_predictions'] += 1
        
        # Update validation statistics
        self._update_validation_stats(transfer_type, predicted_success, actual_success)
        self._update_tier_stats(transfer_tier, is_correct)
        
        # Compute confidence based on historical success rate
        validation = self.validations[transfer_type]
        confidence = validation['success_rate']
        
        # Check for negative transfer
        if validation['total'] >= self.min_samples:
            if validation['success_rate'] < 0.3:
                # Negative transfer detected
                self.blacklist.add(transfer_type)
                self.stats['negative_transfers_detected'] += 1
                self.stats['blacklisted_types'] = len(self.blacklist)
        
        return is_correct, confidence
    
    def _update_validation_stats(self, transfer_type: str, 
                                 predicted: bool, actual: bool):
        """Update validation statistics for transfer type"""
        
        validation = self.validations[transfer_type]
        
        # Store prediction
        validation['predictions'].append((predicted, actual))
        
        # Keep last 50 predictions
        if len(validation['predictions']) > 50:
            validation['predictions'].pop(0)
        
        # Update counts
        validation['total'] += 1
        if predicted == actual:
            validation['correct'] += 1
        
        # Recompute success rate
        validation['success_rate'] = validation['correct'] / validation['total']
        
        # Update quality level
        validation['quality'] = self._compute_quality(validation['success_rate'])
    
    def _update_tier_stats(self, tier: str, is_correct: bool):
        """Update validation statistics for transfer tier"""
        
        tier_val = self.tier_validations[tier]
        tier_val['total'] += 1
        
        if is_correct:
            tier_val['correct'] += 1
        
        tier_val['success_rate'] = tier_val['correct'] / tier_val['total']
    
    def _compute_quality(self, success_rate: float) -> TransferQuality:
        """Compute transfer quality from success rate"""
        
        if success_rate >= 0.8:
            return TransferQuality.EXCELLENT
        elif success_rate >= 0.6:
            return TransferQuality.GOOD
        elif success_rate >= 0.4:
            return TransferQuality.FAIR
        elif success_rate >= 0.2:
            return TransferQuality.POOR
        else:
            return TransferQuality.NEGATIVE
    
    def should_allow_transfer(self, transfer_type: str) -> bool:
        """
        Check if transfer type should be allowed
        
        Returns False if transfer type is blacklisted
        """
        
        # Check blacklist
        if transfer_type in self.blacklist:
            return False
        
        # Check if we have enough data
        validation = self.validations[transfer_type]
        
        if validation['total'] < self.min_samples:
            return True  # Not enough data, allow it
        
        # Check success rate
        return validation['success_rate'] >= 0.3  # Allow if >30% success
    
    def get_transfer_quality(self, transfer_type: str) -> TransferQuality:
        """Get quality level for transfer type"""
        
        validation = self.validations[transfer_type]
        return validation['quality']
    
    def get_tier_quality(self, tier: str) -> float:
        """Get success rate for transfer tier"""
        
        tier_val = self.tier_validations[tier]
        return tier_val['success_rate']
    
    def get_best_transfer_types(self, top_n: int = 5) -> List[Tuple[str, float]]:
        """Get best performing transfer types"""
        
        # Filter to those with enough samples
        valid_types = [
            (t, v['success_rate'])
            for t, v in self.validations.items()
            if v['total'] >= self.min_samples
        ]
        
        # Sort by success rate
        valid_types.sort(key=lambda x: x[1], reverse=True)
        
        return valid_types[:top_n]
    
    def get_worst_transfer_types(self, top_n: int = 5) -> List[Tuple[str, float]]:
        """Get worst performing transfer types"""
        
        # Filter to those with enough samples
        valid_types = [
            (t, v['success_rate'])
            for t, v in self.validations.items()
            if v['total'] >= self.min_samples
        ]
        
        # Sort by success rate (ascending)
        valid_types.sort(key=lambda x: x[1])
        
        return valid_types[:top_n]
    
    def get_statistics(self) -> Dict:
        """Get comprehensive validation statistics"""
        
        return {
            'total_validations': self.stats['total_validations'],
            'correct_predictions': self.stats['correct_predictions'],
            'accuracy': (self.stats['correct_predictions'] / 
                        max(self.stats['total_validations'], 1)),
            'negative_transfers_detected': self.stats['negative_transfers_detected'],
            'blacklisted_types': self.stats['blacklisted_types'],
            'blacklist': list(self.blacklist),
            'transfer_types_tracked': len(self.validations),
            'tier_success_rates': {
                tier: val['success_rate']
                for tier, val in self.tier_validations.items()
            },
            'best_transfers': self.get_best_transfer_types(3),
            'worst_transfers': self.get_worst_transfer_types(3)
        }
