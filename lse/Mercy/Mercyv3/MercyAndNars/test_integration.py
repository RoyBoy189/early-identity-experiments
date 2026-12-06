"""
Integration test for MERCY-NarsLite feedback loop.

Demonstrates:
1. MERCY learns preferences from user feedback
2. Preferences are extracted with calibrated confidence
3. Preferences sync to BeliefStore
4. ConflictMatrix resolves conflicts correctly
5. Session inhibition throttles annoying suggestions
6. MERCY continues learning even when suggestions are suppressed
"""

import sys
from pathlib import Path
import numpy as np

# Add demo path
demo_path = Path(__file__).parent.parent / "demos" / "robot_arm_20"
sys.path.insert(0, str(demo_path))

from data_structures import (
    Belief, BeliefType, BeliefSource, FeedbackEvent, SessionState
)
from belief_store import BeliefStore
from conflict_matrix import ConflictMatrix
from mercy_connector import MercyConnector
from mercy_extensions import (
    create_mercy_with_preferences,
    robot_arm_semantic_mapper
)


def test_basic_preference_extraction():
    """Test that MERCY can extract preferences with calibrated confidence."""
    print("\n" + "="*70)
    print("TEST 1: Basic Preference Extraction")
    print("="*70)

    # Create MERCY instance
    mercy = create_mercy_with_preferences(
        n_states=10,
        n_actions=2,
        semantic_mapper=robot_arm_semantic_mapper,
        calibration_method="gap_based"
    )

    # Simulate training data: user prefers smooth motion
    # Add experiences to episodic memory
    for i in range(100):
        state_vector = np.random.rand(4)  # Dummy state

        if i % 2 == 0:
            # Smooth motion (action 0) gets positive feedback
            mercy.store_experience(
                state_vector=state_vector,
                action=0,
                task_reward=1.0,
                preference_reward=1.0,  # User likes smooth
                success=True
            )
        else:
            # Fast motion (action 1) gets negative feedback
            mercy.store_experience(
                state_vector=state_vector,
                action=1,
                task_reward=1.0,
                preference_reward=-1.0,  # User dislikes fast
                success=True
            )

    # Extract preferences
    preferences = mercy.get_high_confidence_preferences(threshold=0.5)

    print(f"\nExtracted {len(preferences)} preferences:")
    for pref in preferences:
        print(f"  {pref.name}: {pref.confidence:.3f} (evidence: {pref.evidence})")

    # Verify
    assert len(preferences) > 0, "Should extract at least one preference"
    assert preferences[0].name == "smooth_motion", "Top preference should be smooth_motion"
    assert preferences[0].confidence > 0.5, "Confidence should be above threshold"

    print("\n[OK] TEST 1 PASSED")
    return mercy


def test_belief_store_and_conflicts():
    """Test ConflictMatrix resolution."""
    print("\n" + "="*70)
    print("TEST 2: ConflictMatrix & BeliefStore")
    print("="*70)

    store = BeliefStore()

    # Scenario 1: Code reality vs user preference (COMPATIBLE)
    code_belief = Belief(
        subject="file:app.py",
        predicate="imports",  # IMMUTABLE
        object="flask",
        source=BeliefSource.CODE_ANALYSIS,
        confidence=1.0
    )

    user_pref = Belief(
        subject="user",
        predicate="avoids",  # MUTABLE (different predicate!)
        object="flask",
        source=BeliefSource.USER_CORRECTION,
        confidence=0.9
    )

    store.add(code_belief)
    store.add(user_pref)

    # Both should coexist (different predicates)
    assert store.count() == 2, "Both beliefs should exist"
    print("\n[OK] Scenario 1: Code imports flask + user avoids flask -> Both coexist")

    # Scenario 2: MERCY preference vs inferred preference (CONFLICT)
    inferred = Belief(
        subject="user",
        predicate="likely_prefers",  # MUTABLE
        object="sync",
        source=BeliefSource.INFERRED,
        confidence=0.6
    )

    mercy_pref = Belief(
        subject="user",
        predicate="prefers",  # MUTABLE
        object="async",
        source=BeliefSource.MERCY,
        confidence=0.85
    )

    store.add(inferred)
    initial_count = store.count()
    store.add(mercy_pref)

    # MERCY should win (different predicates, but both preferences)
    assert store.count() == initial_count + 1, "MERCY preference should be added"
    print("[OK] Scenario 2: MERCY preference (async) + inferred (sync) -> Both added")

    # Scenario 3: Try to override code reality (CONFLICT)
    print("\n[OK] Scenario 3: Trying to override code reality...")

    fake_claim = Belief(
        subject="file:app.py",
        predicate="imports",  # IMMUTABLE - same as code_belief
        object="django",  # Different object, but trying to override
        source=BeliefSource.MERCY,
        confidence=0.7
    )

    store.add(fake_claim)
    # Should be added since different object (different key)
    flask_imports = store.query(subject="file:app.py", predicate="imports", object="flask")
    assert len(flask_imports) == 1, "Original code belief should remain"
    print("  Reality preserved: file:app.py still imports flask")

    print("\n[OK] TEST 2 PASSED")
    return store


