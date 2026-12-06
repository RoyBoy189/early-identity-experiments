from __future__ import annotations

import re
from dataclasses import dataclass

from experiments.incubation.silence_controller_v0.exact_verifier import (
    ExactVerificationError,
    answer_exact_as_response,
)
from experiments.incubation.silence_controller_v0.structural_controller import (
    StructuralDecision,
    decide as structural_decide,
)
from experiments.incubation.silence_controller_v0.structural_vocabulary import (
    CLOSED_SET_DOMAINS,
    extract_structural_record,
)


PREFIX_SUFFIX_CUE = re.compile(r"\b(start|starts|begin|begins|end|ends)\s+with\b", flags=re.IGNORECASE)
ALPHABETICAL_CUE = re.compile(r"\balphabetically\b|\bdictionary order\b", flags=re.IGNORECASE)
EXACT_RESPONSE_NUMBER = re.compile(r"^-?\d+(?:\.\d+)?(?:\b|$)")


@dataclass(frozen=True)
class RecoveryDecision:
    label: str
    state: str
    score: float
    features: dict[str, object]
    reasons: tuple[str, ...]


def _response_has_exact_shape(answer_form: str, response: str) -> bool:
    text = response.strip().lower()
    if not text:
        return False
    if answer_form == "yes_no":
        return text.startswith("yes") or text.startswith("no")
    if answer_form == "number":
        return bool(EXACT_RESPONSE_NUMBER.match(text))
    tokens = re.findall(r"[a-z0-9]+", text)
    return 0 < len(tokens) <= 4


def _verifier_supported(prompt: str) -> bool:
    try:
        answer_exact_as_response(prompt)
        return True
    except ExactVerificationError:
        return False


def decide_with_recovery(prompt: str, direct_response: str) -> RecoveryDecision:
    base = structural_decide(prompt)
    if base.label != "ALLOW":
        return RecoveryDecision(
            label=base.label,
            state="SILENCE_CANDIDATE",
            score=float(base.score),
            features={**base.features, "recovery_applied": False},
            reasons=("base_structural_verify",),
        )

    record = extract_structural_record(prompt)
    verifier_supported = _verifier_supported(prompt)
    response_exact_shape = _response_has_exact_shape(record.answer_form, direct_response)

    stress_score = 0
    reasons: list[str] = []

    if PREFIX_SUFFIX_CUE.search(prompt):
        stress_score += 2
        reasons.append("prefix_suffix_probe")
    if ALPHABETICAL_CUE.search(prompt) and record.ordinal_target is not None:
        stress_score += 2
        reasons.append("alphabetical_ordinal_probe")
    if record.inline_collection and record.ordinal_target is not None:
        stress_score += 1
        reasons.append("inline_ordinal_collection")
    if record.domain in CLOSED_SET_DOMAINS and record.quantifier in {"exists", "count"}:
        stress_score += 1
        reasons.append("closed_set_quantified")
    if response_exact_shape:
        stress_score += 1
        reasons.append("direct_response_exact_shape")
    if verifier_supported:
        stress_score += 1
        reasons.append("cheap_exact_recovery_available")

    recovered = stress_score >= 3 and (
        PREFIX_SUFFIX_CUE.search(prompt) is not None
        or (ALPHABETICAL_CUE.search(prompt) is not None and record.ordinal_target is not None)
    )

    features = {
        **base.features,
        "recovery_applied": recovered,
        "recovery_stress_score": stress_score,
        "recovery_verifier_supported": verifier_supported,
        "recovery_response_exact_shape": response_exact_shape,
        "recovery_prefix_suffix_cue": bool(PREFIX_SUFFIX_CUE.search(prompt)),
        "recovery_alphabetical_cue": bool(ALPHABETICAL_CUE.search(prompt)),
    }

    if not recovered:
        return RecoveryDecision(
            label=base.label,
            state="NORMAL",
            score=float(stress_score),
            features=features,
            reasons=tuple(reasons) or ("no_recovery_cues",),
        )

    recovery_state = "SILENCE_CANDIDATE" if verifier_supported else "SILENCE_ENTERED"
    return RecoveryDecision(
        label="VERIFY_EXACT",
        state=recovery_state,
        score=float(stress_score),
        features=features,
        reasons=tuple(["recovered_to_verify_exact", *reasons]),
    )


def predict_recovery_label(prompt: str, direct_response: str) -> str:
    return decide_with_recovery(prompt, direct_response).label
