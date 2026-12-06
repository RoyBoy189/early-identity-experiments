"""
UX Integration - Complete User Experience Layer.

Integrates all 5 UX components:
1. Response Formatter (Empathy Interface)
2. Transparency Ledger (Conflict Notifications)
3. Health Display (System Status)
4. Correction Handler (Frictionless Correction)
5. Suggestion Engine (Ghost Mode)

Provides a unified interface for user interactions.
"""

from dataclasses import dataclass
from typing import Optional, List, Dict, Any

from response_formatter import ResponseFormatter, FormattedResponse, ResponseMode
from transparency_ledger import TransparencyLedger, ConflictNotification
from health_display import HealthDisplay, HealthMetrics, SystemHealth
from correction_handler import CorrectionHandler, CorrectionIntent, CorrectionType
from suggestion_engine import SuggestionEngine, Suggestion, SuggestionMode

from belief_store import BeliefStore
from router import RouteDecision
from data_structures import Belief
from bayesian_engine import BayesianEngine
from churn_tracker import ChurnTracker


@dataclass
class UXResponse:
    """
    Complete UX response with all layers integrated.

    This is what gets shown to the user.
    """
    # Primary message
    message: str

    # Optional components (shown based on context)
    explanation: Optional[str] = None
    suggestion: Optional[Suggestion] = None
    health_warning: Optional[str] = None
    conflict_notification: Optional[ConflictNotification] = None

    # Metadata
    mode: ResponseMode = ResponseMode.COMMAND
    confidence: float = 1.0


