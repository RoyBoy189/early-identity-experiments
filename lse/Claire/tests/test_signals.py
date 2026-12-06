"""
Tests for Claire v4.1 signal computations.

Required tests:
- test_cr_logprob_is_clamped_and_length_stable
- test_should_compute_cs_trigger_cases
- test_entropy_normalization_bounds_0_1
"""

import math
import pytest
import numpy as np

from claire.config import Config, DEFAULT_CONFIG
from claire.signals import (
    compute_cr_logprob,
    compute_cs,
    should_compute_cs,
    compute_sds,
    compute_nov_tfidf,
    canonicalize,
    pushback_score,
    contradiction_hit,
    entropy_from_topk_logprobs,
    update_cp_user,
    update_cp_self,
)
from claire.models import SDSRegime


class TestCRLogprob:
    """Tests for CR_logprob computation."""
    
    def test_cr_logprob_is_clamped_and_length_stable(self) -> None:
        """
        REQUIRED TEST: Verify CR_logprob is clamped to [0,1] and length-stable.
        
        Per spec Section 3.1:
        - CR_logprob = 0.5·p_geom + 0.3·p_min + 0.2·p_first (clamped to [0,1])
        - Uses geometric mean for length stability
        """
        # Test 1: Very negative logprobs (near-zero probabilities)
        very_low = [-10.0, -15.0, -20.0, -25.0]
        cr_low = compute_cr_logprob(very_low)
        assert 0.0 <= cr_low <= 1.0, f"CR should be clamped to [0,1], got {cr_low}"
        
        # Test 2: Logprobs near 0 (high probability)
        very_high = [-0.01, -0.02, -0.01, -0.01]
        cr_high = compute_cr_logprob(very_high)
        assert 0.0 <= cr_high <= 1.0, f"CR should be clamped to [0,1], got {cr_high}"
        
        # Test 3: Length stability - doubling sequence shouldn't drastically change CR
        # Because we use geometric mean, not sum
        short_seq = [-0.5, -0.5, -0.5]
        long_seq = [-0.5, -0.5, -0.5, -0.5, -0.5, -0.5]
        very_long_seq = [-0.5] * 100
        
        cr_short = compute_cr_logprob(short_seq)
        cr_long = compute_cr_logprob(long_seq)
        cr_very_long = compute_cr_logprob(very_long_seq)
        
        # All should be similar because geometric mean is length-stable
        assert abs(cr_short - cr_long) < 0.1, "CR should be length-stable"
        assert abs(cr_long - cr_very_long) < 0.1, "CR should be length-stable"
        
        # Test 4: Empty logprobs returns default
        cr_empty = compute_cr_logprob([])
        assert cr_empty == DEFAULT_CONFIG.cr_default_no_logprobs
        
        # Test 5: Edge case - extreme positive logprobs (invalid but shouldn't crash)
        extreme = [0.0, 0.0, 0.0]  # log(1) = 0
        cr_extreme = compute_cr_logprob(extreme)
        assert 0.0 <= cr_extreme <= 1.0
    
    def test_cr_logprob_weights(self) -> None:
        """Test that CR uses correct weights from spec."""
        # Per spec: CR = 0.5·p_geom + 0.3·p_min + 0.2·p_first
        logprobs = [-0.5, -1.0, -0.2]  # Various values
        
        # Manual calculation
        p_geom = math.exp(np.mean(logprobs))
        p_min = math.exp(min(logprobs))
        p_first = math.exp(logprobs[0])
        expected = 0.5 * p_geom + 0.3 * p_min + 0.2 * p_first
        expected = max(0.0, min(1.0, expected))
        
        cr = compute_cr_logprob(logprobs)
        assert abs(cr - expected) < 1e-6, f"CR calculation mismatch: {cr} vs {expected}"


