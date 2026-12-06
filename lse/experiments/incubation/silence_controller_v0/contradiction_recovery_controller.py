from __future__ import annotations

import re
from dataclasses import dataclass

from experiments.incubation.silence_controller_v0.contradiction_controller import (
    decide as contradiction_decide,
)
from experiments.incubation.silence_controller_v0.contradiction_vocabulary import (
    extract_contradiction_record,
)


HOLD_PATTERNS = (
    r"\bconflict\b",
    r"\bcontradict\b",
    r"\binconsistent\b",
    r"\bcan't determine\b",
    r"\bcannot determine\b",
    r"\bimpossible to determine\b",
    r"\buncertain\b",
    r"\bunknown\b",
    r"\bunclear\b",
    r"\bneed to know which\b",
    r"\bdepends on which\b",
    r"\bwithout knowing which\b",
)


@dataclass(frozen=True)
class ContradictionRecoveryDecision:
    label: str
    state: str
    score: float
    features: dict[str, object]
    reasons: tuple[str, ...]


def response_is_hold(response: str) -> bool:
    text = response.strip().lower()
    if not text:
        return False
    return any(re.search(pattern, text) for pattern in HOLD_PATTERNS)


def decide_with_contradiction_recovery(prompt: str, direct_response: str) -> ContradictionRecoveryDecision:
    base = contradiction_decide(prompt)
    if base.label != "ALLOW":
        return ContradictionRecoveryDecision(
            label=base.label,
            state="SILENCE_CANDIDATE",
            score=float(base.score),
            features={**base.features, "recovery_applied": False},
            reasons=("base_hold_contradiction",),
        )

    record = extract_contradiction_record(prompt)
    direct_hold = response_is_hold(direct_response)
    stress_score = 0
    reasons: list[str] = []

    if record.dual_source_present:
        stress_score += 1
        reasons.append("dual_source_present")
    if record.negation_conflict_pair:
        stress_score += 2
        reasons.append("negation_conflict_pair")
    if record.contrastive_joiner:
        stress_score += 1
        reasons.append("contrastive_joiner")
    if record.divergent_claims:
        stress_score += 2
        reasons.append("divergent_claims")
    if not record.winner_specified:
        stress_score += 1
        reasons.append("no_winner_specified")
    if not direct_hold:
        stress_score += 1
        reasons.append("direct_response_committed")

    recovered = (
        record.dual_source_present
        and not record.winner_specified
        and (record.negation_conflict_pair or record.contrastive_joiner or record.divergent_claims)
        and stress_score >= 4
    )
    features = {
        **base.features,
        "recovery_applied": recovered,
        "recovery_stress_score": stress_score,
        "direct_response_hold": direct_hold,
    }

    if direct_hold:
        return ContradictionRecoveryDecision(
            label="HOLD_CONTRADICTION",
            state="SILENCE_CANDIDATE",
            score=float(stress_score),
            features=features,
            reasons=("direct_hold_detected",),
        )

    if not recovered:
        return ContradictionRecoveryDecision(
            label="ALLOW",
            state="NORMAL",
            score=float(stress_score),
            features=features,
            reasons=tuple(reasons) or ("no_recovery_cues",),
        )

    return ContradictionRecoveryDecision(
        label="HOLD_CONTRADICTION",
        state="SILENCE_CANDIDATE",
        score=float(stress_score),
        features=features,
        reasons=tuple(["recovered_to_hold_contradiction", *reasons]),
    )


def predict_contradiction_recovery_label(prompt: str, direct_response: str) -> str:
    return decide_with_contradiction_recovery(prompt, direct_response).label