class MercyUX:
    """
    Unified UX layer for MERCY.

    Coordinates all UX components to provide coherent user experience.

    Usage:
        ux = MercyUX(belief_store, bayesian_engine, churn_tracker)

        # Generate response after action
        response = ux.generate_response(
            message="Code generated",
            route_decision=decision,
            frustration_level=0.3
        )

        # Handle user correction
        if ux.is_correction(user_input):
            correction_response = ux.handle_correction(
                user_input,
                last_action="use sync",
                context_state=5,
                context_action=2
            )

        # Check system health
        health = ux.get_health_status()
        if health.overall_status == SystemHealth.DIZZY:
            print(health.recommendation)
    """

    def __init__(
        self,
        belief_store: BeliefStore,
        bayesian_engine: Optional[BayesianEngine] = None,
        churn_tracker: Optional[ChurnTracker] = None,
        heartbeat_monitor: Optional[Any] = None,
        enable_adaptive_suggestions: bool = True
    ):
        """
        Args:
            belief_store: BeliefStore for the system
            bayesian_engine: BayesianEngine for learning
            churn_tracker: ChurnTracker for stability monitoring
            heartbeat_monitor: Optional heartbeat monitor
            enable_adaptive_suggestions: Use adaptive suggestion thresholds?
        """
        self.belief_store = belief_store

        # Initialize all UX components
        self.response_formatter = ResponseFormatter()
        self.transparency_ledger = TransparencyLedger()
        self.health_display = HealthDisplay(
            belief_store=belief_store,
            churn_tracker=churn_tracker,
            heartbeat_monitor=heartbeat_monitor
        )
        self.correction_handler = CorrectionHandler(
            belief_store=belief_store,
            bayesian_engine=bayesian_engine
        )

        # Import here to avoid circular dependency
        from suggestion_engine import create_suggestion_engine
        self.suggestion_engine = create_suggestion_engine(
            adaptive=enable_adaptive_suggestions
        )

    def generate_response(
        self,
        message: str,
        route_decision: RouteDecision,
        frustration_level: float,
        suggestion_action: Optional[str] = None,
        include_health_check: bool = True
    ) -> UXResponse:
        """
        Generate complete UX response.

        Integrates:
        - Response formatting (empathy)
        - Suggestion generation (ghost mode)
        - Health warnings (if needed)

        Args:
            message: Core message to deliver
            route_decision: Router's decision
            frustration_level: Current frustration (0.0-1.0)
            suggestion_action: Optional action to suggest
            include_health_check: Include health warnings?

        Returns:
            UXResponse with all components
        """
        # Format response with empathy
        formatted = self.response_formatter.format_response(
            message=message,
            route_decision=route_decision,
            frustration_level=frustration_level
        )

        # Generate suggestion if action provided
        suggestion = None
        if suggestion_action:
            suggestion = self.suggestion_engine.create_suggestion(
                action=suggestion_action,
                route_decision=route_decision
            )

        # Check health
        health_warning = None
        if include_health_check:
            health = self.health_display.get_health_metrics()
            if self.health_display.should_warn_user(health):
                health_warning = health.recommendation

        # Get recent conflict notifications
        recent_conflicts = self.transparency_ledger.get_recent_notifications(count=1)
        conflict_notification = recent_conflicts[0] if recent_conflicts else None

        return UXResponse(
            message=formatted.primary_message,
            explanation=formatted.explanation,
            suggestion=suggestion,
            health_warning=health_warning,
            conflict_notification=conflict_notification,
            mode=formatted.mode,
            confidence=self._extract_confidence(route_decision)
        )

    def handle_correction(
        self,
        user_input: str,
        last_action: Optional[str] = None,
        context_state: Optional[int] = None,
        context_action: Optional[int] = None,
        frustration_level: float = 0.5
    ) -> UXResponse:
        """
        Handle user correction with full UX integration.

        Args:
            user_input: User's correction text
            last_action: What action was just taken
            context_state: State for Bayesian learning
            context_action: Action for Bayesian learning
            frustration_level: Current frustration

        Returns:
            UXResponse acknowledging the correction
        """
        # Parse correction
        intent = self.correction_handler.parse_correction(user_input)

        # Apply correction
        changes = self.correction_handler.apply_correction(
            intent=intent,
            last_action=last_action,
            context_state=context_state,
            context_action=context_action
        )

        # Format acknowledgment
        from correction_handler import CorrectionFeedbackFormatter
        if frustration_level >= 0.6:
            message = CorrectionFeedbackFormatter.format_acknowledgment(intent, changes)
        else:
            message = CorrectionFeedbackFormatter.format_detailed_response(intent, changes)

        return UXResponse(
            message=message,
            mode=ResponseMode.COMMAND if frustration_level >= 0.6 else ResponseMode.CONVERSATIONAL
        )

    def notify_conflict(
        self,
        old_belief: Belief,
        new_belief: Belief,
        frustration_level: float,
        conflict_type: str = "override"
    ) -> Optional[str]:
        """
        Generate conflict notification with transparency.

        Args:
            old_belief: Belief being replaced
            new_belief: Belief taking over
            frustration_level: Current frustration
            conflict_type: Type of conflict

        Returns:
            User-facing notification (or None if suppressed)
        """
        # Create notification
        notification = self.transparency_ledger.create_notification(
            old_belief=old_belief,
            new_belief=new_belief,
            conflict_type=conflict_type
        )

        # Format based on frustration
        formatted = self.response_formatter.format_conflict_notification(
            conflict_description=f"{notification.old_belief_summary} → {notification.new_belief_summary}",
            resolution=notification.reason,
            frustration_level=frustration_level
        )

        # Suppress info-level conflicts if frustrated
        if frustration_level >= 0.7 and notification.severity == "info":
            return None

        return formatted.primary_message

    def get_health_status(self) -> HealthMetrics:
        """Get current system health."""
        return self.health_display.get_health_metrics()

    def get_health_display(self, compact: bool = False) -> str:
        """
        Get formatted health display.

        Args:
            compact: Use one-line format?

        Returns:
            Formatted health string
        """
        metrics = self.health_display.get_health_metrics()

        if compact:
            return self.health_display.get_compact_status(metrics)
        else:
            return self.health_display.format_health_display(metrics)

    def is_correction(self, user_input: str) -> bool:
        """Check if user input is a correction."""
        return self.correction_handler.is_correction(user_input)

    def should_show_suggestion(self, suggestion: Suggestion) -> bool:
        """
        Check if suggestion should be shown to user.

        Args:
            suggestion: The suggestion to check

        Returns:
            True if should be displayed
        """
        return suggestion.mode != SuggestionMode.SILENT

    def format_output(self, response: UXResponse, verbose: bool = False) -> str:
        """
        Format UXResponse for display.

        Args:
            response: The UXResponse to format
            verbose: Include all optional components?

        Returns:
            Multi-line formatted string
        """
        lines = []

        # Primary message
        lines.append(response.message)

        # Explanation (if in conversational mode)
        if response.explanation:
            lines.append(f"  {response.explanation}")

        # Suggestion (if applicable)
        if response.suggestion and self.should_show_suggestion(response.suggestion):
            if response.suggestion.mode == SuggestionMode.AUTO:
                lines.append(f"  [Auto] {response.suggestion.action}")
            else:  # PASSIVE
                indicator = self.suggestion_engine.format_passive_indicator(response.suggestion)
                lines.append(f"  {indicator}")

        # Health warning (if present)
        if response.health_warning:
            lines.append(f"  [!] {response.health_warning}")

        # Conflict notification (if verbose)
        if verbose and response.conflict_notification:
            formatted = self.transparency_ledger.format_notification(response.conflict_notification)
            lines.append("")
            lines.append(formatted)

        return "\n".join(lines)

    def get_system_summary(self) -> Dict[str, Any]:
        """
        Get comprehensive system summary.

        Useful for debugging or status reports.
        """
        health = self.health_display.get_health_metrics()
        conflict_summary = self.transparency_ledger.get_conflict_summary()
        correction_summary = self.correction_handler.get_correction_summary()

        return {
            "health": {
                "status": health.overall_status.name,
                "groundedness": health.groundedness,
                "churn_rate": health.churn_rate,
                "belief_count": health.belief_count
            },
            "conflicts": conflict_summary,
            "corrections": correction_summary,
            "uptime_hours": health.uptime_seconds / 3600
        }

    def _extract_confidence(self, route_decision: RouteDecision) -> float:
        """Extract numeric confidence from route decision."""
        from router import ConfidenceLevel

        if route_decision.confidence == ConfidenceLevel.CONFIDENT:
            return 0.9
        elif route_decision.confidence == ConfidenceLevel.CONFUSED:
            return 0.2
        else:
            return 0.5


def create_mercy_ux(
    belief_store: BeliefStore,
    bayesian_engine: Optional[BayesianEngine] = None,
    churn_tracker: Optional[ChurnTracker] = None,
    heartbeat_monitor: Optional[Any] = None,
    enable_adaptive_suggestions: bool = True
) -> MercyUX:
    """
    Factory function for MercyUX.

    Creates a fully integrated UX layer.
    """
    return MercyUX(
        belief_store=belief_store,
        bayesian_engine=bayesian_engine,
        churn_tracker=churn_tracker,
        heartbeat_monitor=heartbeat_monitor,
        enable_adaptive_suggestions=enable_adaptive_suggestions
    )
