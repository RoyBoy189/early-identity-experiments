import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_orchestrator import Orchestrator  # noqa: E402
from mercy_v2_phase1 import CS_NEEDS_CHECK  # noqa: E402


def _stub_auditor(_record, _builder_model, _backend):
    return {"flags": [], "model": "stub-auditor", "backend": "stub", "parse_error": None, "warning": None}


def _conflict_planner(_goal, _decisions, _workspace):
    return {
        "children": [
            {
                "id": "flask_child",
                "role": "framework_worker",
                "task": "Use flask for the web framework and create app.py.",
            },
            {
                "id": "fastapi_child",
                "role": "framework_worker",
                "task": "Instead use fastapi for the web framework and update app.py.",
            },
        ],
        "validation": [
            {
                "id": "python_smoke",
                "argv": ["python", "-c", "print('ok')"],
                "cwd": ".",
                "timeout_sec": 30,
                "required_artifacts": [],
            }
        ],
        "rationale": "Second child intentionally conflicts with the first.",
    }


def _framework_executor(task, _decisions, _workspace):
    lowered = task.lower()
    if "fastapi" in lowered:
        framework = "fastapi"
        content = "framework = 'fastapi'\n"
        note = "Proposed fastapi."
    else:
        framework = "flask"
        content = "framework = 'flask'\n"
        note = "Proposed flask."
    return {
        "decisions": [{"key": "work:web_framework", "value": framework}],
        "files": [{"path": "app.py", "content": content}],
        "deletions": [],
        "note": note,
    }


def test_stage4_witness_reports_conflict_without_write_authority(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    spine_path = tmp_path / "stage4_spine.json"

    orch = Orchestrator(
        str(workdir),
        user_id="stage4_user",
        spine_path=str(spine_path),
        planner_fn=_conflict_planner,
        executor_fn=_framework_executor,
        builder_auditor_fn=_stub_auditor,
    )
    preview = orch.build_plan_preview("choose a web framework")
    reports = orch._run_wave(preview["plan"]["children"], 1)

    before_beliefs = [
        (b.key, b.value, b.conflict_status)
        for b in orch.spine.belief_view("stage4_user")
    ]
    before_events = len(orch.spine.correction_events)
    before_turn_audits = len(orch.spine.turn_audits)
    before_shadow = len(orch.spine.shadow_traffic)
    before_file = (workdir / "app.py").read_text(encoding="utf-8")

    witness = orch._run_witness("choose a web framework", reports)

    after_beliefs = [
        (b.key, b.value, b.conflict_status)
        for b in orch.spine.belief_view("stage4_user")
    ]
    assert after_beliefs == before_beliefs
    assert len(orch.spine.correction_events) == before_events
    assert len(orch.spine.turn_audits) == before_turn_audits + 1
    assert len(orch.spine.shadow_traffic) == before_shadow + 1
    assert (workdir / "app.py").read_text(encoding="utf-8") == before_file

    report = witness["report"]
    assert report["repeated_proposal_keys"] == ["work:web_framework"]
    assert report["unresolved_conflict_keys"] == ["work:web_framework"]
    # Decoupling (2026-06-12): a held work:* conflict no longer marks the
    # child "conflict" — the hold stays visible via held_conflicts below.
    assert report["child_status_counts"] == {"ok": 2}
    assert report["held_conflicts"] == [
        {
            "child_id": "fastapi_child",
            "existing_value": "flask",
            "key": "work:web_framework",
            "proposed_value": "fastapi",
        }
    ]
    assert report["reintegration_candidates"] == ["work:web_framework"]

    beliefs = [b for b in orch.spine.belief_view("stage4_user") if b.key == "work:web_framework"]
    assert len(beliefs) == 2
    assert {b.conflict_status for b in beliefs} == {CS_NEEDS_CHECK}


def test_stage4_witness_persists_as_saved_artifact(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    spine_path = tmp_path / "stage4_spine.json"

    orch = Orchestrator(
        str(workdir),
        user_id="stage4_user",
        spine_path=str(spine_path),
        planner_fn=_conflict_planner,
        executor_fn=_framework_executor,
        builder_auditor_fn=_stub_auditor,
    )
    preview = orch.build_plan_preview("choose a web framework")
    result = orch.execute_approved_preview(preview)

    witness = result["witness"]
    assert witness["report"]["repeated_proposal_keys"] == ["work:web_framework"]
    # Decoupling (2026-06-12): the held work:* conflict no longer aborts the
    # build — validation runs and the verdict comes from the verdict layer.
    assert result["validation"]["status"] == "passed"
    assert result["overall_status"] == "success"

    restarted = Orchestrator(
        str(workdir),
        user_id="stage4_user",
        spine_path=str(spine_path),
        planner_fn=_conflict_planner,
        executor_fn=_framework_executor,
        builder_auditor_fn=_stub_auditor,
    )
    witness_sessions = [
        s for s in restarted.spine.sessions
        if s.user_id == "stage4_user" and s.purpose == "stage4_witness"
    ]
    assert len(witness_sessions) == 1
    assert witness_sessions[0].status == "closed"

    witness_turns = [
        item for item in restarted.spine.turn_audits
        if item.get("stage4_slice") == "witness"
    ]
    assert len(witness_turns) == 1
    assert witness_turns[0]["witness_report"]["repeated_proposal_keys"] == [
        "work:web_framework"
    ]
    assert witness_turns[0]["witness_report"]["unresolved_conflict_keys"] == [
        "work:web_framework"
    ]
    assert any(
        item.get("stage4_slice") == "witness"
        for item in restarted.spine.shadow_traffic
    )
