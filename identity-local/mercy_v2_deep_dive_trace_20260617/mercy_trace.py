"""Mercy v2 organism Stage 3 — Trace / Reflexivity.

The reflexive pass reads the *negative space* of the binding ledger — superseded,
deferred (open NEEDS_CHECK), and quieted-but-unresolved bindings, plus the
correction-event stream — and surfaces recurring behavioral patterns
("database reversed 3x", "you keep deferring auth", blind spots).

Two hard design rules, inherited from the organism's integrity culture:

  1. DERIVE, DON'T STORE SIGNALS. Every count / age / rollup below is recomputed
     from `spine.bindings` + `spine.correction_events` on each call. Storing the
     derived numbers would let them rot. The only persisted state is the marker
     LIFECYCLE, which lives on the spine (`SpineTraceMarker`).

  2. READ-ONLY OVER EVIDENCE. The pass reads bindings/correction_events and never
     mutates them, never touches the disposition ledger (those events are already
     counted there; re-feeding would be a self-reinforcing confirmation loop). Its
     only write is the trace-marker lifecycle table.

`detector_version` is stamped onto every marker the spine touches, so a future
threshold change cannot silently reinterpret old markers.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, List

from mercy_v2_phase1 import CS_NEEDS_CHECK

# Bump when any threshold or detector definition below changes materially.
DETECTOR_VERSION = 1

# correction_event.resolution_type values that count as a reversal (a prior
# decision displaced/retracted). "activate" is first activation, not a reversal.
REVERSAL_TYPES = frozenset({"supersede", "resolve_needs_check", "retract"})

# Thresholds (coupled to DETECTOR_VERSION).
REVERSAL_CHURN_MIN = 2          # >= N reversals on one key -> churn
STALE_DEFERRAL_MIN_SESSIONS = 2  # open NEEDS_CHECK touched across >= N sessions
DEFERRAL_CATEGORY_MIN_KEYS = 2   # a tag spanning >= N flagged keys -> category
QUIETED_VISIBILITY = "quieted"   # M6's quiet-without-delete marker


@dataclass(frozen=True)
class Detection:
    marker_type: str
    subject: str
    value: int
    phrase: str

    def as_dict(self) -> Dict[str, Any]:
        return {
            "marker_type": self.marker_type,
            "subject": self.subject,
            "value": self.value,
            "phrase": self.phrase,
        }


def _detect_reversal_churn(bindings, events) -> List[Detection]:
    counts: Counter = Counter()
    for e in events:
        if e.resolution_type in REVERSAL_TYPES:
            counts[e.key] += 1
    return [
        Detection("reversal_churn", key, n, f"{key} reversed {n}x")
        for key, n in counts.items()
        if n >= REVERSAL_CHURN_MIN
    ]


def _detect_stale_deferral(bindings, events) -> List[Detection]:
    open_keys = {
        b.key for b in bindings
        if b.conflict_status == CS_NEEDS_CHECK and not b.retired
    }
    out: List[Detection] = []
    for key in open_keys:
        sessions = {
            b.source_session_id
            for b in bindings
            if b.key == key and b.source_session_id
        }
        if len(sessions) >= STALE_DEFERRAL_MIN_SESSIONS:
            out.append(
                Detection("stale_deferral", key, len(sessions), f"you keep deferring {key}")
            )
    return out


def _detect_deferral_category(bindings, events) -> List[Detection]:
    tags_for_key: Dict[str, set] = {}
    for b in bindings:
        tags_for_key.setdefault(b.key, set()).update(b.tags)
    flagged_keys = {
        b.key for b in bindings
        if b.conflict_status == CS_NEEDS_CHECK and not b.retired
    }
    flagged_keys |= {e.key for e in events if e.resolution_type in REVERSAL_TYPES}
    by_tag: Dict[str, set] = {}
    for key in flagged_keys:
        for tag in tags_for_key.get(key, ()):
            by_tag.setdefault(tag, set()).add(key)
    return [
        Detection(
            "deferral_category", tag, len(keys),
            f"recurring deferrals tagged '{tag}' ({len(keys)} topics)",
        )
        for tag, keys in by_tag.items()
        if len(keys) >= DEFERRAL_CATEGORY_MIN_KEYS
    ]


def _detect_quieted_unresolved(bindings, events) -> List[Detection]:
    keys = {
        b.key for b in bindings
        if b.conflict_status == CS_NEEDS_CHECK
        and b.visibility == QUIETED_VISIBILITY
        and not b.retired
    }
    return [
        Detection(
            "quieted_unresolved", key, 1,
            f"{key} was quieted but never resolved (blind spot)",
        )
        for key in keys
    ]


DETECTORS = (
    _detect_reversal_churn,
    _detect_stale_deferral,
    _detect_deferral_category,
    _detect_quieted_unresolved,
)


def detect(spine, user_id: str) -> List[Detection]:
    """Pure, read-only: run every detector over one user's negative space."""
    bindings = [b for b in spine.bindings if b.user_id == user_id]
    events = [e for e in spine.correction_events if e.user_id == user_id]
    detections: List[Detection] = []
    for detector in DETECTORS:
        detections.extend(detector(bindings, events))
    return sorted(detections, key=lambda d: (d.marker_type, d.subject))


def trace_report(spine, user_id: str, *, detections: List[Detection] = None) -> Dict[str, Any]:
    """Read-only reflexive view: live (re-derived) signals + persisted lifecycle.

    Does not mutate anything. `markers` come from the spine's persisted lifecycle;
    `live_signals` are recomputed every call.
    """
    if detections is None:
        detections = detect(spine, user_id)
    markers = spine.trace_markers_view(user_id)
    return {
        "user_id": user_id,
        "detector_version": DETECTOR_VERSION,
        "live_signals": [d.as_dict() for d in detections],
        "markers": markers,
        "held": [m for m in markers if m["status"] == "HELD"],
        "resolved": [m for m in markers if m["status"] == "RESOLVED"],
    }


def run_reflexive_pass(spine, user_id: str) -> Dict[str, Any]:
    """Full Stage 3 pass: detect (read-only) -> reconcile marker lifecycle (writes
    ONLY the trace-marker table) -> return the reflexive report.

    The only persisted mutation is the lifecycle reconciliation on the spine.
    Bindings, correction_events, and the disposition ledger are untouched.
    """
    detections = detect(spine, user_id)
    present = [(d.marker_type, d.subject) for d in detections]
    spine.apply_trace_detections(user_id, present, detector_version=DETECTOR_VERSION)
    return trace_report(spine, user_id, detections=detections)
