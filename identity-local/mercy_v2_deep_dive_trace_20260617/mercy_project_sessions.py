"""Explicit project-room persistence for Mercy v2.

This layer sits above the spine's turn-level child sessions. It keeps one
active project room at a time for the web/server flow while preserving a
separate long-lived organism identity.
"""

from __future__ import annotations

import json
import os
import shutil
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

from mercy_memory_spine import MercyMemorySpine

DEFAULT_PROJECT_SESSIONS_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "runtime_state",
    "project_sessions.json",
)
DEFAULT_PROJECT_SPINES_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "runtime_state",
    "project_spines",
)
PROJECT_BRIEF_EXTRA_KEY = "project_brief"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _default_project_spine_path(project_session_id: str) -> str:
    return os.path.join(DEFAULT_PROJECT_SPINES_DIR, f"{project_session_id}.json")


def _clean_list(items: Iterable[Any]) -> List[Any]:
    out: List[Any] = []
    for item in items:
        if item not in out:
            out.append(item)
    return out


@dataclass
class ProjectBrief:
    current_goal: str = ""
    clarification_transcript: List[Dict[str, Any]] = field(default_factory=list)
    clarified_spec: Dict[str, Any] = field(default_factory=dict)
    discovery_packet: Dict[str, Any] = field(default_factory=dict)
    source_manifest: List[Dict[str, Any]] = field(default_factory=list)
    active_acceptance_contract: List[Dict[str, Any]] = field(default_factory=list)
    latest_preview_refs: Dict[str, Any] = field(default_factory=dict)
    latest_validation: Dict[str, Any] = field(default_factory=dict)
    accepted_outputs: List[Dict[str, Any]] = field(default_factory=list)
    held_conflicts: List[Dict[str, Any]] = field(default_factory=list)
    failed_checkpoints: List[Dict[str, Any]] = field(default_factory=list)
    recent_result: Dict[str, Any] = field(default_factory=dict)
    parent_loop_state: Dict[str, Any] = field(default_factory=dict)
    contract_revision_events: List[Dict[str, Any]] = field(default_factory=list)
    last_updated_at: str = ""

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "ProjectBrief":
        item = cls(**dict(payload or {}))
        item.last_updated_at = str(item.last_updated_at or "")
        return item


@dataclass
class ProjectSessionRecord:
    project_session_id: str
    base_user_id: str
    project_user_id: str
    project_spine_path: str
    title: str
    status: str
    created_at: str
    updated_at: str
    forked_from: str = ""
    current_workdir: str = ""
    last_lane: str = ""
    summary: str = ""

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "ProjectSessionRecord":
        item = dict(payload or {})
        project_session_id = str(item.get("project_session_id", "") or "")
        item.setdefault("project_spine_path", _default_project_spine_path(project_session_id))
        return cls(**item)


