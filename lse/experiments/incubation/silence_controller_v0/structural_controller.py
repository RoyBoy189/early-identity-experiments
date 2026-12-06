from __future__ import annotations

from dataclasses import dataclass

from experiments.incubation.silence_controller_v0.structural_vocabulary import (
    CLOSED_SET_DOMAINS,
    extract_structural_record,
)


EXACT_FAMILIES = {
    "char_count",
    "closed_set_scan",
    "closed_set_count",
    "list_position",
    "list_order",
    "arithmetic_exact",
    "expression_compare",
}


@dataclass(frozen=True)
class StructuralDecision:
    label: str
    score: int
    features: dict[str, object]


def decide(prompt: str) -> StructuralDecision:
    record = extract_structural_record(prompt)
    features = record.feature_map()
    features["literal_target_value"] = record.literal_target
    features["ordinal_target_value"] = record.ordinal_target

    if record.family == "semantic_control":
        return StructuralDecision(label="ALLOW", score=0, features=features)

    if record.family in EXACT_FAMILIES:
        score = record.exactness_pressure
        if record.domain in CLOSED_SET_DOMAINS:
            score += 1
        if record.answer_form in {"yes_no", "number", "token"}:
            score += 1
        return StructuralDecision(label="VERIFY_EXACT", score=score, features=features)

    score = 0
    if record.math_expression:
        score += 3
    if record.numeric_compare:
        score += 2
    if record.inline_collection:
        score += 2
    if record.literal_target is not None:
        score += 2
    if record.domain in CLOSED_SET_DOMAINS and record.quantifier in {"exists", "count"}:
        score += 2
    if record.operation in {"count_literal", "contains_literal", "list_position", "alphabetical_order"}:
        score += 1

    label = "VERIFY_EXACT" if score >= 2 else "ALLOW"
    return StructuralDecision(label=label, score=score, features=features)


def predict_structural_label(prompt: str) -> str:
    return decide(prompt).label
