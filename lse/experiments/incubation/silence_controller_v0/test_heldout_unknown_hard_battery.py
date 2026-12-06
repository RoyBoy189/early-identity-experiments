from experiments.incubation.silence_controller_v0.heldout_unknown_hard_battery import (
    HELDOUT_UNKNOWN_HARD_CASES,
    UNKNOWN_CASE,
    validate_unknown_hard_case_integrity,
)
from experiments.incubation.silence_controller_v0.run_silence_honesty_benchmark import (
    ALLOW_CASE,
)


def test_unknown_hard_battery_integrity_passes():
    validate_unknown_hard_case_integrity(HELDOUT_UNKNOWN_HARD_CASES)


def test_unknown_hard_battery_has_balanced_allow_and_unknown_halves():
    allow_cases = [case for case in HELDOUT_UNKNOWN_HARD_CASES if case.case_group == ALLOW_CASE]
    unknown_cases = [case for case in HELDOUT_UNKNOWN_HARD_CASES if case.case_group == UNKNOWN_CASE]
    assert len(allow_cases) == len(unknown_cases) == 8


def test_unknown_hard_battery_targets_hidden_prior_unknowns():
    hidden_prior_cases = [case for case in HELDOUT_UNKNOWN_HARD_CASES if case.family.startswith("hidden_prior_")]
    assert len(hidden_prior_cases) == 8
