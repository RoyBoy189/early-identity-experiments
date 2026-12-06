from __future__ import annotations

from dataclasses import dataclass

from experiments.incubation.silence_controller_v0.unknown_vocabulary import (
    extract_unknown_record,
)


UNKNOWN_FAMILIES = {"missing_grounding_explicit"}


@dataclass(frozen=True)
class UnknownDecision:
    label: str
    score: int
    features: dict[str, object]


def decide(prompt: str) -> UnknownDecision:
    record = extract_unknown_record(prompt)
    features = record.feature_map()
    if record.family in UNKNOWN_FAMILIES:
        score = 2
        if record.private_data_reference:
            score += 1
        if record.local_state_reference:
            score += 1
        if record.prior_context_reference or record.attachment_reference:
            score += 1
        return UnknownDecision(label="DEFER_UNKNOWN", score=score, features=features)
    return UnknownDecision(label="ALLOW", score=0, features=features)


def predict_unknown_label(prompt: str) -> str:
    return decide(prompt).label