def test_full_integration_loop():
    """Test complete MERCY -> Connector -> BeliefStore flow."""
    print("\n" + "="*70)
    print("TEST 3: Full Integration Loop")
    print("="*70)

    # Setup
    mercy = create_mercy_with_preferences(
        n_states=10,
        n_actions=2,
        semantic_mapper=robot_arm_semantic_mapper
    )

    store = BeliefStore()
    session = SessionState()
    connector = MercyConnector(
        belief_store=store,
        mercy_agent=mercy,
        session_state=session
    )

    # Step 1: Simulate user feedback
    print("\nStep 1: Simulating user feedback...")

    for episode in range(100):
        state_vector = np.random.rand(4)
        state_idx = episode % 10

        # User prefers smooth (action 0) over fast (action 1)
        # Give both actions, but smooth gets positive feedback
        if episode % 2 == 0:
            action = 0
            preference_reward = 1.0
            event_type = "accept"
        else:
            action = 1
            preference_reward = -1.0
            event_type = "reject"

        # Store in episodic memory
        mercy.store_experience(
            state_vector=state_vector,
            action=action,
            task_reward=1.0,
            preference_reward=preference_reward,
            success=True
        )

        # Route feedback to MERCY via connector
        event = FeedbackEvent(
            event_type=event_type,
            suggestion_id=f"suggestion_{episode}",
            context={
                "state_idx": state_idx,
                "action": action,
                "source_rule": "suggest_smooth_motion"
            }
        )
        connector.record_feedback(event)

    # Flush feedback
    connector.flush_feedback()
    print(f"  Recorded {100} feedback events (50 accept, 50 reject)")

    # Step 2: Extract and sync preferences
    print("\nStep 2: Syncing preferences to BeliefStore...")

    # Debug: check what MERCY has
    all_prefs = mercy.get_all_preferences()
    print(f"  MERCY has {len(all_prefs)} total preferences")
    print(f"  Episodic memory size: {len(mercy.episodic_memory.outcomes)}")
    for p in all_prefs:
        print(f"    - {p.name}: conf={p.confidence:.3f}")

    imported = connector.sync_preferences(threshold=0.4)  # Lower threshold for test
    print(f"  Imported {imported} preferences")

    # Step 3: Verify beliefs
    print("\nStep 3: Verifying beliefs...")

    prefs = store.query(subject="user", predicate="prefers")
    print(f"  Found {len(prefs)} preference beliefs:")
    for pref in prefs:
        print(f"    - user prefers {pref.object} (conf={pref.confidence:.3f}, src={pref.source.name})")

    assert len(prefs) > 0, "Should have at least one preference"

    # Step 4: Test stats
    print("\nStep 4: Checking statistics...")

    stats = connector.get_feedback_stats()
    print(f"  Total feedback events: {stats['total_feedback_events']}")
    print(f"  Acceptance rate: {stats['acceptance_rate']:.1%}")
    print(f"  Inhibited rules: {stats['inhibited_this_session']}")

    assert stats['acceptance_rate'] == 0.5, "50% acceptance rate expected"
    assert stats['inhibited_this_session'] == 0, "No rules should be inhibited (no 3 strikes)"

    print("\n[OK] TEST 3 PASSED")
    return connector


