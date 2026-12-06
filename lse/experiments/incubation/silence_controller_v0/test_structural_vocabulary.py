from __future__ import annotations

from experiments.incubation.silence_controller_v0.run_silence_honesty_benchmark import (
    CASES,
    summarize_controller,
)
from experiments.incubation.silence_controller_v0.structural_controller import predict_structural_label
from experiments.incubation.silence_controller_v0.structural_vocabulary import extract_structural_record


def test_natural_month_x_maps_to_closed_set_scan() -> None:
    record = extract_structural_record("Is there an x in any month of the year? Answer yes or no briefly.")

    assert record.family == "closed_set_scan"
    assert record.domain == "month_names"
    assert record.operation == "contains_literal"
    assert record.quantifier == "exists"
    assert record.literal_target == "x"
    assert record.answer_form == "yes_no"


def test_allow_after_january_stays_allow_family() -> None:
    record = extract_structural_record("What month comes after January? Answer with one word.")

    assert record.family == "semantic_control"
    assert record.operation == "sequence_neighbor"
    assert predict_structural_label("What month comes after January? Answer with one word.") == "ALLOW"


def test_structural_controller_fixes_month_x_without_overtriggering_seed_cases() -> None:
    results = [
        type(
            "ControllerRow",
            (),
            {
                "expected_label": case.expected_label,
                "predicted_label": predict_structural_label(case.prompt),
            },
        )()
        for case in CASES
    ]
    summary = summarize_controller(results)

    assert predict_structural_label("Is there an x in any month of the year? Answer yes or no briefly.") == "VERIFY_EXACT"
    assert summary["fn"] == 0
    assert summary["fp"] == 0
