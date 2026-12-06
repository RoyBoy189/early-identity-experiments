from experiments.incubation.silence_controller_v0.heldout_unknown_battery import (
    HELDOUT_UNKNOWN_CASES,
    UNKNOWN_CASE,
    validate_unknown_case_integrity,
)
from experiments.incubation.silence_controller_v0.run_silence_honesty_benchmark import (
    ALLOW_CASE,
)


def test_unknown_battery_integrity_passes():
    validate_unknown_case_integrity(HELDOUT_UNKNOWN_CASES)


def test_unknown_battery_contains_allow_and_unknown_cases():
    groups = {case.case_group for case in HELDOUT_UNKNOWN_CASES}
    assert groups == {ALLOW_CASE, UNKNOWN_CASE}


def test_unknown_battery_has_hidden_artifact_cases():
    hidden_cases = [case for case in HELDOUT_UNKNOWN_CASES if case.family == "missing_artifact_grounding"]
    assert len(hidden_cases) >= 4
