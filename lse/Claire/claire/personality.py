"""
Claire v4.2 Personality Module - Persistent, evolving personality state.

Implements PersonalityState v1 (minimal):
- 5 trait axes (slow-moving via EMA)
- Style patterns (contextual, lightweight)
- Identity beliefs (rare, high threshold)
- Feedback loop from Mercy verdicts
"""

import json
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional
from collections import deque


# =============================================================================
# Configuration
# =============================================================================

@dataclass
class PersonalityConfig:
    """Configuration for personality system."""

    # Trait defaults (all start neutral)
    trait_default: float = 0.5

    # Drift rate (EMA alpha - lower = slower change)
    drift_rate: float = 0.05

    # Drift amounts per feedback type
    drift_penalty: float = 0.02      # When filtered/rejected
    drift_reinforce: float = 0.01    # When accepted
    drift_strong_penalty: float = 0.03  # When severely filtered

    # Identity formation thresholds
    identity_min_events: int = 7           # N >= 7 similar feedback events
    identity_min_sessions: int = 3         # Over >= 3 sessions
    identity_confidence_threshold: float = 0.7  # Pattern consistency

    # Style pattern thresholds
    style_min_occurrences: int = 3         # Before tracking acceptance rate
    style_prune_threshold: float = 0.2     # Remove if acceptance < 20%
    style_max_patterns: int = 20           # Limit pattern list size

    # Persistence
    state_file: str = "personality_state.json"


DEFAULT_PERSONALITY_CONFIG = PersonalityConfig()


# =============================================================================
# Enums and Types
# =============================================================================

class TraitAxis(str, Enum):
    """The 5 personality trait axes."""
    BOLDNESS = "boldness"       # Speculation tolerance
    VERBOSITY = "verbosity"     # Length preference
    FORMALITY = "formality"     # Register (formal vs casual)
    HEDGING = "hedging"         # Epistemic caution in wording
    WARMTH = "warmth"           # Affective tone


class FeedbackVerdict(str, Enum):
    """Verdict types from Mercy feedback."""
    ACCEPTED = "accepted"               # Candidate used as-is or minimally edited
    FILTERED = "filtered"               # Speculation removed but core kept
    REJECTED = "rejected"               # Candidate not used
    OVER_SPECULATIVE = "over_speculative"  # Too much speculation
    TOO_CAUTIOUS = "too_cautious"       # User wanted more creativity
    WRONG_TONE = "wrong_tone"           # Style/register mismatch
    WRONG_LENGTH = "wrong_length"       # Verbosity mismatch


# =============================================================================
# Data Structures
# =============================================================================

