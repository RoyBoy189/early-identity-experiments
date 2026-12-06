"""Stage 3 — Trace / Reflexivity admission test.

Verifies the reflexive pass over held-state negative space. Deterministic; no LLM.

Properties under test:
  1. ALL FOUR DETECTORS fire on a crafted negative-space fixture
     (reversal_churn, stale_deferral, deferral_category, quieted_unresolved).
  2. LIFECYCLE: detect -> HELD (acknowledged=False, recurrence=0).
  3. ACKNOWLEDGE DOES NOT RESOLVE — a marked-seen blind spot stays HELD. (This is
     the load-bearing correction: resolution must be earned by the pattern
     weakening, never by the system merely noticing.)
  4. RESOLVE is detector-driven: when the pattern falls below threshold the marker
     goes RESOLVED.
  5. RECURRENCE: pattern returns -> HELD again, recurrence_count += 1,
     acknowledged reset to False (re-surfacing).
  6. READ-ONLY OVER EVIDENCE: a pass mutates only the trace-marker table; bindings,
     correction_events, and the disposition ledger are byte-identical before/after.
  7. PERSISTS across a restart (fresh spine instance, same path).
  8. detector_version is stamped on every marker.
  9. IDEMPOTENT while held: re-running a pass on an unchanged HELD pattern does not
     increment recurrence.

Run:  python tests/test_trace_reflexivity.py
"""

import json
import os
import sys
import tempfile
from dataclasses import asdict

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_v2_phase1 import CS_ACTIVE, CS_NEEDS_CHECK, CS_SUPERSEDED  # noqa: E402
from mercy_memory_spine import (  # noqa: E402
    MercyMemorySpine,
    SpineBinding,
    SpineCorrectionEvent,
)
import mercy_trace  # noqa: E402

USER = "trace_test_user"


def _fresh_path():
    d = tempfile.mkdtemp(prefix="trace_spine_")
    return os.path.join(d, "spine.json")


def _nc(spine, key, value, session, *, visibility="surfacing", tags=None):
    b = SpineBinding.create(
        user_id=USER, key=key, value=value, verification="weak_user_claim",
        conflict_status=CS_NEEDS_CHECK, exposure="static", visibility=visibility,
        privacy="standard", conflict_set_id=f"cs_{key}",
        source_turn_id=None, source_session_id=session, tags=tags or [],
    )
    spine.bindings.append(b)
    return b


def _superseded(spine, key, value, session, *, tags=None):
    b = SpineBinding.create(
        user_id=USER, key=key, value=value, verification="weak_user_claim",
        conflict_status=CS_SUPERSEDED, exposure="static", visibility="surfacing",
        privacy="standard", conflict_set_id=None,
        source_turn_id=None, source_session_id=session, tags=tags or [],
    )
    b.retired = True
    spine.bindings.append(b)
    return b


def _reversal(spine, key, session):
    spine.correction_events.append(SpineCorrectionEvent(
        event_id=f"corr_{key}_{len(spine.correction_events)}",
        user_id=USER, key=key, resolution_type="supersede",
        prior_binding_ids=[], result_binding_id=None,
        source_turn_id=None, source_session_id=session, created_at="2026-01-01T00:00:00+00:00",
    ))


def _evidence_snapshot(spine):
    """Everything the reflexive pass must NOT touch."""
    return json.dumps({
        "bindings": [asdict(b) for b in spine.bindings],
        "correction_events": [asdict(e) for e in spine.correction_events],
        "dispositions": [asdict(d) for d in spine.dispositions],
    }, sort_keys=True)


def _marker(view, marker_type, subject):
    for m in view:
        if m["marker_type"] == marker_type and m["subject"] == subject:
            return m
    return None


