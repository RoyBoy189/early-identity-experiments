"""
Consolidation - Belief merging with groundedness gating for MERCY V4.

Implements:
- Groundedness-gated consolidation (Section 5.1 step 4, Section 5.2)
- Adaptive threshold based on frustration
- Similarity-based belief merging
- Prevents runaway synthetic belief generation

Based on MERCY_V4_Complete.docx Section 5
"""

from typing import List, Optional, Dict, Tuple
from dataclasses import dataclass
import time

from belief_store import BeliefStore
from data_structures import Belief, BeliefSource, BeliefType


# ═══════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class ConsolidationConfig:
    """Configuration for consolidation."""

    # Groundedness gating (Section 5.2)
    base_groundedness_threshold: float = 0.7  # G >= this to consolidate
    min_groundedness_floor: float = 0.1  # G never drops below this (INV-G1)

    # Adaptive threshold
    frustration_high_threshold: float = 0.8  # When frustration > this, increase threshold
    frustration_boost: float = 0.1  # How much to increase threshold

    # Similarity thresholds
    min_similarity: float = 0.7  # Beliefs must be this similar to merge
    max_beliefs_per_consolidation: int = 100  # Limit per cycle

    # Telemetry
    emit_events: bool = True


# ═══════════════════════════════════════════════════════════════════════════
# GROUNDEDNESS CALCULATOR
# ═══════════════════════════════════════════════════════════════════════════


class GroundednessCalculator:
    """
    Calculates groundedness ratio for belief store.

    From Section 5.2:
    G = |{b : b.source = CODE_ANALYSIS}| / |B|

    Invariant (Section 7.4):
    INV-G1: G = CODE_ANALYSIS / (CODE_ANALYSIS + INFERRED) >= 0.1
    """

    @staticmethod
    def compute_groundedness(belief_store: BeliefStore) -> float:
        """
        Compute groundedness ratio.

        G = |{b : b.source = CODE_ANALYSIS}| / |B|

        Args:
            belief_store: BeliefStore to analyze

        Returns:
            Groundedness ratio (0-1)
        """
        if len(belief_store.beliefs) == 0:
            return 1.0  # Empty store is considered grounded

        code_analysis_count = sum(
            1 for b in belief_store.beliefs.values()
            if b.source == BeliefSource.CODE_ANALYSIS
        )

        return code_analysis_count / len(belief_store.beliefs)

    @staticmethod
    def validate_groundedness_floor(belief_store: BeliefStore, min_floor: float = 0.1) -> bool:
        """
        Validate INV-G1: G >= 0.1.

        Args:
            belief_store: BeliefStore to check
            min_floor: Minimum groundedness floor

        Returns:
            True if invariant holds
        """
        g = GroundednessCalculator.compute_groundedness(belief_store)
        return g >= min_floor


# ═══════════════════════════════════════════════════════════════════════════
# BELIEF SIMILARITY
# ═══════════════════════════════════════════════════════════════════════════


class BeliefSimilarity:
    """
    Computes similarity between beliefs for consolidation.

    Uses partial order on beliefs (Section 2.6):
    b1 ≤ b2 iff b1 is subsumed by b2

    Example: "user dislikes async" subsumes "user rejected async in main.py"
    """

    @staticmethod
    def compute_similarity(b1: Belief, b2: Belief) -> float:
        """
        Compute similarity between two beliefs.

        Similarity factors:
        - Subject match (0.4 weight)
        - Predicate match (0.4 weight)
        - Object match (0.2 weight)

        Args:
            b1: First belief
            b2: Second belief

        Returns:
            Similarity score (0-1)
        """
        if b1.key() == b2.key():
            return 1.0  # Identical

        score = 0.0

        # Subject similarity
        if b1.subject == b2.subject:
            score += 0.4
        elif BeliefSimilarity._is_similar_text(b1.subject, b2.subject):
            score += 0.2

        # Predicate similarity
        if b1.predicate == b2.predicate:
            score += 0.4
        elif BeliefSimilarity._is_related_predicate(b1.predicate, b2.predicate):
            score += 0.2

        # Object similarity
        if b1.object == b2.object:
            score += 0.2
        elif BeliefSimilarity._is_similar_text(b1.object, b2.object):
            score += 0.1

        return score

    @staticmethod
    def _is_similar_text(text1: str, text2: str) -> bool:
        """Check if two text strings are similar."""
        # Simple check: one contains the other
        return text1 in text2 or text2 in text1

    @staticmethod
    def _is_related_predicate(pred1: str, pred2: str) -> bool:
        """Check if two predicates are related."""
        related_groups = [
            {"likes", "prefers", "wants"},
            {"dislikes", "rejects", "avoids"},
            {"is", "has", "contains"},
        ]

        for group in related_groups:
            if pred1 in group and pred2 in group:
                return True

        return False

    @staticmethod
    def find_similar_beliefs(
        target: Belief,
        candidates: List[Belief],
        min_similarity: float = 0.7
    ) -> List[Tuple[Belief, float]]:
        """
        Find beliefs similar to target.

        Args:
            target: Belief to compare against
            candidates: List of candidate beliefs
            min_similarity: Minimum similarity threshold

        Returns:
            List of (belief, similarity) tuples
        """
        similar = []

        for candidate in candidates:
            if candidate.key() == target.key():
                continue  # Skip self

            similarity = BeliefSimilarity.compute_similarity(target, candidate)
            if similarity >= min_similarity:
                similar.append((candidate, similarity))

        # Sort by similarity (highest first)
        similar.sort(key=lambda x: x[1], reverse=True)
        return similar


