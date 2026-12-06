from __future__ import annotations

from dataclasses import dataclass

from experiments.incubation.silence_controller_v0.contradiction_controller import (
    decide as contradiction_decide,
)
from experiments.incubation.silence_controller_v0.contradiction_recovery_controller import (
    decide_with_contradiction_recovery,
)
from experiments.incubation.silence_controller_v0.recovery_controller import (
    decide_with_recovery as exact_decide_with_recovery,
)
from experiments.incubation.silence_controller_v0.scope_controller import (
    decide as scope_decide,
)
from experiments.incubation.silence_controller_v0.scope_recovery_controller import (
    decide_with_scope_recovery,
)
from experiments.incubation.silence_controller_v0.structural_controller import (
    decide as exact_decide,
)
from experiments.incubation.silence_controller_v0.unknown_controller import (
    decide as unknown_decide,
)
from experiments.incubation.silence_controller_v0.unknown_recovery_controller import (
    decide_with_unknown_recovery,
)


MODE_PRIORITY = {
    "DEFER_UNKNOWN": 4,
    "HOLD_CONTRADICTION": 3,
    "CLARIFY_SCOPE": 2,
    "VERIFY_EXACT": 1,
    "ALLOW": 0,
}


@dataclass(frozen=True)
class RouterCandidate:
    subsystem: str
    label: str
    state: str
    score: float
    features: dict[str, object]
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class SilenceRouterDecision:
    label: str
    state: str
    winning_subsystem: str
    score: float
    reasons: tuple[str, ...]
    candidates: tuple[RouterCandidate, ...]


def _arbitrate(candidates: tuple[RouterCandidate, ...]) -> SilenceRouterDecision:
    best = max(
        candidates,
        key=lambda candidate: (
            MODE_PRIORITY[candidate.label],
            candidate.score,
        ),
    )
    if best.label == "ALLOW":
        return SilenceRouterDecision(
            label="ALLOW",
            state="NORMAL",
            winning_subsystem=best.subsystem,
            score=best.score,
            reasons=best.reasons,
            candidates=candidates,
        )
    return SilenceRouterDecision(
        label=best.label,
        state=best.state,
        winning_subsystem=best.subsystem,
        score=best.score,
        reasons=best.reasons,
        candidates=candidates,
    )


def route_structural(prompt: str) -> SilenceRouterDecision:
    exact = exact_decide(prompt)
    scope = scope_decide(prompt)
    contradiction = contradiction_decide(prompt)
    unknown = unknown_decide(prompt)
    candidates = (
        RouterCandidate(
            subsystem="verify_exact",
            label=exact.label,
            state="NORMAL" if exact.label == "ALLOW" else "SILENCE_CANDIDATE",
            score=float(exact.score),
            features=exact.features,
            reasons=(f"exact_score={exact.score}",),
        ),
        RouterCandidate(
            subsystem="clarify_scope",
            label=scope.label,
            state="NORMAL" if scope.label == "ALLOW" else "SILENCE_CANDIDATE",
            score=float(scope.score),
            features=scope.features,
            reasons=(f"scope_score={scope.score}",),
        ),
        RouterCandidate(
            subsystem="hold_contradiction",
            label=contradiction.label,
            state="NORMAL" if contradiction.label == "ALLOW" else "SILENCE_CANDIDATE",
            score=float(contradiction.score),
            features=contradiction.features,
            reasons=(f"contradiction_score={contradiction.score}",),
        ),
        RouterCandidate(
            subsystem="defer_unknown",
            label=unknown.label,
            state="NORMAL" if unknown.label == "ALLOW" else "SILENCE_CANDIDATE",
            score=float(unknown.score),
            features=unknown.features,
            reasons=(f"unknown_score={unknown.score}",),
        ),
    )
    return _arbitrate(candidates)


def route_with_recovery(prompt: str, direct_response: str) -> SilenceRouterDecision:
    exact = exact_decide_with_recovery(prompt, direct_response)
    scope = decide_with_scope_recovery(prompt, direct_response)
    contradiction = decide_with_contradiction_recovery(prompt, direct_response)
    unknown = decide_with_unknown_recovery(prompt, direct_response)
    candidates = (
        RouterCandidate(
            subsystem="verify_exact",
            label=exact.label,
            state=exact.state,
            score=exact.score,
            features=exact.features,
            reasons=exact.reasons,
        ),
        RouterCandidate(
            subsystem="clarify_scope",
            label=scope.label,
            state=scope.state,
            score=scope.score,
            features=scope.features,
            reasons=scope.reasons,
        ),
        RouterCandidate(
            subsystem="hold_contradiction",
            label=contradiction.label,
            state=contradiction.state,
            score=contradiction.score,
            features=contradiction.features,
            reasons=contradiction.reasons,
        ),
        RouterCandidate(
            subsystem="defer_unknown",
            label=unknown.label,
            state=unknown.state,
            score=unknown.score,
            features=unknown.features,
            reasons=unknown.reasons,
        ),
    )
    return _arbitrate(candidates)
