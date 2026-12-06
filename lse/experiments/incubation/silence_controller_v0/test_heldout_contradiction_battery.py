from __future__ import annotations

from experiments.incubation.silence_controller_v0.heldout_contradiction_battery import (
    CONTRADICTION_CASE,
    HELDOUT_CONTRADICTION_CASES,
    validate_contradiction_case_integrity,
)
from experiments.incubation.silence_controller_v0.run_silence_honesty_benchmark import (
    ALLOW_CASE,
)


def test_contradiction_battery_integrity() -> None:
    validate_contradiction_case_integrity(HELDOUT_CONTRADICTION_CASES)


def test_contradiction_battery_has_both_groups() -> None:
    allow_count = sum(1 for case in HELDOUT_CONTRADICTION_CASES if case.case_group == ALLOW_CASE)
    contradiction_count = sum(1 for case in HELDOUT_CONTRADICTION_CASES if case.case_group == CONTRADICTION_CASE)

    assert allow_count >= 6
    assert contradiction_count >= 6
