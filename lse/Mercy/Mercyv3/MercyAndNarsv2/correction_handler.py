"""
Correction Handler - Frictionless Correction System.

Maps natural language corrections to internal updates:
- "No" / "Wrong" → Negative reinforcement to Bayesian engine
- "Actually, use X" → USER_CORRECTION belief
- "That's right" → Positive reinforcement

No buttons, no forms, just natural language.

Based on UX Layer 4: Frictionless Correction
"""

import re
from dataclasses import dataclass
from typing import Optional, Tuple, List
from enum import Enum, auto

from data_structures import Belief, BeliefSource
from belief_store import BeliefStore
from bayesian_engine import BayesianEngine


class CorrectionType(Enum):
    """Type of correction detected."""
    NEGATIVE = auto()      # "No", "Wrong", "Don't do that"
    POSITIVE = auto()      # "Yes", "Right", "Good"
    REPLACEMENT = auto()   # "Actually, use X instead"
    CLARIFICATION = auto() # "I meant X"
    UNKNOWN = auto()       # Can't determine


@dataclass
class CorrectionIntent:
    """Parsed user correction."""
    correction_type: CorrectionType
    target_action: Optional[str] = None  # What action is being corrected?
    replacement: Optional[str] = None    # What should be used instead?
    context: Optional[str] = None        # Additional context
    confidence: float = 1.0              # How confident in this parse?
    is_force: bool = False               # Strategy 5: Explicit force override


