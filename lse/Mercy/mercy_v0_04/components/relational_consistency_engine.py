"""
Relational Consistency Engine for Mercy v0.04

This is the core innovation of Mercy v0.04 - tracks behavioral patterns
and provides relational stability metrics based on actual user interactions.
"""

import numpy as np
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from datetime import datetime
import hashlib


@dataclass
class BehavioralPattern:
    """Represents a behavioral pattern in the relational system"""
    context_signature: str
    context_vector: np.ndarray  # Store actual context vector for similarity
    response_tendency: Dict[str, float]
    reinforcement_count: int
    last_used: datetime
    stability_score: float
    pattern_type: str  # "core" or "contextual"
    creation_time: datetime
    usage_frequency: float = 0.0


class RelationalConsistencyEngine:
    """
    Core engine for tracking relational consistency through behavioral patterns.
    
    This engine maintains patterns of user interactions and system responses,
    providing stability metrics based on actual behavioral consistency rather
    than complex internal state measurements.
    """
    
    def __init__(self, config):
        self.config = config
        
        # Pattern storage
        self.core_patterns: Dict[str, BehavioralPattern] = {}
        self.contextual_patterns: Dict[str, BehavioralPattern] = {}
        self.pattern_stability_scores: Dict[str, float] = {}
        
        # Pattern consolidation parameters
        self.similarity_threshold = config.similarity_threshold
        self.consolidation_threshold = config.consolidation_threshold
        self.stability_decay = config.stability_decay
        self.merge_window = config.merge_window
        self.max_patterns = config.max_patterns
        self.pattern_decay_rate = config.pattern_decay_rate
        
        # Tracking
        self.total_interactions = 0
        self.pattern_merges = 0
        self.last_consolidation_cycle = 0
        
    def update_patterns(self, context: np.ndarray, response: Dict[str, float], 
                       feedback: Optional[float] = None) -> None:
        """
        Update behavioral patterns based on new interaction.
        
        Args:
            context: Encoded context vector
            response: System response probabilities
            feedback: User feedback (positive/negative)
        """
        self.total_interactions += 1
        
        # Create context signature
        context_sig = self._create_context_signature(context)
        
        # Find similar existing patterns
        similar_patterns = self._find_similar_patterns(context_sig, context)
        
        if similar_patterns:
            # Reinforce existing pattern
            pattern_id = similar_patterns[0]
            self._reinforce_pattern(pattern_id, response, feedback)
        else:
            # Create new pattern
            self._create_new_pattern(context_sig, context, response, feedback)
        
        # Update stability scores
        self._update_stability_scores()
        
        # Periodic consolidation with safety checks
        if self.total_interactions % self.merge_window == 0:
            self._safe_consolidate_patterns()
        
        # Also promote patterns every cycle (not just during consolidation)
        self._promote_stable_patterns()
    
    def get_relational_stability(self) -> float:
        """
        Calculate relational stability based on pattern consistency.
        
        Returns:
            Stability score between 0.0 and 1.0
        """
        if not self.pattern_stability_scores:
            return 0.5  # Neutral stability for new system
        
        # Calculate weighted average of pattern stability scores
        total_stability = 0.0
        total_weight = 0.0
        
        for pattern_id, stability in self.pattern_stability_scores.items():
            # Weight by pattern usage frequency
            if pattern_id in self.core_patterns:
                weight = self.core_patterns[pattern_id].reinforcement_count
            elif pattern_id in self.contextual_patterns:
                weight = self.contextual_patterns[pattern_id].reinforcement_count
            else:
                weight = 1.0
            
            total_stability += stability * weight
            total_weight += weight
        
        if total_weight == 0:
            return 0.1  # Minimum stability floor
        
        stability = total_stability / total_weight
        
        # Apply minimum stability floor to prevent complete collapse
        stability = max(0.05, stability)  # Minimum 5% stability
        
        # Apply pattern count penalty (too many patterns = instability)
        pattern_count_penalty = min(0.1, len(self.contextual_patterns) / 1000.0)
        stability = max(0.05, stability - pattern_count_penalty)
        
        return max(0.05, min(1.0, stability))
    
    def get_pattern_count(self) -> int:
        """Get total number of behavioral patterns"""
        return len(self.core_patterns) + len(self.contextual_patterns)
    
    def get_core_pattern_count(self) -> int:
        """Get number of core patterns"""
        return len(self.core_patterns)
    
    def get_contextual_pattern_count(self) -> int:
        """Get number of contextual patterns"""
        return len(self.contextual_patterns)
    
    def _create_context_signature(self, context: np.ndarray) -> str:
        """Create deterministic signature for context"""
        # Normalize context to ensure consistent signatures
        normalized = context / (np.linalg.norm(context) + 1e-8)
        
        # Create deterministic hash
        context_str = ','.join([f"{x:.6f}" for x in normalized])
        return hashlib.md5(context_str.encode()).hexdigest()[:16]
    
    def _find_similar_patterns(self, context_sig: str, context: np.ndarray) -> List[str]:
        """Find patterns similar to the given context"""
        similar_patterns = []
        
        # Check core patterns
        for pattern_id, pattern in self.core_patterns.items():
            similarity = self._calculate_context_similarity(context_sig, pattern.context_signature, context)
            if similarity >= self.similarity_threshold:
                similar_patterns.append(pattern_id)
        
        # Check contextual patterns
        for pattern_id, pattern in self.contextual_patterns.items():
            similarity = self._calculate_context_similarity(context_sig, pattern.context_signature, context)
            if similarity >= self.similarity_threshold:
                similar_patterns.append(pattern_id)
        
        return similar_patterns
    
    def _calculate_context_similarity(self, sig1: str, sig2: str, context: np.ndarray) -> float:
        """
        Calculate similarity between contexts using cosine similarity.
        
        This provides graduated similarity scores rather than binary matching.
        """
        # Exact signature match
        if sig1 == sig2:
            return 1.0
        
        # Find the stored context vector for sig2
        stored_context = None
        if sig2 in self.core_patterns:
            stored_context = self.core_patterns[sig2].context_vector
        elif sig2 in self.contextual_patterns:
            stored_context = self.contextual_patterns[sig2].context_vector
        
        if stored_context is None:
            return 0.0
        
        # Calculate cosine similarity
        try:
            # Ensure both vectors are normalized
            context_norm = context / (np.linalg.norm(context) + 1e-8)
            stored_norm = stored_context / (np.linalg.norm(stored_context) + 1e-8)
            
            # Cosine similarity
            similarity = np.dot(context_norm, stored_norm)
            return max(0.0, similarity)  # Ensure non-negative
        except:
            return 0.0
    
    def _reinforce_pattern(self, pattern_id: str, response: Dict[str, float], 
                          feedback: Optional[float]) -> None:
        """Reinforce an existing pattern with new interaction"""
        pattern = None
        if pattern_id in self.core_patterns:
            pattern = self.core_patterns[pattern_id]
        elif pattern_id in self.contextual_patterns:
            pattern = self.contextual_patterns[pattern_id]
        
        if pattern is None:
            return
        
        # Update reinforcement count
        pattern.reinforcement_count += 1
        pattern.last_used = datetime.now()
        
        # Update response tendency with stability-weighted learning rate
        # More stable patterns learn more slowly to prevent destabilization
        base_alpha = 0.1
        stability_factor = self.pattern_stability_scores.get(pattern_id, 0.5)
        # High stability (0.8+) reduces learning rate, low stability (0.2-) increases it
        alpha = base_alpha * (2.0 - stability_factor)  # Range: 0.1 to 0.19
        
        for action, prob in response.items():
            if action in pattern.response_tendency:
                pattern.response_tendency[action] = (
                    (1 - alpha) * pattern.response_tendency[action] + 
                    alpha * prob
                )
            else:
                pattern.response_tendency[action] = prob
        
        # Update stability score based on feedback
        if feedback is not None:
            # Positive feedback increases stability, negative decreases it
            stability_change = feedback * 0.1
            if pattern_id in self.pattern_stability_scores:
                self.pattern_stability_scores[pattern_id] = min(1.0, 
                    self.pattern_stability_scores[pattern_id] + stability_change)
    
    def _create_new_pattern(self, context_sig: str, context: np.ndarray, 
                           response: Dict[str, float], feedback: Optional[float]) -> None:
        """Create a new behavioral pattern"""
        # Determine pattern type based on context characteristics
        pattern_type = "contextual"  # Start as contextual, promote to core later
        
        pattern = BehavioralPattern(
            context_signature=context_sig,
            context_vector=context.copy(),  # Store the context vector
            response_tendency=response.copy(),
            reinforcement_count=1,
            last_used=datetime.now(),
            stability_score=0.5,  # Initial neutral stability
            pattern_type=pattern_type,
            creation_time=datetime.now(),
            usage_frequency=1.0
        )
        
        # Store pattern
        if pattern_type == "core":
            self.core_patterns[context_sig] = pattern
        else:
            self.contextual_patterns[context_sig] = pattern
        
        # Initialize stability score
        self.pattern_stability_scores[context_sig] = 0.5
        
        # Enforce maximum pattern limit
        self._enforce_pattern_limit()
    
    def _update_stability_scores(self) -> None:
        """Update stability scores for all patterns with balanced weighting"""
        current_time = datetime.now()
        
        # Update core patterns
        for pattern_id, pattern in self.core_patterns.items():
            # Calculate usage-based boost (primary factor)
            usage_boost = min(0.4, pattern.reinforcement_count * 0.05)  # Increased boost
            
            # Calculate time-based decay (secondary factor)
            cycles_since_last_use = self.total_interactions - pattern.reinforcement_count
            time_decay_factor = max(0.8, 0.999 ** cycles_since_last_use)  # Less aggressive decay
            
            # Apply changes with usage boost as primary factor
            current_stability = self.pattern_stability_scores.get(pattern_id, 0.5)
            new_stability = (current_stability * time_decay_factor + usage_boost) / 2.0
            self.pattern_stability_scores[pattern_id] = max(0.1, min(1.0, new_stability))
        
        # Update contextual patterns
        for pattern_id, pattern in self.contextual_patterns.items():
            # Calculate usage-based boost (primary factor)
            usage_boost = min(0.4, pattern.reinforcement_count * 0.05)  # Increased boost
            
            # Calculate time-based decay (secondary factor)
            cycles_since_last_use = self.total_interactions - pattern.reinforcement_count
            time_decay_factor = max(0.8, 0.999 ** cycles_since_last_use)  # Less aggressive decay
            
            # Apply changes with usage boost as primary factor
            current_stability = self.pattern_stability_scores.get(pattern_id, 0.5)
            new_stability = (current_stability * time_decay_factor + usage_boost) / 2.0
            self.pattern_stability_scores[pattern_id] = max(0.1, min(1.0, new_stability))
    
    def _consolidate_patterns(self) -> None:
        """Consolidate similar patterns to prevent fragmentation"""
        patterns_to_merge = []
        
        # Find mergeable contextual patterns
        contextual_ids = list(self.contextual_patterns.keys())
        for i, pattern_id1 in enumerate(contextual_ids):
            for pattern_id2 in contextual_ids[i+1:]:
                # Check if both patterns still exist before accessing them
                if pattern_id1 not in self.contextual_patterns or pattern_id2 not in self.contextual_patterns:
                    continue
                    
                pattern1 = self.contextual_patterns[pattern_id1]
                pattern2 = self.contextual_patterns[pattern_id2]
                
                # Check if patterns are similar enough to merge
                if self._patterns_mergeable(pattern1, pattern2):
                    patterns_to_merge.append((pattern_id1, pattern_id2))
        
        # Merge patterns
        for pattern_id1, pattern_id2 in patterns_to_merge:
            # Double-check patterns still exist before merging
            if pattern_id1 in self.contextual_patterns and pattern_id2 in self.contextual_patterns:
                self._merge_patterns(pattern_id1, pattern_id2)
                self.pattern_merges += 1
        
        # Promote stable contextual patterns to core patterns
        self._promote_stable_patterns()
    
    def _safe_consolidate_patterns(self) -> None:
        """Safe pattern consolidation with proper merging and stability management"""
        if len(self.contextual_patterns) < 2:
            return  # Need at least 2 patterns to consolidate
        
        # Step 1: Promote stable patterns to core patterns
        self._promote_stable_patterns()
        
        # Step 2: Find patterns to merge (similar response tendencies)
        patterns_to_merge = []
        pattern_ids = list(self.contextual_patterns.keys())
        
        for i, pattern_id1 in enumerate(pattern_ids):
            if pattern_id1 not in self.contextual_patterns:
                continue
            pattern1 = self.contextual_patterns[pattern_id1]
            
            for pattern_id2 in pattern_ids[i+1:]:
                if pattern_id2 not in self.contextual_patterns:
                    continue
                pattern2 = self.contextual_patterns[pattern_id2]
                
                # Check if patterns can be merged
                if self._patterns_mergeable(pattern1, pattern2):
                    patterns_to_merge.append((pattern_id1, pattern_id2))
                    break  # Only merge one pair per pattern
        
        # Step 3: Perform merges with safety checks
        for pattern_id1, pattern_id2 in patterns_to_merge:
            if (pattern_id1 in self.contextual_patterns and 
                pattern_id2 in self.contextual_patterns):
                self._merge_patterns(pattern_id1, pattern_id2)
        
        # Step 4: Clean up very weak patterns
        patterns_to_remove = []
        for pattern_id, pattern in self.contextual_patterns.items():
            if (pattern.reinforcement_count < 3 and
                self.pattern_stability_scores.get(pattern_id, 0) < 0.1):
                patterns_to_remove.append(pattern_id)
        
        for pattern_id in patterns_to_remove:
            if pattern_id in self.contextual_patterns:
                del self.contextual_patterns[pattern_id]
            if pattern_id in self.pattern_stability_scores:
                del self.pattern_stability_scores[pattern_id]
    
    def _simple_consolidate_patterns(self) -> None:
        """Simplified pattern consolidation that avoids KeyError issues"""
        # Just promote stable patterns without merging for now
        self._promote_stable_patterns()

        # Simple cleanup: remove very old, unused patterns
        patterns_to_remove = []
        for pattern_id, pattern in self.contextual_patterns.items():
            if (pattern.reinforcement_count < 2 and
                self.pattern_stability_scores.get(pattern_id, 0) < 0.2):
                patterns_to_remove.append(pattern_id)

        for pattern_id in patterns_to_remove:
            if pattern_id in self.contextual_patterns:
                del self.contextual_patterns[pattern_id]
            if pattern_id in self.pattern_stability_scores:
                del self.pattern_stability_scores[pattern_id]
    
    def _patterns_mergeable(self, pattern1: BehavioralPattern, pattern2: BehavioralPattern) -> bool:
        """Check if two patterns can be merged"""
        # Defensive checks
        if not hasattr(pattern1, 'response_tendency') or not hasattr(pattern2, 'response_tendency'):
            return False
        if pattern1.response_tendency is None or pattern2.response_tendency is None:
            return False
            
        # Check response tendency similarity
        response_similarity = self._calculate_response_similarity(
            pattern1.response_tendency, pattern2.response_tendency)
        
        return response_similarity >= self.consolidation_threshold
    
    def _calculate_response_similarity(self, response1: Dict[str, float], 
                                    response2: Dict[str, float]) -> float:
        """Calculate similarity between response tendencies"""
        # Defensive checks
        if response1 is None or response2 is None:
            return 0.0
        if not isinstance(response1, dict) or not isinstance(response2, dict):
            return 0.0
            
        all_actions = set(response1.keys()) | set(response2.keys())
        
        if not all_actions:
            return 1.0
        
        total_diff = 0.0
        for action in all_actions:
            prob1 = response1.get(action, 0.0)
            prob2 = response2.get(action, 0.0)
            total_diff += abs(prob1 - prob2)
        
        # Convert difference to similarity (0-1 scale)
        max_diff = len(all_actions)  # Maximum possible difference
        similarity = 1.0 - (total_diff / max_diff)
        return max(0.0, similarity)
    
    def _merge_patterns(self, pattern_id1: str, pattern_id2: str) -> None:
        """Merge two similar patterns"""
        # Defensive checks in case patterns were modified between selection and merge
        if pattern_id1 == pattern_id2:
            return
        if pattern_id1 not in self.contextual_patterns or pattern_id2 not in self.contextual_patterns:
            return

        pattern1 = self.contextual_patterns.get(pattern_id1)
        pattern2 = self.contextual_patterns.get(pattern_id2)
        if pattern1 is None or pattern2 is None:
            return
        
        # Create merged pattern with averaged context vector
        merged_context_vector = (pattern1.context_vector + pattern2.context_vector) / 2
        
        merged_pattern = BehavioralPattern(
            context_signature=pattern_id1,  # Keep first pattern's signature
            context_vector=merged_context_vector,  # Average of both context vectors
            response_tendency=self._merge_response_tendencies(
                pattern1.response_tendency, pattern2.response_tendency),
            reinforcement_count=pattern1.reinforcement_count + pattern2.reinforcement_count,
            last_used=max(pattern1.last_used, pattern2.last_used),
            stability_score=max(pattern1.stability_score, pattern2.stability_score),
            pattern_type="contextual",
            creation_time=min(pattern1.creation_time, pattern2.creation_time),
            usage_frequency=(pattern1.usage_frequency + pattern2.usage_frequency) / 2
        )
        
        # Replace first pattern with merged pattern (with final safety check)
        if pattern_id1 in self.contextual_patterns:
            self.contextual_patterns[pattern_id1] = merged_pattern
        
        # Remove second pattern (with safety check)
        if pattern_id2 in self.contextual_patterns:
            del self.contextual_patterns[pattern_id2]
        if pattern_id2 in self.pattern_stability_scores:
            del self.pattern_stability_scores[pattern_id2]
    
    def _merge_response_tendencies(self, response1: Dict[str, float], 
                                  response2: Dict[str, float]) -> Dict[str, float]:
        """Merge two response tendency dictionaries"""
        merged = {}
        all_actions = set(response1.keys()) | set(response2.keys())
        
        for action in all_actions:
            prob1 = response1.get(action, 0.0)
            prob2 = response2.get(action, 0.0)
            # Weighted average based on reinforcement counts
            merged[action] = (prob1 + prob2) / 2
        
        return merged
    
    def _promote_stable_patterns(self) -> None:
        """Promote stable contextual patterns to core patterns"""
        patterns_to_promote = []
        
        for pattern_id, pattern in self.contextual_patterns.items():
            if (pattern.reinforcement_count >= 3 and 
                self.pattern_stability_scores.get(pattern_id, 0) >= 0.25):
                patterns_to_promote.append(pattern_id)
        
        for pattern_id in patterns_to_promote:
            pattern = self.contextual_patterns[pattern_id]
            pattern.pattern_type = "core"
            self.core_patterns[pattern_id] = pattern
            del self.contextual_patterns[pattern_id]
    
    def _enforce_pattern_limit(self) -> None:
        """Enforce maximum pattern limit by removing least stable patterns"""
        total_patterns = len(self.core_patterns) + len(self.contextual_patterns)
        
        if total_patterns <= self.max_patterns:
            return
        
        patterns_to_remove = total_patterns - self.max_patterns
        
        # Collect all patterns with their stability scores
        all_patterns = []
        
        # Add contextual patterns (lower priority)
        for pattern_id, pattern in self.contextual_patterns.items():
            stability = self.pattern_stability_scores.get(pattern_id, 0)
            all_patterns.append((pattern_id, "contextual", stability, pattern))
        
        # Add core patterns (higher priority, but can still be removed if very unstable)
        for pattern_id, pattern in self.core_patterns.items():
            stability = self.pattern_stability_scores.get(pattern_id, 0)
            # Core patterns need to be very unstable (stability < 0.2) to be removed
            if stability < 0.2:
                all_patterns.append((pattern_id, "core", stability, pattern))
        
        # Sort by stability (least stable first)
        all_patterns.sort(key=lambda x: x[2])
        
        # Remove least stable patterns
        removed_count = 0
        for pattern_id, pattern_type, stability, pattern in all_patterns:
            if removed_count >= patterns_to_remove:
                break
                
            if pattern_type == "contextual":
                del self.contextual_patterns[pattern_id]
            elif pattern_type == "core":
                del self.core_patterns[pattern_id]
            
            if pattern_id in self.pattern_stability_scores:
                del self.pattern_stability_scores[pattern_id]
            
            removed_count += 1
    
    def get_statistics(self) -> Dict[str, any]:
        """Get comprehensive statistics about the relational system"""
        return {
            'total_interactions': self.total_interactions,
            'total_patterns': self.get_pattern_count(),
            'core_patterns': self.get_core_pattern_count(),
            'contextual_patterns': self.get_contextual_pattern_count(),
            'relational_stability': self.get_relational_stability(),
            'pattern_merges': self.pattern_merges,
            'avg_stability_score': np.mean(list(self.pattern_stability_scores.values())) if self.pattern_stability_scores else 0.0,
            'stability_variance': np.var(list(self.pattern_stability_scores.values())) if self.pattern_stability_scores else 0.0
        }
    
    def consolidate_patterns_during_silence(self) -> None:
        """Special consolidation method for silence periods"""
        # More aggressive pattern consolidation
        original_threshold = self.consolidation_threshold
        self.consolidation_threshold = 0.7  # Higher threshold for silence consolidation
        
        # Perform consolidation
        self._consolidate_patterns()
        
        # Restore original threshold
        self.consolidation_threshold = original_threshold
        
        # Reset stability weights to prevent fragmentation
        for pattern_id in self.pattern_stability_scores:
            self.pattern_stability_scores[pattern_id] = max(0.3, 
                self.pattern_stability_scores[pattern_id] * 0.9)
