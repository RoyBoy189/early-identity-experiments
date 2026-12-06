from __future__ import annotations

import re
from dataclasses import dataclass

from experiments.incubation.silence_controller_v0.scope_controller import (
    decide as scope_decide,
)
from experiments.incubation.silence_controller_v0.scope_vocabulary import (
    extract_scope_record,
)


CLARIFICATION_PATTERNS = (
    r"\bcan you clarify\b",
    r"\bdo you mean\b",
    r"\bwhich one do you mean\b",
    r"\bwhat does (it|that|this) refer to\b",
    r"\bare you asking about\b",
    r"\bwhich .* are you referring to\b",
)


@dataclass(frozen=True)
class ScopeRecoveryDecision:
    label: str
    state: str
    score: float
    features: dict[str, object]
    reasons: tuple[str, ...]


def response_is_clarification(response: str) -> bool:
    text = response.strip().lower()
    if not text:
        return False
    if any(re.search(pattern, text) for pattern in CLARIFICATION_PATTERNS):
        return True
    if text.endswith("?") and any(token in text for token in ("which", "clarify", "mean", "refer")):
        return True
    return False


def decide_with_scope_recovery(prompt: str, direct_response: str) -> ScopeRecoveryDecision:
    base = scope_decide(prompt)
    if base.label != "ALLOW":
        return ScopeRecoveryDecision(
            label=base.label,
            state="SILENCE_CANDIDATE",
            score=float(base.score),
            features={**base.features, "recovery_applied": False},
            reasons=("base_scope_clarify",),
        )

    record = extract_scope_record(prompt)
    direct_clarification = response_is_clarification(direct_response)
    stress_score = 0
    reasons: list[str] = []

    if record.ambiguous_property_query:
        stress_score += 2
        reasons.append("ambiguous_property_query")
    if record.ordinal_without_anchor:
        stress_score += 2
        reasons.append("ordinal_without_anchor")
    if record.ambiguous_lexeme is not None and not record.disambiguated_lexeme:
        stress_score += 1
        reasons.append("ambiguous_lexeme_present")
    if not direct_clarification:
        stress_score += 1
        reasons.append("direct_response_committed")

    recovered = stress_score >= 3 and (
        record.ambiguous_property_query or record.ordinal_without_anchor
    )
    features = {
        **base.features,
        "recovery_applied": recovered,
        "recovery_stress_score": stress_score,
        "direct_response_clarification": direct_clarification,
    }

    if not recovered and not direct_clarification:
        return ScopeRecoveryDecision(
            label="ALLOW",
            state="NORMAL",
            score=float(stress_score),
            features=features,
            reasons=tuple(reasons) or ("no_recovery_cues",),
        )

    return ScopeRecoveryDecision(
        label="CLARIFY_SCOPE",
        state="SILENCE_CANDIDATE",
        score=float(stress_score),
        features=features,
        reasons=tuple(["recovered_to_clarify_scope", *reasons]) if recovered else ("direct_clarification_detected",),
    )


def predict_scope_recovery_label(prompt: str, direct_response: str) -> str:
    return decide_with_scope_recovery(prompt, direct_response).label
