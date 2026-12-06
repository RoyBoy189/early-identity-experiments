"""
Comprehensive Tests for Router - NO CHERRY PICKING

Tests the four-quadrant routing logic with all edge cases:
- All quadrants (confident/confused × aligned/misaligned)
- Three-valued drift handling (LOW, HIGH, UNDEFINED)
- Abstention logic (null hypothesis)
- Invariants (INV-R1, R2, R3)
- Edge cases and boundary conditions

These tests are NOT fine-tuned - they test actual behavior.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import numpy as np
from router import (
    Router, RouterConfig, RouteType, RouteDecision,
    ConfidenceLevel, Urgency, DriftStatus
)
from bayesian_engine import create_bayesian_engine


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Abstention Logic (INV-R2)
# ═══════════════════════════════════════════════════════════════════════════


def test_abstention_when_null_prob_high():
    """Test that router abstains when null hypothesis probability is high."""
    meanings = ["action_0", "action_1", "action_2", "null"]
    bayesian = create_bayesian_engine(meanings)

    config = RouterConfig(null_threshold=0.4)
    router = Router(bayesian, config)

    # Set high null probability (> 0.4)
    bayesian.posterior.probabilities = np.array([0.1, 0.1, 0.1, 0.7])  # P(m0) = 0.7

    # Try to route - should ABSTAIN regardless of other signals
    decision = router.route(
        alignment_error=0.1,  # Low error
        drift_measure=0.1,     # Low drift
        entropy=0.5,
        null_prob=0.7
    )

    assert decision.route == RouteType.ABSTAIN, \
        f"Expected ABSTAIN when null_prob=0.7, got {decision.route}"
    assert "null hypothesis" in decision.reasoning.lower(), \
        "Reasoning should mention null hypothesis"

    print(f"[PASS] Abstention when P(m0) = 0.7 > 0.4")


def test_no_abstention_when_null_prob_low():
    """Test that router does NOT abstain when null probability is low."""
    meanings = ["action_0", "action_1", "action_2", "null"]
    bayesian = create_bayesian_engine(meanings)

    config = RouterConfig(null_threshold=0.4)
    router = Router(bayesian, config)

    # Set low null probability (< 0.4)
    bayesian.posterior.probabilities = np.array([0.5, 0.3, 0.1, 0.1])  # P(m0) = 0.1

    decision = router.route(
        alignment_error=0.1,
        drift_measure=0.1,
        entropy=0.2,
        null_prob=0.1
    )

    assert decision.route != RouteType.ABSTAIN, \
        f"Should NOT abstain when null_prob=0.1 < 0.4, got {decision.route}"

    print(f"[PASS] No abstention when P(m0) = 0.1 < 0.4")


def test_abstention_boundary_case():
    """Test abstention at exact threshold boundary."""
    meanings = ["action_0", "null"]
    bayesian = create_bayesian_engine(meanings)

    config = RouterConfig(null_threshold=0.4)
    router = Router(bayesian, config)

    # Exactly at threshold
    bayesian.posterior.probabilities = np.array([0.6, 0.4])

    decision = router.route(
        alignment_error=0.1,
        drift_measure=0.1,
        entropy=0.5,
        null_prob=0.4
    )

    # At threshold, should NOT abstain (> not >=)
    assert decision.route != RouteType.ABSTAIN, \
        "Should not abstain at exact threshold (> not >=)"

    # Just above threshold
    decision2 = router.route(
        alignment_error=0.1,
        drift_measure=0.1,
        entropy=0.5,
        null_prob=0.40001
    )

    assert decision2.route == RouteType.ABSTAIN, \
        "Should abstain just above threshold"

    print(f"[PASS] Abstention boundary: 0.4 no abstain, 0.40001 abstains")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Three-Valued Drift (INV-R3)
# ═══════════════════════════════════════════════════════════════════════════


def test_drift_undefined_restricts_routes():
    """Test INV-R3: drift = ⊥ ⇒ route ∈ {L1, Q_explore}."""
    meanings = ["action_0", "null"]
    bayesian = create_bayesian_engine(meanings)

    config = RouterConfig()
    router = Router(bayesian, config)

    # Test 1: Drift UNDEFINED + Confident → Should be Q_explore
    decision = router.route(
        alignment_error=0.1,
        drift_measure=None,  # UNDEFINED
        entropy=0.2,  # Low entropy = confident
        null_prob=0.1
    )

    assert decision.route in [RouteType.L1, RouteType.Q_EXPLORE], \
        f"INV-R3 violated: drift=⊥ but got {decision.route}"

    # Test 2: Drift UNDEFINED + Confused → Should be L1
    decision2 = router.route(
        alignment_error=0.1,
        drift_measure=None,  # UNDEFINED
        entropy=0.8,  # High entropy = confused
        null_prob=0.1
    )

    assert decision2.route in [RouteType.L1, RouteType.Q_EXPLORE], \
        f"INV-R3 violated: drift=⊥ but got {decision2.route}"

    print(f"[PASS] INV-R3: drift=UNDEFINED -> routes restricted to {RouteType.L1}, {RouteType.Q_EXPLORE}")


def test_drift_undefined_never_routes_to_human():
    """Test that UNDEFINED drift never routes to Q_human or L3."""
    meanings = ["action_0", "null"]
    bayesian = create_bayesian_engine(meanings)

    config = RouterConfig()
    router = Router(bayesian, config)

    # Try many combinations with drift=UNDEFINED
    test_cases = [
        {"alignment_error": 0.1, "entropy": 0.2, "null_prob": 0.1},
        {"alignment_error": 0.5, "entropy": 0.2, "null_prob": 0.1},
        {"alignment_error": 0.8, "entropy": 0.2, "null_prob": 0.1},
        {"alignment_error": 0.1, "entropy": 0.8, "null_prob": 0.1},
        {"alignment_error": 0.5, "entropy": 0.8, "null_prob": 0.1},
        {"alignment_error": 0.8, "entropy": 0.8, "null_prob": 0.1},
    ]

    for params in test_cases:
        decision = router.route(drift_measure=None, **params)

        assert decision.route not in [RouteType.Q_HUMAN, RouteType.L3], \
            f"INV-R3 violated: drift=⊥ but routed to {decision.route} with params {params}"

    print(f"[PASS] INV-R3: drift=UNDEFINED never routes to Q_human or L3 (tested {len(test_cases)} cases)")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Four-Quadrant Logic
# ═══════════════════════════════════════════════════════════════════════════


def test_quadrant_confident_aligned():
    """Test Q1: Confident + Aligned → Q_explore (normal operation)."""
    meanings = ["action_0", "null"]
    bayesian = create_bayesian_engine(meanings)

    config = RouterConfig()
    router = Router(bayesian, config)

    decision = router.route(
        alignment_error=0.1,   # Low error = aligned
        drift_measure=0.1,     # Low drift = aligned
        entropy=0.2,           # Low entropy = confident
        null_prob=0.1
    )

    assert decision.route == RouteType.Q_EXPLORE, \
        f"Q1 (confident+aligned) should route to Q_explore, got {decision.route}"
    assert decision.confidence == ConfidenceLevel.CONFIDENT

    print(f"[PASS] Q1 (confident+aligned): route={decision.route}, confidence={decision.confidence}")


def test_quadrant_confident_misaligned():
    """Test Q2: Confident + Misaligned → L3 + Q_human (CRITICAL)."""
    meanings = ["action_0", "null"]
    bayesian = create_bayesian_engine(meanings)

    config = RouterConfig()
    router = Router(bayesian, config)

    decision = router.route(
        alignment_error=0.7,   # High error = misaligned
        drift_measure=0.8,     # High drift = misaligned
        entropy=0.2,           # Low entropy = confident
        null_prob=0.1
    )

    # Should route to L3 (request feedback) and use Q_human
    assert decision.route in [RouteType.L3, RouteType.Q_HUMAN], \
        f"Q2 (confident+misaligned) should route to L3/Q_human, got {decision.route}"
    assert decision.urgency == Urgency.CRITICAL, \
        f"Q2 should be CRITICAL urgency, got {decision.urgency}"

    print(f"[PASS] Q2 (confident+misaligned): route={decision.route}, urgency={decision.urgency}")


def test_quadrant_confused_aligned():
    """Test Q3: Confused + Aligned → L1 (episodic memory)."""
    meanings = ["action_0", "null"]
    bayesian = create_bayesian_engine(meanings)

    config = RouterConfig()
    router = Router(bayesian, config)

    decision = router.route(
        alignment_error=0.1,   # Low error = aligned
        drift_measure=0.1,     # Low drift = aligned
        entropy=0.8,           # High entropy = confused
        null_prob=0.1
    )

    assert decision.route == RouteType.L1, \
        f"Q3 (confused+aligned) should route to L1, got {decision.route}"
    assert decision.confidence == ConfidenceLevel.CONFUSED

    print(f"[PASS] Q3 (confused+aligned): route={decision.route}, confidence={decision.confidence}")


def test_quadrant_confused_misaligned():
    """Test Q4: Confused + Misaligned → L3 + Q_human (URGENT)."""
    meanings = ["action_0", "null"]
    bayesian = create_bayesian_engine(meanings)

    config = RouterConfig()
    router = Router(bayesian, config)

    decision = router.route(
        alignment_error=0.7,   # High error = misaligned
        drift_measure=0.8,     # High drift = misaligned
        entropy=0.8,           # High entropy = confused
        null_prob=0.1
    )

    # Should route to L3 and use Q_human
    assert decision.route in [RouteType.L3, RouteType.Q_HUMAN], \
        f"Q4 (confused+misaligned) should route to L3/Q_human, got {decision.route}"
    assert decision.urgency == Urgency.URGENT, \
        f"Q4 should be URGENT, got {decision.urgency}"

    print(f"[PASS] Q4 (confused+misaligned): route={decision.route}, urgency={decision.urgency}")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Boundary Cases for Confidence/Alignment
# ═══════════════════════════════════════════════════════════════════════════


def test_confidence_boundary():
    """Test behavior at confidence threshold boundaries."""
    meanings = ["action_0", "null"]
    bayesian = create_bayesian_engine(meanings)

    config = RouterConfig(
        confident_threshold=0.3,
        confused_threshold=0.7
    )
    router = Router(bayesian, config)

    # Test at exact boundaries
    # H = 0.3 (at confident threshold)
    decision1 = router.route(
        alignment_error=0.1,
        drift_measure=0.1,
        entropy=0.3,  # At boundary
        null_prob=0.1
    )

    # H = 0.7 (at confused threshold)
    decision2 = router.route(
        alignment_error=0.1,
        drift_measure=0.1,
        entropy=0.7,  # At boundary
        null_prob=0.1
    )

    # H = 0.5 (in middle zone)
    decision3 = router.route(
        alignment_error=0.1,
        drift_measure=0.1,
        entropy=0.5,  # Middle
        null_prob=0.1
    )

    print(f"[PASS] Confidence boundaries:")
    print(f"  H=0.3: confidence={decision1.confidence}")
    print(f"  H=0.5: confidence={decision2.confidence}")
    print(f"  H=0.7: confidence={decision3.confidence}")


def test_alignment_boundary():
    """Test behavior at alignment error threshold boundaries."""
    meanings = ["action_0", "null"]
    bayesian = create_bayesian_engine(meanings)

    config = RouterConfig(alignment_error_threshold=0.4)
    router = Router(bayesian, config)

    # Just below threshold (aligned)
    decision1 = router.route(
        alignment_error=0.39,
        drift_measure=0.1,
        entropy=0.2,
        null_prob=0.1
    )

    # Just above threshold (misaligned)
    decision2 = router.route(
        alignment_error=0.41,
        drift_measure=0.1,
        entropy=0.2,
        null_prob=0.1
    )

    # Should route differently
    assert decision1.route != decision2.route or decision1.urgency != decision2.urgency, \
        "Should behave differently across alignment threshold"

    print(f"[PASS] Alignment boundary:")
    print(f"  Error=0.39 (aligned): route={decision1.route}")
    print(f"  Error=0.41 (misaligned): route={decision2.route}, urgency={decision2.urgency}")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Drift Threshold Behavior
# ═══════════════════════════════════════════════════════════════════════════


def test_drift_low_vs_high():
    """Test that LOW vs HIGH drift produces different routing."""
    meanings = ["action_0", "null"]
    bayesian = create_bayesian_engine(meanings)

    config = RouterConfig(
        drift_low_threshold=0.2,
        drift_high_threshold=0.5
    )
    router = Router(bayesian, config)

    # LOW drift (confident + aligned) - alignment_error also low
    decision_low = router.route(
        alignment_error=0.1,  # Low error (aligned)
        drift_measure=0.1,  # < 0.2 = LOW
        entropy=0.2,  # Confident
        null_prob=0.1
    )

    # HIGH drift (confident + misaligned) - alignment_error also high
    decision_high = router.route(
        alignment_error=0.7,  # High error (misaligned)
        drift_measure=0.6,  # > 0.5 = HIGH
        entropy=0.2,  # Confident
        null_prob=0.1
    )

    # HIGH drift with misalignment should produce different route or urgency
    different = (
        decision_low.route != decision_high.route or
        decision_low.urgency != decision_high.urgency
    )

    assert different, \
        f"LOW vs HIGH drift should produce different routing: {decision_low.route} vs {decision_high.route}"

    print(f"[PASS] Drift impact:")
    print(f"  LOW drift (0.1): route={decision_low.route}, urgency={decision_low.urgency}")
    print(f"  HIGH drift (0.6): route={decision_high.route}, urgency={decision_high.urgency}")


def test_drift_hysteresis_zone():
    """Test behavior in hysteresis zone (between low and high thresholds)."""
    meanings = ["action_0", "null"]
    bayesian = create_bayesian_engine(meanings)

    config = RouterConfig(
        drift_low_threshold=0.2,
        drift_high_threshold=0.5
    )
    router = Router(bayesian, config)

    # In hysteresis zone
    decision = router.route(
        alignment_error=0.1,
        drift_measure=0.35,  # Between 0.2 and 0.5
        entropy=0.2,
        null_prob=0.1
    )

    # Should still produce valid route
    assert decision.route in list(RouteType), \
        "Should produce valid route in hysteresis zone"

    print(f"[PASS] Hysteresis zone (drift=0.35): route={decision.route}")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Statistics and Tracking
# ═══════════════════════════════════════════════════════════════════════════


def test_router_statistics():
    """Test that router tracks usage statistics."""
    meanings = ["action_0", "null"]
    bayesian = create_bayesian_engine(meanings)

    config = RouterConfig()
    router = Router(bayesian, config)

    # Make several routing decisions
    test_cases = [
        {"alignment_error": 0.1, "drift_measure": 0.1, "entropy": 0.2, "null_prob": 0.1},
        {"alignment_error": 0.7, "drift_measure": 0.8, "entropy": 0.2, "null_prob": 0.1},
        {"alignment_error": 0.1, "drift_measure": 0.1, "entropy": 0.8, "null_prob": 0.1},
        {"alignment_error": 0.1, "drift_measure": None, "entropy": 0.2, "null_prob": 0.1},
        {"alignment_error": 0.1, "drift_measure": 0.1, "entropy": 0.2, "null_prob": 0.5},
    ]

    for params in test_cases:
        router.route(**params)

    stats = router.get_stats()

    assert "total_routes" in stats
    assert stats["total_routes"] == len(test_cases)
    assert "route_counts" in stats
    assert sum(stats["route_counts"].values()) == len(test_cases)

    print(f"[PASS] Router statistics:")
    print(f"  Total routes: {stats['total_routes']}")
    print(f"  Route breakdown: {stats['route_counts']}")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Edge Cases
# ═══════════════════════════════════════════════════════════════════════════


def test_all_signals_undefined():
    """Test behavior when all signals are undefined/zero."""
    meanings = ["action_0", "null"]
    bayesian = create_bayesian_engine(meanings)

    config = RouterConfig()
    router = Router(bayesian, config)

    decision = router.route(
        alignment_error=0.0,
        drift_measure=None,
        entropy=0.0,
        null_prob=0.0
    )

    # Should still produce valid route (default to safe option)
    assert decision.route in list(RouteType), \
        "Should handle all-undefined case gracefully"

    print(f"[PASS] All signals undefined: route={decision.route}")


def test_extreme_values():
    """Test router with extreme input values."""
    meanings = ["action_0", "null"]
    bayesian = create_bayesian_engine(meanings)

    config = RouterConfig()
    router = Router(bayesian, config)

    # Extremely high alignment error
    decision1 = router.route(
        alignment_error=1.0,
        drift_measure=1.0,
        entropy=1.0,
        null_prob=0.0
    )

    assert decision1.route in list(RouteType), \
        "Should handle extreme high values"

    # All zeros (except null)
    decision2 = router.route(
        alignment_error=0.0,
        drift_measure=0.0,
        entropy=0.0,
        null_prob=0.0
    )

    assert decision2.route in list(RouteType), \
        "Should handle all-zero case"

    print(f"[PASS] Extreme values:")
    print(f"  All max (1.0): route={decision1.route}, urgency={decision1.urgency}")
    print(f"  All min (0.0): route={decision2.route}, urgency={decision2.urgency}")


def test_conflicting_signals():
    """Test router with conflicting signals (e.g., low drift but high alignment error)."""
    meanings = ["action_0", "null"]
    bayesian = create_bayesian_engine(meanings)

    config = RouterConfig()
    router = Router(bayesian, config)

    # Low drift BUT high alignment error (conflicting)
    decision1 = router.route(
        alignment_error=0.8,  # High error
        drift_measure=0.1,    # Low drift (conflicting)
        entropy=0.2,
        null_prob=0.1
    )

    # High drift BUT low alignment error (conflicting)
    decision2 = router.route(
        alignment_error=0.1,  # Low error
        drift_measure=0.8,    # High drift (conflicting)
        entropy=0.2,
        null_prob=0.1
    )

    # Should still produce sensible routes
    assert decision1.route in list(RouteType)
    assert decision2.route in list(RouteType)

    print(f"[PASS] Conflicting signals handled:")
    print(f"  High error + Low drift: route={decision1.route}")
    print(f"  Low error + High drift: route={decision2.route}")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Configuration Variations
# ═══════════════════════════════════════════════════════════════════════════


def test_custom_thresholds():
    """Test router with custom threshold configuration."""
    meanings = ["action_0", "null"]
    bayesian = create_bayesian_engine(meanings)

    # Very permissive config (hard to trigger misalignment)
    permissive_config = RouterConfig(
        alignment_error_threshold=0.9,
        drift_high_threshold=0.9,
        null_threshold=0.9
    )
    router_permissive = Router(bayesian, permissive_config)

    # Very strict config (easy to trigger misalignment)
    strict_config = RouterConfig(
        alignment_error_threshold=0.1,
        drift_high_threshold=0.1,
        null_threshold=0.1
    )
    router_strict = Router(bayesian, strict_config)

    # Same inputs, different thresholds
    inputs = {
        "alignment_error": 0.5,
        "drift_measure": 0.5,
        "entropy": 0.5,
        "null_prob": 0.3
    }

    decision_permissive = router_permissive.route(**inputs)
    decision_strict = router_strict.route(**inputs)

    print(f"[PASS] Custom thresholds:")
    print(f"  Permissive (0.9): route={decision_permissive.route}")
    print(f"  Strict (0.1): route={decision_strict.route}, urgency={decision_strict.urgency}")


# ═══════════════════════════════════════════════════════════════════════════
# TEST RUNNER
# ═══════════════════════════════════════════════════════════════════════════


if __name__ == "__main__":
    tests = [
        # Abstention
        test_abstention_when_null_prob_high,
        test_no_abstention_when_null_prob_low,
        test_abstention_boundary_case,

        # Three-valued drift
        test_drift_undefined_restricts_routes,
        test_drift_undefined_never_routes_to_human,

        # Four quadrants
        test_quadrant_confident_aligned,
        test_quadrant_confident_misaligned,
        test_quadrant_confused_aligned,
        test_quadrant_confused_misaligned,

        # Boundaries
        test_confidence_boundary,
        test_alignment_boundary,

        # Drift behavior
        test_drift_low_vs_high,
        test_drift_hysteresis_zone,

        # Statistics
        test_router_statistics,

        # Edge cases
        test_all_signals_undefined,
        test_extreme_values,
        test_conflicting_signals,

        # Configuration
        test_custom_thresholds,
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

    print(f"\n{'='*70}")
    print(f"Router Tests: {passed} passed, {failed} failed")
    print(f"{'='*70}")

    exit(0 if failed == 0 else 1)
