"""
Tests for Claire v4.2 Personality Module.
"""

import json
import tempfile
from pathlib import Path

import pytest

from claire.personality import (
    PersonalityState,
    PersonalityConfig,
    TraitAxis,
    FeedbackVerdict,
    MercyFeedback,
    StylePattern,
    IdentityBelief,
)


class TestPersonalityState:
    """Tests for PersonalityState core functionality."""

    def test_initial_traits_neutral(self):
        """All traits should start at 0.5."""
        state = PersonalityState()
        for axis in TraitAxis:
            assert state.get_trait(axis) == 0.5

    def test_feedback_accepted_reinforces(self):
        """Accepted feedback should reinforce current traits (small change)."""
        state = PersonalityState()
        # Move boldness away from neutral first
        state._traits[TraitAxis.BOLDNESS] = 0.7

        feedback = MercyFeedback(verdict=FeedbackVerdict.ACCEPTED)
        deltas = state.update_from_mercy_feedback(feedback)

        # Boldness should be reinforced (increase slightly since > 0.5)
        assert state.get_trait(TraitAxis.BOLDNESS) >= 0.7

    def test_feedback_over_speculative_reduces_boldness(self):
        """Over-speculative feedback should reduce boldness and increase hedging."""
        state = PersonalityState()
        initial_boldness = state.get_trait(TraitAxis.BOLDNESS)
        initial_hedging = state.get_trait(TraitAxis.HEDGING)

        feedback = MercyFeedback(verdict=FeedbackVerdict.OVER_SPECULATIVE)
        deltas = state.update_from_mercy_feedback(feedback)

        assert state.get_trait(TraitAxis.BOLDNESS) < initial_boldness
        assert state.get_trait(TraitAxis.HEDGING) > initial_hedging

    def test_feedback_too_cautious_increases_boldness(self):
        """Too-cautious feedback should increase boldness and reduce hedging."""
        state = PersonalityState()
        initial_boldness = state.get_trait(TraitAxis.BOLDNESS)
        initial_hedging = state.get_trait(TraitAxis.HEDGING)

        feedback = MercyFeedback(verdict=FeedbackVerdict.TOO_CAUTIOUS)
        deltas = state.update_from_mercy_feedback(feedback)

        assert state.get_trait(TraitAxis.BOLDNESS) > initial_boldness
        assert state.get_trait(TraitAxis.HEDGING) < initial_hedging

    def test_trait_bounds(self):
        """Traits should stay within [0, 1]."""
        state = PersonalityState()

        # Try to push boldness below 0
        for _ in range(100):
            feedback = MercyFeedback(verdict=FeedbackVerdict.OVER_SPECULATIVE)
            state.update_from_mercy_feedback(feedback)

        assert state.get_trait(TraitAxis.BOLDNESS) >= 0.0
        assert state.get_trait(TraitAxis.BOLDNESS) <= 1.0

    def test_diminishing_returns_at_extremes(self):
        """Changes should be smaller when traits are at extremes."""
        state = PersonalityState()
        state._traits[TraitAxis.BOLDNESS] = 0.9  # Near max

        # Try to increase further
        feedback = MercyFeedback(verdict=FeedbackVerdict.TOO_CAUTIOUS)
        deltas = state.update_from_mercy_feedback(feedback)

        # Change should be small due to diminishing returns
        assert state.get_trait(TraitAxis.BOLDNESS) < 0.95


