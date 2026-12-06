"""
ConflictMatrix - Predicate-aware conflict resolution.

Reality (code) beats preferences (MERCY) for IMMUTABLE predicates.
Preferences beat reality for MUTABLE predicates.
Numeric priority is fallback only.
"""

import time
from typing import Set
from data_structures import Belief, BeliefSource


class ConflictMatrix:
    """
    Resolve conflicts using PREDICATE-AWARE policies, not just source priority.

    This is the CONSTITUTION of the belief system.
    All conflict resolution MUST go through this matrix.
    """

    # ═══════════════════════════════════════════════════════════════════════
    # NUMERIC PRIORITY - Fallback only
    # ═══════════════════════════════════════════════════════════════════════

    PRIORITY = {
        BeliefSource.PROTO_SYMBOL: 10,
        BeliefSource.INFERRED: 40,
        BeliefSource.CODE_ANALYSIS: 60,
        BeliefSource.OBSERVED: 80,
        BeliefSource.MERCY: 90,
        BeliefSource.USER_CORRECTION: 100,
    }

    # ═══════════════════════════════════════════════════════════════════════
    # PREDICATE POLICIES
    # ═══════════════════════════════════════════════════════════════════════

    # IMMUTABLE: Objective reality that users cannot override
    IMMUTABLE_PREDICATES: Set[str] = {
        "imports",           # File either imports X or it doesn't
        "defines_function",  # Function either exists or it doesn't
        "defines_class",     # Class either exists or it doesn't
        "has_error",         # Syntax error either exists or it doesn't
        "file_exists",       # File either exists or it doesn't
        "calls_function",    # Code either calls X or it doesn't
        "uses",              # Project uses framework or it doesn't
    }

    # MUTABLE: Subjective preferences that users CAN override
    MUTABLE_PREDICATES: Set[str] = {
        "prefers",           # User can change their mind
        "wants",             # User can change goals
        "avoids",            # User can change dislikes
        "style",             # Coding style is subjective
        "might_prefer",      # Inferred preferences
        "likely_prefers",    # Inferred preferences
        "might_want",        # Inferred goals
    }

    @classmethod
    def resolve(cls, existing: Belief, incoming: Belief) -> Belief:
        """
        Resolve conflict between two beliefs with the same key.

        Order of checks:
        1. Immutable predicates → CODE_ANALYSIS wins (reality)
        2. Mutable predicates → USER_CORRECTION/MERCY wins (preference)
        3. Fallback → Numeric priority

        Returns:
            The winning belief
        """
        # DEBUG: Log conflict resolution
        import os
        if os.environ.get('DEBUG_CONFLICT'):
            print(f"\n[ConflictMatrix DEBUG]")
            print(f"  Existing: {existing.source.name} (priority {cls.PRIORITY.get(existing.source, 0)})")
            print(f"  Incoming: {incoming.source.name} (priority {cls.PRIORITY.get(incoming.source, 0)})")
            print(f"  Predicate: '{existing.predicate}' (mutable={existing.predicate in cls.MUTABLE_PREDICATES})")

        # ───────────────────────────────────────────────────────────────────
        # POLICY 1: Immutable predicates - CODE is ground truth
        # ───────────────────────────────────────────────────────────────────

        if existing.predicate in cls.IMMUTABLE_PREDICATES:
            if existing.source == BeliefSource.CODE_ANALYSIS:
                # Code says "imports flask" - MERCY/user can't override
                if incoming.source in {BeliefSource.MERCY, BeliefSource.USER_CORRECTION}:
                    # Special case: If incoming is trying to REMOVE the fact,
                    # that's only valid if it's USER_CORRECTION telling us code changed
                    if incoming.source == BeliefSource.USER_CORRECTION and incoming.confidence == 0:
                        # User correction with 0 confidence = explicit removal
                        return incoming

                    cls._log_reality_conflict(existing, incoming)
                    return existing  # Reality wins

        if incoming.predicate in cls.IMMUTABLE_PREDICATES:
            if incoming.source == BeliefSource.CODE_ANALYSIS:
                # New code scan found/removed something - always accept
                return incoming

        # ───────────────────────────────────────────────────────────────────
        # POLICY 2: Mutable predicates - Preferences override code patterns
        # ───────────────────────────────────────────────────────────────────

        if existing.predicate in cls.MUTABLE_PREDICATES:
            # MERCY learned "user prefers async" from behavior
            # Later, code scan infers "user prefers sync" from existing code
            # MERCY wins - learned preference beats inferred pattern

            if incoming.source == BeliefSource.USER_CORRECTION:
                return incoming  # Explicit correction beats everything

            if incoming.source == BeliefSource.MERCY:
                # MERCY beats inference and code patterns
                if existing.source in {BeliefSource.INFERRED, BeliefSource.CODE_ANALYSIS}:
                    return incoming

        if incoming.predicate in cls.MUTABLE_PREDICATES:
            if incoming.source == BeliefSource.USER_CORRECTION:
                return incoming  # User knows their preferences best

        # ───────────────────────────────────────────────────────────────────
        # POLICY 3: Fallback - Use numeric priority
        # ───────────────────────────────────────────────────────────────────

        existing_priority = cls.PRIORITY.get(existing.source, 0)
        incoming_priority = cls.PRIORITY.get(incoming.source, 0)

        import os
        if os.environ.get('DEBUG_CONFLICT'):
            print(f"  Fallback: Numeric priority check")
            print(f"  existing_priority={existing_priority}, incoming_priority={incoming_priority}")

        if incoming_priority > existing_priority:
            if os.environ.get('DEBUG_CONFLICT'):
                print(f"  → INCOMING wins (higher priority)")
            return incoming
        elif incoming_priority == existing_priority:
            # Same priority: merge confidences, keep newer timestamp
            if os.environ.get('DEBUG_CONFLICT'):
                print(f"  → MERGE (same priority)")
            return cls._merge_beliefs(existing, incoming)
        else:
            if os.environ.get('DEBUG_CONFLICT'):
                print(f"  → EXISTING wins (higher priority)")
            return existing

    @classmethod
    def _merge_beliefs(cls, existing: Belief, incoming: Belief) -> Belief:
        """
        Merge two beliefs of equal priority.

        Updates confidence as weighted average, updates timestamp.
        """
        existing.confidence = 0.7 * incoming.confidence + 0.3 * existing.confidence
        existing.updated_at = time.time()
        existing.use_count += 1
        return existing

    @classmethod
    def _log_reality_conflict(cls, reality: Belief, claim: Belief):
        """
        Warn when MERCY/user tries to override code reality.

        Example:
        - Code: "file:app.py imports flask" (CODE_ANALYSIS)
        - MERCY: "user avoids flask" (MERCY)

        These are DIFFERENT predicates, so both can coexist!
        But if MERCY tries to NEGATE the import fact, that's wrong.
        """
        print(f"\n[CONFLICT] Cannot override code reality:")
        print(f"  Reality: {reality.subject} {reality.predicate} {reality.object} (CODE)")
        print(f"  Claim:   {claim.subject} {claim.predicate} {claim.object} ({claim.source.name})")
        print(f"  → Reality preserved. Modify code to change this fact.")

    # ═══════════════════════════════════════════════════════════════════════
    # CONFLICT SCENARIOS - Quick reference table
    # ═══════════════════════════════════════════════════════════════════════
    """
    Scenario                                          | Winner
    --------------------------------------------------|------------------
    INFERRED vs CODE_ANALYSIS                         | CODE_ANALYSIS
    INFERRED vs OBSERVED                              | OBSERVED
    INFERRED vs MERCY                                 | MERCY
    INFERRED vs USER_CORRECTION                       | USER_CORRECTION
    CODE_ANALYSIS vs OBSERVED                         | OBSERVED (usually)
    CODE_ANALYSIS vs MERCY (mutable pred)             | MERCY
    CODE_ANALYSIS vs MERCY (immutable pred)           | CODE_ANALYSIS ⚠️
    CODE_ANALYSIS vs USER_CORRECTION (mutable pred)   | USER_CORRECTION
    CODE_ANALYSIS vs USER_CORRECTION (immutable pred) | CODE_ANALYSIS ⚠️
    OBSERVED vs MERCY                                 | MERCY
    OBSERVED vs USER_CORRECTION                       | USER_CORRECTION
    MERCY vs USER_CORRECTION                          | USER_CORRECTION

    ⚠️ SPECIAL: User cannot claim "I don't import X" when code clearly does.
                The code IS the truth. User must change code to change belief.
    """

    @classmethod
    def add_immutable_predicate(cls, predicate: str):
        """Register a new immutable predicate at runtime."""
        cls.IMMUTABLE_PREDICATES.add(predicate)

    @classmethod
    def add_mutable_predicate(cls, predicate: str):
        """Register a new mutable predicate at runtime."""
        cls.MUTABLE_PREDICATES.add(predicate)

    @classmethod
    def is_immutable(cls, predicate: str) -> bool:
        """Check if a predicate is immutable."""
        return predicate in cls.IMMUTABLE_PREDICATES

    @classmethod
    def is_mutable(cls, predicate: str) -> bool:
        """Check if a predicate is mutable."""
        return predicate in cls.MUTABLE_PREDICATES