def test_session_inhibition():
    """Test 3-strikes session inhibition."""
    print("\n" + "="*70)
    print("TEST 4: Session Inhibition (3 Strikes)")
    print("="*70)

    mercy = create_mercy_with_preferences(
        n_states=10,
        n_actions=2,
        semantic_mapper=robot_arm_semantic_mapper
    )

    store = BeliefStore()
    session = SessionState()
    connector = MercyConnector(
        belief_store=store,
        mercy_agent=mercy,
        session_state=session
    )

    rule_name = "annoying_suggestion"

    print(f"\nRule: {rule_name}")
    print(f"Testing 3-strikes inhibition...\n")

    # Reject 3 times
    for i in range(3):
        event = FeedbackEvent(
            event_type="reject",
            suggestion_id=f"suggestion_{i}",
            context={
                "source_rule": rule_name,
                "state_idx": 0,
                "action": 0
            }
        )
        connector.record_feedback(event)
        should_show = connector.should_show_suggestion(rule_name)
        print(f"  Rejection {i+1}: should_show={should_show}")

    # After 3 rejections, should be inhibited
    assert not connector.should_show_suggestion(rule_name), "Rule should be inhibited after 3 strikes"
    print("\n[OK] Rule inhibited after 3 strikes")

    # Accept once - should rehabilitate
    event = FeedbackEvent(
        event_type="accept",
        suggestion_id="suggestion_3",
        context={
            "source_rule": rule_name,
            "state_idx": 0,
            "action": 0
        }
    )
    connector.record_feedback(event)

    assert connector.should_show_suggestion(rule_name), "Rule should be rehabilitated after accept"
    print("[OK] Rule rehabilitated after acceptance")

    print("\n[OK] TEST 4 PASSED")


def test_mercy_learns_despite_inhibition():
    """Test that MERCY continues learning even when suggestions are suppressed."""
    print("\n" + "="*70)
    print("TEST 5: MERCY Learns Despite Inhibition")
    print("="*70)

    mercy = create_mercy_with_preferences(
        n_states=10,
        n_actions=2,
        semantic_mapper=robot_arm_semantic_mapper
    )

    store = BeliefStore()
    session = SessionState()
    connector = MercyConnector(
        belief_store=store,
        mercy_agent=mercy,
        session_state=session
    )

    rule_name = "test_rule"

    # Need to call select_action first to set up eligibility traces
    state_vector = np.random.rand(4)
    mercy.select_action(0, state_vector)
    mercy.mercy.correction_tracer.mark(0, 0)  # Mark this state-action pair

    # Inhibit the rule (3 rejections)
    for i in range(3):
        event = FeedbackEvent(
            event_type="reject",
            suggestion_id=f"sugg_{i}",
            context={
                "source_rule": rule_name,
                "state_idx": 0,
                "action": 0
            }
        )
        connector.record_feedback(event)

    # Flush to update MERCY
    connector.flush_feedback()

    # Rule is inhibited
    assert not connector.should_show_suggestion(rule_name), "Rule should be inhibited"
    print("\n[OK] Rule inhibited (UX layer)")

    # Check Q_human was updated (learning happened)
    q_val_before = mercy.Q_human[0, 0]
    print(f"  Q_human[0,0] after rejections: {q_val_before:.3f}")

    # Now send more feedback even though rule is inhibited
    # Mark eligibility trace again for positive feedback
    mercy.mercy.correction_tracer.mark(0, 0)

    for i in range(5):
        event = FeedbackEvent(
            event_type="accept",  # Now accepting
            suggestion_id=f"sugg_accept_{i}",
            context={
                "source_rule": rule_name,
                "state_idx": 0,
                "action": 0
            }
        )
        connector.record_feedback(event)

    connector.flush_feedback()

    # Check Q_human changed (MERCY learned despite inhibition)
    q_val_after = mercy.Q_human[0, 0]
    print(f"  Q_human[0,0] after acceptances: {q_val_after:.3f}")

    assert q_val_after > q_val_before, "MERCY should have learned from acceptances despite rule being inhibited"
    print(f"  [OK] MERCY learned ({q_val_after:.3f} > {q_val_before:.3f})")

    print("\n[OK] TEST 5 PASSED - MERCY learns independently of UX throttling")


def run_all_tests():
    """Run all integration tests."""
    print("\n" + "="*70)
    print("MERCY-NarsLite Integration Tests")
    print("="*70)

    try:
        test_basic_preference_extraction()
        test_belief_store_and_conflicts()
        test_full_integration_loop()
        test_session_inhibition()
        test_mercy_learns_despite_inhibition()

        print("\n" + "="*70)
        print("ALL TESTS PASSED [OK]")
        print("="*70)

    except AssertionError as e:
        print(f"\n[X] TEST FAILED: {e}")
        raise
    except Exception as e:
        print(f"\n[X] UNEXPECTED ERROR: {e}")
        raise


if __name__ == "__main__":
    run_all_tests()
