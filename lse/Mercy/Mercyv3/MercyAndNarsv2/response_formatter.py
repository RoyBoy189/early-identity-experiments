"""
Response Formatter - The Empathy Interface.

Adapts MERCY's tone and verbosity based on internal state:
- Frustration level (from Context)
- Confidence level (from Router)
- Current route (what action is being taken)

Maps internal state to user-facing communication style:
- COMMAND mode: Brief, direct responses (user is frustrated)
- CONVERSATIONAL mode: Detailed explanations (user is learning)
- CLARIFICATION mode: Asking questions (system is confused)

Based on UX Layer 1: Empathy Interface
"""

from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional, List, Dict, Any

from router import RouteType, ConfidenceLevel, RouteDecision


class ResponseMode(Enum):
    """How should MERCY communicate right now?"""
    COMMAND = auto()        # Brief, minimal explanation
    CONVERSATIONAL = auto() # Detailed, teaching mode
    CLARIFICATION = auto()  # Asking for help


@dataclass
class FormattedResponse:
    """A response adapted to user state."""
    mode: ResponseMode
    primary_message: str
    explanation: Optional[str] = None  # Only in CONVERSATIONAL mode
    alternatives: Optional[List[str]] = None  # Suggestions if uncertain
    internal_state: Optional[str] = None  # Debug info (optional)


