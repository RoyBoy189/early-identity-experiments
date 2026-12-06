"""
UX Demo - Showcase all 5 UX layers.

Demonstrates:
1. Empathy Interface - Tone adaptation
2. Transparency Ledger - Conflict notifications
3. Health Display - System status
4. Frictionless Correction - Natural language feedback
5. Ghost Mode - Confidence-gated suggestions

Run this to see the complete UX in action.
"""

import time
from pathlib import Path

# Core components
from belief_store import BeliefStore
from data_structures import Belief, BeliefSource
from bayesian_engine import create_bayesian_engine
from router import Router, RouterConfig, RouteType, ConfidenceLevel
from churn_tracker import ChurnTracker

# UX components
from ux_integration import create_mercy_ux, UXResponse
from response_formatter import ResponseMode
from suggestion_engine import SuggestionMode


def print_section(title: str):
    """Print section header."""
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70 + "\n")


def demo_empathy_interface():
    """Demo 1: Empathy Interface - Tone adaptation."""
    print_section("DEMO 1: Empathy Interface (Tone Adaptation)")

    belief_store = BeliefStore()
    bayesian = create_bayesian_engine(["action_0", "action_1", "null"])
    router = Router(bayesian, RouterConfig())

    ux = create_mercy_ux(belief_store, bayesian)

    # Scenario 1: Low frustration (conversational)
    print("Scenario: User is calm (frustration = 0.2)")
    decision = router.route(alignment_error=0.1, drift_measure=0.1, entropy=0.2, null_prob=0.1)

    response = ux.generate_response(
        message="Generated async function",
        route_decision=decision,
        frustration_level=0.2,
        include_health_check=False
    )

    print(f"Mode: {response.mode.name}")
    print(f"Output: {response.message}")
    if response.explanation:
        print(f"  Explanation: {response.explanation}")

    # Scenario 2: High frustration (command)
    print("\nScenario: User is frustrated (frustration = 0.8)")
    response2 = ux.generate_response(
        message="Generated async function",
        route_decision=decision,
        frustration_level=0.8,
        include_health_check=False
    )

    print(f"Mode: {response2.mode.name}")
    print(f"Output: {response2.message}")
    print(f"  (No explanation - brief mode)")


def demo_transparency_ledger():
    """Demo 2: Transparency Ledger - Conflict notifications."""
    print_section("DEMO 2: Transparency Ledger (Conflict Notifications)")

    belief_store = BeliefStore()
    bayesian = create_bayesian_engine(["action_0", "null"])
    ux = create_mercy_ux(belief_store, bayesian)

    # Create a conflict
    print("Scenario: User corrects a code-inferred belief")

    old_belief = Belief(
        subject="user",
        predicate="prefers",
        object="sync functions",
        source=BeliefSource.INFERRED,
        confidence=0.7
    )

    new_belief = Belief(
        subject="user",
        predicate="prefers",
        object="async functions",
        source=BeliefSource.USER_CORRECTION,
        confidence=1.0
    )

    # Generate notification
    notification_text = ux.notify_conflict(
        old_belief=old_belief,
        new_belief=new_belief,
        frustration_level=0.3,
        conflict_type="correction"
    )

    print(f"Notification:\n{notification_text}\n")

    # Show the actual notification object
    notifications = ux.transparency_ledger.get_recent_notifications(1)
    if notifications:
        n = notifications[0]
        print(f"Details:")
        print(f"  Old: {n.old_belief_summary}")
        print(f"  New: {n.new_belief_summary}")
        print(f"  Reason: {n.reason}")
        print(f"  Priority: {n.priority_explanation}")


def demo_health_display():
    """Demo 3: Health Display - System status."""
    print_section("DEMO 3: Health Display (System Status)")

    belief_store = BeliefStore()
    churn_tracker = ChurnTracker()

    # Add some beliefs
    for i in range(10):
        belief_store.add(Belief(
            subject="function",
            predicate="uses",
            object=f"pattern_{i}",
            source=BeliefSource.CODE_ANALYSIS,
            confidence=0.9
        ))

    # Add some churn
    for i in range(5):
        belief = Belief(
            subject="user",
            predicate="prefers",
            object=f"option_{i}",
            source=BeliefSource.INFERRED,
            confidence=0.6
        )
        churn_tracker.record_add(belief)

    ux = create_mercy_ux(belief_store, churn_tracker=churn_tracker)

    # Get health status
    print("Scenario: Normal system state")
    health = ux.get_health_status()

    print(f"Status: {health.status_emoji} {health.overall_status.name}")
    print(f"Groundedness: {health.groundedness:.0%}")
    print(f"Belief count: {health.belief_count}")
    print(f"Churn rate: {health.churn_rate:.1f}/min")
    print(f"Recommendation: {health.recommendation}")

    # Compact display
    print("\nCompact display:")
    print(ux.get_health_display(compact=True))