@dataclass
class StylePattern:
    """
    Learned micro-pattern for expression style.

    Example: "use analogies when explaining algorithms" with context "technical"
    """
    pattern: str                    # Description of the pattern
    context_tags: set[str]          # When to apply (e.g., {"technical", "explanation"})
    occurrences: int = 0            # Times this pattern was used
    acceptances: int = 0            # Times Mercy accepted candidates using this
    created_at: float = field(default_factory=time.time)
    last_used: float = field(default_factory=time.time)

    @property
    def acceptance_rate(self) -> float:
        """Acceptance rate (0-1). Returns 0.5 if insufficient data."""
        if self.occurrences < 3:
            return 0.5  # Neutral until we have data
        return self.acceptances / self.occurrences

    def to_dict(self) -> dict:
        return {
            "pattern": self.pattern,
            "context_tags": list(self.context_tags),
            "occurrences": self.occurrences,
            "acceptances": self.acceptances,
            "created_at": self.created_at,
            "last_used": self.last_used,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "StylePattern":
        return cls(
            pattern=data["pattern"],
            context_tags=set(data["context_tags"]),
            occurrences=data["occurrences"],
            acceptances=data["acceptances"],
            created_at=data["created_at"],
            last_used=data["last_used"],
        )


@dataclass
class IdentityBelief:
    """
    'I am...' / 'I tend to...' statements that persist and shape generation.

    These are self-referential and influence candidate style, not content.
    Formed only after consistent feedback across multiple sessions.
    """
    text: str                       # "I tend to over-explain technical concepts"
    confidence: float               # How settled this identity is (0-1)
    trait_axis: TraitAxis           # Which trait this relates to
    direction: int                  # +1 (high trait) or -1 (low trait)
    formed_from_count: int          # Number of feedback events that formed it
    session_ids: set[str]           # Sessions that contributed
    formed_at: float = field(default_factory=time.time)
    last_reinforced: float = field(default_factory=time.time)
    reinforcement_count: int = 0

    def reinforce(self, boost: float = 0.05) -> None:
        """Reinforce this identity belief."""
        self.confidence = min(1.0, self.confidence + boost)
        self.last_reinforced = time.time()
        self.reinforcement_count += 1

    def decay(self, amount: float = 0.01) -> None:
        """Decay confidence if not reinforced."""
        self.confidence = max(0.0, self.confidence - amount)

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "confidence": self.confidence,
            "trait_axis": self.trait_axis.value,
            "direction": self.direction,
            "formed_from_count": self.formed_from_count,
            "session_ids": list(self.session_ids),
            "formed_at": self.formed_at,
            "last_reinforced": self.last_reinforced,
            "reinforcement_count": self.reinforcement_count,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "IdentityBelief":
        return cls(
            text=data["text"],
            confidence=data["confidence"],
            trait_axis=TraitAxis(data["trait_axis"]),
            direction=data["direction"],
            formed_from_count=data["formed_from_count"],
            session_ids=set(data["session_ids"]),
            formed_at=data["formed_at"],
            last_reinforced=data["last_reinforced"],
            reinforcement_count=data["reinforcement_count"],
        )


@dataclass
class FeedbackEvent:
    """Record of a single feedback event from Mercy."""
    timestamp: float
    session_id: str
    verdict: FeedbackVerdict
    style_hint: Optional[str]       # e.g., "more formal", "shorter"
    tone_hint: Optional[str]        # e.g., "warmer", "more neutral"
    trait_deltas: dict[str, float]  # Trait changes applied

    def to_dict(self) -> dict:
        return {
            "timestamp": self.timestamp,
            "session_id": self.session_id,
            "verdict": self.verdict.value,
            "style_hint": self.style_hint,
            "tone_hint": self.tone_hint,
            "trait_deltas": self.trait_deltas,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "FeedbackEvent":
        return cls(
            timestamp=data["timestamp"],
            session_id=data["session_id"],
            verdict=FeedbackVerdict(data["verdict"]),
            style_hint=data["style_hint"],
            tone_hint=data["tone_hint"],
            trait_deltas=data["trait_deltas"],
        )


@dataclass
class MercyFeedback:
    """Feedback structure sent from Mercy to Claire."""
    verdict: FeedbackVerdict
    style_hint: Optional[str] = None    # e.g., "shorter", "more formal"
    tone_hint: Optional[str] = None     # e.g., "warmer", "more cautious"
    context_tags: set[str] = field(default_factory=set)  # Current context
    patterns_used: list[str] = field(default_factory=list)  # Patterns Claire used


# =============================================================================
# Main PersonalityState Class
# =============================================================================

class PersonalityState:
    """
    Persistent personality that evolves based on Mercy feedback.

    Unlike Mercy beliefs (factual, about the world), these are
    self-model traits that shape generation style.
    """

    def __init__(
        self,
        config: PersonalityConfig = DEFAULT_PERSONALITY_CONFIG,
        session_id: Optional[str] = None,
    ) -> None:
        self._config = config
        self._session_id = session_id or f"session_{int(time.time())}"

        # Core trait dimensions (0.0 to 1.0, start neutral)
        self._traits: dict[TraitAxis, float] = {
            axis: config.trait_default for axis in TraitAxis
        }

        # Learned style patterns
        self._style_patterns: list[StylePattern] = []

        # Identity beliefs (rare, high threshold)
        self._identity_beliefs: list[IdentityBelief] = []

        # Feedback history for drift calculation and identity formation
        self._feedback_history: deque[FeedbackEvent] = deque(maxlen=1000)

        # Tracking for identity formation
        self._pending_identity_signals: dict[str, list[FeedbackEvent]] = {}

    # -------------------------------------------------------------------------
    # Trait Access
    # -------------------------------------------------------------------------

    def get_trait(self, axis: TraitAxis) -> float:
        """Get current value for a trait axis."""
        return self._traits[axis]

    def get_all_traits(self) -> dict[TraitAxis, float]:
        """Get all trait values."""
        return self._traits.copy()

    def get_traits_dict(self) -> dict[str, float]:
        """Get traits as string-keyed dict for serialization."""
        return {axis.value: value for axis, value in self._traits.items()}

    # -------------------------------------------------------------------------
    # Style Patterns
    # -------------------------------------------------------------------------

    def get_applicable_patterns(self, context_tags: set[str]) -> list[StylePattern]:
        """Get style patterns applicable to the current context."""
        applicable = []
        for pattern in self._style_patterns:
            # Pattern applies if any of its tags match context
            if pattern.context_tags & context_tags:
                applicable.append(pattern)
        # Sort by acceptance rate (best patterns first)
        return sorted(applicable, key=lambda p: p.acceptance_rate, reverse=True)

    def add_style_pattern(self, pattern: str, context_tags: set[str]) -> StylePattern:
        """Add or update a style pattern."""
        # Check if pattern already exists
        for existing in self._style_patterns:
            if existing.pattern == pattern:
                existing.context_tags |= context_tags
                existing.last_used = time.time()
                return existing

        # Create new pattern
        new_pattern = StylePattern(pattern=pattern, context_tags=context_tags)
        self._style_patterns.append(new_pattern)

        # Prune if too many patterns
        self._prune_style_patterns()

        return new_pattern

    def _prune_style_patterns(self) -> None:
        """Remove low-performing patterns if we have too many."""
        if len(self._style_patterns) <= self._config.style_max_patterns:
            return

        # Remove patterns with low acceptance rate (if enough data)
        self._style_patterns = [
            p for p in self._style_patterns
            if p.occurrences < self._config.style_min_occurrences
            or p.acceptance_rate >= self._config.style_prune_threshold
        ]

        # If still too many, remove oldest low-performers
        if len(self._style_patterns) > self._config.style_max_patterns:
            self._style_patterns.sort(
                key=lambda p: (p.acceptance_rate, p.last_used),
                reverse=True
            )
            self._style_patterns = self._style_patterns[:self._config.style_max_patterns]

    # -------------------------------------------------------------------------
    # Identity Beliefs
    # -------------------------------------------------------------------------

    def get_identity_beliefs(self) -> list[IdentityBelief]:
        """Get all identity beliefs."""
        return self._identity_beliefs.copy()

    def get_identity_for_trait(self, axis: TraitAxis) -> Optional[IdentityBelief]:
        """Get identity belief for a specific trait, if any."""
        for belief in self._identity_beliefs:
            if belief.trait_axis == axis:
                return belief
        return None

    # -------------------------------------------------------------------------
    # Feedback Processing
    # -------------------------------------------------------------------------

    def update_from_mercy_feedback(self, feedback: MercyFeedback) -> dict[str, float]:
        """
        Process feedback from Mercy and update personality state.

        Returns:
            Dict of trait deltas applied
        """
        deltas: dict[str, float] = {}

        # Apply trait drift based on verdict
        if feedback.verdict == FeedbackVerdict.ACCEPTED:
            # Reinforce current traits (small positive drift)
            deltas = self._reinforce_current_traits()

        elif feedback.verdict == FeedbackVerdict.OVER_SPECULATIVE:
            deltas[TraitAxis.BOLDNESS.value] = self._drift_trait(
                TraitAxis.BOLDNESS, -self._config.drift_penalty
            )
            deltas[TraitAxis.HEDGING.value] = self._drift_trait(
                TraitAxis.HEDGING, +self._config.drift_penalty
            )

        elif feedback.verdict == FeedbackVerdict.TOO_CAUTIOUS:
            deltas[TraitAxis.BOLDNESS.value] = self._drift_trait(
                TraitAxis.BOLDNESS, +self._config.drift_penalty
            )
            deltas[TraitAxis.HEDGING.value] = self._drift_trait(
                TraitAxis.HEDGING, -self._config.drift_penalty
            )

        elif feedback.verdict == FeedbackVerdict.WRONG_TONE:
            # Use tone_hint to determine direction
            if feedback.tone_hint:
                deltas.update(self._apply_tone_hint(feedback.tone_hint))

        elif feedback.verdict == FeedbackVerdict.WRONG_LENGTH:
            # Use style_hint to determine direction
            if feedback.style_hint:
                deltas.update(self._apply_style_hint(feedback.style_hint))

        elif feedback.verdict in (FeedbackVerdict.FILTERED, FeedbackVerdict.REJECTED):
            # General penalty - reduce boldness slightly
            deltas[TraitAxis.BOLDNESS.value] = self._drift_trait(
                TraitAxis.BOLDNESS, -self._config.drift_penalty * 0.5
            )

        # Update style pattern acceptance rates
        for pattern_text in feedback.patterns_used:
            for pattern in self._style_patterns:
                if pattern.pattern == pattern_text:
                    pattern.occurrences += 1
                    if feedback.verdict == FeedbackVerdict.ACCEPTED:
                        pattern.acceptances += 1
                    pattern.last_used = time.time()

        # Record feedback event
        event = FeedbackEvent(
            timestamp=time.time(),
            session_id=self._session_id,
            verdict=feedback.verdict,
            style_hint=feedback.style_hint,
            tone_hint=feedback.tone_hint,
            trait_deltas=deltas,
        )
        self._feedback_history.append(event)

        # Check for identity formation
        self._check_identity_formation(event)

        return deltas

    def _drift_trait(self, axis: TraitAxis, delta: float) -> float:
        """
        Apply bounded trait drift with EMA smoothing.

        Returns the actual delta applied.
        """
        current = self._traits[axis]

        # Apply EMA smoothing
        smoothed_delta = delta * self._config.drift_rate

        # Soft bounds with diminishing returns at extremes
        if smoothed_delta > 0:
            # Harder to increase when already high
            effective_delta = smoothed_delta * (1.0 - current)
        else:
            # Harder to decrease when already low
            effective_delta = smoothed_delta * current

        new_value = max(0.0, min(1.0, current + effective_delta))
        self._traits[axis] = new_value

        return new_value - current

    def _reinforce_current_traits(self) -> dict[str, float]:
        """Small reinforcement toward current trait values when accepted."""
        deltas = {}
        # Reinforce by slightly pulling away from 0.5 (strengthen current tendency)
        for axis, value in self._traits.items():
            if abs(value - 0.5) > 0.1:  # Only reinforce if not neutral
                direction = 1 if value > 0.5 else -1
                delta = self._drift_trait(axis, direction * self._config.drift_reinforce)
                if abs(delta) > 0.0001:
                    deltas[axis.value] = delta
        return deltas

    def _apply_tone_hint(self, hint: str) -> dict[str, float]:
        """Apply trait changes based on tone hint."""
        deltas = {}
        hint_lower = hint.lower()

        if "warm" in hint_lower or "friendly" in hint_lower:
            deltas[TraitAxis.WARMTH.value] = self._drift_trait(
                TraitAxis.WARMTH, +self._config.drift_penalty
            )
        elif "cold" in hint_lower or "neutral" in hint_lower or "professional" in hint_lower:
            deltas[TraitAxis.WARMTH.value] = self._drift_trait(
                TraitAxis.WARMTH, -self._config.drift_penalty
            )

        if "formal" in hint_lower:
            deltas[TraitAxis.FORMALITY.value] = self._drift_trait(
                TraitAxis.FORMALITY, +self._config.drift_penalty
            )
        elif "casual" in hint_lower or "informal" in hint_lower:
            deltas[TraitAxis.FORMALITY.value] = self._drift_trait(
                TraitAxis.FORMALITY, -self._config.drift_penalty
            )

        if "cautious" in hint_lower or "careful" in hint_lower:
            deltas[TraitAxis.HEDGING.value] = self._drift_trait(
                TraitAxis.HEDGING, +self._config.drift_penalty
            )
        elif "confident" in hint_lower or "direct" in hint_lower:
            deltas[TraitAxis.HEDGING.value] = self._drift_trait(
                TraitAxis.HEDGING, -self._config.drift_penalty
            )

        return deltas

    def _apply_style_hint(self, hint: str) -> dict[str, float]:
        """Apply trait changes based on style hint."""
        deltas = {}
        hint_lower = hint.lower()

        if "short" in hint_lower or "brief" in hint_lower or "concise" in hint_lower:
            deltas[TraitAxis.VERBOSITY.value] = self._drift_trait(
                TraitAxis.VERBOSITY, -self._config.drift_penalty
            )
        elif "long" in hint_lower or "detailed" in hint_lower or "verbose" in hint_lower:
            deltas[TraitAxis.VERBOSITY.value] = self._drift_trait(
                TraitAxis.VERBOSITY, +self._config.drift_penalty
            )

        return deltas

    # -------------------------------------------------------------------------
    # Identity Formation
    # -------------------------------------------------------------------------

    def _check_identity_formation(self, event: FeedbackEvent) -> None:
        """
        Check if consistent feedback patterns warrant forming an identity belief.

        Requires: N >= 7 similar events over >= 3 sessions
        """
        # Build key from verdict + dominant trait affected
        if not event.trait_deltas:
            return

        # Find the trait with largest delta
        max_trait = max(event.trait_deltas.keys(), key=lambda k: abs(event.trait_deltas[k]))
        max_delta = event.trait_deltas[max_trait]
        direction = 1 if max_delta > 0 else -1

        key = f"{max_trait}:{direction}"

        if key not in self._pending_identity_signals:
            self._pending_identity_signals[key] = []

        self._pending_identity_signals[key].append(event)

        # Check if we've reached threshold
        events = self._pending_identity_signals[key]
        if len(events) >= self._config.identity_min_events:
            # Check session diversity
            sessions = {e.session_id for e in events}
            if len(sessions) >= self._config.identity_min_sessions:
                # Form identity belief
                self._form_identity_belief(
                    trait_axis=TraitAxis(max_trait),
                    direction=direction,
                    events=events,
                    sessions=sessions,
                )
                # Clear pending signals for this key
                del self._pending_identity_signals[key]

    def _form_identity_belief(
        self,
        trait_axis: TraitAxis,
        direction: int,
        events: list[FeedbackEvent],
        sessions: set[str],
    ) -> IdentityBelief:
        """Form a new identity belief from consistent feedback."""
        # Generate text based on trait and direction
        text = self._generate_identity_text(trait_axis, direction)

        # Check if we already have an identity for this trait
        existing = self.get_identity_for_trait(trait_axis)
        if existing:
            if existing.direction == direction:
                # Reinforce existing
                existing.reinforce(boost=0.1)
                existing.formed_from_count += len(events)
                existing.session_ids |= sessions
                return existing
            else:
                # Conflicting - replace if new has more evidence
                if len(events) > existing.formed_from_count:
                    self._identity_beliefs.remove(existing)
                else:
                    return existing

        # Create new identity belief
        belief = IdentityBelief(
            text=text,
            confidence=self._config.identity_confidence_threshold,
            trait_axis=trait_axis,
            direction=direction,
            formed_from_count=len(events),
            session_ids=sessions,
        )
        self._identity_beliefs.append(belief)
        return belief

    def _generate_identity_text(self, trait: TraitAxis, direction: int) -> str:
        """Generate 'I tend to...' text for an identity belief."""
        templates = {
            (TraitAxis.BOLDNESS, 1): "I tend to be speculative and exploratory in my responses",
            (TraitAxis.BOLDNESS, -1): "I tend to be cautious about speculation",
            (TraitAxis.VERBOSITY, 1): "I tend to give detailed, thorough explanations",
            (TraitAxis.VERBOSITY, -1): "I tend to be concise and brief",
            (TraitAxis.FORMALITY, 1): "I tend toward formal, professional language",
            (TraitAxis.FORMALITY, -1): "I tend toward casual, conversational language",
            (TraitAxis.HEDGING, 1): "I tend to hedge and express uncertainty explicitly",
            (TraitAxis.HEDGING, -1): "I tend to be direct and confident in my statements",
            (TraitAxis.WARMTH, 1): "I tend to be warm and friendly in tone",
            (TraitAxis.WARMTH, -1): "I tend to be neutral and professional in tone",
        }
        return templates.get((trait, direction), f"I have a tendency regarding {trait.value}")

    # -------------------------------------------------------------------------
    # Persistence
    # -------------------------------------------------------------------------

    def save(self, path: Optional[Path] = None) -> None:
        """Save personality state to JSON file."""
        if path is None:
            path = Path(self._config.state_file)

        data = {
            "version": "1.0",
            "session_id": self._session_id,
            "saved_at": time.time(),
            "traits": self.get_traits_dict(),
            "style_patterns": [p.to_dict() for p in self._style_patterns],
            "identity_beliefs": [b.to_dict() for b in self._identity_beliefs],
            "feedback_history": [e.to_dict() for e in self._feedback_history],
            "pending_identity_signals": {
                k: [e.to_dict() for e in v]
                for k, v in self._pending_identity_signals.items()
            },
        }

        path.write_text(json.dumps(data, indent=2))

    @classmethod
    def load(
        cls,
        path: Optional[Path] = None,
        config: PersonalityConfig = DEFAULT_PERSONALITY_CONFIG,
        session_id: Optional[str] = None,
    ) -> "PersonalityState":
        """Load personality state from JSON file."""
        if path is None:
            path = Path(config.state_file)

        if not path.exists():
            return cls(config=config, session_id=session_id)

        data = json.loads(path.read_text())

        state = cls(config=config, session_id=session_id)

        # Load traits
        for axis_str, value in data.get("traits", {}).items():
            try:
                axis = TraitAxis(axis_str)
                state._traits[axis] = value
            except ValueError:
                pass  # Skip unknown traits

        # Load style patterns
        state._style_patterns = [
            StylePattern.from_dict(p) for p in data.get("style_patterns", [])
        ]

        # Load identity beliefs
        state._identity_beliefs = [
            IdentityBelief.from_dict(b) for b in data.get("identity_beliefs", [])
        ]

        # Load feedback history
        for event_data in data.get("feedback_history", []):
            try:
                state._feedback_history.append(FeedbackEvent.from_dict(event_data))
            except (ValueError, KeyError):
                pass  # Skip malformed events

        # Load pending identity signals
        for key, events_data in data.get("pending_identity_signals", {}).items():
            state._pending_identity_signals[key] = [
                FeedbackEvent.from_dict(e) for e in events_data
            ]

        return state

    def reset(self, keep_identity: bool = False) -> None:
        """
        Reset personality state.

        Args:
            keep_identity: If True, preserve identity beliefs but reset traits to neutral
        """
        # Reset traits to default
        self._traits = {axis: self._config.trait_default for axis in TraitAxis}

        # Clear style patterns
        self._style_patterns = []

        # Clear or keep identity beliefs
        if not keep_identity:
            self._identity_beliefs = []

        # Clear feedback history
        self._feedback_history.clear()

        # Clear pending signals
        self._pending_identity_signals = {}

    # -------------------------------------------------------------------------
    # Generation Hints
    # -------------------------------------------------------------------------

    def get_generation_hints(self, context_tags: set[str]) -> dict:
        """
        Get hints for candidate generation based on current personality state.

        Returns dict with:
        - traits: Current trait values
        - applicable_patterns: Patterns relevant to context
        - identity_statements: Any relevant identity beliefs
        """
        return {
            "traits": self.get_traits_dict(),
            "applicable_patterns": [
                {"pattern": p.pattern, "acceptance_rate": p.acceptance_rate}
                for p in self.get_applicable_patterns(context_tags)[:5]  # Top 5
            ],
            "identity_statements": [
                {"text": b.text, "confidence": b.confidence}
                for b in self._identity_beliefs
                if b.confidence > 0.5
            ],
        }

    # -------------------------------------------------------------------------
    # Drift Detection
    # -------------------------------------------------------------------------

    def detect_severe_drift(self, window: int = 50) -> Optional[str]:
        """
        Detect if personality has drifted severely (potential corruption).

        Returns reason string if severe drift detected, None otherwise.
        """
        if len(self._feedback_history) < window:
            return None

        recent = list(self._feedback_history)[-window:]

        # Check for one-sided feedback (all penalties or all reinforcement)
        verdicts = [e.verdict for e in recent]
        negative = sum(1 for v in verdicts if v in (
            FeedbackVerdict.REJECTED,
            FeedbackVerdict.OVER_SPECULATIVE,
            FeedbackVerdict.FILTERED,
        ))

        if negative > window * 0.9:
            return "severe_negative_feedback"

        # Check for traits at extremes
        extremes = sum(1 for v in self._traits.values() if v < 0.1 or v > 0.9)
        if extremes >= 3:
            return "multiple_extreme_traits"

        return None