class ResponseFormatter:
    """
    Translates internal MERCY state into user-facing communication.

    Usage:
        formatter = ResponseFormatter()

        # After routing decision
        response = formatter.format_response(
            message="Generated code",
            route_decision=decision,
            frustration_level=0.3
        )

        print(response.primary_message)
        if response.explanation:
            print(f"  {response.explanation}")
    """

    def __init__(
        self,
        frustration_threshold_command: float = 0.6,
        frustration_threshold_conversational: float = 0.3
    ):
        """
        Args:
            frustration_threshold_command: Above this, use COMMAND mode
            frustration_threshold_conversational: Below this, use CONVERSATIONAL mode
        """
        self.frustration_threshold_command = frustration_threshold_command
        self.frustration_threshold_conversational = frustration_threshold_conversational

    def determine_mode(
        self,
        frustration_level: float,
        confidence_level: ConfidenceLevel,
        route: RouteType
    ) -> ResponseMode:
        """
        Decide which communication mode to use.

        Logic:
        1. If asking for user input → CLARIFICATION
        2. If frustrated → COMMAND (brief)
        3. If confident and calm → CONVERSATIONAL (detailed)
        4. Otherwise → COMMAND
        """
        # Routes that need user input
        if route in [RouteType.Q_HUMAN, RouteType.L3]:
            return ResponseMode.CLARIFICATION

        # High frustration = user wants brevity
        if frustration_level >= self.frustration_threshold_command:
            return ResponseMode.COMMAND

        # Low frustration + confident = user is learning
        if (frustration_level < self.frustration_threshold_conversational and
            confidence_level == ConfidenceLevel.CONFIDENT):
            return ResponseMode.CONVERSATIONAL

        # Default to brief
        return ResponseMode.COMMAND

    def format_response(
        self,
        message: str,
        route_decision: RouteDecision,
        frustration_level: float,
        include_internal_state: bool = False
    ) -> FormattedResponse:
        """
        Format a response based on current state.

        Args:
            message: The core message to deliver
            route_decision: Router's decision
            frustration_level: Current user frustration (0.0-1.0)
            include_internal_state: Include debug info?

        Returns:
            FormattedResponse with adapted tone
        """
        mode = self.determine_mode(
            frustration_level,
            route_decision.confidence,
            route_decision.route
        )

        # Build response based on mode
        if mode == ResponseMode.COMMAND:
            return self._format_command(
                message, route_decision, frustration_level, include_internal_state
            )
        elif mode == ResponseMode.CONVERSATIONAL:
            return self._format_conversational(
                message, route_decision, frustration_level, include_internal_state
            )
        else:  # CLARIFICATION
            return self._format_clarification(
                message, route_decision, frustration_level, include_internal_state
            )

    def _format_command(
        self,
        message: str,
        route_decision: RouteDecision,
        frustration_level: float,
        include_internal_state: bool
    ) -> FormattedResponse:
        """Brief, direct response."""
        internal_state = None
        if include_internal_state:
            internal_state = (
                f"[Mode: COMMAND | Route: {route_decision.route.name} | "
                f"Confidence: {route_decision.confidence.name} | "
                f"Frustration: {frustration_level:.2f}]"
            )

        return FormattedResponse(
            mode=ResponseMode.COMMAND,
            primary_message=message,
            explanation=None,  # No explanation in command mode
            alternatives=None,
            internal_state=internal_state
        )

    def _format_conversational(
        self,
        message: str,
        route_decision: RouteDecision,
        frustration_level: float,
        include_internal_state: bool
    ) -> FormattedResponse:
        """Detailed response with explanation."""
        # Generate explanation based on route
        explanation = self._generate_explanation(route_decision)

        internal_state = None
        if include_internal_state:
            internal_state = (
                f"[Mode: CONVERSATIONAL | Route: {route_decision.route.name} | "
                f"Confidence: {route_decision.confidence.name} | "
                f"Frustration: {frustration_level:.2f}]"
            )

        return FormattedResponse(
            mode=ResponseMode.CONVERSATIONAL,
            primary_message=message,
            explanation=explanation,
            alternatives=None,
            internal_state=internal_state
        )

    def _format_clarification(
        self,
        message: str,
        route_decision: RouteDecision,
        frustration_level: float,
        include_internal_state: bool
    ) -> FormattedResponse:
        """Question-asking mode with alternatives."""
        alternatives = self._generate_alternatives(route_decision)

        internal_state = None
        if include_internal_state:
            internal_state = (
                f"[Mode: CLARIFICATION | Route: {route_decision.route.name} | "
                f"Confidence: {route_decision.confidence.name} | "
                f"Frustration: {frustration_level:.2f}]"
            )

        return FormattedResponse(
            mode=ResponseMode.CLARIFICATION,
            primary_message=message,
            explanation=None,
            alternatives=alternatives,
            internal_state=internal_state
        )

    def _generate_explanation(self, route_decision: RouteDecision) -> str:
        """Generate explanation based on routing decision."""
        route = route_decision.route
        confidence = route_decision.confidence

        if route == RouteType.L1:
            return "I executed this directly based on my current understanding."
        elif route == RouteType.Q_EXPLORE:
            return "I'm exploring to learn more about what works in this situation."
        elif route == RouteType.Q_HUMAN:
            return "I used my learned preferences to choose this action."
        elif route == RouteType.L3:
            if confidence == ConfidenceLevel.CONFUSED:
                return "My confidence is low, so I'm asking before proceeding."
            else:
                return "This seems like a significant action, so I'm confirming first."
        elif route == RouteType.ABSTAIN:
            return "I don't have enough information to make a decision."

        return "Processing based on current beliefs."

    def _generate_alternatives(self, route_decision: RouteDecision) -> List[str]:
        """Generate alternative suggestions when asking for clarification."""
        # In clarification mode, provide options
        # This is a placeholder - real implementation would query BeliefStore

        if route_decision.route == RouteType.Q_HUMAN:
            return [
                "Option 1: Use most common pattern",
                "Option 2: Follow last correction",
                "Option 3: Ask you to specify"
            ]

        return []

    def format_error(
        self,
        error_message: str,
        frustration_level: float,
        suggestion: Optional[str] = None
    ) -> FormattedResponse:
        """
        Format an error message with empathy.

        High frustration → Brief apology + fix
        Low frustration → Explanation + learning opportunity
        """
        if frustration_level >= self.frustration_threshold_command:
            # Brief
            primary = f"Error: {error_message}"
            if suggestion:
                primary += f" | Fix: {suggestion}"

            return FormattedResponse(
                mode=ResponseMode.COMMAND,
                primary_message=primary,
                explanation=None,
                alternatives=None
            )
        else:
            # Detailed
            primary = f"I encountered an issue: {error_message}"
            explanation = "This happened because the system state changed. "
            if suggestion:
                explanation += f"I suggest: {suggestion}"

            return FormattedResponse(
                mode=ResponseMode.CONVERSATIONAL,
                primary_message=primary,
                explanation=explanation,
                alternatives=None
            )

    def format_conflict_notification(
        self,
        conflict_description: str,
        resolution: str,
        frustration_level: float
    ) -> FormattedResponse:
        """
        Format a belief conflict notification.

        Part of Transparency Ledger integration.
        """
        if frustration_level >= self.frustration_threshold_command:
            # Brief: just the resolution
            return FormattedResponse(
                mode=ResponseMode.COMMAND,
                primary_message=resolution,
                explanation=None,
                alternatives=None
            )
        else:
            # Detailed: explain the conflict
            return FormattedResponse(
                mode=ResponseMode.CONVERSATIONAL,
                primary_message=resolution,
                explanation=f"Reality check: {conflict_description}",
                alternatives=None
            )


def create_response_formatter(
    frustration_threshold_command: float = 0.6,
    frustration_threshold_conversational: float = 0.3
) -> ResponseFormatter:
    """Factory function for ResponseFormatter."""
    return ResponseFormatter(
        frustration_threshold_command=frustration_threshold_command,
        frustration_threshold_conversational=frustration_threshold_conversational
    )
