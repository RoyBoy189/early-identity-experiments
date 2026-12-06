from __future__ import annotations

import json
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional


def _now_iso() -> str:
    return datetime.now().isoformat()


def _now_epoch_ms() -> int:
    return int(time.time() * 1000)


def _truncate_words(text: str, *, max_words: int) -> str:
    words = " ".join(text.split()).split()
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words]).rstrip(".,;:") + " ..."


def _extract_session_note(summary_text: str) -> str:
    marker = "Session note:"
    if marker in summary_text:
        return summary_text.split(marker, 1)[1].strip()
    return summary_text.strip()


_GENERIC_BINDING_FRAGMENTS = {
    "active",
    "benefits",
    "coverage",
    "current",
    "documents",
    "document",
    "privacy",
    "rule",
    "rules",
    "raw",
    "identifiers",
    "member",
    "members",
    "notes",
    "note",
    "keep",
    "plan",
    "plans",
    "household",
    "workflow",
    "verified",
    "confirmation",
    "confirmed",
}


def _binding_fragments(text: str) -> set[str]:
    fragments: set[str] = set()
    for token in re.findall(r"[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*", text):
        lower = token.lower()
        if lower in _GENERIC_BINDING_FRAGMENTS or len(token) < 3:
            continue
        if any(ch.isdigit() for ch in token) or "-" in token or token.isupper() or len(token) > 4:
            fragments.add(token)
    return fragments


def _sanitize_session_note(note: str, *, stale_fragments: set[str]) -> str:
    compact = " ".join(note.split())
    if not compact or not stale_fragments:
        return compact
    lowered = compact.lower()
    if not any(fragment.lower() in lowered for fragment in stale_fragments):
        return compact
    prefix, separator, _ = compact.partition(":")
    if separator and len(prefix.split()) <= 6:
        return f"{prefix}: corrections applied; current active state retained."
    return "Corrections applied; current active state retained."


_SAVE_RETRY_COUNT = 4
_SAVE_RETRY_DELAY_SEC = 0.15
RECENT_SESSION_SUMMARY_KEY = "recent_session_summary"
MEMORY_RESOLUTION_PREFIX = "memory_resolution::"


class ParentMemoryKind(str, Enum):
    BINDING = "binding"
    SESSION_SUMMARY = "session_summary"


class ParentMemoryVerification(str, Enum):
    USER_CONFIRMED = "user_confirmed"
    PARENT_VERIFIED = "parent_verified"
    INFERRED = "inferred"


_VERIFICATION_RANK = {
    ParentMemoryVerification.INFERRED: 1,
    ParentMemoryVerification.PARENT_VERIFIED: 2,
    ParentMemoryVerification.USER_CONFIRMED: 3,
}


class ParentMemoryConflict(str, Enum):
    NONE = "none"
    NEEDS_CHECK = "needs_check"
    SUPERSEDED = "superseded"
    RETRACTED = "retracted"


class ParentMemoryPrivacy(str, Enum):
    PRIVATE = "private"
    SHARED = "shared"


@dataclass(frozen=True)
class ParentMemoryResolutionRule:
    name: str
    key_prefixes: tuple[str, ...] = ()
    mutable: bool = False
    description: str = ""

    def matches(self, key: str) -> bool:
        return any(key.startswith(prefix) for prefix in self.key_prefixes)


@dataclass
class ParentMemoryItem:
    id: str
    user_id: str
    kind: ParentMemoryKind
    key: str
    value: str
    verification: ParentMemoryVerification
    conflict_status: ParentMemoryConflict
    privacy: ParentMemoryPrivacy
    confidence: float
    tags: list[str] = field(default_factory=list)
    source_session_id: Optional[str] = None
    created_at: str = field(default_factory=_now_iso)
    updated_at: str = field(default_factory=_now_iso)
    last_accessed_at: Optional[str] = None
    access_count: int = 0
    retired: bool = False

    @classmethod
    def create(
        cls,
        *,
        user_id: str,
        kind: ParentMemoryKind,
        key: str,
        value: str,
        verification: ParentMemoryVerification,
        privacy: ParentMemoryPrivacy,
        confidence: float,
        tags: Optional[list[str]] = None,
        source_session_id: Optional[str] = None,
    ) -> "ParentMemoryItem":
        return cls(
            id=uuid.uuid4().hex[:12],
            user_id=user_id,
            kind=kind,
            key=key,
            value=value,
            verification=verification,
            conflict_status=ParentMemoryConflict.NONE,
            privacy=privacy,
            confidence=confidence,
            tags=sorted(set(tags or [])),
            source_session_id=source_session_id,
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "kind": self.kind.value,
            "key": self.key,
            "value": self.value,
            "verification": self.verification.value,
            "conflict_status": self.conflict_status.value,
            "privacy": self.privacy.value,
            "confidence": self.confidence,
            "tags": self.tags,
            "source_session_id": self.source_session_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_accessed_at": self.last_accessed_at,
            "access_count": self.access_count,
            "retired": self.retired,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ParentMemoryItem":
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
            created_at=data.get("created_at", _now_iso()),
            updated_at=data.get("updated_at", _now_iso()),
            last_accessed_at=data.get("last_accessed_at"),
            access_count=int(data.get("access_count", 0)),
            retired=bool(data.get("retired", False)),
        )


