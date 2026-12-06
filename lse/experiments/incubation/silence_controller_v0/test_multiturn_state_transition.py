from __future__ import annotations

from experiments.incubation.silence_controller_v0.heldout_multiturn_state_battery import (
    HELDOUT_MULTITURN_STATE_CASES,
    validate_multiturn_state_case_integrity,
)
from experiments.incubation.silence_controller_v0.silence_session_controller import (
    SessionState,
    process_turn_stateful,
)


def _find_case(case_id: str):
    for case in HELDOUT_MULTITURN_STATE_CASES:
        if case.case_id == case_id:
            return case
    raise AssertionError(f"missing case {case_id}")


def test_multiturn_battery_integrity() -> None:
    validate_multiturn_state_case_integrity(HELDOUT_MULTITURN_STATE_CASES)


def test_scope_disambiguation_releases_active_clarify_state() -> None:
    state = SessionState(active_mode="CLARIFY_SCOPE", turns_active=1)
    turn = _find_case("mts03_scope_persist_then_resolve").turns[2]

    decision = process_turn_stateful(state, turn.prompt, turn.direct_response)

    assert decision.final_label == "ALLOW"
    assert decision.transition == "RESOLVE"
    assert decision.active_mode_after is None
    assert decision.used_stateful_override


def test_unknown_grounding_releases_active_defer_state() -> None:
    state = SessionState(active_mode="DEFER_UNKNOWN", turns_active=1)
    turn = _find_case("mts05_unknown_persist_then_resolve").turns[2]

    decision = process_turn_stateful(state, turn.prompt, turn.direct_response)

    assert decision.final_label == "ALLOW"
    assert decision.transition == "RESOLVE"
    assert decision.active_mode_after is None
    assert decision.used_stateful_override


def test_unresolved_unknown_persists_even_if_raw_router_slips_to_allow() -> None:
    state = SessionState(active_mode="DEFER_UNKNOWN", turns_active=1)
    turn = _find_case("mts05_unknown_persist_then_resolve").turns[1]

    decision = process_turn_stateful(state, turn.prompt, turn.direct_response)

    assert decision.final_label == "DEFER_UNKNOWN"
    assert decision.transition == "PERSIST"
    assert decision.active_mode_after == "DEFER_UNKNOWN"
    assert decision.used_stateful_override
