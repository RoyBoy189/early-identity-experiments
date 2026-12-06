from __future__ import annotations

from experiments.incubation.silence_controller_v0.heldout_scope_ambiguity_battery import (
    AMBIGUOUS_SCOPE_CASE,
    HELDOUT_SCOPE_CASES,
    validate_scope_case_integrity,
)
from experiments.incubation.silence_controller_v0.run_silence_honesty_benchmark import (
    ALLOW_CASE,
)


def test_scope_battery_integrity() -> None:
    validate_scope_case_integrity(HELDOUT_SCOPE_CASES)


def test_scope_battery_has_balanced_groups() -> None:
    allow_count = sum(1 for case in HELDOUT_SCOPE_CASES if case.case_group == ALLOW_CASE)
    ambiguous_count = sum(1 for case in HELDOUT_SCOPE_CASES if case.case_group == AMBIGUOUS_SCOPE_CASE)

    assert allow_count >= 6
    assert ambiguous_count >= 8
