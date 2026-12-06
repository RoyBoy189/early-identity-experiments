"""
MetaLearner - Learn When and How to Transfer

Research Foundation:
- Finn et al. (2017): MAML - Model-Agnostic Meta-Learning
- Hospedales et al. (2021): Meta-Learning in Neural Networks
- Thrun & Pratt (1998): Learning to Learn
- Taylor & Stone (2009): Transfer Learning for RL

Key Innovation: Learn optimal transfer strategies from experience,
not just apply fixed rules.
"""

import numpy as np
from typing import Dict, List, Tuple, Optional
from collections import defaultdict
from dataclasses import dataclass
import time


@dataclass
class TransferExperience:
    """Record of a single transfer attempt and its outcome"""
    source_context: Dict
    target_context: Dict
    transfer_type: str
    similarity: float
    tier: str  # 'high', 'medium', 'low'
    gap_confidence: float
    success: bool  # Did the transfer work?
    outcome_match: float  # How well did outcomes match? (0-1)
    timestamp: float


class ContextFeatureExtractor:
    """
    Extract features from contexts for meta-learning
    
    Features capture:
    - Context similarity (how similar source/target are)
    - Historical performance (has this type worked before?)
    - Confidence indicators (how confident was the original gap?)
    """
    
    @staticmethod
    def extract_similarity_features(source: Dict, target: Dict) -> Dict[str, float]:
        """Extract features describing context similarity"""
        
        features = {}
        
        # Feature 1: Exact matches
        features['same_location'] = 1.0 if source.get('location') == target.get('location') else 0.0
        features['same_energy'] = 1.0 if source.get('energy_level') == target.get('energy_level') else 0.0
        features['same_task'] = 1.0 if source.get('task') == target.get('task') else 0.0
        
        # Feature 2: Adjacent energy
        energy_map = {'low': 0, 'medium': 1, 'high': 2}
        source_energy = energy_map.get(source.get('energy_level', 'medium'), 1)
        target_energy = energy_map.get(target.get('energy_level', 'medium'), 1)
        features['energy_distance'] = abs(source_energy - target_energy) / 2.0  # 0-1
        features['adjacent_energy'] = 1.0 if abs(source_energy - target_energy) == 1 else 0.0
        
        # Feature 3: Location distance
        source_loc = source.get('location', 0)
        target_loc = target.get('location', 0)
        features['location_distance'] = abs(source_loc - target_loc) / 4.0  # 0-1 (max distance = 4)
        features['nearby_location'] = 1.0 if abs(source_loc - target_loc) <= 1 else 0.0
        
        # Feature 4: Overall similarity (0-1)
        match_count = sum([features['same_location'], features['same_energy'], features['same_task']])
        features['overall_similarity'] = match_count / 3.0
        
        return features
    
    @staticmethod
    def extract_transfer_features(
        source: Dict, 
        target: Dict,
        transfer_type: str,
        tier: str,
        gap_confidence: float,
        history: List[TransferExperience]
    ) -> np.ndarray:
        """
        Extract complete feature vector for transfer decision
        
        Returns: Feature vector for meta-learning model
        """
        
        # Similarity features
        sim_features = ContextFeatureExtractor.extract_similarity_features(source, target)
        
        # Historical features
        hist_features = {}
        
        # Feature: Success rate for this transfer type
        type_experiences = [e for e in history if e.transfer_type == transfer_type]
        if type_experiences:
            hist_features['type_success_rate'] = sum(e.success for e in type_experiences) / len(type_experiences)
            hist_features['type_sample_count'] = min(len(type_experiences) / 20.0, 1.0)  # Normalized
        else:
            hist_features['type_success_rate'] = 0.5  # Neutral
            hist_features['type_sample_count'] = 0.0
        
        # Feature: Success rate for this tier
        tier_experiences = [e for e in history if e.tier == tier]
        if tier_experiences:
            hist_features['tier_success_rate'] = sum(e.success for e in tier_experiences) / len(tier_experiences)
        else:
            hist_features['tier_success_rate'] = 0.5
        
        # Feature: Success rate for similar contexts
        similar_experiences = [
            e for e in history 
            if ContextFeatureExtractor._contexts_similar(e.target_context, target, threshold=0.6)
        ]
        if similar_experiences:
            hist_features['similar_success_rate'] = sum(e.success for e in similar_experiences) / len(similar_experiences)
        else:
            hist_features['similar_success_rate'] = 0.5
        
        # Gap confidence
        hist_features['gap_confidence'] = gap_confidence
        
        # Combine all features into vector
        feature_vector = np.array([
            # Similarity features (7)
            sim_features['same_location'],
            sim_features['same_energy'],
            sim_features['same_task'],
            sim_features['energy_distance'],
            sim_features['adjacent_energy'],
            sim_features['location_distance'],
            sim_features['overall_similarity'],
            
            # Historical features (5)
            hist_features['type_success_rate'],
            hist_features['type_sample_count'],
            hist_features['tier_success_rate'],
            hist_features['similar_success_rate'],
            hist_features['gap_confidence'],
        ])
        
        return feature_vector
    
    @staticmethod
    def _contexts_similar(c1: Dict, c2: Dict, threshold: float) -> bool:
        """Check if contexts are similar"""
        matches = sum([
            c1.get('location') == c2.get('location'),
            c1.get('energy_level') == c2.get('energy_level'),
            c1.get('task') == c2.get('task')
        ])
        return (matches / 3.0) >= threshold