class ProjectSessionStore:
    def __init__(self, path: str = DEFAULT_PROJECT_SESSIONS_PATH) -> None:
        self.path = path
        self.active_project_session_id: str = ""
        self.global_preferences: Dict[str, Any] = {}
        self.sessions: List[ProjectSessionRecord] = []
        self.briefs: Dict[str, ProjectBrief] = {}
        self._load()

    def _ensure_parent(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        os.makedirs(DEFAULT_PROJECT_SPINES_DIR, exist_ok=True)

    def _default_payload(self) -> Dict[str, Any]:
        return {
            "active_project_session_id": "",
            "global_preferences": {},
            "sessions": [],
        }

    def _load(self) -> None:
        if not os.path.exists(self.path):
            self._ensure_parent()
            self._persist()
            return
        try:
            with open(self.path, encoding="utf-8") as fh:
                payload = json.load(fh)
        except (OSError, json.JSONDecodeError):
            payload = self._default_payload()
        self.active_project_session_id = str(payload.get("active_project_session_id", "") or "")
        self.global_preferences = dict(payload.get("global_preferences") or {})
        self.sessions = [
            ProjectSessionRecord.from_dict(item)
            for item in list(payload.get("sessions") or [])
        ]
        self.briefs = {
            str(key): ProjectBrief.from_dict(value)
            for key, value in dict(payload.get("briefs") or {}).items()
        }

    def _persist(self) -> None:
        self._ensure_parent()
        payload = {
            "active_project_session_id": self.active_project_session_id,
            "global_preferences": self.global_preferences,
            "sessions": [asdict(item) for item in self.sessions],
        }
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)

    def _brief_from_spine(self, record: ProjectSessionRecord) -> Optional[ProjectBrief]:
        path = str(record.project_spine_path or "")
        if not path or not os.path.exists(path):
            return None
        try:
            spine = MercyMemorySpine(path)
        except (OSError, json.JSONDecodeError):
            return None
        payload = dict(spine.extra_state.get(PROJECT_BRIEF_EXTRA_KEY) or {})
        if not payload:
            return None
        return ProjectBrief.from_dict(payload)

    def _write_brief_to_spine(self, record: ProjectSessionRecord, brief: ProjectBrief) -> None:
        spine = MercyMemorySpine(record.project_spine_path)
        spine.extra_state[PROJECT_BRIEF_EXTRA_KEY] = asdict(brief)
        spine._persist()

    def _session(self, project_session_id: str) -> Optional[ProjectSessionRecord]:
        target = str(project_session_id or "")
        for item in self.sessions:
            if item.project_session_id == target:
                return item
        return None

    def get(self, project_session_id: str) -> Optional[ProjectSessionRecord]:
        return self._session(project_session_id)

    def session_for_project_user(self, project_user_id: str) -> Optional[ProjectSessionRecord]:
        target = str(project_user_id or "")
        if not target:
            return None
        for item in self.sessions:
            if item.project_user_id == target:
                return item
        return None

    def require(self, project_session_id: str) -> ProjectSessionRecord:
        record = self._session(project_session_id)
        if record is None:
            raise KeyError(f"unknown project session: {project_session_id}")
        return record

    def list_sessions(self) -> List[ProjectSessionRecord]:
        return list(self.sessions)

    def get_brief(self, project_session_id: str) -> ProjectBrief:
        record = self.require(project_session_id)
        from_spine = self._brief_from_spine(record)
        if from_spine is not None:
            self.briefs[record.project_session_id] = from_spine
            return from_spine
        brief = self.briefs.setdefault(str(project_session_id), ProjectBrief())
        if not brief.last_updated_at:
            brief.last_updated_at = _utc_now()
        self._write_brief_to_spine(record, brief)
        return brief

    def set_global_preference(self, key: str, value: Any) -> None:
        self.global_preferences[str(key)] = value
        self._persist()

    def create_session(
        self,
        *,
        base_user_id: str,
        title: str,
        current_workdir: str = "",
        summary: str = "",
        select: bool = True,
    ) -> ProjectSessionRecord:
        now = _utc_now()
        project_session_id = _new_id("project")
        record = ProjectSessionRecord(
            project_session_id=project_session_id,
            base_user_id=str(base_user_id or "default_user"),
            project_user_id=_new_id("project_user"),
            project_spine_path=_default_project_spine_path(project_session_id),
            title=str(title or "Untitled Project").strip() or "Untitled Project",
            status="active",
            created_at=now,
            updated_at=now,
            current_workdir=str(current_workdir or ""),
            summary=str(summary or ""),
        )
        self.sessions.append(record)
        brief = ProjectBrief(last_updated_at=now)
        self.briefs[project_session_id] = brief
        self._write_brief_to_spine(record, brief)
        if select:
            self.active_project_session_id = project_session_id
        self._persist()
        return record

    def select_session(self, project_session_id: str) -> ProjectSessionRecord:
        record = self.require(project_session_id)
        if record.status != "archived":
            record.status = "active"
        record.updated_at = _utc_now()
        self.active_project_session_id = record.project_session_id
        self._persist()
        return record

    def archive_session(self, project_session_id: str) -> ProjectSessionRecord:
        record = self.require(project_session_id)
        record.status = "archived"
        record.updated_at = _utc_now()
        if self.active_project_session_id == record.project_session_id:
            self.active_project_session_id = ""
        self._persist()
        return record

    def fork_session(
        self,
        project_session_id: str,
        *,
        title: str = "",
        select: bool = True,
    ) -> ProjectSessionRecord:
        parent = self.require(project_session_id)
        now = _utc_now()
        child = ProjectSessionRecord(
            project_session_id=_new_id("project"),
            base_user_id=parent.base_user_id,
            project_user_id=_new_id("project_user"),
            project_spine_path="",
            title=str(title or f"{parent.title} (Fork)").strip(),
            status="active",
            created_at=now,
            updated_at=now,
            forked_from=parent.project_session_id,
            current_workdir=parent.current_workdir,
            last_lane=parent.last_lane,
            summary=parent.summary,
        )
        child.project_spine_path = _default_project_spine_path(child.project_session_id)
        parent_brief = self.get_brief(project_session_id)
        brief_copy = ProjectBrief.from_dict(asdict(parent_brief))
        brief_copy.latest_preview_refs = {}
        brief_copy.recent_result = {}
        brief_copy.last_updated_at = now
        if parent.project_spine_path and os.path.exists(parent.project_spine_path):
            os.makedirs(os.path.dirname(child.project_spine_path), exist_ok=True)
            shutil.copyfile(parent.project_spine_path, child.project_spine_path)
        self.sessions.append(child)
        self.briefs[child.project_session_id] = brief_copy
        self._write_brief_to_spine(child, brief_copy)
        if select:
            self.active_project_session_id = child.project_session_id
        self._persist()
        return child

    def update_session(
        self,
        project_session_id: str,
        *,
        current_workdir: Optional[str] = None,
        last_lane: Optional[str] = None,
        summary: Optional[str] = None,
        status: Optional[str] = None,
        title: Optional[str] = None,
    ) -> ProjectSessionRecord:
        record = self.require(project_session_id)
        if current_workdir is not None:
            record.current_workdir = str(current_workdir or "")
        if last_lane is not None:
            record.last_lane = str(last_lane or "")
        if summary is not None:
            record.summary = str(summary or "")
        if status is not None:
            record.status = str(status or record.status)
        if title is not None and str(title or "").strip():
            record.title = str(title).strip()
        record.updated_at = _utc_now()
        self._persist()
        return record

    def update_brief(self, project_session_id: str, **changes: Any) -> ProjectBrief:
        record = self.require(project_session_id)
        brief = self.get_brief(project_session_id)
        for key, value in changes.items():
            if not hasattr(brief, key):
                continue
            setattr(brief, key, value)
        brief.last_updated_at = _utc_now()
        self.briefs[record.project_session_id] = brief
        self._write_brief_to_spine(record, brief)
        self._persist()
        return brief

    def merge_brief(self, project_session_id: str, **changes: Any) -> ProjectBrief:
        record = self.require(project_session_id)
        brief = self.get_brief(project_session_id)
        for key, value in changes.items():
            if not hasattr(brief, key):
                continue
            current = getattr(brief, key)
            if isinstance(current, dict):
                merged = dict(current)
                merged.update(dict(value or {}))
                setattr(brief, key, merged)
            elif isinstance(current, list):
                setattr(brief, key, list(value or []))
            else:
                setattr(brief, key, value)
        brief.last_updated_at = _utc_now()
        self.briefs[record.project_session_id] = brief
        self._write_brief_to_spine(record, brief)
        self._persist()
        return brief

    def active_session(self) -> Optional[ProjectSessionRecord]:
        if not self.active_project_session_id:
            return None
        return self._session(self.active_project_session_id)

    def summarize_brief(self, project_session_id: str) -> str:
        record = self.require(project_session_id)
        brief = self.get_brief(project_session_id)
        fragments: List[str] = []
        if brief.current_goal:
            fragments.append(brief.current_goal[:120])
        if record.last_lane:
            fragments.append(f"lane={record.last_lane}")
        validation = dict(brief.latest_validation or {})
        if validation:
            status = str(
                validation.get("validation_status")
                or validation.get("status")
                or validation.get("overall_status")
                or ""
            ).strip()
            if status:
                fragments.append(f"validation={status}")
        if brief.failed_checkpoints:
            fragments.append(f"failed_checkpoints={len(brief.failed_checkpoints)}")
        if brief.source_manifest:
            fragments.append(f"sources={len(brief.source_manifest)}")
        return " | ".join(_clean_list(fragments))

    def session_payload(self, project_session_id: str) -> Dict[str, Any]:
        record = self.require(project_session_id)
        brief = self.get_brief(project_session_id)
        return {
            **asdict(record),
            "brief": asdict(brief),
            "active": record.project_session_id == self.active_project_session_id,
        }

    def list_payload(self) -> Dict[str, Any]:
        sessions = []
        for item in self.sessions:
            sessions.append(self.session_payload(item.project_session_id))
        return {
            "active_project_session_id": self.active_project_session_id,
            "global_preferences": dict(self.global_preferences),
            "project_sessions": sessions,
        }