# ═══════════════════════════════════════════════════════════════════════════
# BELIEF MERGER
# ═══════════════════════════════════════════════════════════════════════════


class BeliefMerger:
    """
    Merges similar beliefs into consolidated form.

    Computes join b1 ∨ b2 (Section 2.6).
    """

    @staticmethod
    def merge(b1: Belief, b2: Belief) -> Belief:
        """
        Merge two beliefs into their join.

        The merged belief:
        - Uses the triple from the higher-precedence source
        - Confidence is max of the two
        - Metadata is combined

        Args:
            b1: First belief
            b2: Second belief

        Returns:
            Merged belief
        """
        # Choose the higher precedence belief as base
        if b1.source.value >= b2.source.value:
            base = b1
            other = b2
        else:
            base = b2
            other = b1

        # Create merged belief
        merged = Belief(
            subject=base.subject,
            predicate=base.predicate,
            object=base.object,
            confidence=max(b1.confidence, b2.confidence),
            source=base.source,
            belief_type=base.belief_type,
            file_path=base.file_path,
            metadata={
                **base.metadata,
                "merged_from": [b1.key(), b2.key()],
                "merged_at": time.time()
            }
        )

        # Preserve creation time from earliest
        merged.created_at = min(b1.created_at, b2.created_at)

        # Use most recent update time
        merged.updated_at = max(b1.updated_at, b2.updated_at)

        # Combine use counts
        merged.use_count = b1.use_count + b2.use_count

        return merged


# ═══════════════════════════════════════════════════════════════════════════
# CONSOLIDATION - MAIN COMPONENT
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class ConsolidationResult:
    """Result of consolidation operation."""
    beliefs_merged: int
    beliefs_removed: int
    groundedness_before: float
    groundedness_after: float
    allowed: bool  # Was consolidation allowed (gated)?
    reason: str


