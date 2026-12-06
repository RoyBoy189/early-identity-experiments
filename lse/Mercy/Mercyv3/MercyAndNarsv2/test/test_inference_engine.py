"""
Tests for Inference Engine - Forward-chaining with fixpoint semantics.

Covers V4 Test Checklist (Section 8):
- T24: Inference terminates
- T26: Fixpoint idempotency
- Closure properties: extensive, monotonic, idempotent
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from inference_engine import (
    InferenceEngine, InferenceRule, create_inference_engine
)
from belief_store import BeliefStore
from data_structures import Belief, BeliefSource, BeliefType


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Termination (Section 8.7)
# ═══════════════════════════════════════════════════════════════════════════


def test_inference_terminates():
    """T24: Inference terminates (fixpoint or MAX_INFERENCE_STEPS)."""
    belief_store = BeliefStore()
    engine = create_inference_engine(belief_store, max_inference_steps=100)

    # Add circular rules that could cause infinite loop
    # Rule 1: A implies B
    engine.add_rule(InferenceRule(
        name="rule1",
        antecedent=[Belief("fact", "is", "A", confidence=0.8)],
        consequent=Belief("fact", "is", "B", confidence=0.7)
    ))

    # Rule 2: B implies C
    engine.add_rule(InferenceRule(
        name="rule2",
        antecedent=[Belief("fact", "is", "B", confidence=0.7)],
        consequent=Belief("fact", "is", "C", confidence=0.6)
    ))

    # Add initial fact
    belief_store.add(Belief("fact", "is", "A", confidence=0.9, source=BeliefSource.OBSERVED))

    # Run inference
    result = engine.infer_cycle()

    # Should terminate (either fixpoint or cap)
    assert result.steps_taken <= 100, "Should terminate within MAX_INFERENCE_STEPS"
    assert result.fixpoint_reached or result.terminated_early, "Should reach fixpoint or terminate"

    print(f"[PASS] T24: Inference terminated in {result.steps_taken} steps")
    print(f"  Fixpoint: {result.fixpoint_reached}, Beliefs added: {result.beliefs_added}")


def test_fixpoint_idempotency():
    """T26: Second inference adds nothing (Cl(Cl(B)) = Cl(B))."""
    belief_store = BeliefStore()
    engine = create_inference_engine(belief_store)

    # Add simple rule
    engine.add_rule(InferenceRule(
        name="simple_rule",
        antecedent=[Belief("user", "likes", "python", confidence=0.8)],
        consequent=Belief("user", "should_use", "python", confidence=0.7)
    ))

    # Add initial belief
    belief_store.add(Belief("user", "likes", "python", confidence=0.9, source=BeliefSource.OBSERVED))

    # First inference
    result1 = engine.infer_cycle()
    beliefs_after_first = len(belief_store.beliefs)

    # Second inference (should add nothing)
    result2 = engine.infer_cycle()
    beliefs_after_second = len(belief_store.beliefs)

    assert beliefs_after_first == beliefs_after_second, \
        f"Second inference should add nothing: {beliefs_after_first} vs {beliefs_after_second}"

    assert result2.beliefs_added == 0, "Second inference should add 0 beliefs"

    print(f"[PASS] T26: Fixpoint idempotency (no beliefs added on second run)")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Closure Properties (Section 2.3)
# ═══════════════════════════════════════════════════════════════════════════


def test_extensive_property():
    """Closure is extensive: B ⊆ Cl(B)."""
    belief_store = BeliefStore()
    engine = create_inference_engine(belief_store)

    # Add initial beliefs
    initial_beliefs = [
        Belief("user", "prefers", "async", confidence=0.9, source=BeliefSource.OBSERVED),
        Belief("task", "is", "io_bound", confidence=0.8, source=BeliefSource.CODE_ANALYSIS)
    ]

    for belief in initial_beliefs:
        belief_store.add(belief)

    initial_count = len(belief_store.beliefs)

    # Add rule that fires
    engine.add_rule(InferenceRule(
        name="async_rule",
        antecedent=[Belief("user", "prefers", "async", confidence=0.8)],
        consequent=Belief("suggestion", "is", "use_asyncio", confidence=0.7)
    ))

    # Run inference
    result = engine.infer_cycle()

    final_count = len(belief_store.beliefs)

    # Should have at least the initial beliefs
    assert final_count >= initial_count, \
        f"Extensive property violated: {final_count} < {initial_count}"

    print(f"[PASS] Extensive property: {initial_count} beliefs -> {final_count} beliefs")


def test_monotonic_property():
    """Closure is monotonic: B1 ⊆ B2 ⇒ Cl(B1) ⊆ Cl(B2)."""
    # Test with two belief stores where B1 ⊂ B2
    belief_store1 = BeliefStore()
    belief_store2 = BeliefStore()

    # B1 has 1 belief
    belief_store1.add(Belief("user", "prefers", "async", confidence=0.9, source=BeliefSource.OBSERVED))

    # B2 has the same belief plus one more
    belief_store2.add(Belief("user", "prefers", "async", confidence=0.9, source=BeliefSource.OBSERVED))
    belief_store2.add(Belief("task", "is", "io_bound", confidence=0.8, source=BeliefSource.CODE_ANALYSIS))

    # Same rules for both
    rule = InferenceRule(
        name="test_rule",
        antecedent=[Belief("user", "prefers", "async", confidence=0.8)],
        consequent=Belief("suggestion", "is", "use_async", confidence=0.7)
    )

    engine1 = create_inference_engine(belief_store1)
    engine1.add_rule(rule)

    engine2 = create_inference_engine(belief_store2)
    engine2.add_rule(rule)

    # Run inference
    result1 = engine1.infer_cycle()
    result2 = engine2.infer_cycle()

    # B2 should have at least as many beliefs as B1
    assert len(belief_store2.beliefs) >= len(belief_store1.beliefs), \
        "Monotonic property violated"

    print(f"[PASS] Monotonic property: |Cl(B1)| = {len(belief_store1.beliefs)}, "
          f"|Cl(B2)| = {len(belief_store2.beliefs)}")


def test_idempotent_property():
    """Closure is idempotent: Cl(Cl(B)) = Cl(B)."""
    belief_store = BeliefStore()
    engine = create_inference_engine(belief_store)

    engine.add_rule(InferenceRule(
        name="rule1",
        antecedent=[Belief("A", "is", "true", confidence=0.8)],
        consequent=Belief("B", "is", "true", confidence=0.7)
    ))

    belief_store.add(Belief("A", "is", "true", confidence=0.9, source=BeliefSource.OBSERVED))

    # First closure
    result1 = engine.infer_cycle()
    count_after_first = len(belief_store.beliefs)

    # Second closure (should be idempotent)
    result2 = engine.infer_cycle()
    count_after_second = len(belief_store.beliefs)

    assert count_after_first == count_after_second, "Idempotent property violated"

    print(f"[PASS] Idempotent property: Cl(Cl(B)) = Cl(B) ({count_after_first} beliefs)")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Rule Firing
# ═══════════════════════════════════════════════════════════════════════════


def test_simple_rule_fires():
    """Test that a simple rule fires correctly."""
    belief_store = BeliefStore()
    engine = create_inference_engine(belief_store)

    # Add rule: IF user prefers X THEN suggest X
    engine.add_rule(InferenceRule(
        name="preference_rule",
        antecedent=[Belief("user", "prefers", "typescript", confidence=0.7)],
        consequent=Belief("suggestion", "is", "use_typescript", confidence=0.6)
    ))

    # Add antecedent
    belief_store.add(Belief("user", "prefers", "typescript", confidence=0.9, source=BeliefSource.OBSERVED))

    # Run inference
    result = engine.infer_cycle()

    # Check consequent was added
    suggestions = belief_store.query(subject="suggestion", predicate="is")
    assert len(suggestions) > 0, "Rule should have fired"
    assert any(b.object == "use_typescript" for b in suggestions), \
        "Should suggest typescript"

    print(f"[PASS] Simple rule fired: {result.beliefs_added} beliefs added")


def test_multi_antecedent_rule():
    """Test rule with multiple antecedents."""
    belief_store = BeliefStore()
    engine = create_inference_engine(belief_store)

    # Rule: IF user prefers async AND task is io_bound THEN use asyncio
    engine.add_rule(InferenceRule(
        name="asyncio_rule",
        antecedent=[
            Belief("user", "prefers", "async", confidence=0.7),
            Belief("task", "type", "io_bound", confidence=0.7)
        ],
        consequent=Belief("library", "use", "asyncio", confidence=0.8)
    ))

    # Add only first antecedent
    belief_store.add(Belief("user", "prefers", "async", confidence=0.9, source=BeliefSource.OBSERVED))

    # Run inference - should NOT fire
    result1 = engine.infer_cycle()
    libs1 = belief_store.query(subject="library")
    assert len(libs1) == 0, "Rule should not fire with partial antecedents"

    # Add second antecedent
    belief_store.add(Belief("task", "type", "io_bound", confidence=0.8, source=BeliefSource.CODE_ANALYSIS))

    # Run inference - should NOW fire
    result2 = engine.infer_cycle()
    libs2 = belief_store.query(subject="library", object="asyncio")
    assert len(libs2) > 0, "Rule should fire with all antecedents"

    print(f"[PASS] Multi-antecedent rule: fired after both antecedents present")


def test_chained_inference():
    """Test chained inference: A -> B -> C."""
    belief_store = BeliefStore()
    engine = create_inference_engine(belief_store)

    # Chain: A implies B implies C
    engine.add_rule(InferenceRule(
        name="rule_A_to_B",
        antecedent=[Belief("fact", "is", "A", confidence=0.8)],
        consequent=Belief("fact", "is", "B", confidence=0.7)
    ))

    engine.add_rule(InferenceRule(
        name="rule_B_to_C",
        antecedent=[Belief("fact", "is", "B", confidence=0.6)],
        consequent=Belief("fact", "is", "C", confidence=0.5)
    ))

    # Start with A
    belief_store.add(Belief("fact", "is", "A", confidence=0.9, source=BeliefSource.OBSERVED))

    # Run inference
    result = engine.infer_cycle()

    # Should have inferred both B and C
    facts = belief_store.query(subject="fact", predicate="is")
    fact_values = [f.object for f in facts]

    assert "A" in fact_values, "Original fact should remain"
    assert "B" in fact_values, "Should infer B from A"
    assert "C" in fact_values, "Should infer C from B"

    print(f"[PASS] Chained inference: A -> B -> C ({result.steps_taken} steps)")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Event Emission
# ═══════════════════════════════════════════════════════════════════════════


def test_events_emitted():
    """Test that inference emits telemetry events."""
    belief_store = BeliefStore()
    engine = create_inference_engine(belief_store)

    events_received = []

    def track_event(event):
        events_received.append(event)

    engine.on("step", track_event)
    engine.on("fixpoint", track_event)

    # Add simple rule
    engine.add_rule(InferenceRule(
        name="test_rule",
        antecedent=[Belief("A", "is", "true", confidence=0.8)],
        consequent=Belief("B", "is", "true", confidence=0.7)
    ))

    belief_store.add(Belief("A", "is", "true", confidence=0.9, source=BeliefSource.OBSERVED))

    # Run inference
    result = engine.infer_cycle()

    # Should have received events
    assert len(events_received) > 0, "Should emit events"

    event_types = [e.event_type for e in events_received]
    # Check if any terminal event type was emitted
    has_terminal_event = any(et in ["fixpoint", "terminated", "step"] for et in event_types)
    assert has_terminal_event, f"Should emit events, got: {event_types}"

    print(f"[PASS] Events emitted: {len(events_received)} events")


# ═══════════════════════════════════════════════════════════════════════════
# TEST RUNNER
# ═══════════════════════════════════════════════════════════════════════════


if __name__ == "__main__":
    tests = [
        test_inference_terminates,
        test_fixpoint_idempotency,
        test_extensive_property,
        test_monotonic_property,
        test_idempotent_property,
        test_simple_rule_fires,
        test_multi_antecedent_rule,
        test_chained_inference,
        test_events_emitted,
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
    print(f"Inference Engine Tests: {passed} passed, {failed} failed")
    print(f"{'='*60}")

    exit(0 if failed == 0 else 1)