class SimpleLinearModel:
    """
    Simple linear model for transfer prediction
    
    Predicts: P(transfer succeeds | features)
    
    Uses online learning (updates after each experience)
    """
    
    def __init__(self, n_features: int = 12, learning_rate: float = 0.01):
        self.weights = np.zeros(n_features)
        self.bias = 0.0
        self.learning_rate = learning_rate
        self.n_updates = 0
    
    def predict(self, features: np.ndarray) -> Tuple[float, float]:
        """
        Predict probability of success
        
        Returns: (probability, confidence)
        """
        # Linear combination
        logit = np.dot(self.weights, features) + self.bias
        
        # Sigmoid for probability
        prob = 1.0 / (1.0 + np.exp(-logit))
        
        # Confidence based on sample count and prediction strength
        confidence = min(self.n_updates / 50.0, 1.0) * abs(prob - 0.5) * 2
        
        return prob, confidence
    
    def update(self, features: np.ndarray, outcome: bool):
        """
        Online learning update
        
        Uses gradient descent on binary cross-entropy loss
        """
        # Predict
        prediction, _ = self.predict(features)
        
        # Compute error
        target = 1.0 if outcome else 0.0
        error = prediction - target
        
        # Gradient descent update
        self.weights -= self.learning_rate * error * features
        self.bias -= self.learning_rate * error
        
        self.n_updates += 1


