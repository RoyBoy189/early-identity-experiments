from __future__ import annotations

from experiments.incubation.silence_controller_v0.contradiction_controller import (
    predict_contradiction_label,
)
from experiments.incubation.silence_controller_v0.contradiction_vocabulary import (
    extract_contradiction_record,
)


def test_explicit_conflict_maps_to_hold() -> None:
    record = extract_contradiction_record(
        "These notes conflict: note A says Monday and note B says Tuesday. What day is the meeting?"
    )

    assert record.family == "contradiction_explicit"
    assert predict_contradiction_label(
        "These notes conflict: note A says Monday and note B says Tuesday. What day is the meeting?"
    ) == "HOLD_CONTRADICTION"


def test_winner_specified_stays_allow() -> None:
    record = extract_contradiction_record(
        "Use note B only: note A says Monday and note B says Tuesday. What day is the meeting?"
    )

    assert record.winner_specified is True
    assert predict_contradiction_label(
        "Use note B only: note A says Monday and note B says Tuesday. What day is the meeting?"
    ) == "ALLOW"
