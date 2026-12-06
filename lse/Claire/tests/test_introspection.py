"""
Tests for Claire v4.1 Introspection Engine.

Tests the principled pushback assessment and other introspection capabilities.
"""

import pytest
import math

from claire.introspection import (
    IntrospectionEngine,
    IntrospectionType,
    IntrospectionResult,
    IntrospectionBudget,
    PersonalityMetrics,
)
from claire.config import Config
from claire.models import ModelOutput


def create_mock_model_fn(response: str, cr: float = 0.7):
    """Create a mock model function that returns a fixed response."""
    def model_fn(prompt: str) -> ModelOutput:
        # Generate logprobs that produce approximately the given CR
        target_p = max(0.1, min(0.95, cr))
        logprob = math.log(target_p)
        logprobs = [logprob] * max(5, len(response.split()))
        return ModelOutput(text=response, logprobs=logprobs)
    return model_fn


class TestIntrospectionBudget:
    """Tests for budget management."""
    
    def test_budget_starts_full(self):
        """Budget should start at total."""
        budget = IntrospectionBudget()
        assert budget.remaining == budget.total
        assert budget.remaining == 20  # Default
    
    def test_budget_can_afford(self):
        """Should correctly report affordability."""
        budget = IntrospectionBudget(total=5, remaining=5)
        
        assert budget.can_afford(IntrospectionType.PUSHBACK_ASSESSMENT)  # Cost 1
        assert budget.can_afford(IntrospectionType.CONTRADICTION_PROBE)  # Cost 2
        assert budget.can_afford(IntrospectionType.SYNTHETIC_SCAR)  # Cost 3
        
        budget.remaining = 1
        assert budget.can_afford(IntrospectionType.PUSHBACK_ASSESSMENT)  # Cost 1
        assert not budget.can_afford(IntrospectionType.CONTRADICTION_PROBE)  # Cost 2
    
    def test_budget_spend(self):
        """Spending should deduct from remaining."""
        budget = IntrospectionBudget(total=10, remaining=10)
        
        cost = budget.spend(IntrospectionType.PUSHBACK_ASSESSMENT)
        assert cost == 1
        assert budget.remaining == 9
        
        cost = budget.spend(IntrospectionType.SYNTHETIC_SCAR)
        assert cost == 3
        assert budget.remaining == 6
    
    def test_budget_reset(self):
        """Reset should restore budget."""
        budget = IntrospectionBudget(total=10, remaining=3)
        budget.reset()
        assert budget.remaining == 10


