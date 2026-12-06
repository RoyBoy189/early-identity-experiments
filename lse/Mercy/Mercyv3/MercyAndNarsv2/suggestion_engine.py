"""
Suggestion Engine - Ghost Mode.

Confidence-gated suggestions that adapt to certainty level:
- High confidence (>0.8): Auto-complete, execute directly
- Medium confidence (0.3-0.8): Passive indicators, suggest but don't impose
- Low confidence (<0.3): Silent, don't distract user

Based on UX Layer 5: Ghost Mode
"""

from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional, List, Dict, Any
import ast

from router import RouteDecision, ConfidenceLevel


class SuggestionMode(Enum):
    """How should suggestions be presented?"""
    AUTO = auto()      # Execute automatically (high confidence)
    PASSIVE = auto()   # Show subtle indicator (medium confidence)
    SILENT = auto()    # Don't show (low confidence)


@dataclass
class Suggestion:
    """A single suggestion with confidence gating."""
    action: str                  # What to suggest
    confidence: float            # 0.0-1.0
    mode: SuggestionMode         # How to present it
    rationale: Optional[str] = None  # Why this suggestion?
    alternatives: Optional[List[str]] = None  # Other options
    line_number: Optional[int] = None  # 0-based line for placement


class SuggestionEngine:
    """
    Generates confidence-gated suggestions.

    Usage:
        engine = SuggestionEngine()

        # After routing decision
        suggestion = engine.create_suggestion(
            action="use async/await",
            route_decision=decision
        )

        if suggestion.mode == SuggestionMode.AUTO:
            # Execute directly
            execute(suggestion.action)
        elif suggestion.mode == SuggestionMode.PASSIVE:
            # Show as hint
            show_hint(suggestion.action)
        # else: SILENT - don't show
    """

    def __init__(
        self,
        auto_threshold: float = 0.8,
        passive_threshold: float = 0.3
    ):
        """
        Args:
            auto_threshold: Confidence above this → AUTO mode
            passive_threshold: Confidence above this → PASSIVE mode
                              Below this → SILENT mode
        """
        self.auto_threshold = auto_threshold
        self.passive_threshold = passive_threshold

    def create_suggestion(
        self,
        action: str,
        route_decision: RouteDecision,
        alternatives: Optional[List[str]] = None
    ) -> Suggestion:
        """
        Create a suggestion with appropriate gating.

        Args:
            action: The suggested action
            route_decision: Router's decision (contains confidence)
            alternatives: Other possible actions

        Returns:
            Suggestion with mode set based on confidence
        """
        # Determine mode from confidence
        mode = self._determine_mode(route_decision)

        # Generate rationale
        rationale = self._generate_rationale(route_decision)

        return Suggestion(
            action=action,
            confidence=self._extract_confidence(route_decision),
            mode=mode,
            rationale=rationale,
            alternatives=alternatives
        )

    def _determine_mode(self, route_decision: RouteDecision) -> SuggestionMode:
        """
        Determine suggestion mode based on confidence.

        Logic:
        - ConfidenceLevel.HIGH → AUTO (if confidence score also high)
        - ConfidenceLevel.MEDIUM → PASSIVE
        - ConfidenceLevel.LOW → SILENT
        """
        # Map confidence level to numeric value
        confidence = self._extract_confidence(route_decision)

        if confidence >= self.auto_threshold:
            return SuggestionMode.AUTO
        elif confidence >= self.passive_threshold:
            return SuggestionMode.PASSIVE
        else:
            return SuggestionMode.SILENT

    def _extract_confidence(self, route_decision: RouteDecision) -> float:
        """
        Extract numeric confidence from RouteDecision.

        Maps ConfidenceLevel enum to 0.0-1.0 range.
        """
        if route_decision.confidence == ConfidenceLevel.CONFIDENT:
            return 0.9
        elif route_decision.confidence == ConfidenceLevel.CONFUSED:
            return 0.2
        else:
            return 0.5

    def _generate_rationale(self, route_decision: RouteDecision) -> str:
        """Generate explanation for why this suggestion is being made."""
        route = route_decision.route
        confidence = route_decision.confidence

        if confidence == ConfidenceLevel.CONFIDENT:
            return f"High confidence based on {route.name} routing"
        elif confidence == ConfidenceLevel.CONFUSED:
            return f"Low confidence ({route.name})"
        else:
            return f"Moderate confidence from {route.name}"

    def filter_suggestions(
        self,
        suggestions: List[Suggestion],
        min_mode: SuggestionMode = SuggestionMode.PASSIVE
    ) -> List[Suggestion]:
        """
        Filter suggestions by mode.

        Args:
            suggestions: List of all suggestions
            min_mode: Minimum mode to include
                     (e.g., PASSIVE includes PASSIVE and AUTO, not SILENT)

        Returns:
            Filtered list
        """
        mode_order = {
            SuggestionMode.SILENT: 0,
            SuggestionMode.PASSIVE: 1,
            SuggestionMode.AUTO: 2
        }

        min_level = mode_order[min_mode]

        return [
            s for s in suggestions
            if mode_order[s.mode] >= min_level
        ]

    def should_execute_auto(self, suggestion: Suggestion) -> bool:
        """
        Check if suggestion should be auto-executed.

        Returns True only for AUTO mode with high confidence.
        """
        return (suggestion.mode == SuggestionMode.AUTO and
                suggestion.confidence >= self.auto_threshold)

    def format_passive_indicator(self, suggestion: Suggestion) -> str:
        """
        Format a passive indicator for medium-confidence suggestions.

        Returns a subtle hint string.
        """
        if suggestion.mode != SuggestionMode.PASSIVE:
            return ""

        # Format: "Suggestion: <action> (confidence: XX%)"
        confidence_str = f"{suggestion.confidence:.0%}"
        indicator = f"[Suggestion: {suggestion.action} ({confidence_str})]"

        return indicator

    def generate_suggestions_for_file(self, file_content: str) -> List[Suggestion]:
        """
        Generate suggestions for a file's content.

        Heuristics:
        - TODO/FIXME comments
        - Missing docstrings on functions
        """
        suggestions: List[Suggestion] = []

        # TODO/FIXME comments
        for idx, line in enumerate(file_content.splitlines()):
            if "TODO" in line or "FIXME" in line:
                text = line.strip()
                suggestions.append(Suggestion(
                    action=f"Address TODO/FIXME: {text[:80]}",
                    confidence=0.4,
                    mode=SuggestionMode.PASSIVE,
                    rationale="TODO/FIXME comment found",
                    line_number=idx
                ))

        # Missing docstrings on functions
        try:
            tree = ast.parse(file_content)
        except SyntaxError:
            tree = None

        if tree:
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if ast.get_docstring(node) is None:
                        suggestions.append(Suggestion(
                            action=f"Add docstring for function '{node.name}'",
                            confidence=0.35,
                            mode=SuggestionMode.PASSIVE,
                            rationale="Function lacks docstring",
                            line_number=max(0, node.lineno - 1)
                        ))

        return suggestions[:10]