# ═══════════════════════════════════════════════════════════════════════════
# BELIEF PRECEDENCE - Proto-Symbol Non-Authority Invariant
# ═══════════════════════════════════════════════════════════════════════════


class BeliefPrecedence:
    """
    Enforces the non-authority invariant for proto-symbols.

    CRITICAL INVARIANT:
        Proto-symbols can NEVER override explicit beliefs.

    Source precedence ordering (matches BELIEF_SOURCE_PRECEDENCE):
        USER_CORRECTION (100) > MERCY (90) > OBSERVED (80) > CODE_ANALYSIS (60)
        > INFERRED (40) > PROTO_SYMBOL (10)

    Proto-symbols are the LOWEST priority. They provide suggestions but cannot
    override any explicit belief, even inferred ones.
    """

    @classmethod
    def resolve(cls, existing: Belief, incoming: Belief) -> Belief:
        """
        Resolve conflict with proto-symbol non-authority check.

        This extends ConflictMatrix.resolve() with an additional check:
        If incoming is PROTO_SYMBOL source, it can NEVER override existing.

        Args:
            existing: Current belief in store
            incoming: New belief trying to be added

        Returns:
            The winning belief
        """
        # CRITICAL CHECK: Proto-symbols cannot override anything
        if incoming.source == BeliefSource.PROTO_SYMBOL:
            # Proto-symbol can only be added if no existing belief exists
            # If there's already a belief, proto-symbol is rejected
            return existing

        # For all other sources, use standard conflict resolution
        return ConflictMatrix.resolve(existing, incoming)

    @classmethod
    def can_proto_symbol_override(cls, existing: Belief) -> bool:
        """
        Check if a proto-symbol could override an existing belief.

        Returns:
            Always False (proto-symbols never override)
        """
        return False

    @classmethod
    def validate_proto_symbol_belief(cls, belief: Belief) -> bool:
        """
        Validate that a proto-symbol belief meets requirements.

        Proto-symbol beliefs must:
        1. Have source=PROTO_SYMBOL
        2. Have low confidence (< 0.5)
        3. Be marked as PATTERN type

        Args:
            belief: Belief to validate

        Returns:
            True if valid proto-symbol belief
        """
        if belief.source != BeliefSource.PROTO_SYMBOL:
            return False

        if belief.confidence >= 0.5:
            # Proto-symbols should have low confidence
            return False

        from data_structures import BeliefType
        if belief.belief_type != BeliefType.PATTERN:
            # Proto-symbols should be pattern beliefs
            return False

        return True
