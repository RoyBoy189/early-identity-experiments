"""
Transparency Ledger - Reality Check Notifications.

Makes belief conflicts visible to users in clear language.
Explains why MERCY changed its mind and what priority rules were applied.

Priority system (from ConflictMatrix):
1. CODE_ANALYSIS (ground truth)
2. USER_CORRECTION (explicit feedback)
3. OBSERVED (runtime behavior)
4. INFERRED (reasoning)

Based on UX Layer 2: Transparency Ledger
"""

from dataclasses import dataclass
from typing import Optional, List, Tuple, Dict
from datetime import datetime

from data_structures import Belief, BeliefSource


@dataclass
class ConflictNotification:
    """A user-facing explanation of a belief conflict."""
    title: str
    old_belief_summary: str
    new_belief_summary: str
    reason: str
    priority_explanation: str
    timestamp: float
    severity: str  # "info", "warning", "critical"


class TransparencyLedger:
    """
    Translates technical belief conflicts into user-facing notifications.

    Usage:
        ledger = TransparencyLedger()

        # When ConflictMatrix resolves a conflict
        notification = ledger.create_notification(old_belief, new_belief)

        print(notification.title)
        print(f"  Old: {notification.old_belief_summary}")
        print(f"  New: {notification.new_belief_summary}")
        print(f"  Why: {notification.reason}")
    """

    # Source priority order (higher = wins conflicts)
    PRIORITY_ORDER = [
        BeliefSource.CODE_ANALYSIS,
        BeliefSource.USER_CORRECTION,
        BeliefSource.OBSERVED,
        BeliefSource.INFERRED
    ]

    def __init__(self, max_history: int = 100):
        """
        Args:
            max_history: Maximum number of notifications to keep
        """
        self.max_history = max_history
        self.history: List[ConflictNotification] = []
        self._conflicts_by_location: Dict[Tuple[str, int], ConflictNotification] = {}

    def create_notification(
        self,
        old_belief: Belief,
        new_belief: Belief,
        conflict_type: str = "override"
    ) -> ConflictNotification:
        """
        Create a user-facing notification for a belief conflict.

        Args:
            old_belief: The belief being replaced
            new_belief: The belief taking over
            conflict_type: "override", "merge", "correction"

        Returns:
            ConflictNotification ready for display
        """
        # Determine severity
        severity = self._determine_severity(old_belief, new_belief)

        # Generate summaries
        old_summary = self._belief_to_summary(old_belief)
        new_summary = self._belief_to_summary(new_belief)

        # Generate reason
        reason = self._explain_conflict(old_belief, new_belief, conflict_type)

        # Explain priority
        priority_explanation = self._explain_priority(old_belief.source, new_belief.source)

        # Create title
        title = self._generate_title(old_belief, new_belief, conflict_type)

        notification = ConflictNotification(
            title=title,
            old_belief_summary=old_summary,
            new_belief_summary=new_summary,
            reason=reason,
            priority_explanation=priority_explanation,
            timestamp=datetime.now().timestamp(),
            severity=severity
        )

        # Add to history
        self.history.append(notification)
        if len(self.history) > self.max_history:
            self.history.pop(0)

        return notification

    def _belief_to_summary(self, belief: Belief) -> str:
        """Convert a belief to user-readable summary."""
        # Format: "subject predicate object (source, confidence)"
        source_str = self._source_to_string(belief.source)
        conf_str = f"{belief.confidence:.0%}"

        return f"{belief.subject} {belief.predicate} {belief.object} [{source_str}, {conf_str}]"

    def _source_to_string(self, source: BeliefSource) -> str:
        """Convert source enum to readable string."""
        if source == BeliefSource.CODE_ANALYSIS:
            return "from code"
        elif source == BeliefSource.USER_CORRECTION:
            return "you told me"
        elif source == BeliefSource.OBSERVED:
            return "I observed"
        elif source == BeliefSource.INFERRED:
            return "I inferred"
        else:
            return source.name.lower()

    def _determine_severity(self, old_belief: Belief, new_belief: Belief) -> str:
        """
        Determine how important this conflict is.

        Critical: User correction overriding code analysis
        Warning: Code analysis overriding user correction
        Info: Everything else
        """
        if (old_belief.source == BeliefSource.CODE_ANALYSIS and
            new_belief.source == BeliefSource.USER_CORRECTION):
            return "critical"  # User is correcting ground truth

        if (old_belief.source == BeliefSource.USER_CORRECTION and
            new_belief.source == BeliefSource.CODE_ANALYSIS):
            return "warning"  # Code changed after user correction

        if new_belief.source == BeliefSource.USER_CORRECTION:
            return "warning"  # Any user correction is notable

        return "info"

    def _generate_title(
        self,
        old_belief: Belief,
        new_belief: Belief,
        conflict_type: str
    ) -> str:
        """Generate a concise title for the notification."""
        if conflict_type == "correction":
            return "Reality Check: Belief Updated"
        elif conflict_type == "override":
            return "Reality Check: Conflict Resolved"
        elif conflict_type == "merge":
            return "Reality Check: Beliefs Merged"
        else:
            return "Reality Check: Change Detected"

    def _explain_conflict(
        self,
        old_belief: Belief,
        new_belief: Belief,
        conflict_type: str
    ) -> str:
        """
        Explain WHY this conflict happened.

        Focus on:
        - Source change (code scan, user feedback, etc.)
        - Confidence change
        - What triggered it
        """
        if conflict_type == "correction":
            return "You corrected my understanding."

        # Check if it's a source priority change
        old_priority = self._get_priority(old_belief.source)
        new_priority = self._get_priority(new_belief.source)

        if new_priority > old_priority:
            return f"A higher-priority source ({self._source_to_string(new_belief.source)}) provided new information."

        # Check if it's a confidence change
        if new_belief.confidence > old_belief.confidence:
            conf_increase = new_belief.confidence - old_belief.confidence
            return f"Confidence increased by {conf_increase:.0%} based on new evidence."

        # Check if it's the same source updating
        if old_belief.source == new_belief.source:
            return f"Updated from the same source ({self._source_to_string(new_belief.source)})."

        # Default
        return "New information became available."

    def _explain_priority(
        self,
        old_source: BeliefSource,
        new_source: BeliefSource
    ) -> str:
        """
        Explain the priority system.

        Format: "Priority: Code > User > Observed > Inferred"
        """
        old_priority = self._get_priority(old_source)
        new_priority = self._get_priority(new_source)

        old_str = self._source_to_string(old_source)
        new_str = self._source_to_string(new_source)

        if new_priority > old_priority:
            return f"Priority: {new_str} (rank {new_priority}) overrides {old_str} (rank {old_priority})"
        elif new_priority == old_priority:
            return f"Same priority level (rank {new_priority}), using latest information"
        else:
            return f"Warning: Lower priority {new_str} (rank {new_priority}) replacing {old_str} (rank {old_priority})"

    def _get_priority(self, source: BeliefSource) -> int:
        """Get priority rank (higher = more important)."""
        try:
            # Reverse index: CODE_ANALYSIS is first, so gets highest rank
            return len(self.PRIORITY_ORDER) - self.PRIORITY_ORDER.index(source)
        except ValueError:
            return 0  # Unknown source gets lowest priority

    def get_recent_notifications(self, count: int = 10) -> List[ConflictNotification]:
        """Get the N most recent notifications."""
        return self.history[-count:]

    def record_conflict_location(self, uri: str, line: int, conflict: ConflictNotification):
        """Record a conflict at a specific document location."""
        self._conflicts_by_location[(uri, line)] = conflict

    def get_conflict_at_location(self, uri: str, line: int) -> Optional[ConflictNotification]:
        """Get a conflict for a specific document location, if any."""
        return self._conflicts_by_location.get((uri, line))

    def get_notifications_by_severity(self, severity: str) -> List[ConflictNotification]:
        """Get all notifications of a specific severity."""
        return [n for n in self.history if n.severity == severity]

    def clear_history(self):
        """Clear all notification history."""
        self.history.clear()

    def format_notification(self, notification: ConflictNotification) -> str:
        """
        Format a notification for display.

        Returns a multi-line string ready to print.
        """
        lines = []

        # Title with severity indicator
        severity_indicator = {
            "critical": "[!]",
            "warning": "[*]",
            "info": "[i]"
        }.get(notification.severity, "[ ]")

        lines.append(f"{severity_indicator} {notification.title}")
        lines.append(f"  Old: {notification.old_belief_summary}")
        lines.append(f"  New: {notification.new_belief_summary}")
        lines.append(f"  Why: {notification.reason}")
        lines.append(f"  {notification.priority_explanation}")

        return "\n".join(lines)

    def get_conflict_summary(self) -> dict:
        """Get statistics about conflicts."""
        total = len(self.history)
        by_severity = {
            "critical": len(self.get_notifications_by_severity("critical")),
            "warning": len(self.get_notifications_by_severity("warning")),
            "info": len(self.get_notifications_by_severity("info"))
        }

        return {
            "total_conflicts": total,
            "by_severity": by_severity,
            "recent_conflicts": min(total, 5)
        }


def create_transparency_ledger(max_history: int = 100) -> TransparencyLedger:
    """Factory function for TransparencyLedger."""
    return TransparencyLedger(max_history=max_history)