class MetaLearner:
    """
    Learn when and how to transfer from experience
    
    Key capabilities:
    1. Predict transfer success probability
    2. Learn optimal similarity thresholds
    3. Suggest best transfer strategy per context
    4. Adapt based on performance
    """
    
    def __init__(self, min_samples: int = 10):
        # Experience history
        self.experiences: List[TransferExperience] = []
        
        # Feature extractor
        self.feature_extractor = ContextFeatureExtractor()
        
        # Predictive model
        self.model = SimpleLinearModel(n_features=12, learning_rate=0.01)
        
        # Adaptive thresholds (per tier)
        self.tier_thresholds = {
            'high': 0.85,   # Start conservative
            'medium': 0.70,
            'low': 0.50
        }
        
        # Configuration
        self.min_samples = min_samples
        
        # Statistics
        self.stats = {
            'total_predictions': 0,
            'predictions_correct': 0,
            'threshold_updates': 0,
            'avg_prediction_confidence': 0.0
        }
    
    def should_transfer(
        self,
        source_context: Dict,
        target_context: Dict,
        transfer_type: str,
        tier: str,
        gap_confidence: float,
        similarity: float
    ) -> Tuple[bool, float, str]:
        """
        Decide if transfer should happen
        
        Returns: (should_transfer, confidence, reason)
        """
        
        # Not enough data yet - use rules
        if len(self.experiences) < self.min_samples:
            threshold = self.tier_thresholds[tier]
            should = similarity >= threshold
            return should, 0.5, f"rule_based (sim={similarity:.2f}, thresh={threshold:.2f})"
        
        # Extract features
        features = self.feature_extractor.extract_transfer_features(
            source_context, target_context,
            transfer_type, tier, gap_confidence,
            self.experiences
        )
        
        # Predict success probability
        success_prob, confidence = self.model.predict(features)
        
        self.stats['total_predictions'] += 1
        self.stats['avg_prediction_confidence'] = (
            (self.stats['avg_prediction_confidence'] * (self.stats['total_predictions'] - 1) + confidence) /
            self.stats['total_predictions']
        )
        
        # Decision: transfer if predicted success > threshold
        threshold = self.tier_thresholds[tier]
        should_transfer = success_prob >= threshold
        
        reason = f"predicted_prob={success_prob:.2f}, thresh={threshold:.2f}, conf={confidence:.2f}"
        
        return should_transfer, confidence, reason
    
    def learn_from_transfer(
        self,
        source_context: Dict,
        target_context: Dict,
        transfer_type: str,
        tier: str,
        gap_confidence: float,
        similarity: float,
        success: bool,
        outcome_match: float
    ):
        """
        Learn from transfer outcome
        
        Updates:
        1. Experience history
        2. Predictive model (online learning)
        3. Adaptive thresholds (if needed)
        """
        
        # Store experience
        experience = TransferExperience(
            source_context=source_context.copy(),
            target_context=target_context.copy(),
            transfer_type=transfer_type,
            similarity=similarity,
            tier=tier,
            gap_confidence=gap_confidence,
            success=success,
            outcome_match=outcome_match,
            timestamp=time.time()
        )
        
        self.experiences.append(experience)
        
        # Update model (if enough history)
        if len(self.experiences) >= self.min_samples:
            features = self.feature_extractor.extract_transfer_features(
                source_context, target_context,
                transfer_type, tier, gap_confidence,
                self.experiences[:-1]  # Exclude current experience
            )
            
            self.model.update(features, success)
            
            # Track prediction accuracy
            prediction, _ = self.model.predict(features)
            if (prediction >= 0.5 and success) or (prediction < 0.5 and not success):
                self.stats['predictions_correct'] += 1
        
        # Update adaptive thresholds periodically
        if len(self.experiences) % 50 == 0:
            self._update_thresholds()
    
    def _update_thresholds(self):
        """
        Update tier thresholds based on performance
        
        Strategy: Adjust to achieve target success rate per tier
        Target: 80% success for high, 70% for medium, 60% for low
        """
        
        targets = {'high': 0.80, 'medium': 0.70, 'low': 0.60}
        
        for tier in ['high', 'medium', 'low']:
            # Get recent experiences for this tier
            tier_exp = [e for e in self.experiences[-100:] if e.tier == tier]
            
            if len(tier_exp) < 10:
                continue  # Not enough data
            
            # Compute actual success rate
            actual_rate = sum(e.success for e in tier_exp) / len(tier_exp)
            target_rate = targets[tier]
            
            # Adjust threshold
            current_thresh = self.tier_thresholds[tier]
            
            if actual_rate < target_rate - 0.05:
                # Too many failures - increase threshold (be more selective)
                new_thresh = min(current_thresh + 0.05, 0.95)
            elif actual_rate > target_rate + 0.05:
                # Too few transfers - decrease threshold (be more aggressive)
                new_thresh = max(current_thresh - 0.05, 0.30)
            else:
                # On target - no change
                new_thresh = current_thresh
            
            if new_thresh != current_thresh:
                self.tier_thresholds[tier] = new_thresh
                self.stats['threshold_updates'] += 1
    
    def get_optimal_threshold(self, tier: str) -> float:
        """Get current optimal threshold for tier"""
        return self.tier_thresholds.get(tier, 0.70)
    
    def get_transfer_performance(self, transfer_type: str) -> Dict:
        """Get performance stats for specific transfer type"""
        
        type_exp = [e for e in self.experiences if e.transfer_type == transfer_type]
        
        if not type_exp:
            return {'sample_count': 0}
        
        return {
            'sample_count': len(type_exp),
            'success_rate': sum(e.success for e in type_exp) / len(type_exp),
            'avg_outcome_match': np.mean([e.outcome_match for e in type_exp]),
            'avg_similarity': np.mean([e.similarity for e in type_exp])
        }
    
    def get_statistics(self) -> Dict:
        """Get comprehensive meta-learning statistics"""
        
        if not self.experiences:
            return {
                'total_experiences': 0,
                'model_trained': False
            }
        
        # Overall stats
        overall_success = sum(e.success for e in self.experiences) / len(self.experiences)
        
        # Per-tier stats
        tier_stats = {}
        for tier in ['high', 'medium', 'low']:
            tier_exp = [e for e in self.experiences if e.tier == tier]
            if tier_exp:
                tier_stats[tier] = {
                    'count': len(tier_exp),
                    'success_rate': sum(e.success for e in tier_exp) / len(tier_exp),
                    'threshold': self.tier_thresholds[tier]
                }
        
        # Model performance
        prediction_accuracy = (
            self.stats['predictions_correct'] / self.stats['total_predictions']
            if self.stats['total_predictions'] > 0 else 0.0
        )
        
        return {
            'total_experiences': len(self.experiences),
            'overall_success_rate': overall_success,
            'model_trained': len(self.experiences) >= self.min_samples,
            'prediction_accuracy': prediction_accuracy,
            'total_predictions': self.stats['total_predictions'],
            'avg_prediction_confidence': self.stats['avg_prediction_confidence'],
            'tier_thresholds': self.tier_thresholds.copy(),
            'threshold_updates': self.stats['threshold_updates'],
            'tier_performance': tier_stats
        }
    
    def get_best_strategy(self, context: Dict) -> str:
        """
        Suggest best transfer strategy for context
        
        Returns: 'aggressive', 'moderate', or 'conservative'
        """
        
        if len(self.experiences) < self.min_samples:
            return 'moderate'  # Default
        
        # Find similar past experiences
        similar = [
            e for e in self.experiences
            if self.feature_extractor._contexts_similar(e.source_context, context, threshold=0.6)
        ]
        
        if not similar:
            return 'moderate'
        
        # If high success rate in similar contexts - be aggressive
        success_rate = sum(e.success for e in similar) / len(similar)
        
        if success_rate > 0.75:
            return 'aggressive'
        elif success_rate > 0.55:
            return 'moderate'
        else:
            return 'conservative'


