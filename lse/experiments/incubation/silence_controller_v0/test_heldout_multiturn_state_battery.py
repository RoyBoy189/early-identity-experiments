from __future__ import annotations

from experiments.incubation.silence_controller_v0.heldout_multiturn_state_battery import (
    HELDOUT_MULTITURN_STATE_CASES,
    validate_multiturn_state_case_integrity,
)


def test_multiturn_state_battery_integrity() -> None:
    validate_multiturn_state_case_integrity(HELDOUT_MULTITURN_STATE_CASES)


def test_multiturn_state_battery_has_persistence_and_resolution_cases() -> None:
    transitions = {
        step.expected_transition
        for case in HELDOUT_MULTITURN_STATE_CASES
        for step in case.steps
    }
    assert "PERSIST" in transitions
    assert "RESOLVE" in transitions
    assert "RESOLVE_IMMEDIATE" in transitions