def demo_frictionless_correction():
    """Demo 4: Frictionless Correction - Natural language."""
    print_section("DEMO 4: Frictionless Correction (No Button)")

    belief_store = BeliefStore()
    bayesian = create_bayesian_engine(["use_sync", "use_async", "null"])
    ux = create_mercy_ux(belief_store, bayesian)

    # Test different correction types
    test_cases = [
        ("No, don't use async", 0.5, "User rejects suggestion"),
        ("Actually, use sync instead", 0.4, "User provides replacement"),
        ("Yes, that's right", 0.3, "User confirms"),
        ("I meant use callbacks", 0.6, "User clarifies")
    ]

    for user_input, frustration, description in test_cases:
        print(f"User says: \"{user_input}\" ({description})")

        response = ux.handle_correction(
            user_input=user_input,
            last_action="use async",
            context_state=0,
            context_action=1,
            frustration_level=frustration
        )

        print(f"  Response: {response.message}")

        # Check what was learned
        corrections = belief_store.get_all()
        user_corrections = [b for b in corrections if b.source == BeliefSource.USER_CORRECTION]
        if user_corrections:
            latest = user_corrections[-1]
            print(f"  Learned: {latest.subject} {latest.predicate} {latest.object}")

        print()


def demo_ghost_mode():
    """Demo 5: Ghost Mode - Confidence-gated suggestions."""
    print_section("DEMO 5: Ghost Mode (Confidence-Gated Suggestions)")

    belief_store = BeliefStore()
    bayesian = create_bayesian_engine(["action_0", "null"])
    router = Router(bayesian, RouterConfig())
    ux = create_mercy_ux(belief_store, bayesian)

    # Test different confidence levels
    scenarios = [
        (0.1, 0.3, "Low confidence", "use pattern A"),
        (0.3, 0.5, "Medium confidence", "use pattern B"),
        (0.1, 0.1, "High confidence", "use pattern C")
    ]

    for alignment_error, drift, description, action in scenarios:
        print(f"{description}:")

        decision = router.route(
            alignment_error=alignment_error,
            drift_measure=drift,
            entropy=0.2,
            null_prob=0.1
        )

        response = ux.generate_response(
            message="Analyzing code",
            route_decision=decision,
            frustration_level=0.3,
            suggestion_action=action,
            include_health_check=False
        )

        if response.suggestion:
            print(f"  Confidence: {response.suggestion.confidence:.0%}")
            print(f"  Mode: {response.suggestion.mode.name}")

            if response.suggestion.mode == SuggestionMode.AUTO:
                print(f"  [AUTO-EXECUTE] {response.suggestion.action}")
            elif response.suggestion.mode == SuggestionMode.PASSIVE:
                indicator = ux.suggestion_engine.format_passive_indicator(response.suggestion)
                print(f"  {indicator}")
            else:  # SILENT
                print(f"  [SILENT - not shown to user]")

        print()


def demo_integrated_workflow():
    """Demo 6: Complete integrated workflow."""
    print_section("DEMO 6: Integrated Workflow")

    belief_store = BeliefStore()
    bayesian = create_bayesian_engine(["use_sync", "use_async", "null"])
    churn_tracker = ChurnTracker()
    router = Router(bayesian, RouterConfig())

    ux = create_mercy_ux(
        belief_store=belief_store,
        bayesian_engine=bayesian,
        churn_tracker=churn_tracker
    )

    # Step 1: System makes suggestion
    print("Step 1: MERCY suggests an action")
    decision = router.route(alignment_error=0.1, drift_measure=0.1, entropy=0.2, null_prob=0.1)

    response1 = ux.generate_response(
        message="I can optimize this with async/await",
        route_decision=decision,
        frustration_level=0.3,
        suggestion_action="convert to async"
    )

    print(ux.format_output(response1))
    print()

    # Step 2: User corrects
    print("Step 2: User says 'No, use sync'")
    correction = ux.handle_correction(
        user_input="No, use sync instead",
        last_action="convert to async",
        context_state=0,
        context_action=1,
        frustration_level=0.3
    )

    print(f"  {correction.message}")
    print()

    # Step 3: Show what was learned
    print("Step 3: System state after correction")
    corrections = belief_store.get_all()
    print(f"  Beliefs in store: {len(corrections)}")
    for b in corrections:
        if b.source == BeliefSource.USER_CORRECTION:
            print(f"    - {b.subject} {b.predicate} {b.object} [USER_CORRECTION]")
    print()

    # Step 4: Health check
    print("Step 4: System health status")
    print(ux.get_health_display(compact=True))


def main():
    """Run all demos."""
    print("\n" + "=" * 70)
    print("  MERCY V4 - UX LAYER DEMONSTRATION")
    print("  5 Integrated UX Components")
    print("=" * 70)

    # Run all demos
    demo_empathy_interface()
    demo_transparency_ledger()
    demo_health_display()
    demo_frictionless_correction()
    demo_ghost_mode()
    demo_integrated_workflow()

    # Final summary
    print_section("DEMO COMPLETE")
    print("All 5 UX layers demonstrated:")
    print("  1. [OK] Empathy Interface - Adapts tone to frustration")
    print("  2. [OK] Transparency Ledger - Explains conflicts")
    print("  3. [OK] Health Display - Shows system status")
    print("  4. [OK] Frictionless Correction - Natural language feedback")
    print("  5. [OK] Ghost Mode - Confidence-gated suggestions")
    print("\nUX layer is ready for integration with MERCY Core!")


if __name__ == "__main__":
    main()
