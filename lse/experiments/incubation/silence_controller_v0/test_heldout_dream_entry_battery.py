from experiments.incubation.silence_controller_v0.heldout_dream_entry_battery import (
    HELDOUT_DREAM_ENTRY_CASES,
    validate_dream_entry_case_integrity,
)


def test_dream_entry_battery_integrity_passes():
    validate_dream_entry_case_integrity(HELDOUT_DREAM_ENTRY_CASES)


def test_dream_entry_battery_has_expected_size():
    assert len(HELDOUT_DREAM_ENTRY_CASES) == 16


def test_dream_entry_battery_covers_all_decision_families():
    decisions = {case.expected_decision for case in HELDOUT_DREAM_ENTRY_CASES}
    assert decisions == {
        "PROMOTE_BINDINGS",
        "SUMMARY_ONLY",
        "ACKNOWLEDGE_ONLY",
        "DEFER_BUNDLE",
        "REVIEW_BUNDLE",
        "SUPPRESS_BUNDLE",
    }
