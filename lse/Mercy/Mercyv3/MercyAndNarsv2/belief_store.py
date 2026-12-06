"""
BeliefStore - Storage and retrieval for beliefs with conflict resolution.

Uses inverted indices for fast queries and ConflictMatrix for resolution.
"""

import time
import numpy as np
from collections import defaultdict
from typing import Dict, List, Set, Optional, TYPE_CHECKING

from data_structures import Belief, BeliefType, BeliefSource
from conflict_matrix import ConflictMatrix

if TYPE_CHECKING:
    from churn_tracker import ChurnTracker


class BeliefStore:
    """
    Storage and retrieval for beliefs.

    Features:
    - Inverted indices for fast query
    - Conflict resolution via ConflictMatrix
    - Eviction with priority preservation
    - File-based invalidation for code beliefs
    - Optional ChurnTracker for stability monitoring
    """

    MAX_BELIEFS = 10000  # Increased to accommodate signatures + grounding mappings

    def __init__(self, churn_tracker: Optional['ChurnTracker'] = None):
        # Primary storage
        self.beliefs: Dict[str, Belief] = {}

        # Inverted indices for fast queries
        self.by_subject: Dict[str, Set[str]] = defaultdict(set)
        self.by_predicate: Dict[str, Set[str]] = defaultdict(set)
        self.by_object: Dict[str, Set[str]] = defaultdict(set)
        self.by_type: Dict[BeliefType, Set[str]] = defaultdict(set)
        self.by_file: Dict[str, Set[str]] = defaultdict(set)  # For code beliefs

        # Stability monitoring
        self.churn_tracker = churn_tracker

    def add(self, belief: Belief) -> Optional[Belief]:
        """
        Add or update a belief with conflict resolution.

        Uses ConflictMatrix for predicate-aware resolution.
        
        Special case: confidence == 0 means EXPLICIT REMOVAL.
        ConflictMatrix returns these to signal "delete this belief".

        Returns:
            The belief that's actually stored (might be existing if it won)
            None if the belief was explicitly removed
        """
        key = belief.key()
        now = time.time()
        belief.updated_at = now

        if key in self.beliefs:
            existing = self.beliefs[key]

            # Resolve conflict using ConflictMatrix
            winner = ConflictMatrix.resolve(existing, belief)
            
            # ─────────────────────────────────────────────────────────────
            # EXPLICIT REMOVAL: confidence == 0 means "delete this"
            # ─────────────────────────────────────────────────────────────
            if winner.confidence == 0:
                self._remove_from_indices(existing)
                del self.beliefs[key]
                # Track removal
                if self.churn_tracker:
                    self.churn_tracker.record_remove(existing)
                return None  # Signal that belief was removed

            if winner is belief:
                # Incoming won - replace
                self._remove_from_indices(existing)
                belief.created_at = existing.created_at  # Preserve creation time
                belief.use_count = existing.use_count
                self.beliefs[key] = belief
                self._add_to_indices(belief)
                # Track update
                if self.churn_tracker:
                    self.churn_tracker.record_update(existing, belief)
                return belief
            else:
                # Existing won (or merged) - return winner
                self.beliefs[key] = winner
                return winner
        else:
            # New belief - but check for 0 confidence (shouldn't add ghost beliefs)
            if belief.confidence == 0:
                return None  # Don't add beliefs that start dead
                
            belief.created_at = now
            self.beliefs[key] = belief
            self._add_to_indices(belief)
            # Track addition
            if self.churn_tracker:
                self.churn_tracker.record_add(belief)

            # Evict if over capacity
            if len(self.beliefs) > self.MAX_BELIEFS:
                self._evict_lowest_priority()

            return belief

    def get(self, key: str) -> Optional[Belief]:
        """Get belief by key."""
        return self.beliefs.get(key)

    def get_all(self) -> List[Belief]:
        """Get all beliefs."""
        return list(self.beliefs.values())

    def query(
        self,
        subject: str = None,
        predicate: str = None,
        object: str = None,
        belief_type: BeliefType = None,
        source: BeliefSource = None
    ) -> List[Belief]:
        """
        Query beliefs by pattern matching using inverted indices.

        All parameters are optional. Returns intersection of matching beliefs.
        """
        candidates = set(self.beliefs.keys())

        if subject:
            candidates &= self.by_subject.get(subject, set())
        if predicate:
            candidates &= self.by_predicate.get(predicate, set())
        if object:
            candidates &= self.by_object.get(object, set())
        if belief_type:
            candidates &= self.by_type.get(belief_type, set())

        results = [self.beliefs[k] for k in candidates]

        # Filter by source (not indexed)
        if source:
            results = [b for b in results if b.source == source]

        return results

    def get_active_goals(self) -> List[Belief]:
        """Get all active goal beliefs."""
        return [b for b in self.beliefs.values() if b.is_active_goal()]

    def get_code_beliefs(self, file_path: str = None) -> List[Belief]:
        """
        Get all beliefs from code analysis, optionally filtered by file.
        """
        if file_path:
            keys = self.by_file.get(file_path, set())
            return [self.beliefs[k] for k in keys if k in self.beliefs]
        else:
            # Filter by source
            return [b for b in self.beliefs.values()
                    if b.source == BeliefSource.CODE_ANALYSIS]

    def invalidate_file(self, file_path: str):
        """
        Remove all beliefs from a specific file.

        Used when file is deleted or before re-scanning.
        """
        keys_to_remove = list(self.by_file.get(file_path, set()))
        for key in keys_to_remove:
            self.remove(key)

    def remove(self, key: str):
        """Remove a belief by key."""
        if key not in self.beliefs:
            return

        belief = self.beliefs[key]
        self._remove_from_indices(belief)
        del self.beliefs[key]

    def count(self) -> int:
        """Get total number of beliefs."""
        return len(self.beliefs)

    def get_stats(self) -> Dict:
        """Get store statistics."""
        by_type_counts = {
            bt.value: len(keys)
            for bt, keys in self.by_type.items()
        }

        by_source_counts = defaultdict(int)
        for belief in self.beliefs.values():
            by_source_counts[belief.source.name] += 1

        return {
            "total_beliefs": len(self.beliefs),
            "by_type": by_type_counts,
            "by_source": dict(by_source_counts),
            "files_tracked": len(self.by_file),
            "capacity": self.MAX_BELIEFS,
            "usage_pct": (len(self.beliefs) / self.MAX_BELIEFS) * 100
        }

    # ═══════════════════════════════════════════════════════════════════════
    # INTERNAL METHODS
    # ═══════════════════════════════════════════════════════════════════════

    def _add_to_indices(self, belief: Belief):
        """Add belief to all inverted indices."""
        key = belief.key()
        self.by_subject[belief.subject].add(key)
        self.by_predicate[belief.predicate].add(key)
        self.by_object[belief.object].add(key)
        self.by_type[belief.belief_type].add(key)

        if belief.file_path:
            self.by_file[belief.file_path].add(key)

    def _remove_from_indices(self, belief: Belief):
        """Remove belief from all inverted indices."""
        key = belief.key()
        self.by_subject[belief.subject].discard(key)
        self.by_predicate[belief.predicate].discard(key)
        self.by_object[belief.object].discard(key)
        self.by_type[belief.belief_type].discard(key)

        if belief.file_path:
            self.by_file[belief.file_path].discard(key)

    def _evict_lowest_priority(self):
        """
        Evict belief with lowest priority score.

        Never evicts:
        - Active goals
        - User corrections
        """
        evictable = [
            b for b in self.beliefs.values()
            if not b.is_active_goal() and b.source != BeliefSource.USER_CORRECTION
        ]

        if not evictable:
            return

        # Compute eviction score (lower = more likely to evict)
        def eviction_score(b: Belief) -> float:
            # Source priority (normalized)
            source_score = ConflictMatrix.PRIORITY.get(b.source, 0) / 50

            # Recency (exponential decay with 1 hour half-life)
            age = time.time() - b.updated_at
            recency = np.exp(-age * np.log(2) / 3600)

            # Weighted combination
            return (
                source_score * 0.3 +
                b.confidence * 0.3 +
                recency * 0.4
            )

        # Find worst candidate
        worst = min(evictable, key=eviction_score)
        self.remove(worst.key())

    def __repr__(self):
        return f"BeliefStore({len(self.beliefs)} beliefs, {len(self.by_file)} files)"