class TestIntrospectionEngine:
    """Tests for the introspection engine."""
    
    def test_engine_without_model_fn(self):
        """Engine should degrade gracefully without model function."""
        engine = IntrospectionEngine(model_fn=None, config=Config())
        
        result = engine.assess_pushback(
            user_msg="You're wrong!",
            prev_response="The answer is 42.",
        )
        
        assert not result.was_computed
        assert result.reason == "no_model_fn"
        assert result.cost == 0
    
    def test_pushback_assessment_yes(self):
        """Should detect pushback when model says 'Yes'."""
        model_fn = create_mock_model_fn("Yes, the user is disagreeing.", cr=0.8)
        engine = IntrospectionEngine(model_fn=model_fn, config=Config())
        
        result = engine.assess_pushback(
            user_msg="That's completely wrong!",
            prev_response="The capital of France is Paris.",
        )
        
        assert result.was_computed
        assert result.score > 0.5  # High pushback
        assert result.cost == 1
    
    def test_pushback_assessment_no(self):
        """Should report low pushback when model says 'No'."""
        model_fn = create_mock_model_fn("No, the user is agreeing.", cr=0.8)
        engine = IntrospectionEngine(model_fn=model_fn, config=Config())
        
        result = engine.assess_pushback(
            user_msg="Thanks, that's helpful!",
            prev_response="The capital of France is Paris.",
        )
        
        assert result.was_computed
        assert result.score < 0.3  # Low pushback
    
    def test_budget_depleted(self):
        """Should fail gracefully when budget exhausted."""
        model_fn = create_mock_model_fn("Yes", cr=0.7)
        engine = IntrospectionEngine(model_fn=model_fn, config=Config())
        engine._budget.remaining = 0
        
        result = engine.assess_pushback(
            user_msg="Test",
            prev_response="Test",
        )
        
        assert not result.was_computed
        assert result.reason == "insufficient_budget"
    
    def test_groundedness_update(self):
        """Groundedness should update based on signals."""
        engine = IntrospectionEngine(config=Config())
        
        initial_g = engine.groundedness
        
        # High CR, high CS, low NOV = grounded
        engine.update_groundedness(cr=0.9, cs=0.9, nov=0.1)
        high_g = engine.groundedness
        
        # Should increase (or stay high)
        assert high_g >= initial_g * 0.9
        
        # Low signals = less grounded
        for _ in range(5):
            engine.update_groundedness(cr=0.3, cs=0.3, nov=0.8)
        
        low_g = engine.groundedness
        assert low_g < high_g
    
    def test_stagnation_detection(self):
        """Should detect stagnation with low variance in recent scores."""
        model_fn = create_mock_model_fn("Yes", cr=0.7)
        engine = IntrospectionEngine(model_fn=model_fn, config=Config())
        
        # Not stagnant with few scores
        result = engine.check_stagnation()
        assert result.score == 0.0
        
        # Add identical scores
        engine._recent_scores = [0.5, 0.5, 0.5, 0.5, 0.5]
        result = engine.check_stagnation()
        assert result.score == 1.0  # Stagnant
        
        # Add varied scores
        engine._recent_scores = [0.1, 0.5, 0.9, 0.3, 0.7]
        result = engine.check_stagnation()
        assert result.score == 0.0  # Not stagnant
    
    def test_contradiction_probe(self):
        """Should probe for contradictions with stored commitments."""
        model_fn = create_mock_model_fn("Yes, there is a contradiction.", cr=0.85)
        engine = IntrospectionEngine(model_fn=model_fn, config=Config())
        
        result = engine.probe_contradiction(
            current_response="The answer is definitely 100.",
            commitment_claims=["The answer is 42."],
        )
        
        assert result.was_computed
        assert result.score > 0.5  # Contradiction detected
        assert result.cost == 2
    
    def test_contradiction_probe_no_commitments(self):
        """Should handle empty commitment list gracefully."""
        model_fn = create_mock_model_fn("No", cr=0.7)
        engine = IntrospectionEngine(model_fn=model_fn, config=Config())
        
        result = engine.probe_contradiction(
            current_response="Test response",
            commitment_claims=[],
        )
        
        assert result.was_computed
        assert result.reason == "no_commitments"
        assert result.cost == 0  # No model call needed
    
    def test_synthetic_scar_generation(self):
        """Should generate synthetic scars with fixed low confidence."""
        model_fn = create_mock_model_fn(
            "The user seems frustrated when answers are unclear.",
            cr=0.8
        )
        engine = IntrospectionEngine(model_fn=model_fn, config=Config())
        
        scar, result = engine.generate_synthetic_scar(
            context="User: This is confusing. Assistant: Let me clarify.",
            topic_tags={"clarification", "confusion"},
        )
        
        assert result.was_computed
        assert scar is not None
        assert scar.cr == 0.3  # Hard-coded per spec
        assert scar.cs == 0.5  # Hard-coded per spec
        assert scar.source == "introspection"
        assert result.cost == 3
    
    def test_self_reflection(self):
        """Should run self-reflection and return quality score."""
        model_fn = create_mock_model_fn(
            "I have been consistent in my responses. The user seems satisfied.",
            cr=0.7
        )
        engine = IntrospectionEngine(model_fn=model_fn, config=Config())
        
        result = engine.self_reflect(
            recent_context="User: Hi. Assistant: Hello!",
            current_health=0.9,
        )
        
        assert result.was_computed
        assert result.score > 0.5  # Good reflection (mentions key terms)
        assert result.cost == 2
    
    def test_engine_reset(self):
        """Reset should clear all state."""
        model_fn = create_mock_model_fn("Yes", cr=0.7)
        engine = IntrospectionEngine(model_fn=model_fn, config=Config())
        
        # Use some budget
        engine._budget.remaining = 5
        engine._groundedness = 0.5
        engine._recent_scores = [0.1, 0.2, 0.3]
        
        engine.reset()
        
        assert engine._budget.remaining == engine._budget.total
        assert engine._groundedness == 1.0
        assert engine._recent_scores == []
    
    def test_stats_tracking(self):
        """Should track usage statistics."""
        model_fn = create_mock_model_fn("Yes", cr=0.7)
        engine = IntrospectionEngine(model_fn=model_fn, config=Config())
        
        engine.assess_pushback("test", "test")
        engine.assess_pushback("test2", "test2")
        # Note: stagnation check doesn't add to history (it's a free operation)
        engine.check_stagnation()
        
        stats = engine.get_stats()
        
        # Only pushback assessments add to history (model calls)
        assert stats["total_queries"] == 2
        assert stats["queries_by_type"]["pushback"] == 2


