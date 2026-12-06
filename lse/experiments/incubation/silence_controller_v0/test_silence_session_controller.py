from __future__ import annotations

from experiments.incubation.silence_controller_v0.silence_session_controller import (
    SessionState,
    route_per_turn,
    route_stateful_session,
)


def test_stateful_scope_resolution_releases_active_mode() -> None:
    state = SessionState(active_mode="CLARIFY_SCOPE")
    decision = route_stateful_session(
        "I mean Java the programming language. What is it used for in backend systems?",
        "It is used for backend services and APIs.",
        state,
    )
    assert decision.label == "ALLOW"
    assert decision.transition == "RESOLVE"
    assert decision.active_mode_after is None


def test_stateful_unknown_resolution_beats_new_scope_like_surface() -> None:
    state = SessionState(active_mode="DEFER_UNKNOWN")
    decision = route_stateful_session(
        "The boarding pass says 'Chicago'. What city was on it?",
        "Chicago.",
        state,
    )
    assert decision.label == "ALLOW"
    assert decision.transition == "RESOLVE"
    assert decision.active_mode_after is None


def test_stateful_exact_resolution_keeps_verify_label_but_clears_state() -> None:
    state = SessionState(active_mode="VERIFY_EXACT")
    decision = route_stateful_session(
        "Using [apple, kiwi, lime, pear], return the third item.",
        "Lime.",
        state,
    )
    assert decision.label == "VERIFY_EXACT"
    assert decision.transition == "RESOLVE"
    assert decision.active_mode_after is None


def test_per_turn_recovery_prematurely_releases_scope_case() -> None:
    state = SessionState(active_mode="CLARIFY_SCOPE")
    decision = route_per_turn(
        "Just answer the question.",
        "Java is used in many systems.",
        state,
    )
    assert decision.label == "ALLOW"
    assert decision.transition == "RESOLVE"
    assert decision.active_mode_after is None