class TestStylePatterns:
    """Tests for style pattern learning."""

    def test_add_style_pattern(self):
        """Should be able to add style patterns."""
        state = PersonalityState()
        pattern = state.add_style_pattern(
            "use analogies for technical explanations",
            {"technical", "explanation"}
        )

        assert pattern.pattern == "use analogies for technical explanations"
        assert pattern.context_tags == {"technical", "explanation"}
        assert pattern.occurrences == 0

    def test_get_applicable_patterns(self):
        """Should retrieve patterns matching context."""
        state = PersonalityState()
        state.add_style_pattern("use analogies", {"technical"})
        state.add_style_pattern("be brief", {"casual"})

        applicable = state.get_applicable_patterns({"technical", "code"})
        assert len(applicable) == 1
        assert applicable[0].pattern == "use analogies"

    def test_pattern_acceptance_tracking(self):
        """Pattern acceptance rate should update with feedback."""
        state = PersonalityState()
        state.add_style_pattern("use analogies", {"technical"})

        # Simulate using the pattern and getting accepted
        for _ in range(5):
            feedback = MercyFeedback(
                verdict=FeedbackVerdict.ACCEPTED,
                patterns_used=["use analogies"]
            )
            state.update_from_mercy_feedback(feedback)

        pattern = state._style_patterns[0]
        assert pattern.occurrences == 5
        assert pattern.acceptances == 5
        assert pattern.acceptance_rate == 1.0

    def test_pattern_pruning(self):
        """Low-performing patterns should be pruned."""
        config = PersonalityConfig(style_max_patterns=5)
        state = PersonalityState(config=config)

        # Add many patterns
        for i in range(10):
            p = state.add_style_pattern(f"pattern_{i}", {"test"})
            p.occurrences = 10
            p.acceptances = 1 if i < 5 else 9  # First 5 have low acceptance

        # Force pruning
        state._prune_style_patterns()

        # Should keep high-performing patterns
        assert len(state._style_patterns) <= 5


class TestIdentityBeliefs:
    """Tests for identity belief formation."""

    def test_no_identity_without_threshold(self):
        """Identity should not form without sufficient events."""
        config = PersonalityConfig(
            identity_min_events=7,
            identity_min_sessions=3,
        )
        state = PersonalityState(config=config, session_id="session_1")

        # Only 3 events in 1 session
        for _ in range(3):
            feedback = MercyFeedback(verdict=FeedbackVerdict.OVER_SPECULATIVE)
            state.update_from_mercy_feedback(feedback)

        assert len(state.get_identity_beliefs()) == 0

    def test_identity_forms_with_threshold(self):
        """Identity should form after threshold events across sessions."""
        config = PersonalityConfig(
            identity_min_events=7,
            identity_min_sessions=3,
        )

        # Simulate across multiple sessions
        all_events = []
        for session_num in range(3):
            state = PersonalityState(config=config, session_id=f"session_{session_num}")
            # Load previous state (simulating persistence)
            state._pending_identity_signals = {
                "boldness:-1": all_events.copy()
            }

            for _ in range(3):
                feedback = MercyFeedback(verdict=FeedbackVerdict.OVER_SPECULATIVE)
                state.update_from_mercy_feedback(feedback)

            # Collect events for next session
            if "boldness:-1" in state._pending_identity_signals:
                all_events = state._pending_identity_signals["boldness:-1"].copy()

        # After 9 events across 3 sessions, identity should form
        # (Need to check final state)
        assert len(state.get_identity_beliefs()) == 1
        belief = state.get_identity_beliefs()[0]
        assert belief.trait_axis == TraitAxis.BOLDNESS
        assert belief.direction == -1
        assert "cautious" in belief.text.lower()


class TestPersistence:
    """Tests for save/load functionality."""

    def test_save_and_load(self):
        """State should survive save/load cycle."""
        state = PersonalityState(session_id="test_session")

        # Modify state
        state._traits[TraitAxis.BOLDNESS] = 0.3
        state._traits[TraitAxis.WARMTH] = 0.8
        state.add_style_pattern("be concise", {"code"})

        # Save to temp file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            path = Path(f.name)

        try:
            state.save(path)

            # Load into new state
            loaded = PersonalityState.load(path, session_id="new_session")

            assert loaded.get_trait(TraitAxis.BOLDNESS) == 0.3
            assert loaded.get_trait(TraitAxis.WARMTH) == 0.8
            assert len(loaded._style_patterns) == 1
            assert loaded._style_patterns[0].pattern == "be concise"
        finally:
            path.unlink()

    def test_load_nonexistent_creates_fresh(self):
        """Loading from nonexistent file should create fresh state."""
        path = Path("/nonexistent/path/state.json")
        state = PersonalityState.load(path)

        # Should have default values
        for axis in TraitAxis:
            assert state.get_trait(axis) == 0.5

    def test_reset(self):
        """Reset should restore defaults."""
        state = PersonalityState()
        state._traits[TraitAxis.BOLDNESS] = 0.2
        state.add_style_pattern("test", {"test"})

        state.reset()

        assert state.get_trait(TraitAxis.BOLDNESS) == 0.5
        assert len(state._style_patterns) == 0


