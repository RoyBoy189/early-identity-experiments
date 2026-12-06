"""
Enhanced Emergent Identity - Continuous Updates

Extends v1.0 identity with real-time continuous updates.

Research Foundation:
- Gallagher (2000): Philosophical conceptions of the self
- Rochat (2003): Five levels of self-awareness
- Metzinger (2003): Being No One - self-model theory
- Damasio (1999): The Feeling of What Happens
"""

import time
import numpy as np
from typing import Dict, List, Set
from collections import defaultdict

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from mercy_v1.identity.emergent_identity import EmergentIdentity
from mercy_v1.decision.decision_types import GapResolution
from mercy_v1_01.identity.SelfModel import SelfModel


class EnhancedEmergentIdentity(EmergentIdentity):
    """
    Enhanced identity with continuous real-time updates
    
    Key Innovation: Identity updates from EVERY experience, not just gaps
    
    Research Insight: Self-identity emerges from continuous integration
    of experiences (Damasio 1999), not discrete learning events
    
    Tracks:
    1. Vocabulary (words learned in context)
    2. Behavioral patterns (action preferences per context)
    3. Self-model (beliefs about own capabilities)
    4. Meta-knowledge (what types of situations are learnable)
    5. Temporal consistency (how stable is identity over time)
    """
    
    def __init__(self):
        """Initialize enhanced identity"""
        super().__init__()
        
        # Enhanced vocabulary tracking
        self.word_contexts = defaultdict(list)  # word -> contexts where used
        self.word_first_seen = {}  # word -> timestamp
        self.word_usage_count = defaultdict(int)  # word -> count
        
        # Behavioral patterns (context_type, action) -> count
        self.behavioral_patterns = defaultdict(int)
        
        # Self-model: beliefs about own capabilities (Phase 3)
        self.self_model_v1 = {}  # context_key -> capability_belief (v1.0 style)
        self.self_model = SelfModel(min_samples=5)  # Phase 3: Full self-model
        
        # Gap type learning
        self.gap_type_resolutions = defaultdict(list)
        
        # Temporal consistency tracking
        self.identity_snapshots = []  # Periodic snapshots for consistency
        self.snapshot_interval = 100  # Take snapshot every 100 experiences
        self.experience_count = 0
        
        # Statistics
        self.stats = {
            'total_experiences': 0,
            'vocabulary_growth': [],
            'consistency_over_time': []
        }
    
    def update_from_experience(self, context: Dict, action: int, 
                              outcome: Dict, feedback: Dict):
        """
        Update identity from EVERY experience (continuous)
        
        This is called on every step, not just gaps
        """
        
        self.experience_count += 1
        self.stats['total_experiences'] += 1
        
        # 1. Update vocabulary from feedback words
        if 'words' in feedback:
            for word in feedback['words']:
                self._update_vocabulary(word, context)
        
        # 2. Update behavioral patterns
        self._update_behavioral_pattern(context, action, outcome)
        
        # 3. Update self-models (both v1 and Phase 3)
        self._update_self_model(context, action, outcome)
        self.self_model.update(context, action, outcome)  # Phase 3 SelfModel
        
        # 4. Take periodic snapshot for consistency tracking
        if self.experience_count % self.snapshot_interval == 0:
            self._take_identity_snapshot()
    
    def update_from_gap_resolution(self, resolution: GapResolution):
        """
        Update identity from gap resolution (high-value learning)
        
        Gaps are special: they teach about learnable situations
        """
        
        # Base update from v1.0
        super().update_from_gap_resolution(resolution)
        
        # Track gap type learning
        gap_type = resolution.gap.gap_type
        self.gap_type_resolutions[gap_type].append(resolution)
        
        # Update vocabulary from gap
        if resolution.gap.intention and resolution.gap.intention.words:
            for word in resolution.gap.intention.words:
                self._update_vocabulary(word, resolution.gap.context)
        
        # Update self-model with gap learning
        self._update_self_model_from_gap(resolution)
    
    def _update_vocabulary(self, word: str, context: Dict):
        """Update vocabulary with context awareness"""
        
        word_lower = word.lower()
        
        # Add to vocabulary
        if word_lower not in self.vocabulary:
            self.vocabulary.add(word_lower)
            self.word_first_seen[word_lower] = time.time()
            self.word_usage_count[word_lower] = 1
            
            # Track vocabulary growth
            self.stats['vocabulary_growth'].append({
                'size': len(self.vocabulary),
                'timestamp': time.time()
            })
        else:
            self.word_usage_count[word_lower] += 1
        
        # Track context where word was used
        self.word_contexts[word_lower].append(context.copy())
    
    def _update_behavioral_pattern(self, context: Dict, action: int, outcome: Dict):
        """Update behavioral patterns from experience"""
        
        # Create context type key
        context_type = self._get_context_type(context)
        
        # Track pattern
        pattern_key = (context_type, action)
        self.behavioral_patterns[pattern_key] += 1
        
        # Weight by outcome (successful actions count more)
        if outcome.get('success', False):
            self.behavioral_patterns[pattern_key] += 1  # Double count successes
    
    def _update_self_model(self, context: Dict, action: int, outcome: Dict):
        """
        Update self-model: beliefs about own capabilities
        
        Self-model tracks: "In context X, I can/cannot do Y"
        """
        
        context_key = self._get_context_key(context)
        
        if context_key not in self.self_model_v1:
            self.self_model_v1[context_key] = {
                'preferred_action': action,
                'confidence': 0.5,
                'experiences': 1,
                'success_rate': 1.0 if outcome.get('success', False) else 0.0,
                'capabilities': set()
            }
        else:
            model = self.self_model_v1[context_key]
            model['experiences'] += 1
            
            # Update success rate (running average)
            success = 1.0 if outcome.get('success', False) else 0.0
            model['success_rate'] = (
                (model['success_rate'] * (model['experiences'] - 1) + success) /
                model['experiences']
            )
            
            # Update preferred action if this one worked better
            if success and model['success_rate'] > 0.6:
                model['preferred_action'] = action
                model['confidence'] = min(0.95, model['confidence'] + 0.05)
            
            # Track capabilities
            if success:
                model['capabilities'].add(f"action_{action}")
    
    def _update_self_model_from_gap(self, resolution: GapResolution):
        """Update self-model from gap resolution (high confidence)"""
        
        context_key = self._get_context_key(resolution.gap.context)
        
        if context_key not in self.self_model_v1:
            self.self_model_v1[context_key] = {
                'preferred_action': resolution.action,
                'confidence': 0.8,
                'experiences': 1,
                'success_rate': 1.0 if resolution.outcome.get('success', False) else 0.0,
                'capabilities': set()
            }
        else:
            model = self.self_model_v1[context_key]
            
            # Gap resolutions have high confidence
            model['preferred_action'] = resolution.action
            model['confidence'] = min(0.95, model['confidence'] + 0.15)
            
            # Add capability
            if resolution.outcome.get('success', False):
                model['capabilities'].add(f"learned_from_gap")
    
    def _take_identity_snapshot(self):
        """Take snapshot of current identity for consistency tracking"""
        
        snapshot = {
            'timestamp': time.time(),
            'vocabulary_size': len(self.vocabulary),
            'behavioral_patterns': dict(self.behavioral_patterns),
            'self_model_size': len(self.self_model_v1),
            'preferred_actions': self._get_preferred_actions()
        }
        
        self.identity_snapshots.append(snapshot)
        
        # Keep last 10 snapshots
        if len(self.identity_snapshots) > 10:
            self.identity_snapshots.pop(0)
        
        # Compute consistency
        if len(self.identity_snapshots) >= 2:
            consistency = self._compute_consistency()
            self.stats['consistency_over_time'].append(consistency)
    
    def _compute_consistency(self) -> float:
        """
        Compute behavioral consistency over time
        
        Measures: How stable are action preferences?
        """
        
        if len(self.identity_snapshots) < 2:
            return 0.0
        
        # Compare last two snapshots
        prev = self.identity_snapshots[-2]
        curr = self.identity_snapshots[-1]
        
        prev_actions = prev['preferred_actions']
        curr_actions = curr['preferred_actions']
        
        # Count how many preferences stayed the same
        if not prev_actions or not curr_actions:
            return 0.0
        
        common_contexts = set(prev_actions.keys()) & set(curr_actions.keys())
        
        if not common_contexts:
            return 0.0
        
        same_count = sum(
            1 for ctx in common_contexts
            if prev_actions[ctx] == curr_actions[ctx]
        )
        
        consistency = same_count / len(common_contexts)
        
        return consistency
    
    def _get_preferred_actions(self) -> Dict[str, int]:
        """Get preferred action for each context type"""
        
        preferred = {}
        
        # Group by context type
        context_patterns = defaultdict(lambda: defaultdict(int))
        
        for (context_type, action), count in self.behavioral_patterns.items():
            context_patterns[context_type][action] += count
        
        # Get most common action per context
        for context_type, actions in context_patterns.items():
            if actions:
                preferred[context_type] = max(actions.items(), key=lambda x: x[1])[0]
        
        return preferred
    
    def _get_context_type(self, context: Dict) -> str:
        """Get context type for pattern tracking"""
        return f"{context.get('energy_level', 'unknown')}_{context.get('task', 'unknown')}"
    
    def _get_context_key(self, context: Dict) -> str:
        """Get context key for self-model"""
        return f"{context.get('location', 0)}_{context.get('energy_level', 'unknown')}_{context.get('task', 'unknown')}"
    
    def get_metrics(self) -> Dict:
        """Get comprehensive identity metrics"""
        
        # Base metrics from v1.0
        base_metrics = super().get_metrics()
        
        # Enhanced metrics
        enhanced_metrics = {
            # Vocabulary
            'vocabulary_size': len(self.vocabulary),
            'vocabulary_diversity': len(self.word_contexts),  # Unique contexts
            'most_used_words': sorted(
                self.word_usage_count.items(),
                key=lambda x: x[1],
                reverse=True
            )[:5],
            
            # Behavioral patterns
            'behavioral_patterns_count': len(self.behavioral_patterns),
            'preferred_actions': self._get_preferred_actions(),
            
            # Self-model (v1 style)
            'self_model_coverage': len(self.self_model_v1),
            'avg_confidence': np.mean([
                m['confidence'] for m in self.self_model_v1.values()
            ]) if self.self_model_v1 else 0.0,
            'avg_success_rate': np.mean([
                m['success_rate'] for m in self.self_model_v1.values()
            ]) if self.self_model_v1 else 0.0,
            
            # Phase 3 SelfModel statistics
            'phase3_self_model': self.self_model.get_statistics(),
            
            # Consistency
            'consistency': self._compute_consistency() if len(self.identity_snapshots) >= 2 else 0.0,
            'consistency_trend': np.mean(self.stats['consistency_over_time'][-5:]) if self.stats['consistency_over_time'] else 0.0,
            
            # Gap learning
            'learnable_gap_types': [
                gap_type for gap_type, resolutions in self.gap_type_resolutions.items()
                if len(resolutions) >= 2
            ],
            
            # Temporal
            'total_experiences': self.stats['total_experiences'],
            'identity_age': time.time() - min(self.word_first_seen.values()) if self.word_first_seen else 0.0
        }
        
        # Merge with base metrics
        return {**base_metrics, **enhanced_metrics}