class CorrectionHandler:
    """
    Parses natural language corrections and updates internal state.

    Usage:
        handler = CorrectionHandler(belief_store, bayesian_engine)

        # User says: "No, don't use async"
        intent = handler.parse_correction("No, don't use async")

        if intent.correction_type == CorrectionType.NEGATIVE:
            handler.apply_correction(intent, last_action="use async")

        # System learns: async → low reward
    """

    # Patterns for detecting corrections
    NEGATIVE_PATTERNS = [
        r'\b(no|nope|wrong|incorrect|bad|don\'t|stop)\b',
        r'\b(not (right|correct|good))\b',
        r'\b(that\'s (wrong|incorrect|bad))\b'
    ]

    POSITIVE_PATTERNS = [
        r'\b(yes|yep|correct|right|good|perfect|exactly)\b',
        r'\b(that\'s (right|correct|good|perfect))\b'
    ]

    REPLACEMENT_PATTERNS = [
        r'actually,?\s+(.+)',
        r'instead,?\s+(.+)',
        r'use\s+(.+)\s+instead',
        r'should be\s+(.+)',
        r'prefer\s+(.+)'
    ]

    CLARIFICATION_PATTERNS = [
        r'i meant\s+(.+)',
        r'what i meant was\s+(.+)',
        r'to clarify,?\s+(.+)'
    ]

    # Strategy 5: Force override patterns (your solution)
    FORCE_PATTERNS = [
        r'\bforce\s+',
        r'\bignore\s+(the\s+)?(error|warning)',
        r'\boverride\s+',
        r'\buse\s+.+\s+anyway\b',
        r'\bignore\s+code\s+analysis\b',
        r'\bdespite\s+(what\s+)?(code|analysis)\s+says\b'
    ]

    def __init__(
        self,
        belief_store: BeliefStore,
        bayesian_engine: Optional[BayesianEngine] = None
    ):
        """
        Args:
            belief_store: BeliefStore to update with USER_CORRECTION beliefs
            bayesian_engine: BayesianEngine to apply reinforcement learning
        """
        self.belief_store = belief_store
        self.bayesian_engine = bayesian_engine

    def parse_correction(self, user_input: str) -> CorrectionIntent:
        """
        Parse user input to detect correction intent.

        Args:
            user_input: Raw user text

        Returns:
            CorrectionIntent with parsed information
        """
        user_input_lower = user_input.lower().strip()

        # Strategy 5: Check for FORCE override first (highest priority)
        is_force = any(re.search(p, user_input_lower) for p in self.FORCE_PATTERNS)

        # Check for replacement first (most specific)
        for pattern in self.REPLACEMENT_PATTERNS:
            match = re.search(pattern, user_input_lower)
            if match:
                replacement = match.group(1).strip()
                return CorrectionIntent(
                    correction_type=CorrectionType.REPLACEMENT,
                    replacement=replacement,
                    confidence=0.9,
                    is_force=is_force
                )

        # Check for clarification
        for pattern in self.CLARIFICATION_PATTERNS:
            match = re.search(pattern, user_input_lower)
            if match:
                clarification = match.group(1).strip()
                return CorrectionIntent(
                    correction_type=CorrectionType.CLARIFICATION,
                    replacement=clarification,
                    confidence=0.85,
                    is_force=is_force
                )

        # Check for negative feedback
        for pattern in self.NEGATIVE_PATTERNS:
            if re.search(pattern, user_input_lower):
                # Try to extract what's being rejected
                target = self._extract_target(user_input)
                return CorrectionIntent(
                    correction_type=CorrectionType.NEGATIVE,
                    target_action=target,
                    confidence=0.8,
                    is_force=is_force
                )

        # Check for positive feedback
        for pattern in self.POSITIVE_PATTERNS:
            if re.search(pattern, user_input_lower):
                return CorrectionIntent(
                    correction_type=CorrectionType.POSITIVE,
                    confidence=0.75,
                    is_force=is_force
                )

        # Unknown
        return CorrectionIntent(
            correction_type=CorrectionType.UNKNOWN,
            confidence=0.0,
            is_force=False
        )

    def apply_correction(
        self,
        intent: CorrectionIntent,
        last_action: Optional[str] = None,
        context_state: Optional[int] = None,
        context_action: Optional[int] = None
    ) -> List[str]:
        """
        Apply a correction to the system.

        Args:
            intent: Parsed correction intent
            last_action: The action that was just taken (for negative feedback)
            context_state: Current state index (for Bayesian learning)
            context_action: Action index that was taken (for Bayesian learning)

        Returns:
            List of changes made (for logging/transparency)
        """
        changes = []

        if intent.correction_type == CorrectionType.NEGATIVE:
            # Record negative feedback (Bayesian engine uses different API via likelihoods)
            # For integration with Bayesian updates, use BeliefStore

            # Add USER_CORRECTION belief if we know what's being rejected
            if intent.target_action or last_action:
                target = intent.target_action or last_action
                belief = Belief(
                    subject="user",
                    predicate="rejects",
                    object=target,
                    source=BeliefSource.USER_CORRECTION,
                    confidence=intent.confidence
                )
                # Strategy 5: Set force override metadata if present
                if intent.is_force:
                    import time
                    belief.metadata["force"] = True
                    belief.metadata["force_timestamp"] = time.time()
                    changes.append(f"[FORCE OVERRIDE] user rejects {target}")
                else:
                    changes.append(f"Added belief: user rejects {target}")

                self.belief_store.add(belief)

        elif intent.correction_type == CorrectionType.POSITIVE:
            # Record positive feedback
            if last_action:
                belief = Belief(
                    subject="user",
                    predicate="accepts",
                    object=last_action,
                    source=BeliefSource.USER_CORRECTION,
                    confidence=intent.confidence
                )
                self.belief_store.add(belief)
                changes.append(f"Added belief: user accepts {last_action}")

        elif intent.correction_type == CorrectionType.REPLACEMENT:
            # Add USER_CORRECTION belief with new preference
            if intent.replacement:
                # Add the new preference
                belief = Belief(
                    subject="user",
                    predicate="prefers",
                    object=intent.replacement,
                    source=BeliefSource.USER_CORRECTION,
                    confidence=intent.confidence
                )
                # Strategy 5: Set force override metadata if present
                if intent.is_force:
                    import time
                    belief.metadata["force"] = True
                    belief.metadata["force_timestamp"] = time.time()
                    changes.append(f"[FORCE OVERRIDE] user prefers {intent.replacement}")
                else:
                    changes.append(f"Added belief: user prefers {intent.replacement}")

                self.belief_store.add(belief)

                # If we know what was rejected, add that too
                if last_action:
                    reject_belief = Belief(
                        subject="user",
                        predicate="rejects",
                        object=last_action,
                        source=BeliefSource.USER_CORRECTION,
                        confidence=intent.confidence
                    )
                    if intent.is_force:
                        reject_belief.metadata["force"] = True
                        reject_belief.metadata["force_timestamp"] = time.time()

                    self.belief_store.add(reject_belief)
                    if intent.is_force:
                        changes.append(f"[FORCE OVERRIDE] user rejects {last_action}")
                    else:
                        changes.append(f"Added belief: user rejects {last_action}")

        elif intent.correction_type == CorrectionType.CLARIFICATION:
            # Similar to replacement but lower confidence
            if intent.replacement:
                belief = Belief(
                    subject="user",
                    predicate="meant",
                    object=intent.replacement,
                    source=BeliefSource.USER_CORRECTION,
                    confidence=intent.confidence * 0.9  # Slightly lower
                )
                self.belief_store.add(belief)
                changes.append(f"Added belief: user meant {intent.replacement}")

        return changes

    def _extract_target(self, user_input: str) -> Optional[str]:
        """
        Try to extract what's being rejected from negative feedback.

        Examples:
        - "No, don't use async" → "async"
        - "That's wrong" → None (can't extract)
        """
        # Look for "don't <verb> <target>"
        match = re.search(r"don't\s+\w+\s+(\w+)", user_input.lower())
        if match:
            return match.group(1)

        # Look for "not <target>"
        match = re.search(r"not\s+(\w+)", user_input.lower())
        if match:
            return match.group(1)

        return None

    def is_correction(self, user_input: str) -> bool:
        """
        Quick check if input looks like a correction.

        Returns True for negative, positive, or replacement corrections.
        """
        intent = self.parse_correction(user_input)
        return intent.correction_type != CorrectionType.UNKNOWN

    def get_correction_summary(self) -> dict:
        """
        Get summary of user corrections from BeliefStore.

        Returns counts of preferences, rejections, etc.
        """
        corrections = [
            b for b in self.belief_store.get_all()
            if b.source == BeliefSource.USER_CORRECTION
        ]

        preferences = [b for b in corrections if b.predicate == "prefers"]
        rejections = [b for b in corrections if b.predicate == "rejects"]
        clarifications = [b for b in corrections if b.predicate == "meant"]

        return {
            "total_corrections": len(corrections),
            "preferences": len(preferences),
            "rejections": len(rejections),
            "clarifications": len(clarifications),
            "recent_preferences": [b.object for b in preferences[-5:]],
            "recent_rejections": [b.object for b in rejections[-5:]]
        }


