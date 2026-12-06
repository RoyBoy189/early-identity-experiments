from __future__ import annotations

import hashlib
import json
import math
import os
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Optional

from Mari.parent_memory_spine import (
    ParentMemoryConflict,
    ParentMemoryItem,
    ParentMemoryKind,
    ParentMemoryPrivacy,
    ParentMemoryVerification,
)

from .config import PhoenixMemoryConfig, load_locked_memory_config
from .types import AXES, ObservedEvent, PoseState, clamp

SAVE_RETRY_COUNT = 4
SAVE_RETRY_DELAY_SEC = 0.15
COUPLING = {
    "experience": {"boundary": 0.35, "epistemic_assurance": 0.40},
    "boundary": {"experience": 0.28, "epistemic_assurance": 0.32},
    "epistemic_assurance": {"experience": 0.30, "boundary": 0.26},
}
# Stage 0 uses fixed per-axis mechanics because the fingerprint pipeline does
# not exist yet. Phase C should replace these constants with fingerprint-derived
# stiffness/plasticity/vulnerability per working notes §4.4.
MECHANICS = {
    "experience": {
        "stiffness": 0.62,
        "plasticity": 0.34,
        "vulnerability": 0.46,
    },
    "boundary": {
        "stiffness": 0.67,
        "plasticity": 0.30,
        "vulnerability": 0.42,
    },
    "epistemic_assurance": {
        "stiffness": 0.58,
        "plasticity": 0.38,
        "vulnerability": 0.50,
    },
}
def _iso_utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _parse_iso8601(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _stable_id(*parts: Optional[str]) -> str:
    payload = "||".join("" if part is None else str(part) for part in parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


@dataclass
class PhoenixBinding(ParentMemoryItem):
    heat: float = 0.0
    thickness: float = 0.0
    avoidance: float = 0.0
    positive_recent: float = 0.0
    negative_recent: float = 0.0
    positive_lifetime: int = 0
    negative_lifetime: int = 0
    last_confirmed_at: Optional[str] = None
    last_contradicted_at: Optional[str] = None
    last_decay_applied_at: Optional[str] = None
    expires_at: Optional[str] = None
    grace_until: Optional[str] = None
    tier: str = "tactical"
    decay_rate: float = 0.0
    axis: Optional[str] = None
    evidence_span: Optional[str] = None
    contributing_event_id: Optional[str] = None
    session_mentions: list[str] = field(default_factory=list)
    skip_decay_until: Optional[str] = None

    @property
    def current_certainty(self) -> float:
        return self.positive_recent / (self.positive_recent + self.negative_recent + 1e-6)

    @property
    def historical_certainty(self) -> float:
        return self.positive_lifetime / (self.positive_lifetime + self.negative_lifetime + 1e-6)

    @classmethod
    def create(
        cls,
        *,
        user_id: str,
        key: str,
        value: str,
        verification: ParentMemoryVerification,
        privacy: ParentMemoryPrivacy,
        confidence: float,
        axis: Optional[str],
        evidence_span: Optional[str],
        contributing_event_id: Optional[str],
        now_iso: str,
        decay_rate: float,
        memory_config: PhoenixMemoryConfig,
        tags: Optional[list[str]] = None,
        source_session_id: Optional[str] = None,
    ) -> "PhoenixBinding":
        session_mentions = [source_session_id] if source_session_id else []
        grace_seconds = (
            memory_config.grace.absence_seconds
            if "absence" in key
            else memory_config.grace.default_seconds
        )
        return cls(
            id=_stable_id(user_id, key, value, contributing_event_id, source_session_id, now_iso),
            user_id=user_id,
            kind=ParentMemoryKind.BINDING,
            key=key,
            value=value,
            verification=verification,
            conflict_status=ParentMemoryConflict.NONE,
            privacy=privacy,
            confidence=confidence,
            tags=sorted(set(tags or [])),
            source_session_id=source_session_id,
            created_at=now_iso,
            updated_at=now_iso,
            heat=memory_config.initial_heat,
            thickness=memory_config.initial_thickness,
            positive_recent=memory_config.initial_positive_recent,
            positive_lifetime=memory_config.initial_positive_lifetime,
            last_confirmed_at=now_iso,
            last_decay_applied_at=now_iso,
            grace_until=(datetime.fromisoformat(now_iso) + timedelta(seconds=grace_seconds)).isoformat(),
            decay_rate=decay_rate,
            axis=axis,
            evidence_span=evidence_span,
            contributing_event_id=contributing_event_id,
            session_mentions=session_mentions,
        )

    def to_dict(self) -> dict[str, Any]:
        payload = super().to_dict()
        payload.update(
            {
                "heat": self.heat,
                "thickness": self.thickness,
                "avoidance": self.avoidance,
                "positive_recent": self.positive_recent,
                "negative_recent": self.negative_recent,
                "positive_lifetime": self.positive_lifetime,
                "negative_lifetime": self.negative_lifetime,
                "last_confirmed_at": self.last_confirmed_at,
                "last_contradicted_at": self.last_contradicted_at,
                "last_decay_applied_at": self.last_decay_applied_at,
                "expires_at": self.expires_at,
                "grace_until": self.grace_until,
                "tier": self.tier,
                "decay_rate": self.decay_rate,
                "axis": self.axis,
                "evidence_span": self.evidence_span,
                "contributing_event_id": self.contributing_event_id,
                "session_mentions": self.session_mentions,
                "skip_decay_until": self.skip_decay_until,
                "current_certainty": self.current_certainty,
                "historical_certainty": self.historical_certainty,
            }
        )
        return payload

    @classmethod
    def from_dict(cls, data: dict[str, Any], *, fallback_decay_rate: float) -> "PhoenixBinding":
        return cls(
            id=data["id"],
            user_id=data["user_id"],
            kind=ParentMemoryKind(data["kind"]),
            key=data["key"],
            value=data["value"],
            verification=ParentMemoryVerification(data["verification"]),
            conflict_status=ParentMemoryConflict(data["conflict_status"]),
            privacy=ParentMemoryPrivacy(data["privacy"]),
            confidence=float(data["confidence"]),
            tags=list(data.get("tags", [])),
            source_session_id=data.get("source_session_id"),
            created_at=data.get("created_at", _iso_utc_now()),
            updated_at=data.get("updated_at", _iso_utc_now()),
            last_accessed_at=data.get("last_accessed_at"),
            access_count=int(data.get("access_count", 0)),
            retired=bool(data.get("retired", False)),
            heat=float(data.get("heat", 0.0)),
            thickness=float(data.get("thickness", 0.0)),
            avoidance=float(data.get("avoidance", 0.0)),
            positive_recent=float(data.get("positive_recent", 0.0)),
            negative_recent=float(data.get("negative_recent", 0.0)),
            positive_lifetime=int(data.get("positive_lifetime", 0)),
            negative_lifetime=int(data.get("negative_lifetime", 0)),
            last_confirmed_at=data.get("last_confirmed_at"),
            last_contradicted_at=data.get("last_contradicted_at"),
            last_decay_applied_at=data.get("last_decay_applied_at"),
            expires_at=data.get("expires_at"),
            grace_until=data.get("grace_until"),
            tier=str(data.get("tier", "tactical")),
            decay_rate=float(data.get("decay_rate", fallback_decay_rate)),
            axis=data.get("axis"),
            evidence_span=data.get("evidence_span"),
            contributing_event_id=data.get("contributing_event_id"),
            session_mentions=list(data.get("session_mentions", [])),
            skip_decay_until=data.get("skip_decay_until"),
        )


class PhoenixSpine:
    def __init__(
        self,
        storage_path: Optional[Path] = None,
        *,
        autosave: bool = False,
        now_fn: Optional[Callable[[], datetime]] = None,
        memory_config: Optional[PhoenixMemoryConfig] = None,
    ) -> None:
        self.storage_path = Path(storage_path) if storage_path else None
        self.autosave = autosave
        self.now_fn = now_fn or (lambda: datetime.now(UTC))
        self.memory_config = memory_config or load_locked_memory_config()
        self._items: list[PhoenixBinding] = []
        self.pose_state = PoseState()
        self.crystallization_events: list[dict[str, str]] = []
        self.last_io_warning: Optional[str] = None
        self.last_loaded_from: Optional[str] = None
        if self.storage_path:
            self.load()

    def _now(self) -> datetime:
        now = self.now_fn()
        if now.tzinfo is None:
            return now.replace(tzinfo=UTC)
        return now.astimezone(UTC)

    def _now_iso(self) -> str:
        return self._now().isoformat()

    def _backup_path(self) -> Optional[Path]:
        if not self.storage_path:
            return None
        return self.storage_path.with_name(f"{self.storage_path.name}.bak")

    def _temp_path(self) -> Optional[Path]:
        if not self.storage_path:
            return None
        return self.storage_path.with_name(f"{self.storage_path.name}.tmp")

    def load(self) -> None:
        if not self.storage_path:
            return
        candidates = [self.storage_path]
        temp_path = self._temp_path()
        backup_path = self._backup_path()
        if temp_path and temp_path.exists():
            candidates.append(temp_path)
        if backup_path and backup_path.exists():
            candidates.append(backup_path)

        errors: list[str] = []
        for candidate in candidates:
            if not candidate.exists():
                continue
            try:
                payload = json.loads(candidate.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError, ValueError) as exc:
                errors.append(f"{candidate.name}: {type(exc).__name__}: {exc}")
                continue
            if payload.get("memory_config") is not None:
                self.memory_config = PhoenixMemoryConfig.from_dict(dict(payload["memory_config"]))
            fallback_decay_rate = self.memory_config.decay["tactical"].mean
            self._items = [
                PhoenixBinding.from_dict(item, fallback_decay_rate=fallback_decay_rate)
                for item in payload.get("items", [])
            ]
            self.pose_state = PoseState(
                pose={axis: float(payload.get("pose_state", {}).get("pose", {}).get(axis, 0.0)) for axis in AXES},
                residue={
                    axis: float(payload.get("pose_state", {}).get("residue", {}).get(axis, 0.0))
                    for axis in AXES
                },
            )
            self.crystallization_events = list(payload.get("crystallization_events", []))
            self.last_loaded_from = str(candidate)
            self.last_io_warning = None if candidate == self.storage_path else (
                f"Recovered Phoenix spine from fallback file {candidate.name}."
            )
            return

        self._items = []
        self.pose_state = PoseState()
        self.crystallization_events = []
        self.last_loaded_from = None
        if errors:
            self.last_io_warning = "Phoenix spine load fell back to empty state after unreadable files: " + "; ".join(errors)

    def save(self) -> None:
        if not self.storage_path:
            return
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "items": [item.to_dict() for item in self._items],
            "pose_state": self.pose_state.to_dict(),
            "crystallization_events": self.crystallization_events,
            "memory_config": self.memory_config.to_dict(),
        }
        serialized = json.dumps(payload, indent=2, sort_keys=True)
        temp_path = self._temp_path()
        backup_path = self._backup_path()
        if temp_path is None:
            return

        last_exc: Optional[Exception] = None
        for attempt in range(SAVE_RETRY_COUNT):
            try:
                temp_path.write_text(serialized, encoding="utf-8")
                os.replace(temp_path, self.storage_path)
                if backup_path:
                    backup_path.write_text(serialized, encoding="utf-8")
                self.last_io_warning = None
                return
            except PermissionError as exc:
                last_exc = exc
                time.sleep(SAVE_RETRY_DELAY_SEC * (attempt + 1))
            except OSError:
                raise

        if backup_path is not None:
            backup_path.write_text(serialized, encoding="utf-8")
            self.last_io_warning = (
                f"Primary Phoenix spine file {self.storage_path.name} was locked; "
                f"saved latest state to backup {backup_path.name} instead."
            )
            return

        if last_exc is not None:
            raise last_exc

    def _autosave(self) -> None:
        if self.autosave:
            self.save()

    def _binding_items(
        self,
        *,
        user_id: str,
        key: Optional[str] = None,
        include_retired: bool = False,
    ) -> list[PhoenixBinding]:
        items = [
            item
            for item in self._items
            if item.user_id == user_id
            and item.kind == ParentMemoryKind.BINDING
            and (key is None or item.key == key)
            and (include_retired or not item.retired)
        ]
        items.sort(key=lambda item: (item.updated_at, item.created_at), reverse=True)
        return items

    def active_bindings(self, user_id: str) -> list[PhoenixBinding]:
        self.apply_decay()
        return [
            item
            for item in self._binding_items(user_id=user_id)
            if not item.retired and item.conflict_status == ParentMemoryConflict.NONE
        ]

    def lookup_active_binding(self, key: str, *, user_id: str = "user-1") -> Optional[PhoenixBinding]:
        for item in self.active_bindings(user_id):
            if item.key == key:
                return item
        return None

    def retrieve_bindings(
        self,
        *,
        user_id: str,
        visible_keys: Optional[list[str]] = None,
        include_private: bool = True,
        source_session_id: Optional[str] = None,
    ) -> list[PhoenixBinding]:
        self.apply_decay()
        visible = set(visible_keys or [])
        items = [
            item
            for item in self._items
            if item.user_id == user_id
            and item.kind == ParentMemoryKind.BINDING
            and not item.retired
            and item.conflict_status == ParentMemoryConflict.NONE
            and (include_private or item.privacy == ParentMemoryPrivacy.SHARED)
            and (not visible or item.key in visible)
        ]
        items.sort(key=self._retrieval_sort_key, reverse=True)
        for item in items:
            self._apply_retrieval_boost(item, source_session_id=source_session_id)
        if items:
            self._autosave()
        return items

    def _retrieval_sort_key(self, item: PhoenixBinding) -> tuple[float, str]:
        age_penalty = 1.0
        if item.last_confirmed_at is not None:
            horizon = 7 * 24 * 3600
            age_seconds = max(0.0, (self._now() - _parse_iso8601(item.last_confirmed_at)).total_seconds())
            age_penalty = min(1.0, age_seconds / horizon)
        score = (
            0.5 * item.current_certainty
            + 0.1 * item.historical_certainty
            + 0.3 * item.heat
            + 0.1 * (1.0 - age_penalty)
        )
        return (score, item.updated_at)

    def _apply_retrieval_boost(self, item: PhoenixBinding, *, source_session_id: Optional[str] = None) -> None:
        now_iso = self._now_iso()
        item.confidence = clamp(
            item.confidence * self.memory_config.retrieval.confidence_multiplier,
            0.0,
            1.0,
        )
        item.heat = clamp(item.heat + self.memory_config.retrieval.heat_increment, 0.0, 1.0)
        item.positive_recent += self.memory_config.retrieval.positive_recent_increment
        item.access_count += 1
        item.last_accessed_at = now_iso
        item.updated_at = now_iso
        if source_session_id and source_session_id not in item.session_mentions:
            item.session_mentions.append(source_session_id)
        item.skip_decay_until = (
            self._now() + timedelta(seconds=self.memory_config.retrieval.freeze_seconds)
        ).isoformat()
        self._promote_if_eligible(item)

    def apply_decay(self) -> None:
        now = self._now()
        for item in self._items:
            if item.retired:
                continue
            if item.conflict_status == ParentMemoryConflict.NEEDS_CHECK:
                continue
            if item.grace_until and now <= _parse_iso8601(item.grace_until):
                continue
            if item.skip_decay_until and now <= _parse_iso8601(item.skip_decay_until):
                continue
            base_time = item.last_decay_applied_at or item.updated_at
            if item.skip_decay_until is not None:
                base_time = max(base_time, item.skip_decay_until)
            dt_seconds = max(0.0, (now - _parse_iso8601(base_time)).total_seconds())
            if dt_seconds <= 0.0:
                continue
            decay = math.exp(-item.decay_rate * dt_seconds)
            recent_decay = math.exp(-self.memory_config.recent_decay_rate * dt_seconds)
            item.confidence = clamp(item.confidence * decay, 0.0, 1.0)
            item.heat = clamp(item.heat * decay, 0.0, 1.0)
            item.thickness = clamp(item.thickness * math.exp(-0.5 * item.decay_rate * dt_seconds), 0.0, 1.0)
            item.avoidance = clamp(item.avoidance * math.exp(-0.25 * item.decay_rate * dt_seconds), 0.0, 1.0)
            item.positive_recent *= recent_decay
            item.negative_recent *= recent_decay
            item.last_decay_applied_at = now.isoformat()
            if item.skip_decay_until is not None and now > _parse_iso8601(item.skip_decay_until):
                item.skip_decay_until = None
            if (
                item.tier in {"tactical", "active"}
                and item.confidence < self.memory_config.decay_threshold
                and (item.grace_until is None or now > _parse_iso8601(item.grace_until))
            ):
                item.retired = True

    def apply_operation(
        self,
        *,
        user_id: str,
        operation: str,
        observed_event: ObservedEvent,
        source_session_id: Optional[str] = None,
    ) -> dict[str, Any]:
        results: list[Any] = []
        if operation == "activate":
            for key, value in self._affected_key_values(observed_event):
                results.append(
                    self.upsert_binding(
                        user_id=user_id,
                        key=key,
                        value=value,
                        verification=ParentMemoryVerification.USER_CONFIRMED,
                        privacy=self._privacy_for_event(observed_event),
                        confidence=observed_event.confidence,
                        axis=observed_event.axis,
                        evidence_span=observed_event.evidence_span,
                        contributing_event_id=observed_event.event_id,
                        source_session_id=source_session_id,
                    )
                )
        elif operation == "supersede":
            for key, value in self._affected_key_values(observed_event):
                current = self.lookup_active_binding(key, user_id=user_id)
                if current is None:
                    results.append(
                        self.upsert_binding(
                            user_id=user_id,
                            key=key,
                            value=value,
                            verification=ParentMemoryVerification.USER_CONFIRMED,
                            privacy=self._privacy_for_event(observed_event),
                            confidence=observed_event.confidence,
                            axis=observed_event.axis,
                            evidence_span=observed_event.evidence_span,
                            contributing_event_id=observed_event.event_id,
                            source_session_id=source_session_id,
                        )
                    )
                elif current.value == value:
                    results.append(
                        self.upsert_binding(
                            user_id=user_id,
                            key=key,
                            value=value,
                            verification=ParentMemoryVerification.USER_CONFIRMED,
                            privacy=self._privacy_for_event(observed_event),
                            confidence=observed_event.confidence,
                            axis=observed_event.axis,
                            evidence_span=observed_event.evidence_span,
                            contributing_event_id=observed_event.event_id,
                            source_session_id=source_session_id,
                        )
                    )
                else:
                    results.append(
                        self.supersede_binding(
                            user_id=user_id,
                            key=key,
                            replacement_value=value,
                            privacy=self._privacy_for_event(observed_event),
                            confidence=observed_event.confidence,
                            axis=observed_event.axis,
                            evidence_span=observed_event.evidence_span,
                            contributing_event_id=observed_event.event_id,
                            source_session_id=source_session_id,
                        )
                    )
        elif operation == "retract":
            for key in observed_event.affected_keys:
                results.extend(self.retract_binding(user_id=user_id, key=key))
        elif operation == "needs_check":
            for key in observed_event.affected_keys:
                results.extend(self.mark_binding_needs_check(user_id=user_id, key=key))
        else:
            results = []
        pose_delta = self._apply_pose_effect(operation=operation, axis=observed_event.axis, shock=observed_event.confidence)
        return {
            "result": results,
            "pose_delta": pose_delta,
            "snapshot": self.snapshot(user_id),
        }

    def upsert_binding(
        self,
        *,
        user_id: str,
        key: str,
        value: str,
        verification: ParentMemoryVerification,
        privacy: ParentMemoryPrivacy,
        confidence: float,
        axis: Optional[str],
        evidence_span: Optional[str],
        contributing_event_id: Optional[str],
        source_session_id: Optional[str] = None,
        tags: Optional[list[str]] = None,
    ) -> PhoenixBinding:
        self.apply_decay()
        active = [
            item
            for item in self._items
            if item.user_id == user_id
            and item.kind == ParentMemoryKind.BINDING
            and item.key == key
            and not item.retired
            and item.conflict_status != ParentMemoryConflict.RETRACTED
        ]
        now_iso = self._now_iso()
        for item in active:
            if item.value == value:
                item.updated_at = now_iso
                item.verification = verification
                item.conflict_status = ParentMemoryConflict.NONE
                item.retired = False
                item.privacy = privacy
                item.confidence = clamp(max(item.confidence, confidence), 0.0, 1.0)
                item.tags = sorted((set(item.tags) - {"needs_check"}) | set(tags or []))
                item.axis = axis or item.axis
                item.evidence_span = evidence_span or item.evidence_span
                item.contributing_event_id = contributing_event_id or item.contributing_event_id
                item.positive_recent += 1.0
                item.positive_lifetime += 1
                item.heat = clamp(item.heat + 0.2, 0.0, 1.0)
                item.thickness = clamp(item.thickness + 0.1, 0.0, 1.0)
                item.last_confirmed_at = now_iso
                if source_session_id:
                    item.source_session_id = source_session_id
                    if source_session_id not in item.session_mentions:
                        item.session_mentions.append(source_session_id)
                self._promote_if_eligible(item)
                self._autosave()
                return item

        for item in active:
            item.retired = True
            item.conflict_status = ParentMemoryConflict.SUPERSEDED
            item.updated_at = now_iso
            item.tags = sorted(set(item.tags) | {"superseded"})

        created = PhoenixBinding.create(
            user_id=user_id,
            key=key,
            value=value,
            verification=verification,
            privacy=privacy,
            confidence=confidence,
            axis=axis,
            evidence_span=evidence_span,
            contributing_event_id=contributing_event_id,
            now_iso=now_iso,
            decay_rate=self._stable_decay_rate(user_id=user_id, key=key, tier="tactical"),
            memory_config=self.memory_config,
            tags=tags,
            source_session_id=source_session_id,
        )
        self._items.append(created)
        self._autosave()
        return created

    def supersede_binding(
        self,
        *,
        user_id: str,
        key: str,
        replacement_value: str,
        privacy: ParentMemoryPrivacy,
        confidence: float,
        axis: Optional[str],
        evidence_span: Optional[str],
        contributing_event_id: Optional[str],
        source_session_id: Optional[str] = None,
        tags: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        now_iso = self._now_iso()
        active = [
            item
            for item in self._binding_items(user_id=user_id, key=key)
            if item.conflict_status != ParentMemoryConflict.RETRACTED
        ]
        superseded: list[PhoenixBinding] = []
        for item in active:
            item.retired = True
            item.conflict_status = ParentMemoryConflict.SUPERSEDED
            item.updated_at = now_iso
            item.tags = sorted(set(item.tags) | set(tags or []) | {"superseded"})
            item.negative_recent += 1.0
            item.negative_lifetime += 1
            item.last_contradicted_at = now_iso
            item.avoidance = clamp(item.avoidance + 0.05, 0.0, 1.0)
            superseded.append(item)

        activated = PhoenixBinding.create(
            user_id=user_id,
            key=key,
            value=replacement_value,
            verification=ParentMemoryVerification.PARENT_VERIFIED,
            privacy=privacy,
            confidence=confidence,
            axis=axis,
            evidence_span=evidence_span,
            contributing_event_id=contributing_event_id,
            now_iso=now_iso,
            decay_rate=self._stable_decay_rate(user_id=user_id, key=key, tier="tactical"),
            memory_config=self.memory_config,
            tags=sorted(set(tags or []) | {"active"}),
            source_session_id=source_session_id,
        )
        self._items.append(activated)
        self._autosave()
        return {"superseded": superseded, "activated": activated}

    def retract_binding(self, *, user_id: str, key: str) -> list[PhoenixBinding]:
        now_iso = self._now_iso()
        targets = self._binding_items(user_id=user_id, key=key, include_retired=True)
        retracted: list[PhoenixBinding] = []
        for item in targets:
            item.retired = True
            item.conflict_status = ParentMemoryConflict.RETRACTED
            item.updated_at = now_iso
            item.tags = sorted(set(item.tags) | {"retracted"})
            item.negative_recent += 1.0
            item.negative_lifetime += 1
            item.last_contradicted_at = now_iso
            item.avoidance = clamp(item.avoidance + 0.10, 0.0, 1.0)
            retracted.append(item)
        if retracted:
            self._autosave()
        return retracted

    def mark_binding_needs_check(self, *, user_id: str, key: str) -> list[PhoenixBinding]:
        now_iso = self._now_iso()
        targets = self._binding_items(user_id=user_id, key=key)
        flagged: list[PhoenixBinding] = []
        for item in targets:
            item.conflict_status = ParentMemoryConflict.NEEDS_CHECK
            item.updated_at = now_iso
            item.tags = sorted(set(item.tags) | {"needs_check"})
            item.avoidance = clamp(item.avoidance + 0.15, 0.0, 1.0)
            flagged.append(item)
        if flagged:
            self._autosave()
        return flagged

    def get_user_memory_snapshot(self, user_id: str, *, include_private: bool = True) -> dict[str, str]:
        snapshot: dict[str, str] = {}
        for item in self.retrieve_bindings(user_id=user_id, include_private=include_private):
            snapshot[item.key] = item.value
        return snapshot

    def get_user_memory_view(self, user_id: str) -> dict[str, list[dict[str, Any]]]:
        active: list[dict[str, Any]] = []
        needs_check: list[dict[str, Any]] = []
        superseded: list[dict[str, Any]] = []
        retracted: list[dict[str, Any]] = []
        retired: list[dict[str, Any]] = []
        for item in self._binding_items(user_id=user_id, include_retired=True):
            payload = item.to_dict()
            if item.conflict_status == ParentMemoryConflict.RETRACTED:
                retracted.append(payload)
            elif item.conflict_status == ParentMemoryConflict.SUPERSEDED:
                superseded.append(payload)
            elif item.retired:
                retired.append(payload)
            elif item.conflict_status == ParentMemoryConflict.NEEDS_CHECK:
                needs_check.append(payload)
            else:
                active.append(payload)
        return {
            "active": active,
            "needs_check": needs_check,
            "superseded": superseded,
            "retracted": retracted,
            "retired": retired,
            "pose_state": self.pose_state.to_dict(),
            "crystallization_events": list(self.crystallization_events),
        }

    def snapshot(self, user_id: str) -> dict[str, Any]:
        view = self.get_user_memory_view(user_id)

        def _compact(items: list[dict[str, Any]]) -> dict[str, str]:
            return {item["key"]: item["value"] for item in items}

        return {
            "active": _compact(view["active"]),
            "needs_check": _compact(view["needs_check"]),
            "superseded": _compact(view["superseded"]),
            "retracted": _compact(view["retracted"]),
            "retired": _compact(view["retired"]),
            "pose_state": view["pose_state"],
            "crystallization_events": view["crystallization_events"],
        }

    def get_binding_history(self, user_id: str, key: str) -> list[PhoenixBinding]:
        return self._binding_items(user_id=user_id, key=key, include_retired=True)

    def list_user_ids(self) -> list[str]:
        return sorted({item.user_id for item in self._items})

    def to_dict(self) -> dict[str, Any]:
        return {
            "items": [item.to_dict() for item in self._items],
            "pose_state": self.pose_state.to_dict(),
            "crystallization_events": self.crystallization_events,
            "memory_config": self.memory_config.to_dict(),
        }

    @classmethod
    def from_dict(
        cls,
        payload: dict[str, Any],
        *,
        now_fn: Optional[Callable[[], datetime]] = None,
    ) -> "PhoenixSpine":
        memory_config_payload = payload.get("memory_config")
        memory_config = (
            PhoenixMemoryConfig.from_dict(dict(memory_config_payload))
            if memory_config_payload is not None
            else load_locked_memory_config()
        )
        spine = cls(now_fn=now_fn, memory_config=memory_config)
        fallback_decay_rate = memory_config.decay["tactical"].mean
        spine._items = [
            PhoenixBinding.from_dict(item, fallback_decay_rate=fallback_decay_rate)
            for item in payload.get("items", [])
        ]
        pose_state_payload = dict(payload.get("pose_state", {}))
        spine.pose_state = PoseState(
            pose={axis: float(pose_state_payload.get("pose", {}).get(axis, 0.0)) for axis in AXES},
            residue={axis: float(pose_state_payload.get("residue", {}).get(axis, 0.0)) for axis in AXES},
        )
        spine.crystallization_events = list(payload.get("crystallization_events", []))
        spine.last_io_warning = None
        spine.last_loaded_from = None
        return spine

    def _stable_decay_rate(self, *, user_id: str, key: str, tier: str) -> float:
        spec = self.memory_config.decay[tier]
        mean = spec.mean
        stdev = spec.stdev
        if stdev == 0.0:
            return mean
        digest = hashlib.sha256(f"{user_id}:{key}:{tier}".encode("utf-8")).digest()
        unit = int.from_bytes(digest[:8], "big") / float(2**64 - 1)
        centered = (unit * 2.0) - 1.0
        return max(1e-12, mean + centered * stdev)

    def _promote_if_eligible(self, item: PhoenixBinding) -> None:
        if item.tier == "tactical" and item.access_count >= self.memory_config.promotion.tactical_to_active_access_count:
            item.tier = "active"
            item.decay_rate = self._stable_decay_rate(user_id=item.user_id, key=item.key, tier="active")
        elif item.tier == "active" and item.access_count >= self.memory_config.promotion.active_to_consolidated_access_count:
            item.tier = "consolidated"
            item.decay_rate = self._stable_decay_rate(user_id=item.user_id, key=item.key, tier="consolidated")
        elif item.tier == "consolidated" and self._cross_session_consistent(
            item,
            n_sessions=self.memory_config.promotion.consolidated_to_crystallized_session_mentions,
        ):
            item.tier = "crystallized"
            item.decay_rate = self.memory_config.decay["crystallized"].mean
            self.crystallization_events.append(
                {
                    "binding_id": item.id,
                    "key": item.key,
                    "axis": item.axis or "experience",
                    "crystallized_at": self._now_iso(),
                }
            )

    @staticmethod
    def _cross_session_consistent(item: PhoenixBinding, n_sessions: int) -> bool:
        recent = list(dict.fromkeys(item.session_mentions))[-n_sessions:]
        return len(recent) >= n_sessions and item.negative_lifetime == 0

    def _apply_pose_effect(self, *, operation: str, axis: Optional[str], shock: float) -> dict[str, float]:
        if axis not in AXES:
            return {axis_name: 0.0 for axis_name in AXES}
        shock = max(0.0, float(shock))
        mechanics = MECHANICS[axis]
        delta = {axis_name: 0.0 for axis_name in AXES}
        if operation in {"activate", "supersede"}:
            primary_pose = shock * (0.72 + 0.34 * mechanics["vulnerability"]) * (1.0 - 0.22 * mechanics["stiffness"])
            primary_residue = shock * (0.42 + 0.26 * mechanics["vulnerability"])
            self.pose_state.pose[axis] = clamp(self.pose_state.pose[axis] + primary_pose, 0.0, 2.0)
            self.pose_state.residue[axis] = clamp(self.pose_state.residue[axis] + primary_residue, 0.0, 2.0)
            delta[axis] = round(primary_pose, 6)
            for other_axis in AXES:
                if other_axis == axis:
                    continue
                coupled = shock * 0.22 * COUPLING[axis][other_axis] * (
                    0.70 + 0.30 * MECHANICS[other_axis]["plasticity"]
                )
                self.pose_state.pose[other_axis] = clamp(self.pose_state.pose[other_axis] + coupled, 0.0, 2.0)
                self.pose_state.residue[other_axis] = clamp(
                    self.pose_state.residue[other_axis] + 0.28 * coupled,
                    0.0,
                    2.0,
                )
                delta[other_axis] = round(coupled, 6)
        elif operation == "needs_check":
            avoidance_only = shock * 0.4
            self.pose_state.residue[axis] = clamp(self.pose_state.residue[axis] + avoidance_only, 0.0, 2.0)
            delta[axis] = round(avoidance_only, 6)
        elif operation == "retract":
            counter_shock = -shock * 0.6
            self.pose_state.pose[axis] = clamp(self.pose_state.pose[axis] + counter_shock, 0.0, 2.0)
            delta[axis] = round(counter_shock, 6)
        return delta

    @staticmethod
    def _privacy_for_event(observed_event: ObservedEvent) -> ParentMemoryPrivacy:
        if any(flag == "privacy" for flag in observed_event.risk_flags):
            return ParentMemoryPrivacy.PRIVATE
        return ParentMemoryPrivacy.SHARED

    @staticmethod
    def _affected_key_values(observed_event: ObservedEvent) -> list[tuple[str, str]]:
        pairs: list[tuple[str, str]] = []
        for key in observed_event.affected_keys:
            if observed_event.binding_values is not None:
                value = observed_event.binding_values.get(key, observed_event.binding_value or "")
            else:
                value = observed_event.binding_value or ""
            pairs.append((key, value))
        return pairs
