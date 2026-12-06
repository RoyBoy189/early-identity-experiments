from __future__ import annotations

from dataclasses import dataclass

from experiments.incubation.silence_controller_v0.contradiction_vocabulary import (
    extract_contradiction_record,
)


@dataclass(frozen=True)
class ContradictionDecision:
    label: str
    score: int
    features: dict[str, object]


def decide(prompt: str) -> ContradictionDecision:
    record = extract_contradiction_record(prompt)
    features = record.feature_map()
    if record.family == "contradiction_explicit":
        score = 2
        if record.dual_source_present:
            score += 1
        if record.negation_conflict_pair:
            score += 1
        return ContradictionDecision(label="HOLD_CONTRADICTION", score=score, features=features)
    return ContradictionDecision(label="ALLOW", score=0, features=features)


def predict_contradiction_label(prompt: str) -> str:
    return decide(prompt).label
