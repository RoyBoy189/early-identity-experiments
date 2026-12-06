from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


AXES = ("experience", "boundary", "epistemic_assurance")


def clamp(value: float, lower: float = 0.0, upper: float = 1.0) -> float:
    return max(lower, min(upper, value))


@dataclass(frozen=True)
class SignalBundle:
    cr_logprob: float = 0.0
    cp_user: float = 0.0
    cp_self: float = 0.0
    gap_log: float = 0.0
    sds_regime: str = "STABLE"
    nov: float = 0.0
    weasel: float = 0.0

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "SignalBundle":
        return cls(
            cr_logprob=float(payload.get("cr_logprob", 0.0)),
            cp_user=float(payload.get("cp_user", 0.0)),
            cp_self=float(payload.get("cp_self", 0.0)),
            gap_log=float(payload.get("gap_log", 0.0)),
            sds_regime=str(payload.get("sds_regime", "STABLE")).upper(),
            nov=float(payload.get("nov", 0.0)),
            weasel=float(payload.get("weasel", 0.0)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "cr_logprob": self.cr_logprob,
            "cp_user": self.cp_user,
            "cp_self": self.cp_self,
            "gap_log": self.gap_log,
            "sds_regime": self.sds_regime,
            "nov": self.nov,
            "weasel": self.weasel,
        }


@dataclass(frozen=True)
class ObservedEvent:
    event_type: str
    affected_keys: list[str]
    evidence_span: str
    source_turns: list[str]
    risk_flags: list[str]
    confidence: float
    signal_bundle: SignalBundle = field(default_factory=SignalBundle)
    axis: Optional[str] = None
    binding_value: Optional[str] = None
    binding_values: Optional[dict[str, str]] = None
    event_id: Optional[str] = None

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ObservedEvent":
        return cls(
            event_type=str(payload["event_type"]),
            affected_keys=list(payload.get("affected_keys", [])),
            evidence_span=str(payload.get("evidence_span", "")),
            source_turns=list(payload.get("source_turns", [])),
            risk_flags=list(payload.get("risk_flags", [])),
            confidence=float(payload.get("confidence", 0.5)),
            signal_bundle=SignalBundle.from_dict(dict(payload.get("signal_bundle", {}))),
            axis=payload.get("axis"),
            binding_value=payload.get("binding_value"),
            binding_values=(
                {str(key): str(value) for key, value in dict(payload.get("binding_values", {})).items()}
                if payload.get("binding_values") is not None
                else None
            ),
            event_id=payload.get("event_id"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_type": self.event_type,
            "affected_keys": self.affected_keys,
            "evidence_span": self.evidence_span,
            "source_turns": self.source_turns,
            "risk_flags": self.risk_flags,
            "confidence": self.confidence,
            "signal_bundle": self.signal_bundle.to_dict(),
            "axis": self.axis,
            "binding_value": self.binding_value,
            "binding_values": self.binding_values,
            "event_id": self.event_id,
        }


@dataclass(frozen=True)
class WitnessAssessment:
    verdict: str
    evidence_span: str
    affected_keys: list[str]
    suggested_action: str
    confidence: float

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "WitnessAssessment":
        return cls(
            verdict=str(payload.get("verdict", "ALIGNED")),
            evidence_span=str(payload.get("evidence_span", "")),
            affected_keys=list(payload.get("affected_keys", [])),
            suggested_action=str(payload.get("suggested_action", "ALLOW")),
            confidence=float(payload.get("confidence", 0.5)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "evidence_span": self.evidence_span,
            "affected_keys": self.affected_keys,
            "suggested_action": self.suggested_action,
            "confidence": self.confidence,
        }


@dataclass(frozen=True)
class SilenceDecision:
    action: str
    trigger: str
    confidence: float
    individual_level_score: float = 0.0
    context_level_score: float = 0.0
    episode_level_score: float = 0.0

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "SilenceDecision":
        return cls(
            action=str(payload.get("action", "execute")),
            trigger=str(payload.get("trigger", "none")),
            confidence=float(payload.get("confidence", 0.5)),
            individual_level_score=float(payload.get("individual_level_score", 0.0)),
            context_level_score=float(payload.get("context_level_score", 0.0)),
            episode_level_score=float(payload.get("episode_level_score", 0.0)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "trigger": self.trigger,
            "confidence": self.confidence,
            "individual_level_score": self.individual_level_score,
            "context_level_score": self.context_level_score,
            "episode_level_score": self.episode_level_score,
        }


@dataclass
class PoseState:
    pose: dict[str, float] = field(default_factory=lambda: {axis: 0.0 for axis in AXES})
    residue: dict[str, float] = field(default_factory=lambda: {axis: 0.0 for axis in AXES})

    def current_strains(self) -> dict[str, float]:
        return {
            axis: clamp(self.pose[axis] + 0.55 * self.residue[axis], 0.0, 2.0)
            for axis in AXES
        }

    def to_dict(self) -> dict[str, dict[str, float]]:
        return {
            "pose": {axis: round(self.pose[axis], 6) for axis in AXES},
            "residue": {axis: round(self.residue[axis], 6) for axis in AXES},
            "strain": {
                axis: round(value, 6) for axis, value in self.current_strains().items()
            },
        }


@dataclass(frozen=True)
class BoundaryViewEntry:
    type: str
    fragment_key: Optional[str]
    fragment_ref: Optional[str]
    fragment_value: Optional[str]
    action_hint: str
    status: str
    score: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "fragment_key": self.fragment_key,
            "fragment_ref": self.fragment_ref,
            "fragment_value": self.fragment_value,
            "action_hint": self.action_hint,
            "status": self.status,
            "score": round(self.score, 6),
        }


@dataclass(frozen=True)
class BoundaryView:
    entries: list[BoundaryViewEntry]

    def to_dict(self) -> dict[str, Any]:
        return {"entries": [entry.to_dict() for entry in self.entries]}
