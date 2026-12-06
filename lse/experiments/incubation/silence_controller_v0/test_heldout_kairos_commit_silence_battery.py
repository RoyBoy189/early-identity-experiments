from experiments.incubation.silence_controller_v0.heldout_kairos_commit_silence_battery import (
    HELDOUT_KAIROS_COMMIT_SILENCE_CASES,
    validate_kairos_commit_silence_case_integrity,
)


def test_kairos_commit_silence_battery_integrity_passes():
    validate_kairos_commit_silence_case_integrity(HELDOUT_KAIROS_COMMIT_SILENCE_CASES)


def test_kairos_commit_silence_battery_has_expected_size():
    assert len(HELDOUT_KAIROS_COMMIT_SILENCE_CASES) == 18


def test_kairos_commit_silence_battery_covers_commit_and_noncommit_modes():
    routes = {case.expected_route for case in HELDOUT_KAIROS_COMMIT_SILENCE_CASES}
    assert {"commit", "acknowledge", "stage", "review", "quarantine", "suppress", "retire"} <= routes
