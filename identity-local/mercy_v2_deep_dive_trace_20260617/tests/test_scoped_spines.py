"""Slice 2 — Scoped-spine routing tests.

What we pin deterministically (the load-bearing routing rule):

  * disposition events ALWAYS land in the organism spine, even when produced
    during project work. Project spines never grow disposition state.
  * Bulky per-project state (turn_audits, shadow_traffic, bindings, ...) lands
    in the addressed project spine, never in organism.
  * Fork clones beliefs/briefs/contracts but CLEARS previews + in-flight
    repair state, AND does NOT clone disposition (it stays on organism).
  * Migration backs up the legacy single spine to .preMigration and seeds a
    clean organism spine + empty project_spines/.

Run:  python tests/test_scoped_spines.py
"""

import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_scoped_spines as mss  # noqa: E402


def run():
    checks = {}
    root = tempfile.mkdtemp(prefix="scoped_spine_")
    router = mss.ScopedSpineRouter(runtime_root=root)

    # =====================================================================
    # 1. Routing rule pure functions
    # =====================================================================
    checks["organism_section_dispositions"] = mss.is_organism_target("dispositions")
    checks["organism_section_trace_markers"] = mss.is_organism_target("trace_markers")
    checks["project_section_bindings"] = mss.is_project_target("bindings")
    checks["project_section_audits"] = mss.is_project_target("turn_audits")
    checks["organism_axis_honesty"] = mss.is_organism_target("disposition_event", "epistemic_honesty")
    checks["organism_axis_auditor"] = mss.is_organism_target("disposition_event", "comm_child_auditor")
    checks["unknown_axis_rejected"] = not mss.is_organism_target("disposition_event", "made_up")

    # =====================================================================
    # 2. Project session ops + organism registers each
    # =====================================================================
    pa = router.new_project(label="A")
    pb = router.new_project(label="B")
    org = router.organism()
    psids = {p["project_session_id"] for p in org.list_projects()}
    checks["organism_registered_both_projects"] = pa in psids and pb in psids

    # =====================================================================
    # 3. Routing: project writes go to the project spine ONLY
    # =====================================================================
    router.route_project_write(pa, "bindings", {"key": "work:lang", "value": "python"})
    router.route_project_write(pa, "turn_audits", {"id": "t1", "data": "x"})
    router.route_project_write(pb, "bindings", {"key": "work:lang", "value": "javascript"})

    sa = router.project(pa).state
    sb = router.project(pb).state
    checks["project_a_has_its_bindings"] = sa["bindings"] and sa["bindings"][0]["value"] == "python"
    checks["project_a_has_its_audits"] = len(sa["turn_audits"]) == 1
    checks["project_b_isolated"] = sb["bindings"] and sb["bindings"][0]["value"] == "javascript"
    checks["project_b_has_no_audits"] = len(sb["turn_audits"]) == 0

    # =====================================================================
    # 4. Routing: disposition events ALWAYS go to organism
    # =====================================================================
    router.route_disposition_event({
        "axis": "epistemic_honesty", "positive": True,
        "source": "user_feedback", "note": "spoke straight",
        "project_session_id": pa,
    })
    router.route_disposition_event({
        "axis": "comm_child_auditor", "positive": False,
        "source": "user_feedback", "note": "auditor mis-flagged",
        "project_session_id": pb,
    })
    org = router.organism()
    checks["organism_has_disposition_events"] = len(org.state["disposition_events"]) == 2
    # critical: project spines must NOT carry disposition state
    sa = router.project(pa).state
    sb = router.project(pb).state
    checks["project_a_has_no_disposition"] = not sa.get("dispositions") and not sa.get("disposition_events")
    checks["project_b_has_no_disposition"] = not sb.get("dispositions") and not sb.get("disposition_events")

    # =====================================================================
    # 5. Disposition route rejects non-organism axes (programmer-error fence)
    # =====================================================================
    try:
        router.route_disposition_event({"axis": "made_up_axis", "positive": True,
                                          "source": "user_feedback"})
        checks["non_organism_axis_rejected"] = False
    except ValueError:
        checks["non_organism_axis_rejected"] = True

    # =====================================================================
    # 6. Fork semantics
    # =====================================================================
    # seed project A with a brief + a preview + an in-flight repair state
    pa_obj = router.project(pa)
    pa_obj.set_dict("briefs", "outline", "essay outline v1")
    pa_obj.set_dict("build_state", "last_contract", {"task_class": "tool_or_cli"})
    pa_obj.append("previews", {"step": "preview_v1"})
    pa_obj.append("shadow_traffic", {"id": "shadow_1"})
    pa_obj.append("turn_audits", {"id": "audit_repair"})  # in-flight

    pa_fork = router.fork_project(pa, label="A fork")
    forked = router.project(pa_fork).state
    # carried forward
    checks["fork_carried_brief"] = forked["briefs"].get("outline") == "essay outline v1"
    checks["fork_carried_contract"] = forked["build_state"].get("last_contract", {}).get("task_class") == "tool_or_cli"
    checks["fork_carried_bindings"] = bool(forked["bindings"])
    # cleared
    checks["fork_cleared_previews"] = forked["previews"] == []
    checks["fork_cleared_shadow"] = forked["shadow_traffic"] == []
    checks["fork_cleared_audits"] = forked["turn_audits"] == []
    # disposition was NOT carried — it lives only on organism
    checks["fork_did_not_carry_disposition"] = not forked.get("dispositions") and not forked.get("disposition_events")
    # organism registered the fork
    org_after = router.organism()
    psids_after = {p["project_session_id"] for p in org_after.list_projects()}
    checks["fork_registered_in_organism"] = pa_fork in psids_after

    # =====================================================================
    # 7. Archive flips the organism flag (project spine untouched)
    # =====================================================================
    router.archive_project(pb)
    org = router.organism()
    entry = next(p for p in org.list_projects() if p["project_session_id"] == pb)
    checks["archive_marks_archived_in_organism"] = entry["archived"] is True

    # =====================================================================
    # 8. Organism size budget — small, well below 256 KB after these writes
    # =====================================================================
    size = router.organism().size_bytes()
    checks["organism_stays_small"] = size < mss.ORGANISM_SIZE_BUDGET_BYTES

    # =====================================================================
    # 9. Migration helper — backs up legacy + seeds clean
    # =====================================================================
    mig_root = tempfile.mkdtemp(prefix="mig_")
    # plant a fake legacy 1 MB spine
    legacy = os.path.join(mig_root, "bridge_spine.json")
    with open(legacy, "w", encoding="utf-8") as fh:
        json.dump({"version": 2, "bindings": [{"x": i} for i in range(100)]}, fh)
    result = mss.migrate_legacy_spine(mig_root)
    checks["migration_backed_up"] = result["legacy_backed_up"] and os.path.exists(result["backup_path"])
    checks["migration_seeded_organism"] = os.path.exists(result["organism_path"])
    checks["migration_made_project_dir"] = os.path.isdir(result["project_dir"])
    # idempotent — running it again does NOT overwrite the backup
    mtime_before = os.path.getmtime(result["backup_path"])
    mss.migrate_legacy_spine(mig_root)
    mtime_after = os.path.getmtime(result["backup_path"])
    checks["migration_idempotent_on_backup"] = mtime_before == mtime_after

    return checks


def main():
    checks = run()
    print("Scoped-spine routing (slice 2)\n")
    ok = True
    for name, passed in checks.items():
        ok &= passed
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    print("\nRESULT:", "routing rule pinned; disposition stays in organism; fork honest; migration backs up"
          if ok else "FAILURE")
    return 0 if ok else 1


def test_scoped_spines():
    checks = run()
    failed = [n for n, ok in checks.items() if not ok]
    assert not failed, f"scoped spines broken: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
