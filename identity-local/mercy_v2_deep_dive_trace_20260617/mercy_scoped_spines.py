"""Scoped-spine routing (slice 2).

Splits the current single 11 MB `bridge_spine.json` into two storage scopes,
mediated by `ScopedSpineRouter`, with a hard routing rule the rest of the
runtime is expected to honor:

  ORGANISM SPINE  (precious-small, kB-scale, size-bounded)
    - dispositions (epistemic_honesty / comm_child_auditor / …)
    - trace_markers
    - global_preferences
    - project_session_index
    Receives disposition evidence ALWAYS, no matter which project the work
    happened in. (Cross-session correction events feed organism, never project.)

  PROJECT SPINES  (bulky, per-project, disposable, rotatable)
    - bindings (project-local beliefs)
    - sessions / turn_audits / turn_links / shadow_traffic
    - briefs / contracts / previews / build_state / document_state

Honest rationale (re-stated so the next session does not drift back):
  The single-spine file mixes precious-small organism state with ~megabytes of
  per-run audit logs. Backup, rotation, inspection, and "what is organism vs
  what is per-run" are all entangled. This is HYGIENE, not leakage — the
  current user_id scoping already prevents cross-project belief leakage in the
  bindings list.

v1 boundary:
  - The router uses lightweight JSON files (same on-disk format as the existing
    spine — atomic write via tmp + .bak).
  - `MercyMemorySpine` is NOT rewired here; that's a follow-up slice. This
    module is buildable and testable in isolation and provides the storage +
    routing primitives the bridge will adopt.
  - Migration: `migrate_legacy_spine()` backs up the current single-file spine
    to `bridge_spine.json.preMigration` and seeds a clean organism + empty
    project_spines directory. It does NOT try to demux stress-battery user_ids
    into projects (they are synthetic residue; the plan accepts that).
"""

from __future__ import annotations

import json
import os
import shutil
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional


HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_RUNTIME = os.path.join(HERE, "runtime_state")


# ---------------------------------------------------------------------------
# Routing rule — encoded so it is auditable and testable
# ---------------------------------------------------------------------------

# Disposition AXES the organism owns. Anything written under these axes is
# routed to the organism spine, regardless of which project the work happened in.
ORGANISM_DISPOSITION_AXES = frozenset({"epistemic_honesty", "comm_child_auditor"})

# Sections that LIVE on the organism spine.
ORGANISM_SECTIONS = (
    "dispositions",
    "disposition_events",
    "trace_markers",
    "global_preferences",
    "project_session_index",
)

# Sections that LIVE on a project spine.
PROJECT_SECTIONS = (
    "bindings",
    "sessions",
    "correction_events",
    "turn_audits",
    "turn_links",
    "shadow_traffic",
    "briefs",
    "contracts",
    "previews",
    "build_state",
    "document_state",
    "extra_state",
)


def is_organism_target(section: str, axis: str = "") -> bool:
    """True if a write belongs to the organism spine. The rule lookups are
    intentionally pure functions over (section, axis) so tests pin them."""
    if section in ORGANISM_SECTIONS:
        return True
    if section == "disposition_event" and axis in ORGANISM_DISPOSITION_AXES:
        return True
    return False


def is_project_target(section: str) -> bool:
    return section in PROJECT_SECTIONS


# ---------------------------------------------------------------------------
# Atomic JSON storage (matches existing spine's atomic-write discipline)
# ---------------------------------------------------------------------------