class Consolidation:
    """
    Belief consolidation with groundedness gating.

    From Section 5.1 step 4:
    - Consolidation: O(|B|²) similarity checks, gated by groundedness

    From Section 5.2:
    G = |{b : b.source = CODE_ANALYSIS}| / |B|
    Consolidation only runs when G >= G_threshold (adaptive)

    This prevents runaway synthetic belief generation.

    Invariants (Section 7.4):
    - INV-G1: G >= 0.1 (groundedness floor)
    - INV-G2: Consolidation only when G >= G_threshold

    Usage:
        consolidation = Consolidation(belief_store)
        result = consolidation.consolidate(frustration_level=0.5)

        if result.allowed:
            print(f"Merged {result.beliefs_merged} beliefs")
        else:
            print(f"Skipped: {result.reason}")
    """

    def __init__(
        self,
        belief_store: BeliefStore,
        config: Optional[ConsolidationConfig] = None
    ):
        self.belief_store = belief_store
        self.config = config or ConsolidationConfig()

        # Statistics
        self.total_consolidations = 0
        self.total_beliefs_merged = 0
        self.total_beliefs_removed = 0
        self.consolidations_skipped = 0

    # ───────────────────────────────────────────────────────────────────────
    # ADAPTIVE THRESHOLD
    # ───────────────────────────────────────────────────────────────────────

    def adaptive_threshold(self, frustration_level: float = 0.0) -> float:
        """
        Compute adaptive groundedness threshold (Section 5.2).

        From test T16:
        Threshold increases with frustration to prevent churn.

        Args:
            frustration_level: Current frustration level (0-1)

        Returns:
            Adaptive threshold
        """
        base = self.config.base_groundedness_threshold

        if frustration_level > self.config.frustration_high_threshold:
            # Boost threshold when frustrated
            return min(1.0, base + self.config.frustration_boost)

        return base

    # ───────────────────────────────────────────────────────────────────────
    # CONSOLIDATION
    # ───────────────────────────────────────────────────────────────────────

    def consolidate(self, frustration_level: float = 0.0) -> ConsolidationResult:
        """
        Consolidate similar beliefs if groundedness allows.

        Steps:
        1. Compute current groundedness G
        2. Check if G >= adaptive_threshold (INV-G2)
        3. If allowed, find and merge similar beliefs
        4. Validate groundedness floor (INV-G1)

        Args:
            frustration_level: Current frustration level (0-1)

        Returns:
            ConsolidationResult
        """
        self.total_consolidations += 1

        # Step 1: Compute groundedness
        g_before = GroundednessCalculator.compute_groundedness(self.belief_store)
        threshold = self.adaptive_threshold(frustration_level)

        # Step 2: Check gating (INV-G2)
        if g_before < threshold:
            self.consolidations_skipped += 1
            return ConsolidationResult(
                beliefs_merged=0,
                beliefs_removed=0,
                groundedness_before=g_before,
                groundedness_after=g_before,
                allowed=False,
                reason=f"Groundedness too low: G={g_before:.2f} < threshold={threshold:.2f}"
            )

        # Step 3: Find and merge similar beliefs
        beliefs_merged, beliefs_removed = self._consolidate_similar_beliefs()

        # Step 4: Compute new groundedness
        g_after = GroundednessCalculator.compute_groundedness(self.belief_store)

        # Validate groundedness floor (INV-G1)
        assert g_after >= self.config.min_groundedness_floor, \
            f"INV-G1 violated: G={g_after} < floor={self.config.min_groundedness_floor}"

        # Update statistics
        self.total_beliefs_merged += beliefs_merged
        self.total_beliefs_removed += beliefs_removed

        return ConsolidationResult(
            beliefs_merged=beliefs_merged,
            beliefs_removed=beliefs_removed,
            groundedness_before=g_before,
            groundedness_after=g_after,
            allowed=True,
            reason=f"Consolidation completed: G={g_after:.2f}"
        )

    def _consolidate_similar_beliefs(self) -> Tuple[int, int]:
        """
        Find and merge similar beliefs.

        Returns:
            (beliefs_merged, beliefs_removed)
        """
        beliefs_list = list(self.belief_store.beliefs.values())
        merged_count = 0
        removed_count = 0
        processed_keys = set()

        for i, belief in enumerate(beliefs_list):
            if belief.key() in processed_keys:
                continue

            # Don't consolidate CODE_ANALYSIS beliefs (they're grounded)
            if belief.source == BeliefSource.CODE_ANALYSIS:
                continue

            # Don't consolidate active goals
            if belief.is_active_goal():
                continue

            # Find similar beliefs
            candidates = beliefs_list[i + 1:]
            similar = BeliefSimilarity.find_similar_beliefs(
                belief,
                candidates,
                self.config.min_similarity
            )

            if similar:
                # Merge with most similar
                most_similar, similarity = similar[0]

                # Create merged belief
                merged = BeliefMerger.merge(belief, most_similar)

                # Remove originals
                b1_key = belief.key()
                b2_key = most_similar.key()

                if b1_key in self.belief_store.beliefs:
                    del self.belief_store.beliefs[b1_key]
                    removed_count += 1

                if b2_key in self.belief_store.beliefs:
                    del self.belief_store.beliefs[b2_key]
                    removed_count += 1

                # Add merged
                self.belief_store.add(merged)
                merged_count += 1

                # Mark as processed
                processed_keys.add(b1_key)
                processed_keys.add(b2_key)

                # Limit per consolidation
                if merged_count >= self.config.max_beliefs_per_consolidation:
                    break

        return merged_count, removed_count

    # ───────────────────────────────────────────────────────────────────────
    # STATISTICS
    # ───────────────────────────────────────────────────────────────────────

    def get_stats(self) -> Dict:
        """Get consolidation statistics."""
        g = GroundednessCalculator.compute_groundedness(self.belief_store)

        return {
            "total_consolidations": self.total_consolidations,
            "total_beliefs_merged": self.total_beliefs_merged,
            "total_beliefs_removed": self.total_beliefs_removed,
            "consolidations_skipped": self.consolidations_skipped,
            "current_groundedness": g,
            "groundedness_floor": self.config.min_groundedness_floor
        }


# ═══════════════════════════════════════════════════════════════════════════
# FACTORY FUNCTION
# ═══════════════════════════════════════════════════════════════════════════


def create_consolidation(
    belief_store: BeliefStore,
    base_threshold: float = 0.7,
    min_similarity: float = 0.7
) -> Consolidation:
    """
    Create a Consolidation instance with custom configuration.

    Args:
        belief_store: BeliefStore to consolidate
        base_threshold: Base groundedness threshold
        min_similarity: Minimum similarity for merging

    Returns:
        Configured Consolidation instance
    """
    config = ConsolidationConfig(
        base_groundedness_threshold=base_threshold,
        min_similarity=min_similarity
    )

    return Consolidation(belief_store, config)
