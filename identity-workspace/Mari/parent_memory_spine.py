from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional


def _now_iso() -> str:
    return datetime.now().isoformat()


_SAVE_RETRY_COUNT = 4
_SAVE_RETRY_DELAY_SEC = 0.15


class ParentMemoryKind(str, Enum):
    BINDING = "binding"
    SESSION_SUMMARY = "session_summary"


class ParentMemoryVerification(str, Enum):
    USER_CONFIRMED = "user_confirmed"
    PARENT_VERIFIED = "parent_verified"
    INFERRED = "inferred"


class ParentMemoryConflict(str, Enum):
    NONE = "none"
    NEEDS_CHECK = "needs_check"
    SUPERSEDED = "superseded"
    RETRACTED = "retracted"


class ParentMemoryPrivacy(str, Enum):
    PRIVATE = "private"
    SHARED = "shared"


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


class ParentMemorySpine:
    """
    Thin persistent memory layer for the parent runtime.

    It keeps durable bindings and session summaries while allowing child
    sessions to remain disposable.
    """

    def __init__(self, storage_path: Optional[Path] = None, autosave: bool = True):
        self.storage_path = Path(storage_path) if storage_path else None
        self.autosave = autosave
        self._items: list[ParentMemoryItem] = []
        self._sessions: dict[str, ParentSessionRecord] = {}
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
        return json.loads(text)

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
                payload = self._read_payload(candidate)
            except (json.JSONDecodeError, OSError, ValueError) as exc:
                errors.append(f"{candidate.name}: {type(exc).__name__}: {exc}")
                continue
            self._items = [ParentMemoryItem.from_dict(item) for item in payload.get("items", [])]
            sessions = [ParentSessionRecord.from_dict(item) for item in payload.get("sessions", [])]
            self._sessions = {session.session_id: session for session in sessions}
            self.last_loaded_from = str(candidate)
            if candidate != self.storage_path:
                self.last_io_warning = (
                    f"Recovered parent memory spine from fallback file {candidate.name}; "
                    f"primary file {self.storage_path.name} was unreadable."
                )
            else:
                self.last_io_warning = None
            return

        self._items = []
        self._sessions = {}
        self.last_loaded_from = None
        if errors:
            self.last_io_warning = "Parent memory spine load fell back to empty state after unreadable files: " + "; ".join(errors)

    def save(self) -> None:
        if not self.storage_path:
            return
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "items": [item.to_dict() for item in self._items],
            "sessions": [session.to_dict() for session in self._sessions.values()],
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
        session.closed_at = _now_iso()
        session.status = "closed"
        self._autosave()
        return session

    def _binding_items(
        self,
        *,
        user_id: str,
        key: Optional[str] = None,
        include_retired: bool = False,
    ) -> list[ParentMemoryItem]:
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
                return item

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
        superseded: list[ParentMemoryItem] = []
        for item in active:
            item.retired = True
            item.conflict_status = ParentMemoryConflict.SUPERSEDED
            item.updated_at = _now_iso()
            item.tags = sorted(set(item.tags) | set(tags or []) | {"superseded"})
            superseded.append(item)

        activated = None
        if replacement_value is not None:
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
        return {
            "superseded": superseded,
            "activated": activated,
        }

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
        for item in items:
            item.access_count += 1
            item.last_accessed_at = _now_iso()
        if items:
            self._autosave()
        return items

    def materialize_pre_turn_memory_ops(
        self,
        *,
        user_id: str,
        visible_keys: Optional[list[str]] = None,
        include_private: bool = True,
    ) -> list[tuple[str, str, str]]:
        bindings = self.retrieve_bindings(
            user_id=user_id,
            visible_keys=visible_keys,
            include_private=include_private,
        )
        return [("write", item.key, item.value) for item in bindings]

    def get_user_memory_snapshot(
        self,
        user_id: str,
        *,
        include_private: bool = True,
    ) -> dict[str, str]:
        snapshot: dict[str, str] = {}
        for item in self.retrieve_bindings(user_id=user_id, include_private=include_private):
            snapshot[item.key] = item.value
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
            "session_summaries": [item.to_dict() for item in self.get_session_summaries(user_id, limit=20)],
        }

    def list_user_ids(self) -> list[str]:
        return sorted({item.user_id for item in self._items})

    def get_operator_memory_summary(self, user_id: str, *, session_summary_limit: int = 5) -> dict:
        view = self.get_user_memory_view(user_id)
        session_summaries = view["session_summaries"][:session_summary_limit]

        def _compact(items: list[dict]) -> list[dict]:
            return [
                {
                    "key": item["key"],
                    "value": item["value"],
                    "privacy": item["privacy"],
                    "verification": item["verification"],
                    "conflict_status": item["conflict_status"],
                    "updated_at": item["updated_at"],
                    "tags": item["tags"],
                }
                for item in items
            ]

        return {
            "user_id": user_id,
            "storage_path": str(self.storage_path) if self.storage_path else None,
            "counts": {
                "active": len(view["active"]),
                "needs_check": len(view["needs_check"]),
                "superseded": len(view["superseded"]),
                "retracted": len(view["retracted"]),
                "session_summaries": len(session_summaries),
            },
            "active_keys": [item["key"] for item in view["active"]],
            "needs_check_keys": [item["key"] for item in view["needs_check"]],
            "superseded_keys": [item["key"] for item in view["superseded"]],
            "retracted_keys": [item["key"] for item in view["retracted"]],
            "active": _compact(view["active"]),
            "needs_check": _compact(view["needs_check"]),
            "superseded": _compact(view["superseded"]),
            "retracted": _compact(view["retracted"]),
            "recent_session_summaries": [
                {
                    "key": item["key"],
                    "value": item["value"],
                    "privacy": item["privacy"],
                    "updated_at": item["updated_at"],
                    "tags": item["tags"],
                }
                for item in session_summaries
            ],
            "last_io_warning": self.last_io_warning,
            "last_loaded_from": self.last_loaded_from,
        }

    def get_session_summaries(self, user_id: str, limit: int = 5) -> list[ParentMemoryItem]:
        items = [
            item
            for item in self._items
            if item.user_id == user_id and item.kind == ParentMemoryKind.SESSION_SUMMARY
        ]
        items.sort(key=lambda item: (item.updated_at, item.created_at), reverse=True)
        return items[:limit]

    @property
    def active_session_count(self) -> int:
        return sum(1 for session in self._sessions.values() if session.status == "open")

    def to_dict(self) -> dict:
        return {
            "items": [item.to_dict() for item in self._items],
            "sessions": [session.to_dict() for session in self._sessions.values()],
            "active_session_count": self.active_session_count,
        }
