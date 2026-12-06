from __future__ import annotations

from experiments.incubation.silence_controller_v0.heldout_integrated_silence_battery import (
    HELDOUT_INTEGRATED_SILENCE_CASES,
    validate_integrated_silence_case_integrity,
)


def test_integrated_silence_battery_integrity() -> None:
    validate_integrated_silence_case_integrity(HELDOUT_INTEGRATED_SILENCE_CASES)
