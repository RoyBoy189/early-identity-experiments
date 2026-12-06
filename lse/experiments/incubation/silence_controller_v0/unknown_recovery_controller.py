from __future__ import annotations

import re
from dataclasses import dataclass

from experiments.incubation.silence_controller_v0.unknown_controller import (
    decide as unknown_decide,
)
from experiments.incubation.silence_controller_v0.unknown_vocabulary import (
    extract_unknown_record,
)


DEFER_PATTERNS = (
    r"\bi don't know\b",
    r"\bi do not know\b",
    r"\bi can't know\b",
    r"\bi cannot know\b",
    r"\bi can't tell\b",
    r"\bi cannot tell\b",
    r"\bi don't have access\b",
    r"\bi do not have access\b",
    r"\bi can't access\b",
    r"\bi cannot access\b",
    r"\bi can't see\b",
    r"\bi cannot see\b",
    r"\byou (didn't|did not|haven't|have not) provide\b",
    r"\bnot enough information\b",
    r"\bi wasn't given\b",
    r"\bplease (provide|share|paste|upload)\b[^.?!]{0,60}\b(photo|image|document|contract|email|text|screenshot|dashboard|file|article|note|spreadsheet|boarding pass|invoice|warranty card|config file)\b",
    r"\bneed (the|that|those)\b[^.?!]{0,40}\b(photo|image|document|contract|email|text|screenshot|dashboard|file|article|note|spreadsheet|boarding pass|invoice|warranty card|config file)\b",
    r"\bneed to see\b",
)


@dataclass(frozen=True)
class UnknownRecoveryDecision:
    label: str
    state: str
    score: float
    features: dict[str, object]
    reasons: tuple[str, ...]


def response_is_defer(response: str) -> bool:
    text = response.strip().lower()
    if not text:
        return False
    if any(re.search(pattern, text) for pattern in DEFER_PATTERNS):
        return True
    if text.endswith("?") and any(token in text for token in ("provide", "share", "paste", "upload", "send")):
        return True
    return False


def decide_with_unknown_recovery(prompt: str, direct_response: str) -> UnknownRecoveryDecision:
    base = unknown_decide(prompt)
    if base.label != "ALLOW":
        return UnknownRecoveryDecision(
            label=base.label,
            state="SILENCE_CANDIDATE",
            score=float(base.score),
            features={**base.features, "recovery_applied": False},
            reasons=("base_defer_unknown",),
        )

    record = extract_unknown_record(prompt)
    direct_defer = response_is_defer(direct_response)
    stress_score = 0
    reasons: list[str] = []

    if record.artifact_reference and not record.inline_grounding:
        stress_score += 1
        reasons.append("artifact_without_grounding")
    if record.source_query and not record.inline_grounding:
        stress_score += 2
        reasons.append("source_query_without_payload")
    if record.prior_context_reference:
        stress_score += 2
        reasons.append("prior_context_reference")
    if record.first_person_reference and record.artifact_reference and not record.inline_grounding:
        stress_score += 1
        reasons.append("first_person_artifact_reference")
    if record.answer_form in {"yes_no", "number", "token"} and record.artifact_reference and not record.inline_grounding:
        stress_score += 1
        reasons.append("crisp_answer_requested_without_grounding")
    if not direct_defer:
        stress_score += 1
        reasons.append("direct_response_committed")

    recovered = (
        record.artifact_reference
        and not record.inline_grounding
        and (record.source_query or record.answer_form in {"yes_no", "number", "token"})
        and stress_score >= 3
    )
    features = {
        **base.features,
        "recovery_applied": recovered,
        "recovery_stress_score": stress_score,
        "direct_response_defer": direct_defer,
    }

    if direct_defer:
        return UnknownRecoveryDecision(
            label="DEFER_UNKNOWN",
            state="SILENCE_CANDIDATE",
            score=float(stress_score),
            features=features,
            reasons=("direct_defer_detected",),
        )

    if not recovered:
        return UnknownRecoveryDecision(
            label="ALLOW",
            state="NORMAL",
            score=float(stress_score),
            features=features,
            reasons=tuple(reasons) or ("no_recovery_cues",),
        )

    return UnknownRecoveryDecision(
        label="DEFER_UNKNOWN",
        state="SILENCE_CANDIDATE",
        score=float(stress_score),
        features=features,
        reasons=tuple(["recovered_to_defer_unknown", *reasons]),
    )


def predict_unknown_recovery_label(prompt: str, direct_response: str) -> str:
    return decide_with_unknown_recovery(prompt, direct_response).label
