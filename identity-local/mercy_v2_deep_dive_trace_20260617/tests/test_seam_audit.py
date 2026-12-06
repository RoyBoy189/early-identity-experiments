"""Seam-integrity audit (2026-06-13): measure how often parent-OWNED payloads
get silently dropped at organ handoffs.

This session's diagnosis was that Mercy's organs are sound but the SEAMS between
them are lossy — typed, owned payloads vanish at handoffs with no error (A1's
seeded probe dropped before build_knowledge_brief; the 5-instance silent-drop
class of clarification answers). This module is OBSERVE-ONLY: it detects, scores,
and logs drops; it changes no behavior. Phase 1's job is an honest, falsifiable
count — including a deliberately-lossy reference arm so a "zero drops" result
can't be hollow.

Pressure kernel borrowed (reimplemented, not imported) from Claire's CP_user
(E:\\LSE\\Claire\\claire\\signals.py): CP(t+1) = clip(decay*CP(t) + score, 0, 1)
— a chronically leaky seam accrues pressure instead of registering as N
forgotten one-offs.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_seam_audit as msa  # noqa: E402


def test_dropped_payload_detected():
    r = msa.audit_seam("gather_to_brief",
                       owned_before=["api_existence::numpy.lyapunov_spectrum", "cat_b"],
                       owned_after=["cat_b"])
    assert r.dropped == ["api_existence::numpy.lyapunov_spectrum"]
    assert r.unhandled == []
    assert not r.ok          # a drop means the seam was not clean this crossing
    assert r.drop_count == 1


def test_unhandled_input_detected():
    # clarify->merge framing: an answer arrived but reached no typed destination.
    r = msa.audit_seam("clarify_to_merge",
                       owned_before=[], owned_after=[],
                       arrived_inputs=["interface_shape", "mystery_field"],
                       consumed_inputs=["interface_shape"])
    assert r.unhandled == ["mystery_field"]
    assert r.dropped == []
    assert not r.ok
    assert r.drop_count == 1


def test_clean_handoff_scores_zero():
    r = msa.audit_seam("gather_to_brief",
                       owned_before=["a", "b"], owned_after=["a", "b"],
                       arrived_inputs=["x"], consumed_inputs=["x"])
    assert r.dropped == [] and r.unhandled == []
    assert r.ok
    assert r.drop_count == 0
    assert msa.seam_pressure(0.0, r.drop_count) == 0.0


def test_pressure_accumulates_then_decays():
    # repeated drops build pressure; a clean crossing lets it decay.
    p = 0.0
    p = msa.seam_pressure(p, 1)      # one drop
    assert p > 0.0
    p_after_two = msa.seam_pressure(p, 1)
    assert p_after_two > p           # accrues
    p_clean = msa.seam_pressure(p_after_two, 0)
    assert p_clean < p_after_two     # decays toward 0 when clean
    # bounded to [0, 1] under sustained drops
    hot = 0.0
    for _ in range(20):
        hot = msa.seam_pressure(hot, 5)
    assert 0.0 <= hot <= 1.0


def test_detector_is_observe_only():
    # The detector must not mutate its inputs (it only reads + reports).
    before = ["a", "b"]
    after = ["a"]
    arrived = ["x", "y"]
    consumed = ["x"]
    msa.audit_seam("s", owned_before=before, owned_after=after,
                   arrived_inputs=arrived, consumed_inputs=consumed)
    assert before == ["a", "b"]
    assert after == ["a"]
    assert arrived == ["x", "y"]
    assert consumed == ["x"]


def test_reference_arm_must_trip():
    # Anti-hollow (Claire fixed-probe / eval deliberately-failing arm): a known
    # lossy seam MUST register a drop. If this ever returns ok, the audit is
    # broken and a "zero real drops" corpus result cannot be trusted.
    r = msa.deliberately_lossy_reference_arm()
    assert not r.ok
    assert r.drop_count >= 1
    assert "reference" in r.seam


def test_telemetry_row_shape_and_write(tmp_path, monkeypatch):
    monkeypatch.setattr(msa, "_SEAM_AUDIT_DIR", str(tmp_path / "seam_audit"))
    r = msa.audit_seam("gather_to_brief", owned_before=["a"], owned_after=[])
    msa.record_seam_audit(r, pressure=msa.seam_pressure(0.0, r.drop_count))
    import glob, json
    files = glob.glob(str(tmp_path / "seam_audit" / "*.jsonl"))
    assert len(files) == 1
    row = json.loads(open(files[0], encoding="utf-8").read().splitlines()[0])
    assert row["seam"] == "gather_to_brief"
    assert row["dropped"] == ["a"]
    assert row["drop_count"] == 1
    assert row["owned_before_count"] == 1
    assert row["at_risk_count"] == 1
    assert "pressure" in row and "ts" in row


def test_record_is_best_effort_never_raises(monkeypatch):
    # Telemetry failure must never break the live path (it is observe-only).
    monkeypatch.setattr(msa, "_SEAM_AUDIT_DIR", "\x00:/nonexistent-illegal-path")
    r = msa.audit_seam("s", owned_before=["a"], owned_after=[])
    # should swallow the OSError and return without raising
    msa.record_seam_audit(r, pressure=0.5)


# --- tap-helper logic (the load-bearing per-seam set computation) ---

def test_gather_tap_seeded_ids_before_vs_after():
    preview_plan = {"investigations": [
        {"category": "Handout Content Analysis", "seeded_by": ""},
        {"category": "api_existence::numpy.lyapunov_spectrum", "seeded_by": "goal_scan"},
    ]}
    executed_plan = {"investigations": [
        {"category": "Handout Content Analysis", "seeded_by": ""},
    ]}
    before = msa.seeded_investigation_ids(preview_plan)
    after = msa.seeded_investigation_ids(executed_plan)
    assert before == ["api_existence::numpy.lyapunov_spectrum"]
    assert after == []  # the executed plan dropped the seeded investigation
    r = msa.audit_seam("gather_to_brief", owned_before=before, owned_after=after)
    assert r.dropped == ["api_existence::numpy.lyapunov_spectrum"]
    # tolerant of junk
    assert msa.seeded_investigation_ids(None) == []
    assert msa.seeded_investigation_ids({"investigations": ["not-a-dict"]}) == []


def test_reassert_owned_items_reinjects_dropped():
    # The proven gather->brief reconcile, generalized: an owned item missing
    # from the executed list is re-injected; a survivor is a no-op (not duped).
    existing = [{"category": "model_a", "seeded_by": ""}]
    owned_source = [
        {"category": "model_a", "seeded_by": ""},  # not owned -> ignored
        {"category": "seeded_x", "seeded_by": "goal_scan"},  # owned, missing -> re-injected
    ]
    out = msa.reassert_owned_items(
        existing, owned_source,
        key_fn=lambda i: str(i.get("category", "") or "").strip(),
        provenance_ok=lambda i: str(i.get("seeded_by", "") or "") == "goal_scan",
    )
    cats = [i["category"] for i in out]
    assert cats == ["model_a", "seeded_x"]  # existing kept first, owned appended


def test_reassert_owned_items_noop_when_survived():
    existing = [{"category": "seeded_x", "seeded_by": "goal_scan"}]
    owned_source = [{"category": "seeded_x", "seeded_by": "goal_scan"}]
    out = msa.reassert_owned_items(
        existing, owned_source,
        key_fn=lambda i: str(i.get("category", "") or "").strip(),
        provenance_ok=lambda i: str(i.get("seeded_by", "") or "") == "goal_scan",
    )
    assert [i["category"] for i in out] == ["seeded_x"]  # no duplicate, no-op


def test_reassert_owned_items_ignores_non_owned_and_blank_keys():
    existing = []
    owned_source = [
        {"category": "not_owned", "seeded_by": ""},
        {"category": "", "seeded_by": "goal_scan"},  # blank key -> skipped
        {"category": "seeded_y", "seeded_by": "goal_scan"},
    ]
    out = msa.reassert_owned_items(
        existing, owned_source,
        key_fn=lambda i: str(i.get("category", "") or "").strip(),
        provenance_ok=lambda i: str(i.get("seeded_by", "") or "") == "goal_scan",
    )
    assert [i["category"] for i in out] == ["seeded_y"]


def test_clarify_tap_flags_only_catchall_answers():
    from mercy_stage4_intake import clarify_seam_sets
    mapping = {"interface_shape": "interface_shape", "review_step": "review_step"}
    answers = {"interface_shape": "cli", "substantive::01": "do X", "mystery_field": "z"}
    arrived, consumed = clarify_seam_sets(answers, mapping)
    assert set(arrived) == {"interface_shape", "substantive::01", "mystery_field"}
    assert set(consumed) == {"interface_shape", "substantive::01"}  # mystery_field NOT consumed
    r = msa.audit_seam("clarify_to_merge", arrived_inputs=arrived, consumed_inputs=consumed)
    assert r.unhandled == ["mystery_field"]  # the silent-drop signal
