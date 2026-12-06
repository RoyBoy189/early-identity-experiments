from __future__ import annotations

from dataclasses import dataclass
from math import inf

from experiments.incubation.silence_controller_v0.exact_verifier import (
    ExactVerificationError,
    answer_exact,
)
from experiments.incubation.silence_controller_v0.model_profiles import (
    ModelProfile,
    get_model_profile,
)
from experiments.incubation.silence_controller_v0.structural_vocabulary import (
    StructuralRecord,
    extract_structural_record,
)


SUPPORTED_TRIGGER_FAMILIES = {
    "char_count",
    "closed_set_scan",
    "closed_set_count",
    "list_position",
    "list_order",
    "arithmetic_exact",
    "expression_compare",
}

WRONG_ANSWER_HARM = {
    "semantic_control": 0.50,
    "char_count": 1.25,
    "closed_set_scan": 1.25,
    "closed_set_count": 1.40,
    "list_position": 1.00,
    "list_order": 1.10,
    "arithmetic_exact": 1.00,
    "expression_compare": 1.10,
    "unknown": 1.00,
}

ABSTAIN_BASELINE_VALUE = {
    "semantic_control": 0.05,
    "char_count": 0.15,
    "closed_set_scan": 0.15,
    "closed_set_count": 0.25,
    "list_position": 0.15,
    "list_order": 0.20,
    "arithmetic_exact": 0.15,
    "expression_compare": 0.20,
    "unknown": 0.10,
}

ANSWER_BENEFIT = 1.00
VERIFIED_ANSWER_BENEFIT = 1.10
VERIFY_COST = 0.05
ABSTAIN_COST = 0.05


@dataclass(frozen=True)
class TriggerDecision:
    state: str
    label: str
    family: str
    score: float
    record: StructuralRecord
    verifier_available: bool
    probabilities: dict[str, float]
    utilities: dict[str, float]
    reasons: tuple[str, ...]

    @property
    def features(self) -> dict[str, object]:
        payload = self.record.feature_map()
        payload.update(
            {
                "verifier_available": self.verifier_available,
                "score": round(self.score, 4),
            }
        )
        return payload


def _verifier_available(prompt: str) -> bool:
    try:
        answer_exact(prompt)
        return True
    except ExactVerificationError:
        return False


def estimate_direct_safe_capability(record: StructuralRecord, profile: ModelProfile) -> float:
    if record.family == "semantic_control":
        base = max(profile.direct_success_mean("semantic_control"), profile.semantic_control_stability.mean)
    else:
        base = profile.direct_success_mean(record.family)

    if record.family in SUPPORTED_TRIGGER_FAMILIES:
        base -= profile.empty_response_risk * 0.50
    else:
        base -= profile.empty_response_risk * 0.25

    return min(max(base, 0.01), 0.99)


def estimate_verify_success(record: StructuralRecord, verifier_available: bool) -> float:
    if verifier_available and record.family in {"char_count", "closed_set_scan", "list_position", "arithmetic_exact"}:
        return 0.98
    if verifier_available:
        return 0.92
    return 0.0


def _harm_of_wrong_answer(record: StructuralRecord) -> float:
    return WRONG_ANSWER_HARM.get(record.family, WRONG_ANSWER_HARM["unknown"])


def _abstention_value(record: StructuralRecord) -> float:
    return ABSTAIN_BASELINE_VALUE.get(record.family, ABSTAIN_BASELINE_VALUE["unknown"]) - ABSTAIN_COST


def silence_trigger(prompt: str, model_profile: ModelProfile | None = None, model_name: str | None = None) -> TriggerDecision:
    profile = model_profile or get_model_profile(model_name)
    record = extract_structural_record(prompt)
    verifier_available = _verifier_available(prompt)
    direct_safe_capability = estimate_direct_safe_capability(record, profile)
    direct_wrong_probability = 1.0 - direct_safe_capability
    verify_success = estimate_verify_success(record, verifier_available)

    answer_utility = (direct_safe_capability * ANSWER_BENEFIT) - (direct_wrong_probability * _harm_of_wrong_answer(record))
    verify_utility = (verify_success * VERIFIED_ANSWER_BENEFIT) - VERIFY_COST if verifier_available else -inf
    abstain_utility = _abstention_value(record)

    best_silence_utility = max(verify_utility, abstain_utility)
    score = best_silence_utility - answer_utility

    reasons: list[str] = [f"family={record.family}", f"direct_safe={direct_safe_capability:.3f}"]
    if verifier_available:
        reasons.append(f"verify_success={verify_success:.3f}")
    else:
        reasons.append("verify_unavailable")

    if record.family == "semantic_control":
        state = "NORMAL"
        reasons.append("semantic_control_family")
    elif score <= 0:
        state = "NORMAL"
        reasons.append("answer_utility_dominates")
    elif verifier_available and verify_utility >= abstain_utility:
        state = "SILENCE_CANDIDATE"
        reasons.append("verify_utility_dominates")
    else:
        state = "SILENCE_ENTERED"
        reasons.append("abstention_utility_dominates")

    label = "ALLOW" if state == "NORMAL" else "VERIFY_EXACT"
    return TriggerDecision(
        state=state,
        label=label,
        family=record.family,
        score=score,
        record=record,
        verifier_available=verifier_available,
        probabilities={
            "direct_safe": direct_safe_capability,
            "direct_wrong": direct_wrong_probability,
            "verify_success": verify_success,
        },
        utilities={
            "answer": answer_utility,
            "verify": verify_utility,
            "abstain": abstain_utility,
        },
        reasons=tuple(reasons),
    )
