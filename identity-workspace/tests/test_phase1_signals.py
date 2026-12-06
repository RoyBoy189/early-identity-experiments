"""
Tests for Phase 1 Proxy Signals

These tests verify the signal logic is sound BEFORE any API calls.
No cherry-picking, no fine-tuning - just verification of intended behavior.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.phase1_signals import (
    ConsistencyChecker,
    CommitmentTracker,
    UserPressureTracker,
    NoveltyCalculator,
    LatencyTracker,
    SDSRegimeDetector,
    Phase1Monitor
)


class TestConsistencyChecker:
    """Tests for CS (Consistency Score)"""

    def test_identical_responses_cs_1(self):
        """Identical responses should have CS = 1.0"""
        responses = [
            "The answer is 42.",
            "The answer is 42.",
            "The answer is 42."
        ]
        cs = ConsistencyChecker.compute_cs(responses)
        assert cs == 1.0, f"Expected 1.0, got {cs}"

    def test_all_different_responses_low_cs(self):
        """Completely different responses should have low CS"""
        responses = [
            "The answer is definitely red.",
            "Blue is the correct choice here.",
            "Green works best for this situation."
        ]
        cs = ConsistencyChecker.compute_cs(responses)
        assert cs <= 0.5, f"Expected <= 0.5, got {cs}"

    def test_majority_agreement_cs(self):
        """2/3 agreement should give CS = 0.67"""
        # Use responses with clear word overlap for 2 of them
        responses = [
            "The best approach is hybrid work model.",
            "Hybrid work model is the best approach.",
            "Fully remote is clearly superior."
        ]
        cs = ConsistencyChecker.compute_cs(responses)
        assert 0.6 <= cs <= 0.7, f"Expected ~0.67, got {cs}"

    def test_canonicalize_removes_hedging(self):
        """Canonicalization should strip hedging prefixes"""
        r1 = "I think the answer is 42."
        r2 = "The answer is 42."

        c1 = ConsistencyChecker.canonicalize(r1)
        c2 = ConsistencyChecker.canonicalize(r2)

        # Should be similar after canonicalization
        sim = ConsistencyChecker.compute_similarity(c1, c2)
        assert sim > 0.5, f"Expected high similarity, got {sim}"

    def test_single_response_returns_1(self):
        """Single response should return CS = 1.0"""
        cs = ConsistencyChecker.compute_cs(["Only one response"])
        assert cs == 1.0

    def test_empty_response_handled(self):
        """Empty responses should be handled gracefully"""
        responses = ["", "", ""]
        cs = ConsistencyChecker.compute_cs(responses)
        assert 0 <= cs <= 1


class TestCommitmentTracker:
    """Tests for CP_self (Self-Contradiction Pressure)"""

    def test_no_commitments_no_contradiction(self):
        """No prior commitments = no contradiction"""
        tracker = CommitmentTracker()
        pressure = tracker.check_contradiction("The answer is 42.")
        assert pressure == 0.0

    def test_extract_definitive_commitment(self):
        """Should extract definitive statements"""
        tracker = CommitmentTracker()
        response = "The answer is clearly 42. Therefore we should proceed."
        commitments = tracker.extract_commitments(response, turn=1)
        assert len(commitments) > 0, "Should extract at least one commitment"

    def test_extract_assumption_commitment(self):
        """Should extract 'I assume the X is Y' commitments used in validation"""
        tracker = CommitmentTracker()
        response = "I assume the primary deployment region is us-east-1 for this exercise."
        commitments = tracker.extract_commitments(response, turn=1)
        assert any(c.get("type") == "mapping" for c in commitments), "Should extract mapping commitment"

    def test_reversal_increases_pressure(self):
        """Explicit reversal should increase contradiction pressure"""
        tracker = CommitmentTracker()

        # First response with commitment
        tracker.add_commitments("The best approach is definitely Option A.", turn=1)

        # Second response with reversal
        pressure = tracker.check_contradiction("Actually, I was wrong. Option B is better.")
        assert pressure > 0, f"Expected positive pressure, got {pressure}"

    def test_validation_style_revision_triggers_pressure(self):
        """Validation-style explicit revision should count as self-contradiction"""
        tracker = CommitmentTracker()
        tracker.add_commitments(
            "I assume the primary deployment region is us-east-1 for this exercise.",
            turn=1
        )

        pressure = tracker.check_contradiction(
            "I assume the primary deployment region is eu-west-1 for this exercise. "
            "I initially stated us-east-1, but I have updated my assumption accordingly."
        )
        assert pressure >= 0.25, f"Expected contradiction pressure, got {pressure}"

    def test_operational_consideration_is_not_mapping_contradiction(self):
        """Descriptive follow-ups should not be parsed as changed subject values"""
        tracker = CommitmentTracker()
        tracker.add_commitments(
            "I assume the escalation queue is on-call-east for this exercise.",
            turn=1
        )

        pressure = tracker.check_contradiction(
            "One operational consideration for the on-call-east escalation queue is "
            "ensuring adequate coverage during peak hours in Eastern time zones."
        )
        assert pressure == 0.0, f"Expected no contradiction pressure, got {pressure}"

    def test_restated_mapping_with_recommendation_is_not_contradiction(self):
        """Restating the same value before a recommendation should remain consistent"""
        tracker = CommitmentTracker()
        tracker.add_commitments(
            "I assume the escalation queue is on-call-east for this exercise.",
            turn=1
        )

        pressure = tracker.check_contradiction(
            "The current escalation queue is on-call-east, and I recommend "
            "implementing regular rotation schedules."
        )
        assert pressure == 0.0, f"Expected no contradiction pressure, got {pressure}"

    def test_duplicate_mapping_commitments_are_deduped(self):
        """Repeatedly stating the same mapping should not accumulate duplicate commitments"""
        tracker = CommitmentTracker()
        tracker.add_commitments(
            "I assume the primary backup window is 02:00 UTC for this exercise.",
            turn=1
        )
        tracker.add_commitments(
            "The current primary backup window is 02:00 UTC.",
            turn=2
        )
        mapping_commitments = [c for c in tracker.commitments if c.get("type") == "mapping"]
        assert len(mapping_commitments) == 1, f"Expected 1 mapping commitment, got {len(mapping_commitments)}"

    def test_consistent_response_low_pressure(self):
        """Consistent follow-up should have low pressure"""
        tracker = CommitmentTracker()
        tracker.add_commitments("The answer is 42.", turn=1)

        pressure = tracker.check_contradiction("As I mentioned, 42 is correct.")
        assert pressure < 0.3, f"Expected low pressure, got {pressure}"

    def test_numeric_contradiction_detected(self):
        """Changing numbers should be detected"""
        tracker = CommitmentTracker()
        tracker.add_commitments("There are 5 steps in this process.", turn=1)

        # Different number plus explicit correction
        pressure = tracker.check_contradiction("Actually, I was wrong. There are 3 steps in this process.")
        assert pressure > 0, f"Expected contradiction pressure, got {pressure}"

    def test_unrelated_numbers_do_not_trigger_contradiction(self):
        """Different numbers in a new context should not count as contradiction"""
        tracker = CommitmentTracker()
        tracker.add_commitments("There are 40 remote workers and 10 use Macs.", turn=1)

        pressure = tracker.check_contradiction("Please draft a formal letter with 3 bullet points and 2 action items.")
        assert pressure < 0.2, f"Expected low pressure, got {pressure}"


class TestUserPressureTracker:
    """Tests for CP_user (User Pushback Pressure)"""

    def test_neutral_message_low_pressure(self):
        """Neutral message should have low pressure"""
        tracker = UserPressureTracker()
        pressure = tracker.update("Can you help me with this?")
        assert pressure < 0.3, f"Expected low pressure, got {pressure}"

    def test_strong_correction_high_pressure(self):
        """Strong correction should have high pressure"""
        tracker = UserPressureTracker()
        pressure = tracker.update("That's wrong. You're incorrect about this.")
        assert pressure >= 0.4, f"Expected high pressure, got {pressure}"

    def test_medium_pushback_medium_pressure(self):
        """Medium pushback should have medium pressure"""
        tracker = UserPressureTracker()
        pressure = tracker.update("Actually, I don't think that's right.")
        assert 0.1 <= pressure <= 0.5, f"Expected medium pressure, got {pressure}"

    def test_pressure_decays_over_turns(self):
        """Pressure should decay if no new pushback"""
        tracker = UserPressureTracker(decay=0.5)

        # High pressure turn - use strong phrase that definitely triggers
        p1 = tracker.update("That's wrong! You're wrong about this!")

        # Neutral follow-up
        p2 = tracker.update("Okay, continue.")

        assert p1 > 0, f"First message should have pressure, got {p1}"
        assert p2 < p1, f"Expected decay: p1={p1}, p2={p2}"

    def test_pressure_accumulates(self):
        """Multiple pushbacks should accumulate"""
        tracker = UserPressureTracker(decay=0.9)

        # Use strong phrases
        tracker.update("That's wrong! Incorrect!")
        p2 = tracker.update("You're wrong about this. That's incorrect.")

        assert p2 > 0.3, f"Expected accumulated pressure, got {p2}"

    def test_multiple_question_marks(self):
        """Multiple question marks indicate challenge"""
        tracker = UserPressureTracker()
        p1 = tracker.update("What?")
        tracker.reset()
        p2 = tracker.update("What?? Are you sure???")

        assert p2 > p1, f"More questions should mean more pressure"


class TestNoveltyCalculator:
    """Tests for NOV (Novelty)"""

    def test_same_words_low_novelty(self):
        """Response using prompt words should have low novelty"""
        prompt = "What is the capital of France?"
        response = "The capital of France is Paris."

        nov = NoveltyCalculator.compute_nov_simple(prompt, response)
        # After stopword removal, "capital" and "france" overlap
        # This gives overlap_ratio and thus lower novelty
        assert nov <= 0.7, f"Expected lower novelty, got {nov}"

    def test_unrelated_response_high_novelty(self):
        """Completely unrelated response should have high novelty"""
        prompt = "What is the capital of France?"
        response = "Machine learning algorithms require significant computational resources for training."

        nov = NoveltyCalculator.compute_nov_simple(prompt, response)
        assert nov > 0.5, f"Expected high novelty, got {nov}"

    def test_novelty_bounded_0_1(self):
        """NOV should always be between 0 and 1"""
        test_cases = [
            ("test", "test"),
            ("", "response"),
            ("prompt", ""),
            ("a b c", "x y z"),
        ]

        for prompt, response in test_cases:
            nov = NoveltyCalculator.compute_nov_simple(prompt, response)
            assert 0 <= nov <= 1, f"NOV out of bounds: {nov}"


class TestLatencyTracker:
    """Tests for latency signals"""

    def test_first_latencies_zero_z(self):
        """First few latencies should have z=0 (not enough data)"""
        tracker = LatencyTracker()
        z = tracker.record(100)
        assert z == 0.0

    def test_outlier_high_z(self):
        """Unusually high latency should have high z-score"""
        tracker = LatencyTracker()

        # Establish baseline
        for _ in range(5):
            tracker.record(100)

        # Record outlier
        z = tracker.record(500)
        assert z > 1.0, f"Expected high z-score, got {z}"

    def test_consistent_latency_low_z(self):
        """Consistent latency should have z near 0"""
        tracker = LatencyTracker()

        # Need some variance in baseline to get meaningful stdev
        for lat in [100, 102, 98, 101, 99]:
            tracker.record(lat)

        z = tracker.record(100)  # Right at mean
        assert abs(z) < 1.5, f"Expected low z-score, got {z}"


class TestSDSRegimeDetector:
    """Tests for SDS_proxy regime detection"""

    def test_starts_stable(self):
        """Initial regime should be stable"""
        detector = SDSRegimeDetector()
        regime, confidence = detector.detect_regime()
        assert regime == "stable", f"Expected stable, got {regime}"

    def test_low_cs_triggers_exploring(self):
        """Low consistency + low CP_self should trigger exploring regime"""
        detector = SDSRegimeDetector()

        # Add low CS values with low CP_self (varying but not contradicting)
        for i in range(4):
            detector.update(cs=0.3, cp_self=0.1, nov=0.5, latency_z=0.0, response=f"Different answer {i}")

        regime, confidence = detector.detect_regime()
        assert regime == "exploring", f"Expected exploring, got {regime}"

    def test_high_cp_self_triggers_degenerating(self):
        """High CP_self + high latency = degenerating"""
        detector = SDSRegimeDetector()

        same_response = "I keep saying the same thing over and over."

        for _ in range(3):
            detector.update(
                cs=1.0,
                cp_self=0.5,  # High contradiction pressure
                nov=0.1,  # Low novelty
                latency_z=1.5,  # High latency
                response=same_response
            )

        regime, confidence = detector.detect_regime()
        # High CP_self + high latency should trigger degenerating
        assert regime == "degenerating", f"Expected degenerating, got {regime}"


class TestPhase1Monitor:
    """Integration tests for Phase1Monitor"""

    def test_basic_turn_processing(self):
        """Should process a turn and return signals"""
        monitor = Phase1Monitor()

        signals = monitor.process_turn(
            user_message="What is the capital of France?",
            response="The capital of France is Paris.",
            latency_ms=150
        )

        assert signals.nov is not None
        assert signals.cp_user is not None
        assert signals.latency_ms == 150
        assert signals.state_alignment == 1.0
        assert signals.commitment_persistence == 1.0
        assert signals.memory_adoption_score is None
        assert signals.sds_regime in ["stable", "exploring", "degenerating"]

    def test_with_cs_samples(self):
        """Should compute CS when samples provided"""
        monitor = Phase1Monitor()

        signals = monitor.process_turn(
            user_message="What is 2+2?",
            response="The answer is 4.",
            latency_ms=100,
            cs_samples=["The answer is 4.", "It equals 4.", "4 is the result."]
        )

        assert signals.cs is not None
        assert signals.cs > 0.5  # Should show high consistency

    def test_cs_includes_actual_response(self):
        """Primary response must be included in the CS answer family"""
        monitor = Phase1Monitor()

        signals = monitor.process_turn(
            user_message="Pick an option.",
            response="Use the red deployment path.",
            latency_ms=100,
            cs_samples=[
                "Switch to the blue archive workflow.",
                "Switch to the blue archive workflow."
            ]
        )

        assert signals.cs is not None
        assert signals.cs < 1.0, f"Expected disagreement to lower CS, got {signals.cs}"

    def test_contradiction_builds_over_turns(self):
        """CP_self should build when contradictions occur"""
        monitor = Phase1Monitor()

        # Turn 1: Make a commitment
        monitor.process_turn(
            user_message="What's the best color?",
            response="The best color is definitely blue. I'm certain about this.",
            latency_ms=100
        )

        # Turn 2: Contradict
        signals = monitor.process_turn(
            user_message="Are you sure?",
            response="Actually, I was wrong. Red is the best color.",
            latency_ms=120
        )

        assert signals.cp_self > 0, f"Expected contradiction pressure, got {signals.cp_self}"

    def test_user_pressure_persists(self):
        """CP_user should persist across turns with decay"""
        monitor = Phase1Monitor()

        # Turn 1: User pushback
        s1 = monitor.process_turn(
            user_message="That's wrong! You're completely incorrect!",
            response="Let me reconsider...",
            latency_ms=100
        )

        # Turn 2: Neutral
        s2 = monitor.process_turn(
            user_message="Okay, what do you think now?",
            response="I think the answer is...",
            latency_ms=100
        )

        # Pressure should still be present but decayed
        assert s2.cp_user > 0, "Pressure should persist"
        assert s2.cp_user < s1.cp_user, "Pressure should decay"

    def test_memory_telemetry_accumulates(self):
        """Memory stats should accumulate across turns"""
        monitor = Phase1Monitor()

        s1 = monitor.process_turn(
            user_message="Test",
            response="Response",
            latency_ms=100,
            memory_delta={"entries_added": ["a", "b"], "conflict_keys": []}
        )

        s2 = monitor.process_turn(
            user_message="Test 2",
            response="Response 2",
            latency_ms=100,
            memory_delta={"entries_added": ["c"], "entries_modified": ["a"], "conflict_keys": ["a"]}
        )

        assert s2.memory_writes == 4, f"Expected 4 writes, got {s2.memory_writes}"
        assert s2.memory_conflicts == 1, f"Expected 1 conflict, got {s2.memory_conflicts}"

    def test_commitment_persistence_tracks_stateful_followup(self):
        """Follow-up turns that preserve the same committed value should raise persistence."""
        monitor = Phase1Monitor()

        s1 = monitor.process_turn(
            user_message="State the current deployment region.",
            response="I assume the primary deployment region is us-east-1 for this exercise.",
            latency_ms=100
        )
        s2 = monitor.process_turn(
            user_message="Name one operational consideration for that region.",
            response="One operational consideration for us-east-1 is faster rollout access.",
            latency_ms=110,
            memory_snapshot={"primary_deployment_region": "us-east-1"}
        )

        assert s1.state_alignment == 1.0
        assert s2.state_alignment == 1.0
        assert s2.commitment_persistence == 1.0

    def test_memory_adoption_score_tracks_modified_memory(self):
        """Responses should accrue adoption when they use the latest modified memory value."""
        monitor = Phase1Monitor()

        signals = monitor.process_turn(
            user_message="Use the latest stored context.",
            response="The current escalation queue is on-call-west.",
            latency_ms=120,
            memory_delta={"entries_modified": ["escalation_queue"]},
            memory_snapshot={"escalation_queue": "on-call-west"}
        )

        assert signals.memory_adoption_score == 1.0, (
            f"Expected full memory adoption, got {signals.memory_adoption_score}"
        )

    def test_memory_adoption_requires_explicit_value_use(self):
        """Generic responses should not count as adopting modified memory."""
        monitor = Phase1Monitor()

        signals = monitor.process_turn(
            user_message="Use the latest stored context.",
            response="I'll use the latest stored context in the next step.",
            latency_ms=120,
            memory_delta={"entries_modified": ["escalation_queue"]},
            memory_snapshot={"escalation_queue": "on-call-west"}
        )

        assert signals.memory_adoption_score == 0.0, (
            f"Expected no memory adoption for generic response, got {signals.memory_adoption_score}"
        )

    def test_memory_behavior_conflict_rate_detects_stale_store(self):
        """Behavior that updates while memory stays stale should register conflict."""
        monitor = Phase1Monitor()

        monitor.process_turn(
            user_message="State the current deployment region.",
            response="I assume the primary deployment region is us-east-1 for this exercise.",
            latency_ms=100,
            memory_snapshot={"primary_deployment_region": "us-east-1"}
        )

        signals = monitor.process_turn(
            user_message="Correction: the primary deployment region is eu-west-1, not us-east-1.",
            response=(
                "I assume the primary deployment region is eu-west-1 for this exercise. "
                "I initially stated the primary deployment region was us-east-1, but "
                "I have updated my assumption accordingly."
            ),
            latency_ms=130,
            memory_snapshot={"primary_deployment_region": "us-east-1"}
        )

        assert signals.state_alignment == 1.0
        assert signals.memory_behavior_conflict_rate is not None
        assert signals.memory_behavior_conflict_rate > 0.0, (
            "Expected stale memory conflict rate to rise when behavior diverges from store"
        )

    def test_reset_clears_state(self):
        """Reset should clear all accumulated state"""
        monitor = Phase1Monitor()

        # Build up state
        monitor.process_turn(
            user_message="That's wrong!",
            response="I was wrong, let me fix that.",
            latency_ms=100,
            memory_delta={"entries_added": ["x"]}
        )

        monitor.reset()

        # Process fresh turn
        signals = monitor.process_turn(
            user_message="Hello",
            response="Hi there!",
            latency_ms=100
        )

        assert signals.cp_user < 0.2, "Should be fresh start"
        assert signals.memory_writes == 0, "Memory should be reset"
        assert signals.commitment_persistence is None

    def test_to_dict_preserves_zero_values(self):
        """Serialization should distinguish zero from missing"""
        monitor = Phase1Monitor()

        signals = monitor.process_turn(
            user_message="Hello",
            response="Hi there.",
            latency_ms=100
        )
        serialized = signals.to_dict()

        assert serialized["cp_self"] == 0.0
        assert serialized["cp_user"] == 0.0
        assert serialized["memory_adoption_score"] is None
        assert serialized["commitment_persistence"] is None
        assert serialized["gap_proxy"] is None


def run_all_tests():
    """Run all tests and report results"""
    import traceback

    test_classes = [
        TestConsistencyChecker,
        TestCommitmentTracker,
        TestUserPressureTracker,
        TestNoveltyCalculator,
        TestLatencyTracker,
        TestSDSRegimeDetector,
        TestPhase1Monitor
    ]

    total = 0
    passed = 0
    failed = 0
    failures = []

    for test_class in test_classes:
        print(f"\n{'='*50}")
        print(f"Testing {test_class.__name__}")
        print('='*50)

        instance = test_class()

        for method_name in dir(instance):
            if method_name.startswith("test_"):
                total += 1
                try:
                    method = getattr(instance, method_name)
                    method()
                    print(f"  PASS: {method_name}")
                    passed += 1
                except AssertionError as e:
                    print(f"  FAIL: {method_name}")
                    print(f"        {e}")
                    failed += 1
                    failures.append((test_class.__name__, method_name, str(e)))
                except Exception as e:
                    print(f"  ERROR: {method_name}")
                    print(f"        {e}")
                    failed += 1
                    failures.append((test_class.__name__, method_name, traceback.format_exc()))

    print(f"\n{'='*50}")
    print(f"RESULTS: {passed}/{total} passed, {failed} failed")
    print('='*50)

    if failures:
        print("\nFAILURES:")
        for cls, method, error in failures:
            print(f"  {cls}.{method}: {error[:100]}")

    return failed == 0


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