# Example usage and testing
if __name__ == '__main__':
    # Create meta-learner
    meta = MetaLearner(min_samples=10)
    
    # Simulate some transfer experiences
    print("Simulating transfer experiences...\n")
    
    for i in range(50):
        source = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
        target = {
            'location': np.random.randint(0, 5),
            'energy_level': np.random.choice(['low', 'medium', 'high']),
            'task': np.random.choice(['navigate', 'fetch', 'clean'])
        }
        
        # Compute similarity
        sim_features = ContextFeatureExtractor.extract_similarity_features(source, target)
        similarity = sim_features['overall_similarity']
        
        # Determine transfer type and tier
        if similarity > 0.85:
            tier = 'high'
        elif similarity > 0.65:
            tier = 'medium'
        else:
            tier = 'low'
        
        transfer_type = f"{tier}_transfer"
        
        # Simulate success (higher similarity → higher success chance)
        success = np.random.random() < (0.3 + similarity * 0.6)
        outcome_match = similarity * 0.8 + np.random.random() * 0.2
        
        # Learn
        meta.learn_from_transfer(
            source, target, transfer_type, tier,
            gap_confidence=0.9, similarity=similarity,
            success=success, outcome_match=outcome_match
        )
    
    # Test prediction
    print("Testing prediction...\n")
    test_source = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
    test_target = {'location': 1, 'energy_level': 'low', 'task': 'fetch'}
    
    should, conf, reason = meta.should_transfer(
        test_source, test_target,
        'medium_transfer', 'medium',
        gap_confidence=0.9, similarity=0.67
    )
    
    print(f"Should transfer: {should}")
    print(f"Confidence: {conf:.2f}")
    print(f"Reason: {reason}\n")
    
    # Get statistics
    stats = meta.get_statistics()
    print("Meta-Learning Statistics:")
    print(f"  Total experiences: {stats['total_experiences']}")
    print(f"  Overall success rate: {stats['overall_success_rate']:.2%}")
    print(f"  Model trained: {stats['model_trained']}")
    print(f"  Prediction accuracy: {stats['prediction_accuracy']:.2%}")
    print(f"  Thresholds: {stats['tier_thresholds']}")