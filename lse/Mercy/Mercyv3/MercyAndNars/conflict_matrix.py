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
        BeliefSource.INFERRED: 10,
        BeliefSource.CODE_ANALYSIS: 20,
        BeliefSource.OBSERVED: 30,
        BeliefSource.MERCY: 40,
        BeliefSource.USER_CORRECTION: 50,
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

        if incoming_priority > existing_priority:
            return incoming
        elif incoming_priority == existing_priority:
            # Same priority: merge confidences, keep newer timestamp
            return cls._merge_beliefs(existing, incoming)
        else:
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