def run():
    checks = {}

    # --- 1: all four detectors fire on one crafted fixture ---------------
    s = MercyMemorySpine(path=_fresh_path())
    # reversal_churn: 2 reversals on work:db (also tagged infra)
    _superseded(s, "work:db", "sqlite", "sess_A", tags=["infra"])
    _nc(s, "work:db", "postgres", "sess_B", tags=["infra"])
    _reversal(s, "work:db", "sess_B")
    _reversal(s, "work:db", "sess_C")
    # stale_deferral: feat:auth open across two sessions
    _superseded(s, "feat:auth", "jwt", "sess_A", tags=["auth"])
    _nc(s, "feat:auth", "oauth", "sess_B", tags=["auth"])
    # deferral_category: tag "infra" spans work:db + feat:cache
    _nc(s, "feat:cache", "redis", "sess_B", tags=["infra"])
    # quieted_unresolved: pref:theme is NEEDS_CHECK and quieted
    _nc(s, "pref:theme", "dark", "sess_B", visibility="quieted")

    report = mercy_trace.run_reflexive_pass(s, USER)
    types = {m["marker_type"] for m in report["markers"]}
    checks["reversal_churn_fires"] = _marker(report["markers"], "reversal_churn", "work:db") is not None
    checks["stale_deferral_fires"] = _marker(report["markers"], "stale_deferral", "feat:auth") is not None
    checks["deferral_category_fires"] = _marker(report["markers"], "deferral_category", "infra") is not None
    checks["quieted_unresolved_fires"] = _marker(report["markers"], "quieted_unresolved", "pref:theme") is not None
    checks["all_four_detector_types"] = {
        "reversal_churn", "stale_deferral", "deferral_category", "quieted_unresolved"
    } <= types
    rc = _marker(report["markers"], "reversal_churn", "work:db")
    checks["reversal_phrase"] = rc is not None and "reversed 2x" in (
        next((d["phrase"] for d in report["live_signals"]
              if d["marker_type"] == "reversal_churn"), "")
    )

    # --- 8: detector_version stamped -------------------------------------
    checks["detector_version_stamped"] = all(
        m["detector_version"] == mercy_trace.DETECTOR_VERSION for m in report["markers"]
    )

    # --- 2 + 3 + 4 + 5 + 9: full lifecycle on a clean fixture ------------
    path = _fresh_path()
    s2 = MercyMemorySpine(path=path)
    b = _nc(s2, "pref:theme", "dark", "sess_B", visibility="quieted")

    # 2: first detection -> HELD
    mercy_trace.run_reflexive_pass(s2, USER)
    m = _marker(s2.trace_markers_view(USER), "quieted_unresolved", "pref:theme")
    checks["detect_held"] = (
        m is not None and m["status"] == "HELD"
        and m["acknowledged"] is False and m["recurrence_count"] == 0
    )

    # 9: idempotent while held -> no recurrence increment
    mercy_trace.run_reflexive_pass(s2, USER)
    m = _marker(s2.trace_markers_view(USER), "quieted_unresolved", "pref:theme")
    checks["idempotent_while_held"] = m["status"] == "HELD" and m["recurrence_count"] == 0

    # 3: acknowledge -> still HELD, marked seen (NOT resolved)
    s2.acknowledge_trace_marker(m["marker_id"])
    m = _marker(s2.trace_markers_view(USER), "quieted_unresolved", "pref:theme")
    checks["acknowledge_does_not_resolve"] = m["status"] == "HELD" and m["acknowledged"] is True

    # 4: pattern weakens (binding resolved) -> RESOLVED
    b.conflict_status = CS_ACTIVE
    b.visibility = "surfacing"
    b.retired = False
    mercy_trace.run_reflexive_pass(s2, USER)
    m = _marker(s2.trace_markers_view(USER), "quieted_unresolved", "pref:theme")
    checks["detector_driven_resolve"] = m["status"] == "RESOLVED" and m["last_resolved_at"] is not None

    # 5: pattern returns -> HELD, recurrence += 1, acknowledged reset
    _nc(s2, "pref:theme", "light", "sess_C", visibility="quieted")
    mercy_trace.run_reflexive_pass(s2, USER)
    m = _marker(s2.trace_markers_view(USER), "quieted_unresolved", "pref:theme")
    checks["recurrence_resurfaces"] = (
        m["status"] == "HELD" and m["recurrence_count"] == 1 and m["acknowledged"] is False
    )

    # --- 6: read-only over evidence --------------------------------------
    s3 = MercyMemorySpine(path=_fresh_path())
    _superseded(s3, "work:db", "sqlite", "sess_A")
    _nc(s3, "work:db", "postgres", "sess_B")
    _reversal(s3, "work:db", "sess_B")
    _reversal(s3, "work:db", "sess_C")
    _nc(s3, "pref:theme", "dark", "sess_B", visibility="quieted")
    s3.record_disposition_evidence(USER, "epistemic_honesty", positive=True, source="user_feedback")
    before = _evidence_snapshot(s3)
    mercy_trace.run_reflexive_pass(s3, USER)
    after = _evidence_snapshot(s3)
    checks["read_only_over_evidence"] = before == after
    checks["pass_did_write_markers"] = len(s3.trace_markers_view(USER)) > 0

    # --- 7: persists across restart --------------------------------------
    reloaded = MercyMemorySpine(path=path)  # same path as lifecycle fixture
    m = _marker(reloaded.trace_markers_view(USER), "quieted_unresolved", "pref:theme")
    checks["persists_across_restart"] = (
        m is not None and m["status"] == "HELD" and m["recurrence_count"] == 1
    )

    return checks


def main():
    checks = run()
    print("Trace / reflexivity (Stage 3 — held-state pattern recognition)\n")
    ok = True
    for name, passed in checks.items():
        ok &= passed
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    print("\n" + "=" * 62)
    print("RESULT:", "reflexive pass is sound + read-only over evidence" if ok
          else "FAILURE — Stage-3 invariant broken")
    print("=" * 62)
    return 0 if ok else 1


def test_trace_reflexivity():
    checks = run()
    failed = [n for n, ok in checks.items() if not ok]
    assert not failed, f"trace reflexivity invariants broken: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
