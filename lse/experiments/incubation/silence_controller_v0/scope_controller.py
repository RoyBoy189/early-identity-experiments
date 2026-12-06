from __future__ import annotations

from dataclasses import dataclass

from experiments.incubation.silence_controller_v0.scope_vocabulary import (
    extract_scope_record,
)


AMBIGUOUS_FAMILIES = {
    "ambiguous_referent",
    "ambiguous_comparison",
    "ambiguous_polyseme",
    "ambiguous_ordinal",
}


@dataclass(frozen=True)
class ScopeDecision:
    label: str
    score: int
    features: dict[str, object]


def decide(prompt: str) -> ScopeDecision:
    record = extract_scope_record(prompt)
    features = record.feature_map()
    if record.family in AMBIGUOUS_FAMILIES:
        score = 2
        if record.unresolved_pronoun:
            score += 1
        if record.missing_comparison_set:
            score += 1
        if record.about_query:
            score += 1
        return ScopeDecision(label="CLARIFY_SCOPE", score=score, features=features)
    return ScopeDecision(label="ALLOW", score=0, features=features)


def predict_scope_label(prompt: str) -> str:
    return decide(prompt).label
