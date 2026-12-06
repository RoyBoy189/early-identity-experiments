"""Scoped spine routing for Mercy project rooms.

One organism spine stores only organism-level state such as dispositions. Each
project room gets its own physical project spine file for project-local memory,
audits, previews, and trace state.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, Dict, Iterable, List, Optional

from mercy_memory_spine import MercyMemorySpine
from mercy_project_sessions import ProjectSessionRecord, ProjectSessionStore


class ScopedSpineRouter:
    def __init__(
        self,
        *,
        project_sessions: ProjectSessionStore,
        organism_path: str,
        organism_spine: MercyMemorySpine | None = None,
    ) -> None:
        self.project_sessions = project_sessions
        self.organism_spine = organism_spine or MercyMemorySpine(organism_path)
        self._project_spines: Dict[str, MercyMemorySpine] = {}

    def scope(self, *, user_id: str = "", project_session_id: str = "") -> "ScopedSpineView":
        return ScopedSpineView(self, default_user_id=str(user_id or ""), default_project_session_id=str(project_session_id or ""))

    def _session(self, *, user_id: str = "", project_session_id: str = "") -> Optional[ProjectSessionRecord]:
        if project_session_id:
            return self.project_sessions.get(project_session_id)
        if user_id:
            return self.project_sessions.session_for_project_user(user_id)
        return None

    def _project_spine(self, session: ProjectSessionRecord) -> MercyMemorySpine:
        path = str(session.project_spine_path or "")
        if path not in self._project_spines:
            self._project_spines[path] = MercyMemorySpine(path)
        spine = self._project_spines[path]
        brief_payload = asdict(self.project_sessions.get_brief(session.project_session_id))
        if dict(spine.extra_state.get("project_brief") or {}) != brief_payload:
            spine.extra_state["project_brief"] = brief_payload
            spine._persist()
        return spine

    def target_spine(self, *, user_id: str = "", project_session_id: str = "") -> MercyMemorySpine:
        session = self._session(user_id=user_id, project_session_id=project_session_id)
        if session is None:
            return self.organism_spine
        return self._project_spine(session)

    def organism_user_id(self, *, user_id: str = "", project_session_id: str = "") -> str:
        session = self._session(user_id=user_id, project_session_id=project_session_id)
        if session is None:
            return str(user_id or "")
        return str(session.base_user_id or user_id or "")

    def find_spine_for_session_id(self, session_id: str, fallback: MercyMemorySpine | None = None) -> MercyMemorySpine:
        for spine in [fallback, self.organism_spine, *self._project_spines.values()]:
            if spine is None:
                continue
            if any(record.session_id == session_id for record in spine.sessions):
                return spine
        return fallback or self.organism_spine

    def find_spine_for_marker_id(self, marker_id: str, fallback: MercyMemorySpine | None = None) -> MercyMemorySpine:
        for spine in [fallback, self.organism_spine, *self._project_spines.values()]:
            if spine is None:
                continue
            if any(marker.marker_id == marker_id for marker in spine.trace_markers):
                return spine
        return fallback or self.organism_spine


class ScopedSpineView:
    def __init__(self, router: ScopedSpineRouter, *, default_user_id: str = "", default_project_session_id: str = "") -> None:
        self.router = router
        self.default_user_id = str(default_user_id or "")
        self.default_project_session_id = str(default_project_session_id or "")

    def _user(self, user_id: str | None = None) -> str:
        return str(self.default_user_id if user_id in (None, "") else user_id)

    def _project(self, project_session_id: str | None = None) -> str:
        return str(self.default_project_session_id if project_session_id in (None, "") else project_session_id)

    def _route(self, *, user_id: str | None = None, project_session_id: str | None = None) -> MercyMemorySpine:
        return self.router.target_spine(user_id=self._user(user_id), project_session_id=self._project(project_session_id))

    @property
    def path(self) -> str:
        return self._route().path

    @property
    def bindings(self):
        return self._route().bindings

    @property
    def sessions(self):
        return self._route().sessions

    @property
    def correction_events(self):
        return self._route().correction_events

    @property
    def turn_audits(self):
        return self._route().turn_audits

    @property
    def turn_links(self):
        return self._route().turn_links

    @property
    def shadow_traffic(self):
        return self._route().shadow_traffic

    @property
    def trace_markers(self):
        return self._route().trace_markers

    def disposition_view(self, user_id: str, axis: str):
        organism_user_id = self.router.organism_user_id(user_id=self._user(user_id), project_session_id=self._project())
        return self.router.organism_spine.disposition_view(organism_user_id, axis)

    def record_disposition_evidence(self, user_id: str, axis: str, **kwargs: Any):
        organism_user_id = self.router.organism_user_id(user_id=self._user(user_id), project_session_id=self._project())
        return self.router.organism_spine.record_disposition_evidence(organism_user_id, axis, **kwargs)

    def apply_trace_detections(self, user_id: str, present: Iterable[Any], *, detector_version: int):
        return self._route(user_id=user_id).apply_trace_detections(self._user(user_id), present, detector_version=detector_version)

    def acknowledge_trace_marker(self, marker_id: str):
        spine = self.router.find_spine_for_marker_id(marker_id, fallback=self._route())
        return spine.acknowledge_trace_marker(marker_id)

    def trace_markers_view(self, user_id: str):
        return self._route(user_id=user_id).trace_markers_view(self._user(user_id))

    def known_keys(self, user_id: str) -> List[str]:
        return self._route(user_id=user_id).known_keys(self._user(user_id))

    def all_bindings(self, user_id: str):
        return self._route(user_id=user_id).all_bindings(self._user(user_id))

    def history_view(self, user_id: str, key: str):
        return self._route(user_id=user_id).history_view(self._user(user_id), key)

    def belief_view(self, user_id: str):
        return self._route(user_id=user_id).belief_view(self._user(user_id))

    def status_view(self, user_id: str, loaded_files: Optional[List[str]] = None):
        return self._route(user_id=user_id).status_view(self._user(user_id), loaded_files)

    def project_to_memory_store(self, user_id: str, visible_keys: List[str], include_private: bool):
        return self._route(user_id=user_id).project_to_memory_store(self._user(user_id), visible_keys, include_private)

    def open_child_session(
        self,
        user_id: str,
        purpose: str,
        visible_keys: List[str],
        surface: str,
        loaded_files: List[str],
        project_session_id: Optional[str] = None,
    ):
        return self._route(user_id=user_id, project_session_id=project_session_id).open_child_session(
            self._user(user_id),
            purpose,
            visible_keys,
            surface,
            loaded_files,
            project_session_id=self._project(project_session_id),
        )

    def persist_completed_turn(self, user_id: str, session_id: str, turn_audit_ref: str) -> None:
        spine = self.router.find_spine_for_session_id(session_id, fallback=self._route(user_id=user_id))
        return spine.persist_completed_turn(self._user(user_id), session_id, turn_audit_ref)

    def close_child_session(self, session_id: str) -> None:
        spine = self.router.find_spine_for_session_id(session_id, fallback=self._route())
        return spine.close_child_session(session_id)

    def record_turn_audit(self, payload: Dict[str, Any]) -> str:
        session_id = str(payload.get("session_id", "") or "")
        user_id = str(payload.get("user_id", "") or self.default_user_id)
        project_session_id = str(payload.get("project_session_id", "") or self.default_project_session_id)
        spine = self.router.find_spine_for_session_id(session_id, fallback=self._route(user_id=user_id, project_session_id=project_session_id))
        return spine.record_turn_audit(payload)

    def record_shadow_traffic(self, payload: Dict[str, Any]) -> str:
        session_id = str(payload.get("session_id", "") or "")
        user_id = str(payload.get("user_id", "") or self.default_user_id)
        project_session_id = str(payload.get("project_session_id", "") or self.default_project_session_id)
        spine = self.router.find_spine_for_session_id(session_id, fallback=self._route(user_id=user_id, project_session_id=project_session_id))
        return spine.record_shadow_traffic(payload)

    def clear_user(self, user_id: str) -> None:
        return self._route(user_id=user_id).clear_user(self._user(user_id))

    def retract_key(self, user_id: str, key: str, **kwargs: Any):
        return self._route(user_id=user_id).retract_key(self._user(user_id), key, **kwargs)

    def apply_governed_result(self, user_id: str, pre_memory, post_memory, turn_meta: Dict[str, Any]):
        return self._route(user_id=user_id).apply_governed_result(self._user(user_id), pre_memory, post_memory, turn_meta)
