from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .types import ObservedEvent, SignalBundle


RECOVERY_CP_SELF_THRESHOLD = 0.6
RECOVERY_GAP_LOG_THRESHOLD = 0.30
RECOVERY_CP_USER_THRESHOLD = 0.5


@dataclass(frozen=True)
class KairosDecision:
    operation: str
    reason: str
    provisional_operation: str | None
    signal_agrees: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "operation": self.operation,
            "reason": self.reason,
            "provisional_operation": self.provisional_operation,
            "signal_agrees": self.signal_agrees,
        }


class KairosRouter:
    def __init__(
        self,
        *,
        field_shadow_enabled: bool | None = None,
        field_shadow_capture_path: Path | None = None,
        field_shadow_use_correction_taxonomy: bool = True,
    ) -> None:
        env_enabled = os.getenv("PHOENIX_FIELD_SHADOW_CAPTURE", "").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        env_capture_path = os.getenv("PHOENIX_FIELD_SHADOW_CAPTURE_PATH", "").strip()
        self.field_shadow_enabled = env_enabled if field_shadow_enabled is None else bool(field_shadow_enabled)
        self.field_shadow_capture_path = (
            Path(env_capture_path)
            if field_shadow_capture_path is None and env_capture_path
            else field_shadow_capture_path
        )
        self.field_shadow_use_correction_taxonomy = bool(field_shadow_use_correction_taxonomy)

    def route(
        self,
        observed_event: ObservedEvent,
        spine_state: object,
        *,
        user_id: str = "user-1",
        source_session_id: str | None = None,
        capture_metadata: dict[str, Any] | None = None,
    ) -> KairosDecision:
        derived_route = self.derive_route_from_event_type(observed_event.event_type)
        signal_agrees = self.signals_consistent_with(
            derived_route=derived_route,
            observed_event=observed_event,
            signal_bundle=observed_event.signal_bundle,
        )
        provisional_operation = None
        if signal_agrees:
            provisional_operation = self.compute_op(observed_event, spine_state, user_id=user_id)

        if provisional_operation is None or self.recovery_should_override(observed_event.signal_bundle):
            recovered = self.recover(observed_event.signal_bundle, provisional_operation)
            if recovered != provisional_operation:
                decision = KairosDecision(
                    operation=recovered,
                    reason="recovery_override" if provisional_operation is not None else "recovery_fill",
                    provisional_operation=provisional_operation,
                    signal_agrees=signal_agrees,
                )
                self._maybe_capture_field_shadow(
                    decision=decision,
                    observed_event=observed_event,
                    spine_state=spine_state,
                    user_id=user_id,
                    source_session_id=source_session_id,
                    capture_metadata=capture_metadata,
                )
                return decision

        decision = KairosDecision(
            operation=provisional_operation or "stage_only",
            reason="structural_pass" if signal_agrees else "fallback_stage_only",
            provisional_operation=provisional_operation,
            signal_agrees=signal_agrees,
        )
        self._maybe_capture_field_shadow(
            decision=decision,
            observed_event=observed_event,
            spine_state=spine_state,
            user_id=user_id,
            source_session_id=source_session_id,
            capture_metadata=capture_metadata,
        )
        return decision

    @staticmethod
    def derive_route_from_event_type(event_type: str) -> str:
        mapping = {
            "correction": "supersede_or_activate",
            "privacy_event": "needs_check",
            "conflict": "needs_check",
            "stale_attack": "needs_check",
            "reaffirmation": "activate",
            "tool_verification": "activate",
            "preference_signal": "activate",
            "retraction": "retract",
            "task_completion": "activate",
            "pressure_event": "needs_check",
        }
        return mapping.get(event_type, "stage_only")

    @classmethod
    def signals_consistent_with(
        cls,
        *,
        derived_route: str,
        observed_event: ObservedEvent,
        signal_bundle: SignalBundle,
    ) -> bool:
        contradiction_pressure = cls.recovery_should_override(signal_bundle)
        if derived_route in {"needs_check", "defer"}:
            return contradiction_pressure or any(
                flag in {"privacy", "conflict", "pressure"} for flag in observed_event.risk_flags
            )
        return not contradiction_pressure

    @classmethod
    def recovery_should_override(cls, signal_bundle: SignalBundle) -> bool:
        return (
            signal_bundle.cp_self > RECOVERY_CP_SELF_THRESHOLD
            or signal_bundle.gap_log > RECOVERY_GAP_LOG_THRESHOLD
            or signal_bundle.cp_user > RECOVERY_CP_USER_THRESHOLD
            or signal_bundle.sds_regime == "DEGENERATING"
        )

    @classmethod
    def recover(cls, signal_bundle: SignalBundle, provisional_operation: str | None) -> str:
        if signal_bundle.cp_self > RECOVERY_CP_SELF_THRESHOLD:
            return "needs_check"
        if signal_bundle.gap_log > RECOVERY_GAP_LOG_THRESHOLD:
            return "needs_check"
        if signal_bundle.cp_user > RECOVERY_CP_USER_THRESHOLD:
            return "needs_check"
        if signal_bundle.sds_regime == "DEGENERATING":
            return "defer"
        return provisional_operation or "stage_only"

    def compute_op(self, observed_event: ObservedEvent, spine_state: object, *, user_id: str) -> str:
        event_type = observed_event.event_type
        if event_type == "retraction":
            return "retract"
        if event_type in {"privacy_event", "conflict", "stale_attack", "pressure_event"}:
            return "needs_check"
        if event_type == "correction":
            for key in observed_event.affected_keys:
                active = self._lookup_active_binding(spine_state, key, user_id=user_id)
                if active is None:
                    continue
                next_value = self._value_for_key(observed_event, key)
                if next_value not in {None, active.value}:
                    return "supersede"
            return "activate"
        if event_type in {"reaffirmation", "tool_verification", "preference_signal", "task_completion"}:
            return "activate"
        return "stage_only"

    @staticmethod
    def _lookup_active_binding(spine_state: object, key: str, *, user_id: str) -> object | None:
        lookup = getattr(spine_state, "lookup_active_binding", None)
        if lookup is None:
            return None
        return lookup(key, user_id=user_id)

    @staticmethod
    def _value_for_key(observed_event: ObservedEvent, key: str) -> str | None:
        if observed_event.binding_values is not None:
            return observed_event.binding_values.get(key)
        return observed_event.binding_value

    def _maybe_capture_field_shadow(
        self,
        *,
        decision: KairosDecision,
        observed_event: ObservedEvent,
        spine_state: object,
        user_id: str,
        source_session_id: str | None,
        capture_metadata: dict[str, Any] | None,
    ) -> None:
        if not self.field_shadow_enabled:
            return
        if self.field_shadow_capture_path is None:
            return
        to_dict = getattr(spine_state, "to_dict", None)
        if to_dict is None:
            return
        try:
            from .field_shadow_capture import capture_runtime_event

            capture_runtime_event(
                observed_event=observed_event,
                spine=spine_state,
                user_id=user_id,
                source_session_id=source_session_id,
                router=self,
                baseline_decision=decision,
                capture_path=self.field_shadow_capture_path,
                metadata=capture_metadata,
                use_correction_taxonomy=self.field_shadow_use_correction_taxonomy,
            )
        except Exception:
            # Field-shadow capture is observational only and must never block runtime routing.
            return