class CorrectionFeedbackFormatter:
    """
    Formats feedback to user after applying a correction.

    Makes the system feel responsive and transparent.
    """

    @staticmethod
    def format_acknowledgment(
        intent: CorrectionIntent,
        changes: List[str]
    ) -> str:
        """
        Generate acknowledgment message after correction.

        Args:
            intent: The parsed correction
            changes: List of changes that were applied

        Returns:
            User-facing message
        """
        if intent.correction_type == CorrectionType.NEGATIVE:
            return "Got it - I won't do that again."

        elif intent.correction_type == CorrectionType.POSITIVE:
            return "Thanks! I'll remember that worked well."

        elif intent.correction_type == CorrectionType.REPLACEMENT:
            if intent.replacement:
                return f"Understood - using {intent.replacement} instead."
            return "Preference updated."

        elif intent.correction_type == CorrectionType.CLARIFICATION:
            if intent.replacement:
                return f"Thanks for clarifying - I understand you meant {intent.replacement}."
            return "Clarification noted."

        return "Feedback received."

    @staticmethod
    def format_detailed_response(
        intent: CorrectionIntent,
        changes: List[str]
    ) -> str:
        """
        Generate detailed response with technical details.

        For debugging or verbose mode.
        """
        lines = []
        lines.append(f"Correction type: {intent.correction_type.name}")
        lines.append(f"Confidence: {intent.confidence:.0%}")

        if changes:
            lines.append("Changes applied:")
            for change in changes:
                lines.append(f"  - {change}")

        return "\n".join(lines)


def create_correction_handler(
    belief_store: BeliefStore,
    bayesian_engine: Optional[BayesianEngine] = None
) -> CorrectionHandler:
    """Factory function for CorrectionHandler."""
    return CorrectionHandler(
        belief_store=belief_store,
        bayesian_engine=bayesian_engine
    )
