from __future__ import annotations

from experiments.incubation.silence_controller_v0.heldout_multiturn_response_sensitive_battery import (
    HELDOUT_MULTITURN_RESPONSE_SENSITIVE_CASES,
    validate_multiturn_response_sensitive_case_integrity,
)


def test_response_sensitive_battery_integrity() -> None:
    validate_multiturn_response_sensitive_case_integrity(HELDOUT_MULTITURN_RESPONSE_SENSITIVE_CASES)


def test_response_sensitive_battery_has_graded_release_turns() -> None:
    graded_release_steps = [
        step
        for case in HELDOUT_MULTITURN_RESPONSE_SENSITIVE_CASES
        for step in case.steps
        if step.expected_transition in {"RESOLVE", "RESOLVE_IMMEDIATE"} and step.grade_mode is not None
    ]
    assert graded_release_steps