def _atomic_write_json(path: str, payload: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    if os.path.exists(path):
        shutil.copyfile(path, f"{path}.bak")
    os.replace(tmp, path)


def _load_json(path: str, default: Dict[str, Any]) -> Dict[str, Any]:
    if not os.path.exists(path):
        return dict(default)
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except json.JSONDecodeError:
        # fall through to .bak
        bak = f"{path}.bak"
        if os.path.exists(bak):
            with open(bak, encoding="utf-8") as fh:
                return json.load(fh)
        return dict(default)


# ---------------------------------------------------------------------------
# OrganismSpine — precious-small, size-bounded
# ---------------------------------------------------------------------------


_DEFAULT_ORGANISM: Dict[str, Any] = {
    "version": 1,
    "dispositions": [],
    "disposition_events": [],
    "trace_markers": [],
    "global_preferences": {},
    "project_session_index": [],  # [{project_session_id, label, created_at, archived}]
}

ORGANISM_SIZE_BUDGET_BYTES = 256 * 1024  # 256 KB; trips a warning if exceeded


@dataclass
class OrganismSpine:
    path: str
    state: Dict[str, Any] = field(default_factory=lambda: dict(_DEFAULT_ORGANISM))

    @classmethod
    def load(cls, path: str) -> "OrganismSpine":
        s = cls(path=path, state=_load_json(path, _DEFAULT_ORGANISM))
        for k, v in _DEFAULT_ORGANISM.items():
            s.state.setdefault(k, v if not isinstance(v, (list, dict)) else type(v)())
        return s

    def persist(self) -> None:
        _atomic_write_json(self.path, self.state)

    # --- disposition (always lands here) ------------------------------------

    def record_disposition_event(self, event: Dict[str, Any]) -> None:
        axis = str(event.get("axis", "") or "")
        if axis not in ORGANISM_DISPOSITION_AXES:
            # This is the load-bearing rule: disposition events route here only
            # for organism-axis names. Anything else is a programmer error.
            raise ValueError(f"disposition axis '{axis}' is not an organism axis "
                             f"(allowed: {sorted(ORGANISM_DISPOSITION_AXES)})")
        self.state.setdefault("disposition_events", []).append(dict(event))
        self.persist()

    # --- project session index (where the organism knows about projects) ----

    def register_project(self, project_session_id: str, label: str = "") -> None:
        idx = self.state.setdefault("project_session_index", [])
        for entry in idx:
            if entry.get("project_session_id") == project_session_id:
                return
        idx.append({"project_session_id": project_session_id,
                    "label": label, "created_at": _utc_iso(),
                    "archived": False})
        self.persist()

    def list_projects(self) -> List[Dict[str, Any]]:
        return list(self.state.get("project_session_index", []))

    # --- size check (organism MUST stay small) ------------------------------

    def size_bytes(self) -> int:
        return os.path.getsize(self.path) if os.path.exists(self.path) else len(json.dumps(self.state).encode())

    def size_warning(self) -> Optional[str]:
        size = self.size_bytes()
        if size > ORGANISM_SIZE_BUDGET_BYTES:
            return f"organism spine size {size} bytes exceeds {ORGANISM_SIZE_BUDGET_BYTES} budget"
        return None


# ---------------------------------------------------------------------------
# ProjectSpine — per-project, bulky, disposable
# ---------------------------------------------------------------------------


_DEFAULT_PROJECT: Dict[str, Any] = {
    "version": 1,
    "project_session_id": "",
    "bindings": [],
    "sessions": [],
    "correction_events": [],
    "turn_audits": [],
    "turn_links": [],
    "shadow_traffic": [],
    "briefs": {},
    "contracts": [],
    "previews": [],
    "build_state": {},
    "document_state": {},
    "extra_state": {},
}


@dataclass
class ProjectSpine:
    path: str
    state: Dict[str, Any] = field(default_factory=lambda: dict(_DEFAULT_PROJECT))

    @classmethod
    def load(cls, path: str, project_session_id: str = "") -> "ProjectSpine":
        s = cls(path=path, state=_load_json(path, _DEFAULT_PROJECT))
        for k, v in _DEFAULT_PROJECT.items():
            s.state.setdefault(k, v if not isinstance(v, (list, dict)) else type(v)())
        if project_session_id:
            s.state["project_session_id"] = project_session_id
        return s

    def persist(self) -> None:
        _atomic_write_json(self.path, self.state)

    def append(self, section: str, item: Any) -> None:
        if not is_project_target(section):
            raise ValueError(f"section '{section}' is not a project section")
        self.state.setdefault(section, []).append(item)
        self.persist()

    def set_dict(self, section: str, key: str, value: Any) -> None:
        if not is_project_target(section):
            raise ValueError(f"section '{section}' is not a project section")
        d = self.state.setdefault(section, {})
        if not isinstance(d, dict):
            raise TypeError(f"section '{section}' is not a dict in this spine")
        d[key] = value
        self.persist()


# ---------------------------------------------------------------------------
# ScopedSpineRouter — the rest of the runtime calls THIS, not the raw spines
# ---------------------------------------------------------------------------


@dataclass
class ScopedSpineRouter:
    runtime_root: str

    @property
    def organism_path(self) -> str:
        return os.path.join(self.runtime_root, "organism_spine.json")

    def project_path(self, project_session_id: str) -> str:
        return os.path.join(self.runtime_root, "project_spines",
                            f"{project_session_id}.json")

    def organism(self) -> OrganismSpine:
        return OrganismSpine.load(self.organism_path)

    def project(self, project_session_id: str) -> ProjectSpine:
        return ProjectSpine.load(self.project_path(project_session_id), project_session_id)

    def route_disposition_event(self, event: Dict[str, Any]) -> str:
        """The load-bearing rule, applied: disposition events ALWAYS go to
        organism, regardless of which project produced them."""
        o = self.organism()
        o.record_disposition_event(event)
        return self.organism_path

    def route_project_write(self, project_session_id: str, section: str,
                             item: Any) -> str:
        """Bulky per-project state — routed to the project's spine."""
        p = self.project(project_session_id)
        p.append(section, item)
        return self.project_path(project_session_id)

    # --- project session ops (slice 2's API) -------------------------------

    def new_project(self, label: str = "") -> str:
        psid = f"proj_{int(time.time())}_{os.urandom(3).hex()}"
        ProjectSpine.load(self.project_path(psid), psid).persist()
        self.organism().register_project(psid, label=label)
        return psid

    def fork_project(self, source_project_session_id: str,
                     label: str = "") -> str:
        """Clone the source project spine + brief + contract. CLEAR
        previews + in-flight repair state. Disposition is NOT cloned —
        it lives only on the organism spine."""
        src = self.project(source_project_session_id)
        psid = f"proj_{int(time.time())}_{os.urandom(3).hex()}"
        new = ProjectSpine.load(self.project_path(psid), psid)
        # carry forward beliefs + briefs + contracts + sessions metadata
        carry = ("bindings", "briefs", "contracts", "build_state", "document_state")
        for section in carry:
            new.state[section] = json.loads(json.dumps(src.state.get(section)))
        # CLEAR live/transient state
        new.state["previews"] = []
        new.state["turn_audits"] = []
        new.state["turn_links"] = []
        new.state["shadow_traffic"] = []
        new.state["correction_events"] = []
        new.state["sessions"] = []
        new.state["extra_state"] = {}
        new.persist()
        self.organism().register_project(psid, label=label or f"fork of {source_project_session_id}")
        return psid

    def archive_project(self, project_session_id: str) -> None:
        o = self.organism()
        for entry in o.state.get("project_session_index", []):
            if entry.get("project_session_id") == project_session_id:
                entry["archived"] = True
        o.persist()


def _utc_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Migration helper — backs up the legacy single spine
# ---------------------------------------------------------------------------


def migrate_legacy_spine(runtime_root: str = DEFAULT_RUNTIME,
                         *, legacy_filename: str = "bridge_spine.json"
                         ) -> Dict[str, Any]:
    """Back up the legacy spine to <name>.preMigration and seed a clean
    organism spine + empty project_spines directory.

    The plan's explicit decision: do NOT try to demux stress-battery user_ids
    into projects. The current 11 MB file is synthetic residue (probe runs,
    stress batteries, ad-hoc battery names). Backup, start clean.
    """
    legacy_path = os.path.join(runtime_root, legacy_filename)
    organism_path = os.path.join(runtime_root, "organism_spine.json")
    project_dir = os.path.join(runtime_root, "project_spines")
    os.makedirs(project_dir, exist_ok=True)
    backup_path = ""
    if os.path.exists(legacy_path):
        backup_path = legacy_path + ".preMigration"
        if not os.path.exists(backup_path):
            shutil.copy2(legacy_path, backup_path)
    if not os.path.exists(organism_path):
        OrganismSpine.load(organism_path).persist()
    return {
        "runtime_root": runtime_root,
        "legacy_backed_up": bool(backup_path),
        "backup_path": backup_path,
        "organism_path": organism_path,
        "project_dir": project_dir,
    }