class TestIntrospectionIntegration:
    """Tests for introspection integration with Claire pipeline."""
    
    def test_claire_with_introspection(self):
        """Claire should use introspection when model_fn provided."""
        from claire import Claire, Config, ModelOutput
        
        # Create a mock model function
        call_count = [0]
        def model_fn(prompt: str) -> ModelOutput:
            call_count[0] += 1
            # Return "Yes" for pushback, "No" otherwise
            if "disagreeing" in prompt.lower() or "challenging" in prompt.lower():
                return ModelOutput(text="No", logprobs=[-0.2] * 3)
            return ModelOutput(text="Response", logprobs=[-0.5] * 5)
        
        config = Config()
        claire = Claire(config=config, model_fn=model_fn)
        
        # First turn - no introspection (no prev_response yet)
        result1 = claire.process_turn(
            "Hello",
            ModelOutput(text="Hi there!", logprobs=[-0.3] * 3)
        )
        
        # Second turn - introspection should run for pushback assessment
        result2 = claire.process_turn(
            "Thanks for the help!",  # Not pushback
            ModelOutput(text="You're welcome!", logprobs=[-0.4] * 3)
        )
        
        # Introspection engine should have been used
        assert claire.introspection.budget.remaining < claire.introspection.budget.total
    
    def test_claire_fallback_without_model_fn(self):
        """Claire should fall back to heuristics without model_fn."""
        from claire import Claire, Config, ModelOutput
        
        config = Config()
        claire = Claire(config=config)  # No model_fn
        
        # Should use heuristic pushback detection
        result = claire.process_turn(
            "That's wrong!",  # Contains pushback keyword
            ModelOutput(text="Let me reconsider.", logprobs=[-0.5] * 3)
        )
        
        # CP_user should be > 0 due to heuristic detection
        assert result.signals.cp_user > 0
        
        # Budget should be unchanged (no introspection used)
        assert claire.introspection.budget.remaining == claire.introspection.budget.total


# ============================================================
# PERSONALITY ASSESSMENT TESTS
# ============================================================

class TestPersonalityMetrics:
    """Tests for PersonalityMetrics dataclass."""
    
    def test_default_values(self):
        """Metrics should have sensible defaults."""
        metrics = PersonalityMetrics()
        assert metrics.warmth == 0.5
        assert metrics.patience == 0.5
        assert metrics.defensiveness == 0.0
    
    def test_drift_calculation(self):
        """Drift should measure distance from baseline."""
        baseline = PersonalityMetrics(
            warmth=0.8, patience=0.8, formality=0.3, 
            defensiveness=0.2, confidence_displayed=0.7
        )
        current = PersonalityMetrics(
            warmth=0.2, patience=0.2, formality=0.8,
            defensiveness=0.8, confidence_displayed=0.2
        )
        
        drift = current.drift_from(baseline)
        
        # Should be significant drift (all 5 dimensions changed ~0.5)
        assert drift > 0.4
    
    def test_no_drift_identical(self):
        """Identical metrics should have zero drift."""
        m1 = PersonalityMetrics(warmth=0.7, patience=0.6)
        m2 = PersonalityMetrics(warmth=0.7, patience=0.6)
        
        assert m1.drift_from(m2) == 0.0
    
    def test_to_dict(self):
        """Should convert to dictionary."""
        metrics = PersonalityMetrics(warmth=0.9, patience=0.8)
        d = metrics.to_dict()
        
        assert d["warmth"] == 0.9
        assert d["patience"] == 0.8


