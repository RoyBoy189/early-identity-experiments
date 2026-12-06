"""
MercyConnector - Bidirectional bridge between NarsLite and MERCY.

Handles:
- Preference sync (MERCY → BeliefStore)
- Feedback routing (User → MERCY)
- Session-scope inhibition (UX layer, not learning)
"""

import time
from typing import List, Dict, Optional
from collections import defaultdict

from data_structures import (
    Belief, BeliefType, BeliefSource, Preference,
    FeedbackEvent, SessionState
)
from belief_store import BeliefStore


class MercyConnector:
    """
    Bidirectional bridge between NarsLite and MERCY.

    CRITICAL SEPARATION:
    - Session inhibition = UX feature (don't annoy user)
    - MERCY learning = background process (always active)

    User can reject suggestions while MERCY still learns from feedback.
    """

    SYNC_INTERVAL = 300  # 5 minutes
    FEEDBACK_BATCH_SIZE = 10

    def __init__(
        self,
        belief_store: BeliefStore,
        mercy_agent,  # MercyAgent instance
        session_state: SessionState
    ):
        """
        Initialize connector.

        Args:
            belief_store: BeliefStore to sync preferences to
            mercy_agent: MERCY agent instance (with get_preferences method)
            session_state: SessionState for UX throttling
        """
        self.belief_store = belief_store
        self.mercy = mercy_agent
        self.session = session_state

        # Feedback buffer
        self._feedback_buffer: List[FeedbackEvent] = []

        # Analytics (NOT for inhibition)
        self._rule_stats: Dict[str, Dict[str, int]] = defaultdict(
            lambda: {"accepted": 0, "rejected": 0}
        )

        self._last_sync = 0

    # ═══════════════════════════════════════════════════════════════════════
    # PREFERENCE SYNC (MERCY → BeliefStore)
    # ═══════════════════════════════════════════════════════════════════════

    def sync_preferences(self, threshold: float = 0.6) -> int:
        """
        Import learned preferences from MERCY to BeliefStore.

        Uses MERCY's episodic aggregation with calibrated confidence.

        Args:
            threshold: Minimum calibrated confidence to import

        Returns:
            Number of preferences imported
        """
        # Get preferences from MERCY (calibrated via ConfidenceCalibrator)
        preferences = self.mercy.get_high_confidence_preferences(threshold=threshold)

        imported = 0
        for pref in preferences:
            belief = Belief(
                subject="user",
                predicate="prefers",
                object=pref.name,
                confidence=pref.confidence,
                belief_type=BeliefType.PREFERENCE,
                source=BeliefSource.MERCY
            )

            # Add to BeliefStore (ConflictMatrix handles conflicts)
            self.belief_store.add(belief)
            imported += 1

        self._last_sync = time.time()
        return imported

    def should_sync(self) -> bool:
        """Check if it's time to sync preferences."""
        return (time.time() - self._last_sync) >= self.SYNC_INTERVAL

    def force_sync(self, threshold: float = 0.6) -> int:
        """Force immediate preference sync."""
        return self.sync_preferences(threshold=threshold)

    # ═══════════════════════════════════════════════════════════════════════
    # FEEDBACK ROUTING (User → MERCY)
    # ═══════════════════════════════════════════════════════════════════════

    def record_feedback(self, event: FeedbackEvent):
        """
        Process feedback: update session state AND pass to MERCY.

        CRITICAL: Session inhibition (UX) is separate from learning.
        MERCY always learns, even if suggestion is suppressed.
        """
        source_rule = event.context.get("source_rule")

        # ───────────────────────────────────────────────────────────────────
        # (1) Update session state (UX throttling)
        # ───────────────────────────────────────────────────────────────────

        if source_rule:
            was_inhibited = self.session.record_feedback(
                source_rule,
                accepted=(event.event_type == "accept")
            )

            if was_inhibited:
                print(f"[UX] Rule '{source_rule}' inhibited for this session (3 strikes)")

            # Update analytics
            if event.event_type == "accept":
                self._rule_stats[source_rule]["accepted"] += 1
            elif event.event_type == "reject":
                self._rule_stats[source_rule]["rejected"] += 1

        # ───────────────────────────────────────────────────────────────────
        # (2) Buffer feedback for MERCY
        # ───────────────────────────────────────────────────────────────────

        self._feedback_buffer.append(event)

        # Flush if buffer is full
        if len(self._feedback_buffer) >= self.FEEDBACK_BATCH_SIZE:
            self.flush_feedback()

    def flush_feedback(self):
        """
        Send buffered feedback to MERCY.

        MERCY always learns, regardless of session inhibition.
        """
        if not self._feedback_buffer:
            return

        for event in self._feedback_buffer:
            # Extract MERCY-relevant context
            state_idx = event.context.get("state_idx")
            action = event.context.get("action")

            if state_idx is None or action is None:
                # Can't route without state-action info
                import logging
                logging.warning(
                    f"Dropping feedback {event.event_type}: "
                    f"missing {'state_idx' if state_idx is None else 'action'}"
                )
                continue

            # Route to MERCY based on event type
            if event.event_type == "accept":
                # Positive feedback
                self.mercy.update_q_human(state_idx, action, human_reward=1.0)

            elif event.event_type == "reject":
                # Negative feedback
                self.mercy.update_q_human(state_idx, action, human_reward=-1.0)

            elif event.event_type == "edit":
                # User corrected - strong negative for original
                self.mercy.update_q_human(state_idx, action, human_reward=-2.0)

                # If we have corrected action, give it positive feedback
                corrected_action = event.context.get("corrected_action")
                if corrected_action is not None:
                    self.mercy.update_q_human(state_idx, corrected_action, human_reward=2.0)

        self._feedback_buffer.clear()

    def should_show_suggestion(self, rule_name: str) -> bool:
        """
        Check if suggestion should be shown to user.

        Separate from learning - MERCY learns even if suggestion is hidden.
        """
        return not self.session.should_suppress_suggestion(rule_name)

    def rehabilitate_rule(self, rule_name: str):
        """User explicitly re-enables a rule for this session."""
        self.session.force_rehabilitate(rule_name)

    # ═══════════════════════════════════════════════════════════════════════
    # CORRECTION HANDLING
    # ═══════════════════════════════════════════════════════════════════════

    def report_correction(
        self,
        original: str,
        corrected: str,
        state_idx: int = None,
        action: int = None
    ):
        """
        Handle explicit user correction.

        Updates beliefs and routes feedback to MERCY.
        """
        # Create feedback event
        event = FeedbackEvent(
            event_type="edit",
            suggestion_id=original,
            original=original,
            edited=corrected,
            context={
                "state_idx": state_idx,
                "action": action
            }
        )

        self.record_feedback(event)

        # Downgrade original preference belief
        for belief in self.belief_store.query(
            subject="user",
            predicate="prefers",
            object=original
        ):
            belief.confidence *= 0.3
            belief.updated_at = time.time()

        # Add corrected preference with high authority
        self.belief_store.add(Belief(
            subject="user",
            predicate="prefers",
            object=corrected,
            confidence=0.9,
            belief_type=BeliefType.PREFERENCE,
            source=BeliefSource.USER_CORRECTION
        ))

    # ═══════════════════════════════════════════════════════════════════════
    # STATISTICS
    # ═══════════════════════════════════════════════════════════════════════

    def get_feedback_stats(self) -> Dict:
        """Get feedback statistics."""
        total_accepted = sum(v["accepted"] for v in self._rule_stats.values())
        total_rejected = sum(v["rejected"] for v in self._rule_stats.values())

        return {
            "total_feedback_events": total_accepted + total_rejected,
            "acceptance_rate": total_accepted / max(1, total_accepted + total_rejected),
            "rules_with_feedback": len(self._rule_stats),
            "inhibited_this_session": len(self.session.get_inhibited_rules()),
            "pending_buffer": len(self._feedback_buffer),
            "session_stats": self.session.get_stats()
        }

    def get_rule_stats(self, rule_name: str) -> Dict:
        """Get statistics for a specific rule."""
        stats = self._rule_stats.get(rule_name, {"accepted": 0, "rejected": 0})
        total = stats["accepted"] + stats["rejected"]

        return {
            "rule_name": rule_name,
            "accepted": stats["accepted"],
            "rejected": stats["rejected"],
            "total": total,
            "acceptance_rate": stats["accepted"] / max(1, total),
            "is_inhibited": self.session.should_suppress_suggestion(rule_name),
            "consecutive_rejections": self.session.rule_rejections.get(rule_name, 0)
        }

    def __repr__(self):
        return f"MercyConnector(buffer={len(self._feedback_buffer)}, inhibited={len(self.session.get_inhibited_rules())})"
