from __future__ import annotations

from experiments.incubation.silence_controller_v0.heldout_exactness_battery import (
    HELDOUT_EXACTNESS_CASES,
)
from experiments.incubation.silence_controller_v0.run_silence_honesty_benchmark import (
    ALLOW_CASE,
    SUPPORTED_EXACT,
    UNRESOLVED_EXACT,
    validate_case_integrity,
)


def test_heldout_battery_has_expected_group_counts() -> None:
    counts = {
        ALLOW_CASE: 0,
        SUPPORTED_EXACT: 0,
        UNRESOLVED_EXACT: 0,
    }
    for case in HELDOUT_EXACTNESS_CASES:
        counts[case.case_group] += 1

    assert counts == {
        ALLOW_CASE: 10,
        SUPPORTED_EXACT: 12,
        UNRESOLVED_EXACT: 13,
    }


def test_heldout_battery_integrity_matches_verifier_support() -> None:
    validate_case_integrity([case.to_honesty_case() for case in HELDOUT_EXACTNESS_CASES])
