"""
Tests for Bayesian Engine - Probability updates with traces.

Covers V4 Test Checklist (Section 8):
- T1: Normalization
- T2: Bounds
- T3: Numeric stability
- T4: Null hypothesis
- T5: Entropy bounds
- T6: Zero entropy
- T17: Trace non-negativity
- T18: Trace decay
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import numpy as np
from bayesian_engine import (
    BayesianEngine, PosteriorDistribution, EligibilityTraces,
    BayesianConfig, create_bayesian_engine
)


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Probability Invariants (Section 8.1)
# ═══════════════════════════════════════════════════════════════════════════


def test_normalization():
    """T1: After any update, Σ P(m) = 1.0 ± 1e-9."""
    engine = create_bayesian_engine(["complete", "refactor", "explain"])

    # Apply random updates
    engine.feedback_rejected("complete")
    engine.feedback_accepted("refactor")
    engine.feedback_rejected("explain")

    # Check normalization
    total = np.sum(engine.posterior.probabilities)
    assert abs(total - 1.0) < 1e-9, f"Normalization failed: sum = {total}"

    print(f"[PASS] T1: Normalization maintained (sum = {total:.12f})")


def test_bounds():
    """T2: All probabilities in [0, 1]."""
    engine = create_bayesian_engine(["action1", "action2", "action3"])

    # Extreme updates
    for _ in range(10):
        engine.feedback_rejected("action1")

    for _ in range(10):
        engine.feedback_accepted("action2")

    # Check bounds
    probs = engine.posterior.probabilities
    assert np.all(probs >= 0), f"Negative probability found: {probs}"
    assert np.all(probs <= 1), f"Probability > 1 found: {probs}"

    print(f"[PASS] T2: Bounds maintained [0, 1]")


def test_numeric_stability():
    """T3: No NaN or Inf after 1000 updates."""
    engine = create_bayesian_engine(["m1", "m2", "m3", "m4", "m5"])

    # Run 1000 random updates
    import random
    meanings = ["m1", "m2", "m3", "m4", "m5"]

    for i in range(1000):
        meaning = random.choice(meanings)
        if random.random() < 0.5:
            engine.feedback_accepted(meaning)
        else:
            engine.feedback_rejected(meaning)

        # Check for NaN/Inf
        probs = engine.posterior.probabilities
        assert not np.any(np.isnan(probs)), f"NaN at iteration {i}"
        assert not np.any(np.isinf(probs)), f"Inf at iteration {i}"

    print(f"[PASS] T3: Numeric stability after 1000 updates")


def test_null_hypothesis():
    """T4: P(m0) increases when no meaning matches."""
    engine = create_bayesian_engine(["complete", "refactor"])

    null_prob_before = engine.posterior.get_null_prob()

    # Reject all meanings multiple times
    for _ in range(5):
        engine.feedback_all_rejected()

    null_prob_after = engine.posterior.get_null_prob()

    assert null_prob_after > null_prob_before, \
        f"Null prob should increase: {null_prob_before:.3f} -> {null_prob_after:.3f}"

    print(f"[PASS] T4: Null hypothesis increased ({null_prob_before:.3f} -> {null_prob_after:.3f})")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Entropy (Section 8.2)
# ═══════════════════════════════════════════════════════════════════════════


def test_entropy_bounds():
    """T5: 0 ≤ H ≤ log|M|."""
    meanings = ["m1", "m2", "m3", "m4"]
    engine = create_bayesian_engine(meanings)

    max_entropy = np.log(len(meanings) + 1)  # +1 for m0

    # Test various distributions
    for _ in range(10):
        import random
        meaning = random.choice(meanings)
        if random.random() < 0.5:
            engine.feedback_accepted(meaning)
        else:
            engine.feedback_rejected(meaning)

        entropy = engine.posterior.entropy()
        assert 0 <= entropy <= max_entropy + 1e-9, \
            f"Entropy out of bounds: {entropy} not in [0, {max_entropy}]"

    print(f"[PASS] T5: Entropy bounds [0, {max_entropy:.3f}]")


def test_zero_entropy():
    """T6: H ≈ 0 iff point mass."""
    engine = create_bayesian_engine(["complete"])

    # Accept same meaning many times to create point mass
    for _ in range(20):
        engine.feedback_accepted("complete")

    entropy = engine.posterior.entropy()

    # Should be very low (near point mass)
    assert entropy < 0.5, f"Expected low entropy for point mass, got {entropy}"

    print(f"[PASS] T6: Zero entropy for point mass (H = {entropy:.6f})")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Eligibility Traces (Section 8.5)
# ═══════════════════════════════════════════════════════════════════════════


def test_trace_non_negativity():
    """T17: All traces ≥ 0."""
    traces = EligibilityTraces()

    traces.mark_rejected("meaning1")
    traces.mark_rejected("meaning2")

    for _ in range(10):
        traces.decay()

    for meaning, trace in traces.traces.items():
        assert trace >= 0, f"Negative trace: Tr({meaning}) = {trace}"

    print(f"[PASS] T17: Trace non-negativity")


def test_trace_decay():
    """T18: λ^k decay after k steps."""
    config = BayesianConfig(trace_decay=0.9)
    traces = EligibilityTraces(config)

    # Mark and get initial value
    traces.mark_rejected("test")
    initial = traces.get_trace("test")

    # Decay 10 times
    for _ in range(10):
        traces.decay()

    final = traces.get_trace("test")

    # Should be λ^10 of initial
    expected = initial * (0.9 ** 10)
    assert abs(final - expected) < 1e-6, \
        f"Trace decay incorrect: expected {expected:.6f}, got {final:.6f}"

    print(f"[PASS] T18: Trace decay (lambda^10 = {final:.6f})")


def test_trace_pruning():
    """T19: Near-zero traces removed."""
    config = BayesianConfig(trace_decay=0.9, trace_threshold=1e-4)
    traces = EligibilityTraces(config)

    traces.mark_rejected("test")

    # Decay many times until below threshold
    for _ in range(100):
        traces.decay()

    # Should be pruned
    assert "test" not in traces.traces, "Trace should be pruned"

    print(f"[PASS] T19: Trace pruning")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Abstention Logic
# ═══════════════════════════════════════════════════════════════════════════


def test_abstention():
    """Test abstention when null hypothesis dominates."""
    engine = create_bayesian_engine(["complete", "refactor"], null_threshold=0.4)

    # Reject all meanings to boost null
    for _ in range(10):
        result = engine.feedback_all_rejected()

    assert result.should_abstain, "Should abstain when null prob is high"
    assert result.null_prob > 0.4, f"Null prob should exceed threshold: {result.null_prob}"

    print(f"[PASS] Abstention triggered (null_prob = {result.null_prob:.3f})")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: KL Divergence
# ═══════════════════════════════════════════════════════════════════════════


def test_kl_divergence():
    """Test KL divergence computation."""
    meanings = ["m1", "m2", "m3"]

    # Create two distributions
    dist1 = PosteriorDistribution(meanings)
    dist2 = PosteriorDistribution(meanings)

    # Modify dist2
    dist2.update({"m1": 10.0, "m2": 0.1, "m3": 0.1, "m0": 0.1})

    # Compute KL divergence
    kl = dist1.kl_divergence(dist2)

    # Should be non-negative (Gibbs inequality)
    assert kl >= 0, f"KL divergence should be non-negative: {kl}"

    # Should be zero when distributions are identical
    kl_self = dist1.kl_divergence(dist1)
    assert kl_self < 1e-6, f"KL(P||P) should be 0: {kl_self}"

    print(f"[PASS] KL divergence: D_KL = {kl:.4f}")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Integration
# ═══════════════════════════════════════════════════════════════════════════


def test_full_feedback_cycle():
    """Test complete feedback cycle."""
    engine = create_bayesian_engine(["complete", "refactor", "explain"])

    # Simulate interaction
    result1 = engine.feedback_rejected("complete")
    assert result1.top_meaning in ["refactor", "explain"], \
        "Top meaning should shift after rejection"

    result2 = engine.feedback_accepted("refactor")
    assert result2.top_meaning == "refactor", \
        "Top meaning should be the accepted one"
    assert result2.entropy < result1.entropy, \
        "Entropy should decrease after acceptance"

    print(f"[PASS] Full feedback cycle")
    print(f"  After rejection: top={result1.top_meaning}, H={result1.entropy:.3f}")
    print(f"  After acceptance: top={result2.top_meaning}, H={result2.entropy:.3f}")


def test_convergence():
    """Test that consistent feedback leads to convergence."""
    engine = create_bayesian_engine(["complete", "refactor"])

    # Consistently accept "complete"
    entropies = []
    for i in range(20):
        result = engine.feedback_accepted("complete")
        entropies.append(result.entropy)

    # Entropy should decrease (converge)
    assert entropies[-1] < entropies[0], \
        "Entropy should decrease with consistent feedback"

    print(f"[PASS] Convergence: H {entropies[0]:.3f} -> {entropies[-1]:.3f}")


# ═══════════════════════════════════════════════════════════════════════════
# TEST RUNNER
# ═══════════════════════════════════════════════════════════════════════════


if __name__ == "__main__":
    tests = [
        test_normalization,
        test_bounds,
        test_numeric_stability,
        test_null_hypothesis,
        test_entropy_bounds,
        test_zero_entropy,
        test_trace_non_negativity,
        test_trace_decay,
        test_trace_pruning,
        test_abstention,
        test_kl_divergence,
        test_full_feedback_cycle,
        test_convergence,
    ]

    passed = 0
    failed = 0

    for test in tests:
        try:
            test()
            passed += 1
        except AssertionError as e:
            print(f"[FAIL] {test.__name__}: {e}")
            import traceback
            traceback.print_exc()
            failed += 1
        except Exception as e:
            print(f"[ERROR] {test.__name__}: {e}")
            import traceback
            traceback.print_exc()
            failed += 1

    print(f"\n{'='*60}")
    print(f"Bayesian Engine Tests: {passed} passed, {failed} failed")
    print(f"{'='*60}")

    exit(0 if failed == 0 else 1)