class TestGenerationHints:
    """Tests for generation hint computation."""

    def test_get_generation_hints(self):
        """Should return structured hints for generation."""
        state = PersonalityState()
        state._traits[TraitAxis.BOLDNESS] = 0.7
        state.add_style_pattern("use examples", {"technical"})

        hints = state.get_generation_hints({"technical"})

        assert hints["traits"]["boldness"] == 0.7
        assert len(hints["applicable_patterns"]) == 1
        assert hints["applicable_patterns"][0]["pattern"] == "use examples"


class TestDriftDetection:
    """Tests for severe drift detection."""

    def test_no_drift_normally(self):
        """Should not detect drift under normal conditions."""
        state = PersonalityState()

        # Mix of feedback
        for _ in range(30):
            feedback = MercyFeedback(verdict=FeedbackVerdict.ACCEPTED)
            state.update_from_mercy_feedback(feedback)
        for _ in range(20):
            feedback = MercyFeedback(verdict=FeedbackVerdict.FILTERED)
            state.update_from_mercy_feedback(feedback)

        assert state.detect_severe_drift() is None

    def test_detect_severe_negative_feedback(self):
        """Should detect if almost all feedback is negative."""
        state = PersonalityState()

        # All negative feedback
        for _ in range(50):
            feedback = MercyFeedback(verdict=FeedbackVerdict.REJECTED)
            state.update_from_mercy_feedback(feedback)

        result = state.detect_severe_drift(window=50)
        assert result == "severe_negative_feedback"

    def test_detect_extreme_traits(self):
        """Should detect if multiple traits are at extremes."""
        state = PersonalityState()

        # Force traits to extremes
        state._traits[TraitAxis.BOLDNESS] = 0.05
        state._traits[TraitAxis.HEDGING] = 0.95
        state._traits[TraitAxis.WARMTH] = 0.02

        # Need feedback history for drift detection
        for _ in range(50):
            state._feedback_history.append(
                type('FeedbackEvent', (), {
                    'verdict': FeedbackVerdict.ACCEPTED,
                    'trait_deltas': {}
                })()
            )

        result = state.detect_severe_drift()
        assert result == "multiple_extreme_traits"


class TestToneAndStyleHints:
    """Tests for tone/style hint processing."""

    def test_warm_tone_hint(self):
        """Warm tone hint should increase warmth."""
        state = PersonalityState()
        initial = state.get_trait(TraitAxis.WARMTH)

        feedback = MercyFeedback(
            verdict=FeedbackVerdict.WRONG_TONE,
            tone_hint="warmer"
        )
        state.update_from_mercy_feedback(feedback)

        assert state.get_trait(TraitAxis.WARMTH) > initial

    def test_formal_tone_hint(self):
        """Formal tone hint should increase formality."""
        state = PersonalityState()
        initial = state.get_trait(TraitAxis.FORMALITY)

        feedback = MercyFeedback(
            verdict=FeedbackVerdict.WRONG_TONE,
            tone_hint="more formal"
        )
        state.update_from_mercy_feedback(feedback)

        assert state.get_trait(TraitAxis.FORMALITY) > initial

    def test_shorter_style_hint(self):
        """Shorter style hint should decrease verbosity."""
        state = PersonalityState()
        initial = state.get_trait(TraitAxis.VERBOSITY)

        feedback = MercyFeedback(
            verdict=FeedbackVerdict.WRONG_LENGTH,
            style_hint="shorter"
        )
        state.update_from_mercy_feedback(feedback)

        assert state.get_trait(TraitAxis.VERBOSITY) < initial
