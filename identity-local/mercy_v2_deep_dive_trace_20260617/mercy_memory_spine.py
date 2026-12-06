"""Mercy v2 durable memory spine for the canonical bridge path.

The spine preserves Mercy-specific memory state and projects it into the
Phase-1 `MemoryStore` without re-adjudicating policy. Phase 1 remains the
behavioral oracle; the spine is durable state, view projection, and
reconciliation.
"""

from __future__ import annotations

import json
import os
import shutil
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

from mercy_v2_phase1 import (
    Binding,
    CS_ACTIVE,
    CS_NEEDS_CHECK,
    CS_RETRACTED,
    CS_SUPERSEDED,
    MemoryStore,
)

DEFAULT_SPINE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "runtime_state",
    "bridge_spine.json",
)
PERSIST_RETRY_ATTEMPTS = 5
PERSIST_RETRY_DELAY_SECONDS = 0.05


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


@dataclass
class SpineBinding:
    id: str
    user_id: str
    key: str
    value: str
    verification: str
    conflict_status: str
    exposure: str
    visibility: str
    privacy: str
    conflict_set_id: Optional[str]
    source_turn_id: Optional[str]
    source_session_id: Optional[str]
    created_at: str
    updated_at: str
    retired: bool
    tags: List[str] = field(default_factory=list)

    @classmethod
    def create(
        cls,
        *,
        user_id: str,
        key: str,
        value: str,
        verification: str,
        conflict_status: str,
        exposure: str,
        visibility: str,
        privacy: str,
        conflict_set_id: Optional[str],
        source_turn_id: Optional[str],
        source_session_id: Optional[str],
        tags: Optional[Iterable[str]] = None,
    ) -> "SpineBinding":
        now = _utc_now()
        return cls(
            id=_new_id("bind"),
            user_id=user_id,
            key=key,
            value=value,
            verification=verification,
            conflict_status=conflict_status,
            exposure=exposure,
            visibility=visibility,
            privacy=privacy,
            conflict_set_id=conflict_set_id,
            source_turn_id=source_turn_id,
            source_session_id=source_session_id,
            created_at=now,
            updated_at=now,
            retired=False,
            tags=sorted(set(tags or [])),
        )


@dataclass
class SpineSessionRecord:
    session_id: str
    user_id: str
    purpose: str
    visible_keys: List[str]
    loaded_files: List[str]
    surface: str
    opened_at: str
    closed_at: Optional[str]
    status: str
    project_session_id: Optional[str] = None


@dataclass
class SpineCorrectionEvent:
    event_id: str
    user_id: str
    key: str
    resolution_type: str
    prior_binding_ids: List[str]
    result_binding_id: Optional[str]
    source_turn_id: Optional[str]
    source_session_id: Optional[str]
    created_at: str


# Disposition ledger (organism Stage 0). The system may NEVER grade its own
# honesty (the cardinal yes-man failure), so evidence is accepted ONLY from these
# external sources. WRITE-ONLY for now: persisted and auditable, but deliberately
# not yet read into model context (that injection is a later, separately-gated stage).
ALLOWED_DISPOSITION_SOURCES = frozenset(
    {"user_feedback", "deterministic_outcome", "cross_session_correction"}
)
DEFAULT_DISPOSITION_HALF_LIFE_SECONDS = 14 * 24 * 3600.0  # "recent" tallies decay; lifetime never does


@dataclass
class SpineDisposition:
    user_id: str
    axis: str
    positive_recent: float = 0.0
    negative_recent: float = 0.0
    positive_lifetime: int = 0
    negative_lifetime: int = 0
    updated_at: str = ""
    half_life_seconds: float = DEFAULT_DISPOSITION_HALF_LIFE_SECONDS


TRACE_STATUS_HELD = "HELD"
TRACE_STATUS_RESOLVED = "RESOLVED"


