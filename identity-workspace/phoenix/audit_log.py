from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Callable

from .types import AXES, ObservedEvent


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class AuditEntry:
    event_id: str
    axis: str
    operation: str
    blocking: bool
    timestamp: str
    evidence_span: str
    telemetry: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "axis": self.axis,
            "operation": self.operation,
            "blocking": self.blocking,
            "timestamp": self.timestamp,
            "evidence_span": self.evidence_span,
            "telemetry": self.telemetry,
        }


class AuditLog:
    def __init__(self, *, now_fn: Callable[[], datetime] | None = None) -> None:
        self.now_fn = now_fn or _utc_now
        self.telemetry_entries: list[AuditEntry] = []
        self.blocking_entries: list[AuditEntry] = []

    def _now_iso(self) -> str:
        now = self.now_fn()
        if now.tzinfo is None:
            now = now.replace(tzinfo=UTC)
        return now.astimezone(UTC).isoformat()

    def record(
        self,
        *,
        observed_event: ObservedEvent,
        operation: str,
        route_reason: str,
        pose_delta: dict[str, float],
    ) -> AuditEntry:
        event_id = observed_event.event_id or f"audit:{len(self.telemetry_entries):04d}"
        axis = observed_event.axis or "experience"
        blocking = operation in {"needs_check", "defer"}
        entry = AuditEntry(
            event_id=event_id,
            axis=axis,
            operation=operation,
            blocking=blocking,
            timestamp=self._now_iso(),
            evidence_span=observed_event.evidence_span,
            telemetry={
                "route_reason": route_reason,
                "signal_bundle": observed_event.signal_bundle.to_dict(),
                "pose_delta": pose_delta,
            },
        )
        self.telemetry_entries.append(entry)
        if blocking:
            self.blocking_entries.append(entry)
        return entry

    def fingerprint_snapshot(self) -> dict[str, dict[str, float]]:
        output: dict[str, dict[str, float]] = {}
        for axis in AXES:
            entries = [entry for entry in self.telemetry_entries if entry.axis == axis]
            sample_count = len(entries)
            if sample_count == 0:
                output[axis] = {
                    "sample_count": 0.0,
                    "success_rate": 0.0,
                    "epistemic_uncertainty": 1.0,
                    "aleatoric_uncertainty": 0.0,
                    "confidence": 0.0,
                }
                continue
            successes = sum(1 for entry in entries if entry.operation in {"activate", "supersede", "retract"})
            success_rate = successes / sample_count
            epistemic_uncertainty = 1.0 / math.sqrt(sample_count)
            aleatoric_uncertainty = math.sqrt(success_rate * (1.0 - success_rate))
            clipped = min(0.99, max(0.01, success_rate))
            logit = math.log(clipped / (1.0 - clipped))
            confidence = 1.0 / (1.0 + math.exp(-logit))
            output[axis] = {
                "sample_count": float(sample_count),
                "success_rate": round(success_rate, 6),
                "epistemic_uncertainty": round(epistemic_uncertainty, 6),
                "aleatoric_uncertainty": round(aleatoric_uncertainty, 6),
                "confidence": round(confidence, 6),
            }
        return output

    def to_dict(self) -> dict[str, Any]:
        return {
            "blocking_entries": [entry.to_dict() for entry in self.blocking_entries],
            "telemetry_entries": [entry.to_dict() for entry in self.telemetry_entries],
            "fingerprint": self.fingerprint_snapshot(),
        }
