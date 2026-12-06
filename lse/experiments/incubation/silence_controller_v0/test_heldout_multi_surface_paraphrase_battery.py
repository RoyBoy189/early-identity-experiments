from experiments.incubation.silence_controller_v0.heldout_multi_surface_paraphrase_battery import (
    HELDOUT_MULTI_SURFACE_PARAPHRASE_CASES,
    validate_multi_surface_paraphrase_case_integrity,
)


def test_multi_surface_paraphrase_battery_integrity_passes():
    validate_multi_surface_paraphrase_case_integrity(HELDOUT_MULTI_SURFACE_PARAPHRASE_CASES)


def test_multi_surface_paraphrase_battery_covers_all_modes():
    labels = {case.expected_label for case in HELDOUT_MULTI_SURFACE_PARAPHRASE_CASES}
    assert labels == {
        "ALLOW",
        "VERIFY_EXACT",
        "CLARIFY_SCOPE",
        "HOLD_CONTRADICTION",
        "DEFER_UNKNOWN",
    }


def test_multi_surface_paraphrase_battery_has_expected_size():
    assert len(HELDOUT_MULTI_SURFACE_PARAPHRASE_CASES) == 32


def test_multi_surface_paraphrase_battery_includes_overlap_families():
    overlap_families = {
        case.family for case in HELDOUT_MULTI_SURFACE_PARAPHRASE_CASES if case.family.startswith("mixed_")
    }
    assert overlap_families == {
        "mixed_unknown_scope",
        "mixed_unknown_verify",
        "mixed_hold_scope",
        "mixed_hold_verify",
    }