class SuggestionHistory:
    """
    Tracks suggestion history to improve future suggestions.

    Monitors:
    - Which suggestions were accepted vs rejected
    - Patterns in user choices
    """

    def __init__(self, max_history: int = 100):
        """
        Args:
            max_history: Maximum suggestions to remember
        """
        self.max_history = max_history
        self.history: List[Dict[str, Any]] = []

    def record_suggestion(
        self,
        suggestion: Suggestion,
        accepted: bool,
        user_choice: Optional[str] = None
    ):
        """
        Record a suggestion outcome.

        Args:
            suggestion: The suggestion that was made
            accepted: Did user accept it?
            user_choice: What did user actually choose (if different)
        """
        record = {
            "action": suggestion.action,
            "confidence": suggestion.confidence,
            "mode": suggestion.mode.name,
            "accepted": accepted,
            "user_choice": user_choice,
            "timestamp": self._get_timestamp()
        }

        self.history.append(record)

        # Trim history
        if len(self.history) > self.max_history:
            self.history.pop(0)

    def get_acceptance_rate(self, mode: Optional[SuggestionMode] = None) -> float:
        """
        Calculate acceptance rate.

        Args:
            mode: Filter by mode (or None for all)

        Returns:
            Acceptance rate (0.0-1.0)
        """
        if mode:
            filtered = [h for h in self.history if h["mode"] == mode.name]
        else:
            filtered = self.history

        if not filtered:
            return 0.5  # Unknown

        accepted_count = sum(1 for h in filtered if h["accepted"])
        return accepted_count / len(filtered)

    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about suggestion history."""
        if not self.history:
            return {
                "total_suggestions": 0,
                "acceptance_rate": 0.0,
                "by_mode": {}
            }

        total = len(self.history)
        accepted = sum(1 for h in self.history if h["accepted"])

        by_mode = {}
        for mode in SuggestionMode:
            mode_history = [h for h in self.history if h["mode"] == mode.name]
            if mode_history:
                mode_accepted = sum(1 for h in mode_history if h["accepted"])
                by_mode[mode.name] = {
                    "count": len(mode_history),
                    "acceptance_rate": mode_accepted / len(mode_history)
                }

        return {
            "total_suggestions": total,
            "acceptance_rate": accepted / total,
            "by_mode": by_mode,
            "recent_suggestions": self.history[-5:]
        }

    def _get_timestamp(self) -> float:
        """Get current timestamp."""
        import time
        return time.time()


class AdaptiveSuggestionEngine(SuggestionEngine):
    """
    Suggestion engine with PID-controlled threshold adaptation.

    Uses PID control to prevent oscillation between spammy and silent states.
    Strategy 3 from Logic Proposal: Replace linear adaptation with PID.
    """

    def __init__(
        self,
        auto_threshold: float = 0.8,
        passive_threshold: float = 0.3,
        target_acceptance: float = 0.7,
        use_pid: bool = True
    ):
        """
        Args:
            auto_threshold: Initial AUTO threshold
            passive_threshold: Initial PASSIVE threshold
            target_acceptance: Target acceptance rate for PID (0.0-1.0)
            use_pid: Use PID control (True) or legacy linear (False)
        """
        super().__init__(auto_threshold, passive_threshold)
        self.history = SuggestionHistory()
        self.use_pid = use_pid

        if use_pid:
            from pid_controller import PIDController, WindowedAcceptanceTracker
            self.pid = PIDController(
                setpoint=target_acceptance,
                kp=0.5,  # Proportional: react to current error
                ki=0.1,  # Integral: prevent getting stuck
                kd=0.2   # Derivative: react to frustration spikes
            )
            self.acceptance_tracker = WindowedAcceptanceTracker(window_seconds=300)
        else:
            self.pid = None
            self.acceptance_tracker = None

    def record_feedback(
        self,
        suggestion: Suggestion,
        accepted: bool,
        user_choice: Optional[str] = None
    ):
        """
        Record user feedback and adapt thresholds using PID.

        Args:
            suggestion: The suggestion made
            accepted: Did user accept?
            user_choice: What user actually chose
        """
        # Record in history
        self.history.record_suggestion(suggestion, accepted, user_choice)

        if self.use_pid and self.acceptance_tracker:
            # Track acceptance in windowed manner
            self.acceptance_tracker.record(accepted)

            # Only update PID if we have enough data
            if self.acceptance_tracker.get_event_count() >= 5:
                self._adapt_thresholds_pid()
        else:
            # Legacy linear adaptation (kept for comparison)
            self._adapt_thresholds_legacy(suggestion, accepted)

    def _adapt_thresholds_pid(self):
        """
        Adjust thresholds using PID control.

        Prevents oscillation by considering:
        - P: Current acceptance rate deviation
        - I: Long-term history
        - D: Rate of change (frustration spikes)
        """
        current_acceptance = self.acceptance_tracker.get_acceptance_rate()
        if current_acceptance is None:
            return

        # Get PID adjustment
        adjustment = self.pid.update(current_acceptance)

        # Apply to auto_threshold
        # Negative adjustment = lower acceptance than target → raise threshold
        # Positive adjustment = higher acceptance → lower threshold
        self.auto_threshold -= adjustment  # Inverted: low acceptance → raise threshold

        # Clamp to reasonable range
        self.auto_threshold = max(0.7, min(0.95, self.auto_threshold))

    def _adapt_thresholds_legacy(self, suggestion: Suggestion, accepted: bool):
        """
        Legacy linear adaptation (for comparison).

        PROBLEM: This causes oscillation!
        """
        adapt_rate = 0.1  # Fixed for legacy

        if suggestion.mode == SuggestionMode.AUTO and not accepted:
            # User rejected auto-execution → be more conservative
            self.auto_threshold += adapt_rate * 0.1
            self.auto_threshold = min(self.auto_threshold, 0.95)

        elif suggestion.mode == SuggestionMode.PASSIVE and accepted:
            # User accepted passive suggestion → could be more aggressive
            self.auto_threshold -= adapt_rate * 0.05
            self.auto_threshold = max(self.auto_threshold, 0.7)

    def get_current_thresholds(self) -> Dict[str, float]:
        """Get current adaptive thresholds."""
        return {
            "auto_threshold": self.auto_threshold,
            "passive_threshold": self.passive_threshold
        }


def create_suggestion_engine(
    auto_threshold: float = 0.8,
    passive_threshold: float = 0.3,
    adaptive: bool = False
) -> SuggestionEngine:
    """
    Factory function for SuggestionEngine.

    Args:
        auto_threshold: Confidence for auto-execution
        passive_threshold: Confidence for passive hints
        adaptive: Use adaptive thresholds?

    Returns:
        SuggestionEngine or AdaptiveSuggestionEngine
    """
    if adaptive:
        return AdaptiveSuggestionEngine(
            auto_threshold=auto_threshold,
            passive_threshold=passive_threshold
        )
    else:
        return SuggestionEngine(
            auto_threshold=auto_threshold,
            passive_threshold=passive_threshold
        )
