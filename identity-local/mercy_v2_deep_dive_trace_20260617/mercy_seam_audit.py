"""Seam-integrity audit — OBSERVE-ONLY (2026-06-13).

Mercy's organs are individually sound; the SEAMS between them are lossy. Typed,
parent-OWNED payloads (seeded investigations, user answers, frozen-contract
fields) get dropped at handoffs silently, with no error — the dominant failure
class this whole line keeps hitting by hand (A1's seeded probe dropped before
the brief; the 5-instance clarification silent-drop class).

This module measures that, and only measures it. It detects + scores + logs;
it changes NO behavior and touches NO verdict (witness / validation / probe).
Phase 1 is a falsifiable count: if seams rarely leak, the theory was wrong and
we stop; if they leak often, enforcement (parent reconcile / visible defer) is
justified by evidence rather than by ~5 anecdotes.

Two failure shapes, both reported:
- `dropped`   : an owned payload present BEFORE a handoff is absent AFTER it
                (gather->brief: a seeded investigation the executed plan lost).
- `unhandled` : an input that arrived but was consumed by nothing typed
                (clarify->merge: an answer id that reached only the catch-all).

Pressure (Claire CP_user kernel, reimplemented not imported):
    pressure(t+1) = clip(decay*pressure(t) + drop_score, 0, 1)
so a chronically leaky seam accrues state instead of registering as N one-offs.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

_HERE = os.path.dirname(os.path.abspath(__file__))
_SEAM_AUDIT_DIR = os.path.join(_HERE, "runtime_state", "seam_audit")

# One drop registers clearly (0.5); two or more saturate toward the ceiling.
_PER_DROP_WEIGHT = 0.5
_DEFAULT_DECAY = 0.9


@dataclass
class SeamAuditResult:
    seam: str
    dropped: List[str] = field(default_factory=list)
    unhandled: List[str] = field(default_factory=list)
    # Denominators: how many owned/arrived payloads this crossing carried AT
    # RISK. Without these, a clean row is ambiguous between "nothing was owned"
    # and "owned payload survived" — and the honest drop RATE needs the former.
    owned_before_count: int = 0
    arrived_count: int = 0

    @property
    def drop_count(self) -> int:
        return len(self.dropped) + len(self.unhandled)

    @property
    def at_risk_count(self) -> int:
        return self.owned_before_count + self.arrived_count

    @property
    def ok(self) -> bool:
        return self.drop_count == 0

    def as_row(self, *, pressure: float) -> Dict[str, Any]:
        return {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "seam": self.seam,
            "dropped": list(self.dropped),
            "unhandled": list(self.unhandled),
            "drop_count": self.drop_count,
            "at_risk_count": self.at_risk_count,
            "owned_before_count": self.owned_before_count,
            "arrived_count": self.arrived_count,
            "pressure": round(float(pressure), 4),
            "commit": _commit_hash(),
        }


def _ordered_diff(before: Sequence[str], after: Sequence[str]) -> List[str]:
    """Items present in `before` but absent in `after`, in `before` order,
    deduped, blanks dropped. Pure — never mutates the inputs."""
    after_set = {str(item).strip() for item in (after or []) if str(item).strip()}
    out: List[str] = []
    seen: set = set()
    for item in before or []:
        text = str(item).strip()
        if not text or text in after_set or text in seen:
            continue
        seen.add(text)
        out.append(text)
    return out


def audit_seam(
    seam_name: str,
    *,
    owned_before: Sequence[str] | None = None,
    owned_after: Sequence[str] | None = None,
    arrived_inputs: Sequence[str] | None = None,
    consumed_inputs: Sequence[str] | None = None,
) -> SeamAuditResult:
    """Deterministic, side-effect-free audit of one handoff crossing.

    `dropped`  = owned_before - owned_after  (owned payload lost in transit)
    `unhandled`= arrived_inputs - consumed_inputs (input typed-handled by nothing)

    Each seam's tap decides what "owned"/"arrived"/"consumed" mean for it; this
    function only diffs and reports."""
    return SeamAuditResult(
        seam=str(seam_name or ""),
        dropped=_ordered_diff(owned_before or [], owned_after or []),
        unhandled=_ordered_diff(arrived_inputs or [], consumed_inputs or []),
        owned_before_count=len([x for x in (owned_before or []) if str(x).strip()]),
        arrived_count=len([x for x in (arrived_inputs or []) if str(x).strip()]),
    )


def seam_pressure(prev_pressure: float, drop_count: int, *, decay: float = _DEFAULT_DECAY) -> float:
    """Claire CP_user kernel: clip(decay*prev + drop_score, 0, 1). Accrues under
    repeated drops, decays toward 0 on clean crossings."""
    try:
        prev = float(prev_pressure)
    except (TypeError, ValueError):
        prev = 0.0
    drop_score = min(1.0, max(0, int(drop_count)) * _PER_DROP_WEIGHT)
    return float(max(0.0, min(1.0, decay * prev + drop_score)))


_COMMIT_CACHE: Optional[str] = None


def _commit_hash() -> str:
    """Best-effort short commit hash, resolved once. Read-only; failure -> ''."""
    global _COMMIT_CACHE
    if _COMMIT_CACHE is not None:
        return _COMMIT_CACHE
    _COMMIT_CACHE = ""
    try:
        head = os.path.join(_HERE, ".git", "HEAD")
        # mercy_v2 is its own repo root; .git lives beside this file.
        if os.path.isfile(head):
            with open(head, encoding="utf-8") as fh:
                ref = fh.read().strip()
            if ref.startswith("ref:"):
                ref_path = os.path.join(_HERE, ".git", ref.split(" ", 1)[1].strip())
                if os.path.isfile(ref_path):
                    with open(ref_path, encoding="utf-8") as fh:
                        _COMMIT_CACHE = fh.read().strip()[:10]
            else:
                _COMMIT_CACHE = ref[:10]
    except OSError:
        _COMMIT_CACHE = ""
    return _COMMIT_CACHE


def record_seam_audit(result: SeamAuditResult, *, pressure: float) -> bool:
    """Append one telemetry row to runtime_state/seam_audit/<utc-date>.jsonl.
    Best-effort: an OSError degrades visibly (returns False) but NEVER raises —
    the audit is observe-only and must not break the live path."""
    try:
        os.makedirs(_SEAM_AUDIT_DIR, exist_ok=True)
        path = os.path.join(_SEAM_AUDIT_DIR, time.strftime("%Y%m%d", time.gmtime()) + ".jsonl")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(result.as_row(pressure=pressure)) + "\n")
        return True
    except (OSError, ValueError):
        return False


def observe_seam(
    seam_name: str,
    *,
    owned_before: Sequence[str] | None = None,
    owned_after: Sequence[str] | None = None,
    arrived_inputs: Sequence[str] | None = None,
    consumed_inputs: Sequence[str] | None = None,
    prev_pressure: float = 0.0,
) -> SeamAuditResult:
    """Convenience for taps: audit + compute pressure + log, in one call.
    Returns the result so a caller could read it, but changes no behavior."""
    result = audit_seam(
        seam_name,
        owned_before=owned_before, owned_after=owned_after,
        arrived_inputs=arrived_inputs, consumed_inputs=consumed_inputs,
    )
    record_seam_audit(result, pressure=seam_pressure(prev_pressure, result.drop_count))
    return result


def reassert_owned_items(
    executed_items: Sequence[Any] | None,
    owned_source_items: Sequence[Any] | None,
    *,
    key_fn,
    provenance_ok,
) -> List[Any]:
    """The proven gather->brief reconcile, generalized (Track 1, 2026-06-13).

    "The parent re-stamps what it owns." Returns the executed dict-items with
    any OWNED source items (provenance_ok True) that are MISSING from executed
    (by key_fn) re-injected at the end. Pure and **fails safe**: when every
    owned item already survived, the result is the existing items unchanged
    (no duplicates, no reordering). This is the deterministic guarantee that an
    owned payload cannot be silently lost across a survive-shape handoff — and
    it is plain code precisely because that guarantee must be ironclad, not a
    fallible model.

    Use only for the SURVIVE shape (owned payload must persist across a
    transform). It does NOT fit the unhandled-input shape (an input with no
    typed handler) — you cannot re-inject a value into a handler that does not
    exist; that shape stays covered by the seam audit + the catch-all."""
    existing = [item for item in (executed_items or []) if isinstance(item, dict)]
    existing_keys = {str(key_fn(item) or "").strip() for item in existing if str(key_fn(item) or "").strip()}
    missing = [
        item for item in (owned_source_items or [])
        if isinstance(item, dict)
        and provenance_ok(item)
        and str(key_fn(item) or "").strip()
        and str(key_fn(item) or "").strip() not in existing_keys
    ]
    return existing + missing


def seeded_investigation_ids(plan: Any, *, seeded_by: str = "goal_scan") -> List[str]:
    """Owned-payload ids for the gather->brief seam: the categories of
    investigations the PARENT seeded (provenance `seeded_by`). Pure; tolerates
    a missing/oddly-shaped plan by returning []."""
    if not isinstance(plan, dict):
        return []
    out: List[str] = []
    for item in list(plan.get("investigations") or []):
        if not isinstance(item, dict):
            continue
        if str(item.get("seeded_by", "") or "").strip() != seeded_by:
            continue
        category = str(item.get("category", "") or "").strip()
        if category:
            out.append(category)
    return out


def deliberately_lossy_reference_arm() -> SeamAuditResult:
    """Anti-hollow reference arm (Claire fixed-probe / eval deliberately-failing
    arm): a handoff that is KNOWN to drop an owned payload. It MUST register a
    drop. If it ever returns ok, the detector is broken and any 'zero real
    drops' corpus result is untrustworthy."""
    return audit_seam(
        "reference::known_lossy_seam",
        owned_before=["reference_owned_payload"],
        owned_after=[],
    )


def summarize(date_utc: Optional[str] = None) -> Dict[str, Any]:
    """Aggregate a day's seam-audit rows by seam: crossings, total drops, and
    the last observed pressure. The corpus drop-count read for the findings doc."""
    day = date_utc or time.strftime("%Y%m%d", time.gmtime())
    path = os.path.join(_SEAM_AUDIT_DIR, day + ".jsonl")
    by_seam: Dict[str, Dict[str, Any]] = {}
    total_rows = 0
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                total_rows += 1
                seam = str(row.get("seam", "") or "(unknown)")
                agg = by_seam.setdefault(seam, {
                    "crossings": 0, "at_risk_crossings": 0, "total_drops": 0, "last_pressure": 0.0})
                agg["crossings"] += 1
                if int(row.get("at_risk_count", 0) or 0) > 0:
                    agg["at_risk_crossings"] += 1
                agg["total_drops"] += int(row.get("drop_count", 0) or 0)
                agg["last_pressure"] = float(row.get("pressure", 0.0) or 0.0)
    return {"date": day, "total_rows": total_rows, "by_seam": by_seam}