@dataclass
class ParentSessionRecord:
    session_id: str
    user_id: str
    purpose: str
    visible_keys: list[str]
    privacy: ParentMemoryPrivacy
    tags: list[str] = field(default_factory=list)
    opened_at: str = field(default_factory=_now_iso)
    closed_at: Optional[str] = None
    status: str = "open"

    @classmethod
    def create(
        cls,
        *,
        user_id: str,
        purpose: str,
        visible_keys: list[str],
        privacy: ParentMemoryPrivacy,
        tags: Optional[list[str]] = None,
    ) -> "ParentSessionRecord":
        return cls(
            session_id=uuid.uuid4().hex[:12],
            user_id=user_id,
            purpose=purpose,
            visible_keys=sorted(set(visible_keys)),
            privacy=privacy,
            tags=sorted(set(tags or [])),
        )

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "purpose": self.purpose,
            "visible_keys": self.visible_keys,
            "privacy": self.privacy.value,
            "tags": self.tags,
            "opened_at": self.opened_at,
            "closed_at": self.closed_at,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ParentSessionRecord":
        return cls(
            session_id=data["session_id"],
            user_id=data["user_id"],
            purpose=data["purpose"],
            visible_keys=list(data.get("visible_keys", [])),
            privacy=ParentMemoryPrivacy(data.get("privacy", ParentMemoryPrivacy.PRIVATE.value)),
            tags=list(data.get("tags", [])),
            opened_at=data.get("opened_at", _now_iso()),
            closed_at=data.get("closed_at"),
            status=data.get("status", "open"),
        )


@dataclass
class ResolvedMemoryView:
    active_bindings: dict[str, str] = field(default_factory=dict)
    verification_priority: dict[str, str] = field(default_factory=dict)
    hidden_superseded: dict[str, list[str]] = field(default_factory=dict)
    unresolved_conflicts: dict[str, dict] = field(default_factory=dict)
    resolution_notes: dict[str, str] = field(default_factory=dict)
    materialized_snapshot: dict[str, str] = field(default_factory=dict)
    pre_turn_memory_ops: list[tuple[str, str, str]] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "active_bindings": dict(self.active_bindings),
            "verification_priority": dict(self.verification_priority),
            "hidden_superseded": {key: list(values) for key, values in self.hidden_superseded.items()},
            "unresolved_conflicts": dict(self.unresolved_conflicts),
            "resolution_notes": dict(self.resolution_notes),
            "materialized_snapshot": dict(self.materialized_snapshot),
        }


@dataclass
class ParentMemoryConflictCapsule:
    key: str
    candidate_values: list[str] = field(default_factory=list)
    highest_verification: str = ParentMemoryVerification.INFERRED.value
    hidden_superseded_count: int = 0
    churn_flip_count: int = 0
    recommended_action: str = "request_confirmation"
    status: str = ParentMemoryConflict.NEEDS_CHECK.value

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "candidate_values": list(self.candidate_values),
            "highest_verification": self.highest_verification,
            "hidden_superseded_count": self.hidden_superseded_count,
            "churn_flip_count": self.churn_flip_count,
            "recommended_action": self.recommended_action,
            "status": self.status,
        }