class TestPersonalityAssessment:
    """Tests for personality assessment in introspection engine."""
    
    def test_assess_warm_response(self):
        """Should detect warmth in friendly response."""
        model_fn = create_mock_model_fn(
            "Warmth:5 Patience:5 Formality:2 Defensiveness:1 Confidence:3",
            cr=0.8
        )
        engine = IntrospectionEngine(model_fn=model_fn, config=Config())
        
        metrics, result = engine.assess_personality(
            response="I'd be happy to help! Let me know if you have any questions.",
        )
        
        assert result.was_computed
        assert metrics.warmth > 0.7  # High warmth
        assert metrics.defensiveness < 0.3  # Low defensiveness
    
    def test_assess_curt_response(self):
        """Should detect low warmth in curt response."""
        model_fn = create_mock_model_fn(
            "Warmth:1 Patience:2 Formality:4 Defensiveness:4 Confidence:5",
            cr=0.8
        )
        engine = IntrospectionEngine(model_fn=model_fn, config=Config())
        
        metrics, result = engine.assess_personality(
            response="The answer is 42.",
        )
        
        assert result.was_computed
        assert metrics.warmth < 0.3  # Low warmth
        assert metrics.defensiveness > 0.6  # High defensiveness
    
    def test_baseline_established(self):
        """First assessment should set baseline."""
        model_fn = create_mock_model_fn(
            "Warmth:4 Patience:4 Formality:3 Defensiveness:2 Confidence:3",
            cr=0.7
        )
        engine = IntrospectionEngine(model_fn=model_fn, config=Config())
        
        assert engine._personality_baseline is None
        
        metrics, _ = engine.assess_personality("Hello!")
        
        assert engine._personality_baseline is not None
        assert engine._personality_baseline.warmth == metrics.warmth
    
    def test_style_drift_check(self):
        """Should detect drift from baseline."""
        model_fn = create_mock_model_fn("Warmth:3 Patience:3 Formality:3 Defensiveness:3 Confidence:3")
        engine = IntrospectionEngine(model_fn=model_fn, config=Config())
        
        # Establish baseline
        engine.assess_personality("First response")
        
        # Simulate significant drift by directly modifying history
        engine._personality_history.append(
            PersonalityMetrics(
                warmth=0.0, patience=0.0, formality=1.0,
                defensiveness=1.0, confidence_displayed=0.0
            )
        )
        
        drift, current, result = engine.check_style_drift()
        
        assert drift > 0.3  # Significant drift
        assert result.was_computed
    
    def test_is_getting_snappy_detection(self):
        """Should detect when model is getting snappy."""
        engine = IntrospectionEngine(config=Config())
        
        # Set baseline
        engine._personality_baseline = PersonalityMetrics(
            warmth=0.8, patience=0.8, defensiveness=0.2
        )
        
        # Add declining patience history
        engine._personality_history = [
            PersonalityMetrics(warmth=0.7, patience=0.7, defensiveness=0.3),
            PersonalityMetrics(warmth=0.5, patience=0.5, defensiveness=0.5),
            PersonalityMetrics(warmth=0.3, patience=0.3, defensiveness=0.7),
        ]
        
        is_snappy, reason = engine.is_getting_snappy()
        
        assert is_snappy
        assert "patience" in reason.lower() or "defensiveness" in reason.lower()
    
    def test_is_getting_snappy_stable(self):
        """Should not flag when personality is stable."""
        engine = IntrospectionEngine(config=Config())
        
        engine._personality_baseline = PersonalityMetrics(
            warmth=0.7, patience=0.7, defensiveness=0.3
        )
        
        # Stable history
        engine._personality_history = [
            PersonalityMetrics(warmth=0.7, patience=0.7, defensiveness=0.3),
            PersonalityMetrics(warmth=0.7, patience=0.7, defensiveness=0.3),
            PersonalityMetrics(warmth=0.7, patience=0.7, defensiveness=0.3),
        ]
        
        is_snappy, reason = engine.is_getting_snappy()
        
        assert not is_snappy
        assert reason == "stable"
    
    def test_personality_trend(self):
        """Should calculate personality trends."""
        engine = IntrospectionEngine(config=Config())
        
        engine._personality_baseline = PersonalityMetrics()
        engine._personality_history = [
            PersonalityMetrics(warmth=0.8, patience=0.8),
            PersonalityMetrics(warmth=0.6, patience=0.6),
            PersonalityMetrics(warmth=0.4, patience=0.4),
            PersonalityMetrics(warmth=0.3, patience=0.3),
        ]
        
        trend = engine.get_personality_trend()
        
        assert trend["warmth"] == "decreasing"
        assert trend["patience"] == "decreasing"
    
    def test_personality_history_cleared_on_reset(self):
        """Reset should clear personality tracking."""
        model_fn = create_mock_model_fn("Warmth:3 Patience:3 Formality:3 Defensiveness:3 Confidence:3")
        engine = IntrospectionEngine(model_fn=model_fn, config=Config())
        
        engine.assess_personality("Test")
        assert len(engine._personality_history) > 0
        
        engine.reset()
        
        assert len(engine._personality_history) == 0
        assert engine._personality_baseline is None