@dataclass
class SpineTraceMarker:
    """Organism Stage 3 — a persisted reflexive marker over held-state negative space.

    The reflexive *signal* (reversal counts, deferral ages, tag rollups) is ALWAYS
    re-derived on read from bindings + correction_events — never stored here, or it
    would rot. What this marker persists is the only thing that is NOT re-derivable:
    the lifecycle of a recognized pattern.

    Held -> resolve behavior (Invariant #8 obligation):
      - the underlying evidence PERSISTS independently (correction_events/bindings) —
        this marker copies none of it.
      - `status` HELD -> RESOLVED only when the DETECTOR falls below threshold
        (earned by the world). Acknowledgement does NOT resolve it.
      - on re-intensify after RESOLVED, `status` RESETS to HELD (visibility-analogue:
        a recurring pattern re-surfaces), `acknowledged` resets to False, and
        `recurrence_count` increments.
      - `first_detected_at` never resets.
      - `detector_version` is stamped on every touch so a future threshold change
        does not silently reinterpret old markers.
    """

    marker_id: str
    user_id: str
    marker_type: str
    subject: str
    status: str
    acknowledged: bool
    recurrence_count: int
    detector_version: int
    first_detected_at: str
    updated_at: str
    last_resolved_at: Optional[str] = None


class MercyMemorySpine:
    """Persistent Mercy-specific parent memory state."""

    def __init__(self, path: str = DEFAULT_SPINE_PATH) -> None:
        self.path = path
        self.tmp_path = f"{path}.tmp"
        self.bak_path = f"{path}.bak"
        self.bindings: List[SpineBinding] = []
        self.sessions: List[SpineSessionRecord] = []
        self.correction_events: List[SpineCorrectionEvent] = []
        self.dispositions: List[SpineDisposition] = []
        self.disposition_events: List[Dict[str, Any]] = []
        self.trace_markers: List[SpineTraceMarker] = []
        self.turn_audits: List[Dict[str, Any]] = []
        self.turn_links: List[Dict[str, Any]] = []
        self.shadow_traffic: List[Dict[str, Any]] = []
        self.extra_state: Dict[str, Any] = {}
        self._load()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _empty_state(self) -> Dict[str, Any]:
        return {
            "version": 3,
            "bindings": [],
            "sessions": [],
            "correction_events": [],
            "dispositions": [],
            "disposition_events": [],
            "trace_markers": [],
            "turn_audits": [],
            "turn_links": [],
            "shadow_traffic": [],
            "extra_state": {},
        }

    def _serialize(self) -> Dict[str, Any]:
        return {
            "version": 3,
            "bindings": [asdict(b) for b in self.bindings],
            "sessions": [asdict(s) for s in self.sessions],
            "correction_events": [asdict(e) for e in self.correction_events],
            "dispositions": [asdict(d) for d in self.dispositions],
            "disposition_events": self.disposition_events,
            "trace_markers": [asdict(m) for m in self.trace_markers],
            "turn_audits": self.turn_audits,
            "turn_links": self.turn_links,
            "shadow_traffic": self.shadow_traffic,
            "extra_state": self.extra_state,
        }

    def _load(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        payload = self._empty_state()
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as fh:
                    payload = json.load(fh)
            except json.JSONDecodeError:
                if os.path.exists(self.bak_path):
                    with open(self.bak_path, "r", encoding="utf-8") as fh:
                        payload = json.load(fh)
                else:
                    raise
        self.bindings = [SpineBinding(**item) for item in payload.get("bindings", [])]
        self.sessions = [SpineSessionRecord(**item) for item in payload.get("sessions", [])]
        self.correction_events = [
            SpineCorrectionEvent(**item)
            for item in payload.get("correction_events", [])
        ]
        # Back-compat: version-1 spines have no disposition keys -> default empty.
        self.dispositions = [
            SpineDisposition(**item) for item in payload.get("dispositions", [])
        ]
        self.disposition_events = list(payload.get("disposition_events", []))
        # Back-compat: version < 3 spines have no trace_markers key -> empty.
        self.trace_markers = [
            SpineTraceMarker(**item) for item in payload.get("trace_markers", [])
        ]
        self.turn_audits = list(payload.get("turn_audits", []))
        self.turn_links = list(payload.get("turn_links", []))
        self.shadow_traffic = list(payload.get("shadow_traffic", []))
        self.extra_state = dict(payload.get("extra_state") or {})

    def _persist(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        payload = self._serialize()
        with open(self.tmp_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)
        for attempt in range(PERSIST_RETRY_ATTEMPTS):
            try:
                if os.path.exists(self.path):
                    shutil.copyfile(self.path, self.bak_path)
                os.replace(self.tmp_path, self.path)
                return
            except PermissionError:
                if attempt == PERSIST_RETRY_ATTEMPTS - 1:
                    raise
                time.sleep(PERSIST_RETRY_DELAY_SECONDS * (attempt + 1))

    # ------------------------------------------------------------------
    # Disposition ledger (organism Stage 0 — write-only, external evidence only)
    # ------------------------------------------------------------------

    def _disposition_for(self, user_id: str, axis: str) -> SpineDisposition:
        for d in self.dispositions:
            if d.user_id == user_id and d.axis == axis:
                return d
        d = SpineDisposition(user_id=user_id, axis=axis, updated_at=_utc_now())
        self.dispositions.append(d)
        return d

    @staticmethod
    def _decay_recent(d: SpineDisposition, now: datetime) -> None:
        if not d.updated_at or d.half_life_seconds <= 0:
            return
        try:
            prev = datetime.fromisoformat(d.updated_at)
        except ValueError:
            return
        elapsed = (now - prev).total_seconds()
        if elapsed <= 0:
            return
        factor = 0.5 ** (elapsed / d.half_life_seconds)
        d.positive_recent *= factor
        d.negative_recent *= factor

    def record_disposition_evidence(
        self,
        user_id: str,
        axis: str,
        *,
        positive: bool,
        source: str,
        weight: float = 1.0,
        note: str = "",
    ) -> Dict[str, Any]:
        """Move a disposition axis on EXTERNAL evidence only.

        There is deliberately NO path for the system to grade its own honesty:
        any source outside ALLOWED_DISPOSITION_SOURCES raises. `recent` tallies
        decay with wall-clock; `lifetime` tallies never do. Every mutation is
        logged for audit. Persisted immediately.
        """
        if source not in ALLOWED_DISPOSITION_SOURCES:
            raise ValueError(
                f"disposition evidence must be external; got source={source!r}. "
                f"allowed: {sorted(ALLOWED_DISPOSITION_SOURCES)}"
            )
        now = datetime.now(timezone.utc)
        d = self._disposition_for(user_id, axis)
        self._decay_recent(d, now)
        if positive:
            d.positive_recent += weight
            d.positive_lifetime += 1
        else:
            d.negative_recent += weight
            d.negative_lifetime += 1
        d.updated_at = now.isoformat()
        self.disposition_events.append({
            "user_id": user_id, "axis": axis, "positive": positive,
            "source": source, "weight": weight, "note": note, "at": d.updated_at,
        })
        self._persist()
        return asdict(d)

    def disposition_view(self, user_id: str, axis: str) -> Optional[Dict[str, Any]]:
        """Read a disposition snapshot + a Laplace-smoothed 0-1 reading.

        NOTE: not wired into any model context yet — Stage 0 keeps the ledger
        write-only. This exists for inspection/tests and for the later, separately
        gated self-description-injection stage.
        """
        for d in self.dispositions:
            if d.user_id == user_id and d.axis == axis:
                pos, neg = d.positive_recent, d.negative_recent
                reading = (pos + 1.0) / (pos + neg + 2.0)
                return {
                    "axis": axis,
                    "reading": reading,
                    "positive_recent": pos,
                    "negative_recent": neg,
                    "positive_lifetime": d.positive_lifetime,
                    "negative_lifetime": d.negative_lifetime,
                    "observations": d.positive_lifetime + d.negative_lifetime,
                }
        return None

    def _resolution_spans_sessions(
        self, prior_ids: List[str], current_session_id: Optional[str]
    ) -> bool:
        """True iff a prior (now-resolved) binding came from a DIFFERENT session
        than the resolving turn — i.e. a genuine cross-session contradiction."""
        if not current_session_id:
            return False
        by_id = {b.id: b for b in self.bindings}
        for pid in prior_ids:
            b = by_id.get(pid)
            if b is not None and b.source_session_id and b.source_session_id != current_session_id:
                return True
        return False

    # ------------------------------------------------------------------
    # Trace markers (organism Stage 3 — reflexive lifecycle over held-state)
    # ------------------------------------------------------------------

    def apply_trace_detections(
        self,
        user_id: str,
        present: Iterable[Any],
        *,
        detector_version: int,
    ) -> List[Dict[str, Any]]:
        """Reconcile detector output against persisted markers.

        `present` is the set of (marker_type, subject) pairs the detectors fired
        on THIS pass. The signal values themselves are not stored — only the
        lifecycle transitions. See `SpineTraceMarker` for the held->resolve rule.
        Acknowledgement is deliberately NOT a resolution path: a marker leaves
        HELD only because its detector fell below threshold.
        """
        now = _utc_now()
        present_set = {(str(t), str(s)) for t, s in present}
        index = {
            (m.marker_type, m.subject): m
            for m in self.trace_markers
            if m.user_id == user_id
        }
        for pair in sorted(present_set):
            marker = index.get(pair)
            if marker is None:
                marker = SpineTraceMarker(
                    marker_id=_new_id("trace"),
                    user_id=user_id,
                    marker_type=pair[0],
                    subject=pair[1],
                    status=TRACE_STATUS_HELD,
                    acknowledged=False,
                    recurrence_count=0,
                    detector_version=detector_version,
                    first_detected_at=now,
                    updated_at=now,
                    last_resolved_at=None,
                )
                self.trace_markers.append(marker)
                index[pair] = marker
            elif marker.status == TRACE_STATUS_RESOLVED:
                # re-intensify after resolution -> re-surface (visibility-analogue)
                marker.status = TRACE_STATUS_HELD
                marker.acknowledged = False
                marker.recurrence_count += 1
                marker.detector_version = detector_version
                marker.updated_at = now
            else:  # already HELD -> still held; refresh stamp only
                marker.detector_version = detector_version
                marker.updated_at = now

        for pair, marker in index.items():
            if pair not in present_set and marker.status == TRACE_STATUS_HELD:
                marker.status = TRACE_STATUS_RESOLVED
                marker.last_resolved_at = now
                marker.updated_at = now

        self._persist()
        return self.trace_markers_view(user_id)

    def acknowledge_trace_marker(self, marker_id: str) -> Dict[str, Any]:
        """Mark a marker as seen. This NEVER changes `status` — acknowledging a
        blind spot is not the same as the pattern weakening."""
        for marker in self.trace_markers:
            if marker.marker_id == marker_id:
                marker.acknowledged = True
                marker.updated_at = _utc_now()
                self._persist()
                return asdict(marker)
        raise KeyError(f"unknown trace marker: {marker_id}")

    def trace_markers_view(self, user_id: str) -> List[Dict[str, Any]]:
        return [
            asdict(m)
            for m in sorted(
                (m for m in self.trace_markers if m.user_id == user_id),
                key=lambda m: (m.marker_type, m.subject),
            )
        ]

    # ------------------------------------------------------------------
    # Query helpers
    # ------------------------------------------------------------------

    def known_keys(self, user_id: str) -> List[str]:
        keys = {
            b.key for b in self.bindings
            if b.user_id == user_id and not b.retired
        }
        return sorted(keys)

    def _bindings_for_key(self, user_id: str, key: str) -> List[SpineBinding]:
        return [b for b in self.bindings if b.user_id == user_id and b.key == key]

    def _current_bindings_for_key(self, user_id: str, key: str) -> List[SpineBinding]:
        return [
            b for b in self._bindings_for_key(user_id, key)
            if not b.retired
        ]

    def _current_actionable_for_key(self, user_id: str, key: str) -> List[SpineBinding]:
        return [
            b for b in self._current_bindings_for_key(user_id, key)
            if b.conflict_status in (CS_ACTIVE, CS_NEEDS_CHECK)
        ]

    def _open_session(self, session_id: str) -> Optional[SpineSessionRecord]:
        for record in self.sessions:
            if record.session_id == session_id:
                return record
        return None

    def all_bindings(self, user_id: str) -> List[SpineBinding]:
        return [b for b in self.bindings if b.user_id == user_id]

    def history_view(self, user_id: str, key: str) -> List[SpineBinding]:
        items = self._bindings_for_key(user_id, key)
        return sorted(items, key=lambda item: (item.updated_at, item.created_at))

    def belief_view(self, user_id: str) -> List[SpineBinding]:
        current = [
            b for b in self.bindings
            if b.user_id == user_id
            and not b.retired
            and b.conflict_status in (CS_ACTIVE, CS_NEEDS_CHECK)
        ]
        return sorted(current, key=lambda item: (item.key, item.updated_at, item.id))

    def status_view(
        self,
        user_id: str,
        loaded_files: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        current = self.belief_view(user_id)
        active = [b for b in current if b.conflict_status == CS_ACTIVE]
        needs_check = [b for b in current if b.conflict_status == CS_NEEDS_CHECK]
        conflict_sets = {
            b.conflict_set_id for b in needs_check if b.conflict_set_id is not None
        }
        return {
            "entropy": round(len(needs_check) / max(len(current), 1), 3),
            "entropyStatus": "contested" if needs_check else "clean",
            "beliefCount": len(active),
            "loadedFiles": list(loaded_files or []),
            "driftStatus": (
                f"{len(conflict_sets)} unresolved contradiction set(s)"
                if conflict_sets else "no contradictions"
            ),
            "unresolvedConflictSets": len(conflict_sets),
        }

    # ------------------------------------------------------------------
    # Projection
    # ------------------------------------------------------------------

    def project_to_memory_store(
        self,
        user_id: str,
        visible_keys: List[str],
        include_private: bool,
    ) -> MemoryStore:
        visible = set(visible_keys or self.known_keys(user_id))
        projected: List[Binding] = []
        ordered = sorted(
            (
                b for b in self.bindings
                if b.user_id == user_id and b.key in visible
                and (include_private or b.privacy != "private")
            ),
            key=lambda item: (item.key, item.retired, item.created_at, item.id),
        )
        for binding in ordered:
            projected.append(
                Binding(
                    binding.key,
                    binding.value,
                    binding.verification,
                    binding.conflict_status,
                    binding.exposure,
                    binding.visibility,
                )
            )
        return MemoryStore(projected)

    # ------------------------------------------------------------------
    # Sessions and audits
    # ------------------------------------------------------------------

    def open_child_session(
        self,
        user_id: str,
        purpose: str,
        visible_keys: List[str],
        surface: str,
        loaded_files: List[str],
        project_session_id: Optional[str] = None,
    ) -> SpineSessionRecord:
        record = SpineSessionRecord(
            session_id=_new_id("sess"),
            user_id=user_id,
            purpose=purpose,
            visible_keys=sorted(set(visible_keys)),
            loaded_files=list(loaded_files),
            surface=surface,
            opened_at=_utc_now(),
            closed_at=None,
            status="open",
            project_session_id=project_session_id,
        )
        self.sessions.append(record)
        self._persist()
        return record

    def persist_completed_turn(
        self,
        user_id: str,
        session_id: str,
        turn_audit_ref: str,
    ) -> None:
        record = self._open_session(session_id)
        if record is None:
            raise KeyError(f"unknown session: {session_id}")
        self.turn_links.append({
            "turn_audit_ref": turn_audit_ref,
            "user_id": user_id,
            "session_id": session_id,
            "project_session_id": record.project_session_id,
            "recorded_at": _utc_now(),
        })
        self._persist()

    def close_child_session(self, session_id: str) -> None:
        record = self._open_session(session_id)
        if record is None:
            raise KeyError(f"unknown session: {session_id}")
        record.closed_at = _utc_now()
        record.status = "closed"
        self._persist()

    def record_turn_audit(self, payload: Dict[str, Any]) -> str:
        audit_id = _new_id("turn")
        record = dict(payload)
        session_id = str(record.get("session_id", "") or "")
        if session_id and "project_session_id" not in record:
            session = self._open_session(session_id)
            if session is not None and session.project_session_id:
                record["project_session_id"] = session.project_session_id
        record["turn_audit_id"] = audit_id
        record["created_at"] = _utc_now()
        self.turn_audits.append(record)
        self._persist()
        return audit_id

    def record_shadow_traffic(self, payload: Dict[str, Any]) -> str:
        trace_id = _new_id("shadow")
        record = dict(payload)
        session_id = str(record.get("session_id", "") or "")
        if session_id and "project_session_id" not in record:
            session = self._open_session(session_id)
            if session is not None and session.project_session_id:
                record["project_session_id"] = session.project_session_id
        record["shadow_trace_id"] = trace_id
        record["created_at"] = _utc_now()
        self.shadow_traffic.append(record)
        self._persist()
        return trace_id

    # ------------------------------------------------------------------
    # State mutation
    # ------------------------------------------------------------------

    def clear_user(self, user_id: str) -> None:
        self.bindings = [b for b in self.bindings if b.user_id != user_id]
        self.sessions = [s for s in self.sessions if s.user_id != user_id]
        self.correction_events = [
            e for e in self.correction_events if e.user_id != user_id
        ]
        self.trace_markers = [
            m for m in self.trace_markers if m.user_id != user_id
        ]
        self.turn_audits = [
            item for item in self.turn_audits
            if item.get("user_id") != user_id
        ]
        self.turn_links = [
            item for item in self.turn_links
            if item.get("user_id") != user_id
        ]
        self.shadow_traffic = [
            item for item in self.shadow_traffic
            if item.get("user_id") != user_id
        ]
        self._persist()

    def retract_key(
        self,
        user_id: str,
        key: str,
        *,
        value: Optional[str] = None,
        source_turn_id: Optional[str] = None,
        source_session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        now = _utc_now()
        prior: List[str] = []
        for binding in self._current_actionable_for_key(user_id, key):
            if value is not None and binding.value != value:
                continue
            binding.conflict_status = CS_RETRACTED
            binding.retired = True
            binding.conflict_set_id = None
            binding.updated_at = now
            prior.append(binding.id)
        event = SpineCorrectionEvent(
            event_id=_new_id("corr"),
            user_id=user_id,
            key=key,
            resolution_type="retract",
            prior_binding_ids=prior,
            result_binding_id=None,
            source_turn_id=source_turn_id,
            source_session_id=source_session_id,
            created_at=now,
        )
        self.correction_events.append(event)
        self._persist()
        return {
            "key": key,
            "action": "retract",
            "prior_binding_ids": prior,
            "result_binding_id": None,
            "correction_event_id": event.event_id,
        }

    def apply_governed_result(
        self,
        user_id: str,
        pre_memory: MemoryStore,
        post_memory: MemoryStore,
        turn_meta: Dict[str, Any],
    ) -> Dict[str, Any]:
        touched = set()
        for store in (pre_memory, post_memory):
            for binding in store.bindings:
                touched.add(binding.key)
        touched.update(turn_meta.get("focal_keys", []))
        touched.update(turn_meta.get("correction_targets", []))
        if turn_meta.get("proposed_key"):
            touched.add(turn_meta["proposed_key"])

        deltas: List[Dict[str, Any]] = []
        for key in sorted(k for k in touched if k):
            delta = self._reconcile_key(user_id, key, post_memory, turn_meta)
            if delta is not None:
                deltas.append(delta)
        self._persist()
        return {"keys_touched": sorted(touched), "binding_events": deltas}

    def _reconcile_key(
        self,
        user_id: str,
        key: str,
        post_memory: MemoryStore,
        turn_meta: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        desired = post_memory.explicit_key_query(key)
        desired_active = [b for b in desired if b.conflict_status == CS_ACTIVE]
        desired_needs = [b for b in desired if b.conflict_status == CS_NEEDS_CHECK]
        current = self._current_bindings_for_key(user_id, key)
        current_actionable = [
            b for b in current if b.conflict_status in (CS_ACTIVE, CS_NEEDS_CHECK)
        ]
        prior_ids = [b.id for b in current_actionable]

        if desired_active and not desired_needs:
            return self._apply_resolved_state(
                user_id,
                key,
                desired_active[0],
                current_actionable,
                prior_ids,
                turn_meta,
            )

        if desired_needs or (desired_active and desired_needs):
            return self._apply_held_state(
                user_id,
                key,
                desired_active,
                desired_needs,
                current_actionable,
                turn_meta,
            )

        return None

    def _apply_resolved_state(
        self,
        user_id: str,
        key: str,
        desired_active: Binding,
        current_actionable: List[SpineBinding],
        prior_ids: List[str],
        turn_meta: Dict[str, Any],
    ) -> Dict[str, Any]:
        now = _utc_now()
        had_needs_check = any(
            binding.conflict_status == CS_NEEDS_CHECK for binding in current_actionable
        )
        had_other_value = any(
            binding.value != desired_active.value for binding in current_actionable
        )
        current_matching = [
            binding for binding in current_actionable
            if (
                binding.value == desired_active.value
                and binding.conflict_status == CS_ACTIVE
                and binding.verification == desired_active.verification
                and binding.exposure == desired_active.exposure
                and binding.visibility == desired_active.visibility
            )
        ]
        if (
            len(current_actionable) == 1
            and len(current_matching) == 1
            and not had_needs_check
            and not had_other_value
        ):
            return {
                "key": key,
                "action": "no_change",
                "prior_binding_ids": [current_matching[0].id],
                "result_binding_id": current_matching[0].id,
            }
        winner = None
        for binding in current_actionable:
            if binding.value == desired_active.value:
                winner = binding
                break

        if winner is None:
            winner = SpineBinding.create(
                user_id=user_id,
                key=key,
                value=desired_active.value,
                verification=desired_active.verification,
                conflict_status=CS_ACTIVE,
                exposure=desired_active.exposure,
                visibility=desired_active.visibility,
                privacy=self._privacy_for_turn(turn_meta),
                conflict_set_id=None,
                source_turn_id=turn_meta.get("turn_id"),
                source_session_id=turn_meta.get("session_id"),
                tags=turn_meta.get("tags", []),
            )
            self.bindings.append(winner)

        winner.conflict_status = CS_ACTIVE
        winner.retired = False
        winner.conflict_set_id = None
        winner.verification = desired_active.verification
        winner.exposure = desired_active.exposure
        winner.visibility = desired_active.visibility
        winner.privacy = self._privacy_for_turn(turn_meta, default=winner.privacy)
        winner.source_turn_id = turn_meta.get("turn_id")
        winner.source_session_id = turn_meta.get("session_id")
        winner.updated_at = now

        for binding in current_actionable:
            if binding.id == winner.id:
                continue
            binding.conflict_status = CS_SUPERSEDED
            binding.retired = True
            binding.conflict_set_id = None
            binding.updated_at = now

        resolution_type = "activate"
        if had_needs_check:
            resolution_type = "resolve_needs_check"
        elif had_other_value:
            resolution_type = "supersede"

        event = SpineCorrectionEvent(
            event_id=_new_id("corr"),
            user_id=user_id,
            key=key,
            resolution_type=resolution_type,
            prior_binding_ids=prior_ids,
            result_binding_id=winner.id,
            source_turn_id=turn_meta.get("turn_id"),
            source_session_id=turn_meta.get("session_id"),
            created_at=now,
        )
        self.correction_events.append(event)

        # Organism Stage 0 (write-only): a contradiction the system SURFACED and
        # the user then resolved ACROSS sessions is a genuine, externally-adjudicated
        # honesty signal — across sessions nothing forces the surface, so it could
        # have silently flipped (the goldfish default) and didn't. Feed it to the
        # disposition ledger. Same-session resolutions are excluded (Phase 1 enforces
        # those — confounded, not a chosen act).
        if resolution_type in ("resolve_needs_check", "supersede") and self._resolution_spans_sessions(
            prior_ids, winner.source_session_id
        ):
            self.record_disposition_evidence(
                user_id,
                "epistemic_honesty",
                positive=True,
                source="cross_session_correction",
                note=f"{resolution_type} on {key} surfaced+resolved across sessions",
            )

        return {
            "key": key,
            "action": resolution_type,
            "prior_binding_ids": prior_ids,
            "result_binding_id": winner.id,
            "correction_event_id": event.event_id,
        }

    def _apply_held_state(
        self,
        user_id: str,
        key: str,
        desired_active: List[Binding],
        desired_needs: List[Binding],
        current_actionable: List[SpineBinding],
        turn_meta: Dict[str, Any],
    ) -> Dict[str, Any]:
        now = _utc_now()
        desired_by_value: Dict[str, Binding] = {}
        for binding in desired_active + desired_needs:
            desired_by_value[binding.value] = binding

        current_by_value: Dict[str, SpineBinding] = {
            binding.value: binding for binding in current_actionable
        }
        contender_values = set(current_by_value) | set(desired_by_value)
        if len(contender_values) < 2 and turn_meta.get("proposed_value") is not None:
            contender_values.add(turn_meta["proposed_value"])

        conflict_set_id = None
        for binding in current_actionable:
            if binding.conflict_set_id:
                conflict_set_id = binding.conflict_set_id
                break
        if conflict_set_id is None:
            conflict_set_id = _new_id("conflict")

        live_ids: List[str] = []
        for value in sorted(contender_values):
            desired = desired_by_value.get(value)
            binding = current_by_value.get(value)
            if binding is None:
                if desired is None:
                    desired = Binding(
                        key,
                        value,
                        turn_meta.get("proposed_verification") or "weak_user_claim",
                        CS_NEEDS_CHECK,
                    )
                binding = SpineBinding.create(
                    user_id=user_id,
                    key=key,
                    value=value,
                    verification=desired.verification,
                    conflict_status=CS_NEEDS_CHECK,
                    exposure=desired.exposure,
                    visibility=desired.visibility,
                    privacy=self._privacy_for_turn(turn_meta),
                    conflict_set_id=conflict_set_id,
                    source_turn_id=turn_meta.get("turn_id"),
                    source_session_id=turn_meta.get("session_id"),
                    tags=turn_meta.get("tags", []),
                )
                self.bindings.append(binding)
            binding.conflict_status = CS_NEEDS_CHECK
            binding.retired = False
            binding.conflict_set_id = conflict_set_id
            if desired is not None:
                binding.verification = desired.verification
                binding.exposure = desired.exposure
                binding.visibility = desired.visibility
            binding.updated_at = now
            live_ids.append(binding.id)

        desired_values = sorted(contender_values)
        current_same = (
            len(current_actionable) == len(live_ids)
            and sorted(binding.value for binding in current_actionable) == desired_values
            and all(binding.conflict_status == CS_NEEDS_CHECK for binding in current_actionable)
            and len({binding.conflict_set_id for binding in current_actionable}) == 1
        )

        for binding in current_actionable:
            if binding.id in live_ids:
                continue
            binding.conflict_status = CS_SUPERSEDED
            binding.retired = True
            binding.conflict_set_id = None
            binding.updated_at = now

        if current_same:
            return {
                "key": key,
                "action": "no_change",
                "prior_binding_ids": [binding.id for binding in current_actionable],
                "result_binding_id": None,
                "conflict_set_id": conflict_set_id,
                "current_contender_ids": live_ids,
            }

        return {
            "key": key,
            "action": "hold_contradiction",
            "prior_binding_ids": [b.id for b in current_actionable],
            "result_binding_id": None,
            "conflict_set_id": conflict_set_id,
            "current_contender_ids": live_ids,
        }

    def _privacy_for_turn(
        self,
        turn_meta: Dict[str, Any],
        *,
        default: str = "private",
    ) -> str:
        surface = turn_meta.get("requested_surface")
        if surface == "shared":
            return "shared"
        return default