@dataclass
class ParentMemoryChurnRecord:
    user_id: str
    key: str
    flip_count: int = 0
    correction_count: int = 0
    recent_values: list[str] = field(default_factory=list)
    last_changed_at: Optional[str] = None
    last_source: str = "unknown"

    def register_change(self, *, new_value: str, source: str, correction: bool = False) -> None:
        normalized = " ".join(str(new_value).split())
        if normalized:
            if not self.recent_values or self.recent_values[-1] != normalized:
                self.recent_values.append(normalized)
                if len(self.recent_values) > 4:
                    self.recent_values = self.recent_values[-4:]
        self.flip_count += 1
        if correction:
            self.correction_count += 1
        self.last_changed_at = _now_iso()
        self.last_source = source

    @property
    def unstable(self) -> bool:
        return self.flip_count >= 2 or self.correction_count >= 1

    def to_dict(self) -> dict:
        return {
            "user_id": self.user_id,
            "key": self.key,
            "flip_count": self.flip_count,
            "correction_count": self.correction_count,
            "recent_values": list(self.recent_values),
            "last_changed_at": self.last_changed_at,
            "last_source": self.last_source,
            "unstable": self.unstable,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ParentMemoryChurnRecord":
        return cls(
            user_id=str(data["user_id"]),
            key=str(data["key"]),
            flip_count=int(data.get("flip_count", 0)),
            correction_count=int(data.get("correction_count", 0)),
            recent_values=[str(value) for value in data.get("recent_values", [])],
            last_changed_at=data.get("last_changed_at"),
            last_source=str(data.get("last_source", "unknown")),
        )


class ParentMemorySpine:
    """
    Thin persistent memory layer for the parent runtime.

    It keeps durable bindings and session summaries while allowing child
    sessions to remain disposable.
    """

    RESOLUTION_RULES: tuple[ParentMemoryResolutionRule, ...] = (
        ParentMemoryResolutionRule(
            name="user_preference",
            key_prefixes=("user_pref.", "preference.", "preferences.", "goal.", "style."),
            mutable=True,
            description="User-facing preferences and goals; user-confirmed values dominate inferred patterns.",
        ),
        ParentMemoryResolutionRule(
            name="default_fact",
            description="Default fact binding; verified active values win and stale values stay hidden.",
        ),
    )

    def __init__(self, storage_path: Optional[Path] = None, autosave: bool = True):
        self.storage_path = Path(storage_path) if storage_path else None
        self.autosave = autosave
        self._items: list[ParentMemoryItem] = []
        self._sessions: dict[str, ParentSessionRecord] = {}
        self._churn: dict[str, ParentMemoryChurnRecord] = {}
        self.last_io_warning: Optional[str] = None
        self.last_loaded_from: Optional[str] = None
        if self.storage_path:
            self.load()

    def _backup_path(self) -> Optional[Path]:
        if not self.storage_path:
            return None
        return self.storage_path.with_name(f"{self.storage_path.name}.bak")

    def _temp_path(self) -> Optional[Path]:
        if not self.storage_path:
            return None
        return self.storage_path.with_name(f"{self.storage_path.name}.tmp")

    def _read_payload(self, path: Path) -> dict:
        text = path.read_text(encoding="utf-8")
        if not text.strip():
            raise ValueError(f"Empty parent memory spine file: {path}")
        payload = json.loads(text)
        if not isinstance(payload, dict):
            raise ValueError(f"Invalid parent memory spine payload in {path}")
        return payload

    def _payload_timestamp_ms(self, path: Path, payload: dict) -> int:
        meta = payload.get("_spine_meta")
        if isinstance(meta, dict):
            saved_at = meta.get("saved_at_epoch_ms")
            if isinstance(saved_at, (int, float)):
                return int(saved_at)
        return int(path.stat().st_mtime * 1000)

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

        valid_candidates: list[tuple[Path, dict, int]] = []
        invalid_errors: list[str] = []
        for candidate in candidates:
            if not candidate.exists():
                continue
            try:
                payload = self._read_payload(candidate)
            except (json.JSONDecodeError, OSError, ValueError) as exc:
                invalid_errors.append(f"{candidate.name}: {type(exc).__name__}: {exc}")
                continue
            valid_candidates.append(
                (candidate, payload, self._payload_timestamp_ms(candidate, payload))
            )

        if valid_candidates:
            candidate, payload, _ = max(valid_candidates, key=lambda item: item[2])
            self._items = [ParentMemoryItem.from_dict(item) for item in payload.get("items", [])]
            sessions = [ParentSessionRecord.from_dict(item) for item in payload.get("sessions", [])]
            self._sessions = {session.session_id: session for session in sessions}
            churn = [ParentMemoryChurnRecord.from_dict(item) for item in payload.get("churn_records", [])]
            self._churn = {f"{record.user_id}::{record.key}": record for record in churn}
            self.last_loaded_from = str(candidate)
            if candidate != self.storage_path:
                self.last_io_warning = (
                    f"Recovered parent memory spine from newer fallback file {candidate.name}; "
                    f"primary file {self.storage_path.name} was stale or unreadable."
                )
            else:
                self.last_io_warning = None
            return

        self._items = []
        self._sessions = {}
        self._churn = {}
        self.last_loaded_from = None
        if invalid_errors:
            self.last_io_warning = (
                "Parent memory spine load fell back to empty state after unreadable files: "
                + "; ".join(invalid_errors)
            )

    def save(self) -> None:
        if not self.storage_path:
            return
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "_spine_meta": {
                "saved_at_epoch_ms": _now_epoch_ms(),
                "format_version": 3,
            },
            "items": [item.to_dict() for item in self._items],
            "sessions": [session.to_dict() for session in self._sessions.values()],
            "churn_records": [record.to_dict() for record in self._churn.values()],
        }
        serialized = json.dumps(payload, indent=2)
        temp_path = self._temp_path()
        backup_path = self._backup_path()
        if not temp_path:
            return

        last_exc: Optional[Exception] = None
        for attempt in range(_SAVE_RETRY_COUNT):
            try:
                temp_path.write_text(serialized, encoding="utf-8")
                os.replace(temp_path, self.storage_path)
                if backup_path:
                    backup_path.write_text(serialized, encoding="utf-8")
                self.last_io_warning = None
                return
            except PermissionError as exc:
                last_exc = exc
                time.sleep(_SAVE_RETRY_DELAY_SEC * (attempt + 1))
            except OSError:
                raise

        if backup_path is not None:
            backup_path.write_text(serialized, encoding="utf-8")
            self.last_io_warning = (
                f"Primary parent memory spine file {self.storage_path.name} was locked; "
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
        include_private: bool = True,
    ) -> list[ParentMemoryItem]:
        items = [
            item
            for item in self._items
            if item.user_id == user_id
            and item.kind == ParentMemoryKind.BINDING
            and (key is None or item.key == key)
            and (include_retired or not item.retired)
            and (include_private or item.privacy == ParentMemoryPrivacy.SHARED)
        ]
        items.sort(key=lambda item: (item.updated_at, item.created_at), reverse=True)
        return items

    def _resolution_rule_for_key(self, key: str) -> ParentMemoryResolutionRule:
        for rule in self.RESOLUTION_RULES:
            if rule.key_prefixes and rule.matches(key):
                return rule
        return self.RESOLUTION_RULES[-1]

    def _verification_rank(self, verification: ParentMemoryVerification) -> int:
        return _VERIFICATION_RANK.get(verification, 0)

    def _candidate_sort_key(self, item: ParentMemoryItem) -> tuple:
        is_live = int(not item.retired and item.conflict_status == ParentMemoryConflict.NONE)
        is_reviewable = int(not item.retired and item.conflict_status == ParentMemoryConflict.NEEDS_CHECK)
        return (
            is_live,
            is_reviewable,
            self._verification_rank(item.verification),
            round(float(item.confidence), 6),
            item.updated_at,
            item.created_at,
        )

    def _mark_accessed(self, items: list[ParentMemoryItem]) -> None:
        if not items:
            return
        now = _now_iso()
        for item in items:
            item.access_count += 1
            item.last_accessed_at = now
        self._autosave()

    def _churn_key(self, *, user_id: str, key: str) -> str:
        return f"{user_id}::{key}"

    def _churn_record(self, *, user_id: str, key: str) -> ParentMemoryChurnRecord:
        churn_key = self._churn_key(user_id=user_id, key=key)
        record = self._churn.get(churn_key)
        if record is None:
            record = ParentMemoryChurnRecord(user_id=user_id, key=key)
            self._churn[churn_key] = record
        return record

    def _register_binding_change(
        self,
        *,
        user_id: str,
        key: str,
        new_value: str,
        previous_values: list[str],
        source: str,
        correction: bool = False,
    ) -> None:
        normalized_new = " ".join(str(new_value).split())
        normalized_previous = {" ".join(str(value).split()) for value in previous_values if str(value).strip()}
        if normalized_new in normalized_previous:
            return
        if not normalized_previous and not correction:
            return
        record = self._churn_record(user_id=user_id, key=key)
        record.register_change(new_value=normalized_new, source=source, correction=correction)
        self._autosave()

    def get_churn_report(self, user_id: str, *, key: Optional[str] = None) -> list[dict]:
        records = [
            record
            for record in self._churn.values()
            if record.user_id == user_id and (key is None or record.key == key)
        ]
        records.sort(key=lambda record: (record.last_changed_at or "", record.key), reverse=True)
        return [record.to_dict() for record in records]

    def list_unresolved_conflict_capsules(self, user_id: str, *, visible_keys: Optional[list[str]] = None) -> list[dict]:
        keys = sorted(
            {
                item.key
                for item in self._binding_items(
                    user_id=user_id,
                    include_retired=True,
                    include_private=True,
                )
                if not visible_keys or item.key in set(visible_keys)
            }
        )
        capsules: list[dict] = []
        for key in keys:
            capsule = self.build_unresolved_conflict_capsule(user_id=user_id, key=key)
            if capsule is not None:
                capsules.append(capsule.to_dict())
        return capsules

    def build_unresolved_conflict_capsule(self, *, user_id: str, key: str) -> Optional[ParentMemoryConflictCapsule]:
        candidates = self._binding_items(
            user_id=user_id,
            key=key,
            include_retired=True,
            include_private=True,
        )
        candidates = [item for item in candidates if item.conflict_status != ParentMemoryConflict.RETRACTED]
        if not candidates or not self._has_unresolved_conflict(candidates):
            return None
        live = [item for item in candidates if not item.retired]
        ordered = sorted(live or candidates, key=self._candidate_sort_key, reverse=True)
        highest = ordered[0] if ordered else candidates[0]
        superseded = [
            item
            for item in candidates
            if item.retired and item.conflict_status == ParentMemoryConflict.SUPERSEDED
        ]
        churn = self._churn.get(self._churn_key(user_id=user_id, key=key))
        return ParentMemoryConflictCapsule(
            key=key,
            candidate_values=list(dict.fromkeys(item.value for item in ordered[:3])),
            highest_verification=highest.verification.value,
            hidden_superseded_count=len(superseded),
            churn_flip_count=churn.flip_count if churn is not None else 0,
            recommended_action="request_confirmation",
            status=ParentMemoryConflict.NEEDS_CHECK.value,
        )

    def _has_unresolved_conflict(self, candidates: list[ParentMemoryItem]) -> bool:
        live = [
            item
            for item in candidates
            if not item.retired and item.conflict_status != ParentMemoryConflict.RETRACTED
        ]
        if not live:
            return False
        if any(item.conflict_status == ParentMemoryConflict.NEEDS_CHECK for item in live):
            return True

        distinct_values = {item.value for item in live}
        if len(distinct_values) <= 1:
            return False

        ordered = sorted(live, key=self._candidate_sort_key, reverse=True)
        if len(ordered) < 2:
            return False

        top = ordered[0]
        runner_up = ordered[1]
        return (
            top.value != runner_up.value
            and self._verification_rank(top.verification) == self._verification_rank(runner_up.verification)
            and abs(float(top.confidence) - float(runner_up.confidence)) < 0.2
        )

    def open_session(
        self,
        *,
        user_id: str,
        purpose: str,
        visible_keys: list[str],
        privacy: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        tags: Optional[list[str]] = None,
    ) -> ParentSessionRecord:
        session = ParentSessionRecord.create(
            user_id=user_id,
            purpose=purpose,
            visible_keys=visible_keys,
            privacy=privacy,
            tags=tags,
        )
        self._sessions[session.session_id] = session
        self._autosave()
        return session

    def close_session(self, session_id: str) -> ParentSessionRecord:
        session = self._sessions[session_id]
        if session.status == "closed":
            return session
        session.closed_at = _now_iso()
        session.status = "closed"
        self._autosave()
        return session

    def get_session(self, session_id: str) -> Optional[ParentSessionRecord]:
        return self._sessions.get(session_id)

    def require_open_session(self, session_id: str, *, user_id: Optional[str] = None) -> ParentSessionRecord:
        session = self._sessions.get(session_id)
        if session is None:
            raise KeyError(f"Unknown parent session: {session_id}")
        if user_id is not None and session.user_id != user_id:
            raise ValueError(f"Session {session_id} does not belong to user {user_id}")
        if session.status != "open":
            raise ValueError(f"Session {session_id} is not open")
        return session

    def _settle_resolved_binding(
        self,
        *,
        user_id: str,
        key: str,
        resolved_item: ParentMemoryItem,
        tags: Optional[list[str]] = None,
    ) -> None:
        now = _now_iso()
        resolution_tags = set(tags or [])
        resolved_tags = resolution_tags | {"resolved_active"}
        superseded_tags = resolution_tags | {"superseded", "resolved_from_confirmation"}
        changed = False
        for item in self._binding_items(
            user_id=user_id,
            key=key,
            include_retired=True,
            include_private=True,
        ):
            if item.conflict_status == ParentMemoryConflict.RETRACTED:
                continue
            if item.id == resolved_item.id:
                if item.retired or item.conflict_status != ParentMemoryConflict.NONE:
                    changed = True
                item.retired = False
                item.conflict_status = ParentMemoryConflict.NONE
                item.updated_at = now
                item.tags = sorted(set(item.tags) | resolved_tags)
                continue
            if not item.retired or item.conflict_status != ParentMemoryConflict.SUPERSEDED:
                changed = True
            item.retired = True
            item.conflict_status = ParentMemoryConflict.SUPERSEDED
            item.updated_at = now
            item.tags = sorted(set(item.tags) | superseded_tags)
        if changed:
            self._autosave()

    def activate_binding(
        self,
        *,
        user_id: str,
        key: str,
        value: str,
        verification: ParentMemoryVerification = ParentMemoryVerification.USER_CONFIRMED,
        privacy: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        confidence: float = 0.9,
        tags: Optional[list[str]] = None,
        source_session_id: Optional[str] = None,
    ) -> ParentMemoryItem:
        return self.upsert_binding(
            user_id=user_id,
            key=key,
            value=value,
            verification=verification,
            privacy=privacy,
            confidence=confidence,
            tags=tags,
            source_session_id=source_session_id,
        )

    def upsert_binding(
        self,
        *,
        user_id: str,
        key: str,
        value: str,
        verification: ParentMemoryVerification = ParentMemoryVerification.USER_CONFIRMED,
        privacy: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        confidence: float = 0.9,
        tags: Optional[list[str]] = None,
        source_session_id: Optional[str] = None,
    ) -> ParentMemoryItem:
        active = [
            item
            for item in self._items
            if item.user_id == user_id
            and item.kind == ParentMemoryKind.BINDING
            and item.key == key
            and not item.retired
            and item.conflict_status != ParentMemoryConflict.RETRACTED
        ]
        previous_values = [item.value for item in active]

        for item in active:
            if item.value == value:
                item.updated_at = _now_iso()
                item.verification = verification
                item.privacy = privacy
                item.confidence = confidence
                item.tags = sorted(set(item.tags) | set(tags or []))
                if source_session_id:
                    item.source_session_id = source_session_id
                self._autosave()
                if verification != ParentMemoryVerification.INFERRED:
                    self._settle_resolved_binding(
                        user_id=user_id,
                        key=key,
                        resolved_item=item,
                        tags=tags,
                    )
                return item

        self._register_binding_change(
            user_id=user_id,
            key=key,
            new_value=value,
            previous_values=previous_values,
            source="upsert_binding",
            correction=("user_correction" in set(tags or [])),
        )
        for item in active:
            item.retired = True
            item.conflict_status = ParentMemoryConflict.SUPERSEDED
            item.updated_at = _now_iso()

        created = ParentMemoryItem.create(
            user_id=user_id,
            kind=ParentMemoryKind.BINDING,
            key=key,
            value=value,
            verification=verification,
            privacy=privacy,
            confidence=confidence,
            tags=tags,
            source_session_id=source_session_id,
        )
        self._items.append(created)
        self._autosave()
        if verification != ParentMemoryVerification.INFERRED:
            self._settle_resolved_binding(
                user_id=user_id,
                key=key,
                resolved_item=created,
                tags=tags,
            )
        return created

    def supersede_binding(
        self,
        *,
        user_id: str,
        key: str,
        replacement_value: Optional[str] = None,
        verification: ParentMemoryVerification = ParentMemoryVerification.PARENT_VERIFIED,
        privacy: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        confidence: float = 0.85,
        tags: Optional[list[str]] = None,
        source_session_id: Optional[str] = None,
    ) -> dict:
        active = [
            item
            for item in self._binding_items(user_id=user_id, key=key)
            if item.conflict_status != ParentMemoryConflict.RETRACTED
        ]
        previous_values = [item.value for item in active]
        superseded: list[ParentMemoryItem] = []
        for item in active:
            item.retired = True
            item.conflict_status = ParentMemoryConflict.SUPERSEDED
            item.updated_at = _now_iso()
            item.tags = sorted(set(item.tags) | set(tags or []) | {"superseded"})
            superseded.append(item)

        activated = None
        if replacement_value is not None:
            self._register_binding_change(
                user_id=user_id,
                key=key,
                new_value=replacement_value,
                previous_values=previous_values,
                source="supersede_binding",
                correction=("user_correction" in set(tags or [])),
            )
            activated = ParentMemoryItem.create(
                user_id=user_id,
                kind=ParentMemoryKind.BINDING,
                key=key,
                value=replacement_value,
                verification=verification,
                privacy=privacy,
                confidence=confidence,
                tags=sorted(set(tags or []) | {"active"}),
                source_session_id=source_session_id,
            )
            self._items.append(activated)

        if superseded or activated is not None:
            self._autosave()
        if activated is not None and verification != ParentMemoryVerification.INFERRED:
            self._settle_resolved_binding(
                user_id=user_id,
                key=key,
                resolved_item=activated,
                tags=tags,
            )
        return {"superseded": superseded, "activated": activated}

    def seed_unresolved_conflict(
        self,
        *,
        user_id: str,
        key: str,
        candidate_values: list[str],
        verification: ParentMemoryVerification = ParentMemoryVerification.PARENT_VERIFIED,
        privacy: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        confidence: float = 0.7,
        tags: Optional[list[str]] = None,
        source_session_id: Optional[str] = None,
        replace_existing: bool = True,
    ) -> list[ParentMemoryItem]:
        normalized_values = [
            " ".join(str(value).split())
            for value in candidate_values
            if str(value).strip()
        ]
        normalized_values = list(dict.fromkeys(normalized_values))
        if not normalized_values:
            return []

        live = [
            item
            for item in self._binding_items(user_id=user_id, key=key, include_retired=True)
            if not item.retired and item.conflict_status != ParentMemoryConflict.RETRACTED
        ]
        conflict_tags = sorted(set(tags or []) | {"needs_check", "unresolved_conflict_seed"})

        if replace_existing:
            for item in live:
                item.retired = True
                item.conflict_status = ParentMemoryConflict.SUPERSEDED
                item.updated_at = _now_iso()
                item.tags = sorted(set(item.tags) | set(conflict_tags) | {"superseded"})
        else:
            for item in live:
                item.conflict_status = ParentMemoryConflict.NEEDS_CHECK
                item.updated_at = _now_iso()
                item.tags = sorted(set(item.tags) | set(conflict_tags))

        created_items: list[ParentMemoryItem] = []
        for value in normalized_values:
            created = ParentMemoryItem.create(
                user_id=user_id,
                kind=ParentMemoryKind.BINDING,
                key=key,
                value=value,
                verification=verification,
                privacy=privacy,
                confidence=confidence,
                tags=conflict_tags,
                source_session_id=source_session_id,
            )
            created.conflict_status = ParentMemoryConflict.NEEDS_CHECK
            self._items.append(created)
            created_items.append(created)

        if live or created_items:
            self._autosave()
        return created_items

    def promote_user_correction(
        self,
        *,
        user_id: str,
        key: str,
        corrected_value: str,
        previous_value: Optional[str] = None,
        privacy: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        confidence: float = 0.98,
        tags: Optional[list[str]] = None,
        source_session_id: Optional[str] = None,
    ) -> dict:
        correction_tags = sorted(set(tags or []) | {"user_correction", "correction_promoted"})
        active = self._binding_items(user_id=user_id, key=key)
        if previous_value is not None:
            matching_previous = [item for item in active if item.value == previous_value]
            if matching_previous:
                for item in matching_previous:
                    item.retired = True
                    item.conflict_status = ParentMemoryConflict.SUPERSEDED
                    item.updated_at = _now_iso()
                    item.tags = sorted(set(item.tags) | {"superseded", "user_corrected"})
            else:
                self.mark_binding_needs_check(
                    user_id=user_id,
                    key=key,
                    tags=["correction_previous_value_missing"],
                )
        result = self.supersede_binding(
            user_id=user_id,
            key=key,
            replacement_value=corrected_value,
            verification=ParentMemoryVerification.USER_CONFIRMED,
            privacy=privacy,
            confidence=confidence,
            tags=correction_tags,
            source_session_id=source_session_id,
        )
        self._autosave()
        return result

    def retract_binding(
        self,
        *,
        user_id: str,
        key: str,
        value: Optional[str] = None,
        tags: Optional[list[str]] = None,
    ) -> list[ParentMemoryItem]:
        targets = [
            item
            for item in self._binding_items(user_id=user_id, key=key, include_retired=True)
            if value is None or item.value == value
        ]
        retracted: list[ParentMemoryItem] = []
        for item in targets:
            item.retired = True
            item.conflict_status = ParentMemoryConflict.RETRACTED
            item.updated_at = _now_iso()
            item.tags = sorted(set(item.tags) | set(tags or []) | {"retracted"})
            retracted.append(item)
        if retracted:
            self._autosave()
        return retracted

    def mark_binding_needs_check(
        self,
        *,
        user_id: str,
        key: str,
        value: Optional[str] = None,
        tags: Optional[list[str]] = None,
    ) -> list[ParentMemoryItem]:
        targets = [
            item
            for item in self._binding_items(user_id=user_id, key=key)
            if value is None or item.value == value
        ]
        flagged: list[ParentMemoryItem] = []
        for item in targets:
            item.conflict_status = ParentMemoryConflict.NEEDS_CHECK
            item.updated_at = _now_iso()
            item.tags = sorted(set(item.tags) | set(tags or []) | {"needs_check"})
            flagged.append(item)
        if flagged:
            self._autosave()
        return flagged

    def record_session_summary(
        self,
        *,
        user_id: str,
        session_id: str,
        summary: str,
        tags: Optional[list[str]] = None,
        verification: ParentMemoryVerification = ParentMemoryVerification.PARENT_VERIFIED,
        privacy: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        confidence: float = 0.8,
    ) -> ParentMemoryItem:
        created = ParentMemoryItem.create(
            user_id=user_id,
            kind=ParentMemoryKind.SESSION_SUMMARY,
            key=f"session_summary:{session_id}",
            value=summary,
            verification=verification,
            privacy=privacy,
            confidence=confidence,
            tags=tags,
            source_session_id=session_id,
        )
        self._items.append(created)
        self._autosave()
        return created

    def retrieve_bindings(
        self,
        *,
        user_id: str,
        visible_keys: Optional[list[str]] = None,
        include_private: bool = True,
    ) -> list[ParentMemoryItem]:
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
        items.sort(key=lambda item: (item.updated_at, item.created_at), reverse=True)
        self._mark_accessed(items)
        return items

    def resolve_memory_view(
        self,
        *,
        user_id: str,
        visible_keys: Optional[list[str]] = None,
        include_private: bool = True,
        include_resolution_notes: bool = False,
        materialize_resolution_notes: bool = False,
    ) -> ResolvedMemoryView:
        visible = list(visible_keys or [])
        binding_keys = [key for key in visible if key != RECENT_SESSION_SUMMARY_KEY] if visible else None
        if binding_keys is None:
            binding_keys = sorted(
                {
                    item.key
                    for item in self._binding_items(
                        user_id=user_id,
                        include_retired=True,
                        include_private=include_private,
                    )
                }
            )

        view = ResolvedMemoryView()
        accessed: list[ParentMemoryItem] = []

        for key in binding_keys:
            candidates = self._binding_items(
                user_id=user_id,
                key=key,
                include_retired=True,
                include_private=include_private,
            )
            candidates = [
                item for item in candidates if item.conflict_status != ParentMemoryConflict.RETRACTED
            ]
            if not candidates:
                continue

            rule = self._resolution_rule_for_key(key)
            live = [item for item in candidates if not item.retired]
            active = [item for item in live if item.conflict_status == ParentMemoryConflict.NONE]
            superseded = [
                item
                for item in candidates
                if item.retired and item.conflict_status == ParentMemoryConflict.SUPERSEDED
            ]
            primary_pool = active or live or candidates
            if not primary_pool:
                continue

            primary = sorted(primary_pool, key=self._candidate_sort_key, reverse=True)[0]
            view.verification_priority[key] = primary.verification.value
            if superseded:
                view.hidden_superseded[key] = [item.value for item in superseded]

            if self._has_unresolved_conflict(candidates):
                capsule = self.build_unresolved_conflict_capsule(user_id=user_id, key=key)
                view.unresolved_conflicts[key] = (
                    capsule.to_dict()
                    if capsule is not None
                    else {
                        "key": key,
                        "policy": rule.name,
                        "status": ParentMemoryConflict.NEEDS_CHECK.value,
                        "highest_verification": primary.verification.value,
                        "hidden_superseded_count": len(superseded),
                        "recommended_action": "request_confirmation",
                    }
                )
                if include_resolution_notes:
                    note_key = f"{MEMORY_RESOLUTION_PREFIX}{key}"
                    view.resolution_notes[note_key] = (
                        f"status=needs_check; policy={rule.name}; "
                        f"highest_verification={primary.verification.value}; "
                        f"hidden_superseded_count={len(superseded)}; "
                        f"recommended_action=request_confirmation"
                    )
                continue

            view.active_bindings[key] = primary.value
            accessed.append(primary)
            if include_resolution_notes:
                note_key = f"{MEMORY_RESOLUTION_PREFIX}{key}"
                view.resolution_notes[note_key] = (
                    f"status=resolved; policy={rule.name}; "
                    f"verification={primary.verification.value}; "
                    f"hidden_superseded_count={len(superseded)}"
                )

        for key in sorted(view.active_bindings):
            value = view.active_bindings[key]
            view.pre_turn_memory_ops.append(("write", key, value))
            view.materialized_snapshot[key] = value
        if materialize_resolution_notes:
            for key in sorted(view.resolution_notes):
                value = view.resolution_notes[key]
                view.pre_turn_memory_ops.append(("write", key, value))
                view.materialized_snapshot[key] = value

        if not visible or RECENT_SESSION_SUMMARY_KEY in visible:
            summary_text = self.build_recent_session_summary(
                user_id,
                include_private=include_private,
            )
            if summary_text:
                view.pre_turn_memory_ops.append(("write", RECENT_SESSION_SUMMARY_KEY, summary_text))
                view.materialized_snapshot[RECENT_SESSION_SUMMARY_KEY] = summary_text

        self._mark_accessed(accessed)
        return view

    def materialize_pre_turn_memory_ops(
        self,
        *,
        user_id: str,
        visible_keys: Optional[list[str]] = None,
        include_private: bool = True,
        resolution_mode: str = "active_only",
        materialize_resolution_notes: bool = False,
    ) -> list[tuple[str, str, str]]:
        if resolution_mode == "conflict_aware":
            view = self.resolve_memory_view(
                user_id=user_id,
                visible_keys=visible_keys,
                include_private=include_private,
                include_resolution_notes=True,
                materialize_resolution_notes=materialize_resolution_notes,
            )
            return list(view.pre_turn_memory_ops)

        visible = list(visible_keys or [])
        binding_keys = [key for key in visible if key != RECENT_SESSION_SUMMARY_KEY] if visible else None
        bindings = self.retrieve_bindings(
            user_id=user_id,
            visible_keys=binding_keys,
            include_private=include_private,
        )
        ops = [("write", item.key, item.value) for item in bindings]
        if not visible or RECENT_SESSION_SUMMARY_KEY in visible:
            summary_text = self.build_recent_session_summary(
                user_id,
                include_private=include_private,
            )
            if summary_text:
                ops.append(("write", RECENT_SESSION_SUMMARY_KEY, summary_text))
        return ops

    def get_user_memory_snapshot(self, user_id: str, *, include_recent_summary: bool = False) -> dict[str, str]:
        view = self.resolve_memory_view(
            user_id=user_id,
            include_private=True,
            include_resolution_notes=False,
        )
        snapshot = dict(view.active_bindings)
        if include_recent_summary and RECENT_SESSION_SUMMARY_KEY in view.materialized_snapshot:
            snapshot[RECENT_SESSION_SUMMARY_KEY] = view.materialized_snapshot[RECENT_SESSION_SUMMARY_KEY]
        elif include_recent_summary:
            summary_text = self.build_recent_session_summary(user_id)
            if summary_text:
                snapshot[RECENT_SESSION_SUMMARY_KEY] = summary_text
        return snapshot

    def get_binding_history(self, user_id: str, key: str) -> list[ParentMemoryItem]:
        return self._binding_items(user_id=user_id, key=key, include_retired=True)

    def get_user_memory_view(self, user_id: str) -> dict[str, list[dict]]:
        active: list[dict] = []
        needs_check: list[dict] = []
        superseded: list[dict] = []
        retracted: list[dict] = []
        for item in self._binding_items(user_id=user_id, include_retired=True):
            payload = item.to_dict()
            if item.conflict_status == ParentMemoryConflict.RETRACTED:
                retracted.append(payload)
            elif item.conflict_status == ParentMemoryConflict.SUPERSEDED or item.retired:
                superseded.append(payload)
            elif item.conflict_status == ParentMemoryConflict.NEEDS_CHECK:
                needs_check.append(payload)
            else:
                active.append(payload)
        return {
            "active": active,
            "needs_check": needs_check,
            "superseded": superseded,
            "retracted": retracted,
            "churn": self.get_churn_report(user_id),
            "session_summaries": [item.to_dict() for item in self.get_session_summaries(user_id, limit=20)],
        }

    def get_session_summaries(self, user_id: str, limit: int = 5) -> list[ParentMemoryItem]:
        items = [
            item
            for item in self._items
            if item.user_id == user_id
            and item.kind == ParentMemoryKind.SESSION_SUMMARY
            and not item.retired
            and item.conflict_status != ParentMemoryConflict.RETRACTED
        ]
        items.sort(key=lambda item: (item.updated_at, item.created_at), reverse=True)
        return items[:limit]

    def build_recent_session_summary(
        self,
        user_id: str,
        *,
        limit: int = 3,
        include_private: bool = True,
        max_words: int = 72,
    ) -> str:
        binding_keys = sorted(
            {
                item.key
                for item in self._binding_items(
                    user_id=user_id,
                    include_retired=True,
                    include_private=include_private,
                )
                if item.key != RECENT_SESSION_SUMMARY_KEY
            }
        )
        current_binding_digest = ""
        stale_fragments: set[str] = set()
        pending_confirmation_keys: list[str] = []
        if binding_keys:
            current_view = self.resolve_memory_view(
                user_id=user_id,
                visible_keys=binding_keys,
                include_private=include_private,
            )
            current_binding_digest = "; ".join(
                f"{key}={value}" for key, value in sorted(current_view.active_bindings.items())[:3]
            )
            active_fragments = {
                fragment
                for value in current_view.active_bindings.values()
                for fragment in _binding_fragments(value)
            }
            superseded_fragments = {
                fragment
                for values in current_view.hidden_superseded.values()
                for value in values
                for fragment in _binding_fragments(value)
            }
            active_lower = {fragment.lower() for fragment in active_fragments}
            stale_fragments = {
                fragment
                for fragment in superseded_fragments
                if fragment.lower() not in active_lower
            }
            pending_confirmation_keys = sorted(current_view.unresolved_conflicts)[:3]

        items = [
            item
            for item in self.get_session_summaries(user_id, limit=max(limit, 1) * 2)
            if include_private or item.privacy == ParentMemoryPrivacy.SHARED
        ][: max(limit, 1)]
        if not items and not current_binding_digest and not pending_confirmation_keys:
            return ""

        if items:
            self._mark_accessed(items)

        note_word_budget = max(10, (max_words - 12) // max(len(items), 1 if items else 1))
        note_parts = [
            _truncate_words(
                _sanitize_session_note(
                    _extract_session_note(item.value),
                    stale_fragments=stale_fragments,
                ),
                max_words=note_word_budget,
            )
            for item in reversed(items)
        ]
        parts: list[str] = []
        if current_binding_digest:
            parts.append(
                _truncate_words(
                    f"Current bindings: {current_binding_digest}.",
                    max_words=max(12, max_words // 3),
                )
            )
        if pending_confirmation_keys:
            parts.append(
                _truncate_words(
                    f"Pending confirmation: {', '.join(pending_confirmation_keys)}.",
                    max_words=max(8, max_words // 5),
                )
            )
        parts.extend(part for part in note_parts if part)
        return _truncate_words(" | ".join(parts), max_words=max_words)

    @property
    def active_session_count(self) -> int:
        return sum(1 for session in self._sessions.values() if session.status == "open")

    def to_dict(self) -> dict:
        return {
            "items": [item.to_dict() for item in self._items],
            "sessions": [session.to_dict() for session in self._sessions.values()],
            "active_session_count": self.active_session_count,
        }