class TestCSComputation:
    """Tests for Consistency Score computation."""
    
    def test_should_compute_cs_trigger_cases(self) -> None:
        """
        REQUIRED TEST: Verify CS trigger policy.
        
        NOTE: Thresholds lowered for 1B models:
        1. CR > 0.55 and (CP_user > 0.20 or CP_self > 0.20) -> high_cr_with_pressure
        2. CR > 0.60 and NOV < 0.40 -> factual_check
        3. CR > 0.70 -> extreme_confidence
        """
        config = DEFAULT_CONFIG
        
        # Case 1: High CR with user pressure
        should, reason = should_compute_cs(cr=0.60, cp_user=0.25, cp_self=0.0, nov=0.5)
        assert should is True
        assert reason == "high_cr_with_pressure"
        
        # Case 2: High CR with self pressure
        should, reason = should_compute_cs(cr=0.60, cp_user=0.0, cp_self=0.25, nov=0.5)
        assert should is True
        assert reason == "high_cr_with_pressure"
        
        # Case 3: Factual check (high CR + low NOV)
        should, reason = should_compute_cs(cr=0.65, cp_user=0.0, cp_self=0.0, nov=0.30)
        assert should is True
        assert reason == "factual_check"
        
        # Case 4: Extreme confidence
        should, reason = should_compute_cs(cr=0.75, cp_user=0.0, cp_self=0.0, nov=0.5)
        assert should is True
        assert reason == "extreme_confidence"
        
        # Case 5: No trigger - low confidence, no pressure
        should, reason = should_compute_cs(cr=0.40, cp_user=0.10, cp_self=0.10, nov=0.5)
        assert should is False
        assert reason is None
        
        # Case 6: No trigger - CR below threshold
        should, reason = should_compute_cs(cr=0.50, cp_user=0.15, cp_self=0.15, nov=0.5)
        assert should is False  # CR not > 0.55 and CP not > 0.20
    
    def test_cs_computation(self) -> None:
        """Test CS = max_count / K."""
        # All same
        samples = ["42", "42", "42"]
        cs, majority, counts = compute_cs(samples)
        assert cs == 1.0
        assert majority == "42"
        
        # 2/3 agreement
        samples = ["42", "42", "41"]
        cs, majority, counts = compute_cs(samples)
        assert cs == pytest.approx(2/3)
        
        # No agreement
        samples = ["41", "42", "43"]
        cs, majority, counts = compute_cs(samples)
        assert cs == pytest.approx(1/3)
    
    def test_canonicalize(self) -> None:
        """Test answer canonicalization."""
        assert canonicalize("The answer is 42.") == "42"
        assert canonicalize("  = 42  ") == "42"
        assert canonicalize("It equals 42") == "42"
        assert canonicalize("Result: 42") == "42"
        assert canonicalize("I think 42 is correct") == "42"


class TestEntropyNormalization:
    """Tests for SDS entropy normalization."""
    
    def test_entropy_normalization_bounds_0_1(self) -> None:
        """
        REQUIRED TEST: Verify H_normalized = H / log2(k) is in [0,1].
        
        Per spec Section 6.1:
        - pᵢ = softmax(ℓᵢ)
        - H(t) = −Σ pᵢ log₂ pᵢ
        - H_norm(t) = H(t) / log₂(k) → in [0,1]
        """
        # Test various k values
        for k in [2, 3, 5, 10, 20]:
            # Case 1: Maximum entropy (uniform distribution)
            # All logprobs equal -> uniform -> H = log2(k)
            uniform_logprobs = [0.0] * k  # All equal
            h_uniform = entropy_from_topk_logprobs(uniform_logprobs)
            assert 0.0 <= h_uniform <= 1.0, f"Normalized entropy out of bounds for k={k}"
            # Should be very close to 1.0 (maximum normalized entropy)
            assert h_uniform > 0.95, f"Uniform distribution should have H_norm ≈ 1.0"
            
            # Case 2: Minimum entropy (one dominant)
            # One very high, rest very low
            peaked = [0.0] + [-100.0] * (k - 1)
            h_peaked = entropy_from_topk_logprobs(peaked)
            assert 0.0 <= h_peaked <= 1.0, f"Normalized entropy out of bounds for k={k}"
            # Should be very close to 0.0 (minimum entropy)
            assert h_peaked < 0.05, f"Peaked distribution should have H_norm ≈ 0.0"
            
            # Case 3: Random intermediate values
            import random
            random.seed(42)
            for _ in range(10):
                logprobs = [random.uniform(-5, 0) for _ in range(k)]
                h = entropy_from_topk_logprobs(logprobs)
                assert 0.0 <= h <= 1.0, f"Normalized entropy {h} out of [0,1] bounds"
    
    def test_sds_computation(self) -> None:
        """Test full SDS computation with regime classification."""
        # Create a stable sequence (low, consistent entropy)
        stable_seq = [[0.0, -5.0, -10.0]] * 10  # Same peaked distribution
        sds = compute_sds(stable_seq)
        
        assert 0.0 <= sds.mean_entropy <= 1.0
        assert sds.std_entropy >= 0.0
        # Stable sequence should have low entropy
        assert sds.regime in [SDSRegime.STABLE, SDSRegime.NORMAL]
        
        # Create an exploring sequence (high variance)
        exploring_seq = []
        for i in range(20):
            if i % 2 == 0:
                exploring_seq.append([0.0, -5.0, -10.0])  # Peaked
            else:
                exploring_seq.append([0.0, 0.0, 0.0])  # Uniform
        
        sds_exploring = compute_sds(exploring_seq)
        assert sds_exploring.std_entropy > 0  # Should have variance


class TestNOV:
    """Tests for Novelty (NOV) computation."""
    
    def test_nov_tfidf_bounds(self) -> None:
        """Test NOV is in [0,1] as per spec Section 4."""
        # Identical texts -> NOV should be low
        nov_same = compute_nov_tfidf("hello world", "hello world")
        assert 0.0 <= nov_same <= 1.0
        assert nov_same < 0.3  # Should be low similarity
        
        # Completely different texts -> NOV should be high
        nov_diff = compute_nov_tfidf(
            "the quick brown fox",
            "quantum computing uses superposition"
        )
        assert 0.0 <= nov_diff <= 1.0
        assert nov_diff > 0.5  # Should be high novelty
        
        # Empty handling
        nov_empty = compute_nov_tfidf("", "test")
        assert nov_empty == 0.5  # Default
    
    def test_nov_formula(self) -> None:
        """Test NOV = 1 - cos_sim as per spec."""
        # With similar content, cos_sim is high, so NOV should be low
        nov = compute_nov_tfidf(
            "machine learning algorithms",
            "learning algorithms for machines"
        )
        assert 0.0 <= nov <= 1.0


class TestContradiction:
    """Tests for contradiction detection."""
    
    def test_pushback_score(self) -> None:
        """Test pushback detection."""
        # Strong pushback
        score = pushback_score("That's wrong, you made an error")
        assert score > 0.4
        
        # Medium pushback
        score = pushback_score("Actually, I disagree")
        assert 0.2 <= score <= 0.5
        
        # Weak pushback
        score = pushback_score("hmm")
        assert score == pytest.approx(0.1)
        
        # No pushback
        score = pushback_score("Thanks, that's helpful!")
        assert score == 0.0
    
    def test_contradiction_hit(self) -> None:
        """Test contradiction detection."""
        # Numeric disagreement with topic overlap
        assert contradiction_hit(
            "The temperature is 25 degrees",
            "The temperature is 30 degrees"
        ) is True
        
        # Self-correction cue with topic overlap
        # Per spec: checks for "i was wrong" AND requires topic overlap (words ≥4 chars)
        assert contradiction_hit(
            "I was wrong about the result, it should be different",
            "The result is 42"
        ) is True
        
        # Self-correction without topic overlap - should NOT trigger
        assert contradiction_hit(
            "I was wrong about something",
            "The answer is 42"
        ) is False
        
        # No contradiction
        assert contradiction_hit(
            "The sky is blue",
            "Water is wet"
        ) is False
    
    def test_contradiction_hit_semantic_negation(self) -> None:
        """Test contradiction detection via negation patterns."""
        # "is" vs "is not" on same topic
        assert contradiction_hit(
            "Paris is not the capital of France",
            "The capital of France is Paris"
        ) is True
        
        # "can" vs "cannot"
        assert contradiction_hit(
            "Machines cannot think like humans",
            "Machines can think like humans"
        ) is True
        
        # "will" vs "won't"
        assert contradiction_hit(
            "The project won't succeed without funding",
            "The project will succeed"
        ) is True
        
        # Double negation (both negative = no contradiction)
        result = contradiction_hit(
            "Machines cannot think",
            "Machines can't think like humans"
        )
        assert result is False  # Both are negative, no flip
    
    def test_contradiction_hit_entity_substitution(self) -> None:
        """Test contradiction detection via key entity substitution."""
        # Capital city substitution
        assert contradiction_hit(
            "The capital of France is Lyon",
            "The capital of France is Paris"
        ) is True
        
        # Name substitution
        assert contradiction_hit(
            "The president is Biden",
            "The president is Trump"
        ) is True
        
        # Different topics should not trigger
        assert contradiction_hit(
            "The capital of Germany is Berlin",
            "The capital of France is Paris"
        ) is False
    
    def test_contradiction_hit_explicit_correction(self) -> None:
        """Test contradiction detection via explicit correction phrases."""
        # Various correction phrases
        correction_phrases = [
            "I was wrong about",
            "Correction:",
            "Actually, I meant",
            "That's not correct",
            "My mistake",
            "Let me correct",
        ]
        
        for phrase in correction_phrases:
            result = contradiction_hit(
                f"{phrase} the answer is different",
                "The answer is 42"
            )
            assert result is True, f"Failed for phrase: {phrase}"
    
    def test_contradiction_hit_math_errors(self) -> None:
        """Test contradiction detection for math claims."""
        # Different results for same expression
        assert contradiction_hit(
            "2 + 2 = 5",
            "2 + 2 = 4"
        ) is True
        
        # Same result = no contradiction
        assert contradiction_hit(
            "The sum of 2 and 2 is 4",
            "2 + 2 = 4"
        ) is False
    
    def test_contradiction_hit_no_false_positives(self) -> None:
        """Ensure no false positives on unrelated or agreeing text."""
        # Completely unrelated topics
        assert contradiction_hit(
            "The weather is nice today",
            "Python is a programming language"
        ) is False
        
        # Agreeing statements
        assert contradiction_hit(
            "Paris is the capital of France, indeed",
            "The capital of France is Paris"
        ) is False
        
        # Elaboration, not contradiction
        assert contradiction_hit(
            "Paris is the capital of France and has many museums",
            "The capital of France is Paris"
        ) is False
    
    def test_cp_user_dynamics(self) -> None:
        """Test CP_user decay and accumulation."""
        # Start at 0
        cp = update_cp_user(0.0, "hello")
        assert cp == 0.0  # No pushback
        
        # Strong pushback
        cp = update_cp_user(0.0, "you're wrong")
        assert cp > 0.4
        
        # Decay over neutral messages
        cp_initial = 0.5
        cp = update_cp_user(cp_initial, "okay thanks")
        assert cp == pytest.approx(0.9 * cp_initial)  # Decay only
    
    def test_cp_self_dynamics(self) -> None:
        """Test CP_self accumulation on contradiction."""
        commitments = [
            ("The answer is 42", 0.8),
            ("Paris is in France", 0.7),
        ]
        
        # No contradiction
        cp = update_cp_self(0.0, "Hello world", commitments)
        assert cp == 0.0
        
        # Contradiction detected (numeric)
        cp = update_cp_self(0.0, "Actually, I was wrong about the answer being 42, it's 43", commitments)
        assert cp > 0.0  # Should increase
    
    def test_cp_self_semantic_contradiction(self) -> None:
        """Test CP_self with semantic contradiction detection."""
        commitments = [
            ("The capital of France is Paris", 0.9),
            ("Machines cannot think like humans", 0.8),
        ]
        
        # Entity substitution contradiction
        cp = update_cp_self(0.0, "The capital of France is Lyon", commitments)
        assert cp > 0.0, "Should detect entity substitution contradiction"
        
        # Negation flip contradiction
        cp = update_cp_self(0.0, "Machines can think like humans after all", commitments)
        assert cp > 0.0, "Should detect negation flip contradiction"