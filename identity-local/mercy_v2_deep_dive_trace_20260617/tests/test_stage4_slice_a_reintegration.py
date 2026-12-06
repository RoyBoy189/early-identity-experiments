import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_orchestrator import Orchestrator  # noqa: E402
from mercy_v2_phase1 import CS_ACTIVE, CS_NEEDS_CHECK, CS_SUPERSEDED  # noqa: E402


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


def _confirm_planner(_goal, _decisions, _workspace):
    return {
        "children": [
            {
                "id": "confirm_fastapi",
                "role": "framework_worker",
                "task": "Confirm fastapi for the web framework and update app.py.",
            }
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
        "rationale": "Resolve the held contradiction by repeating the chosen value.",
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


def test_stage4_cross_child_conflict_is_held_then_resolved(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    spine_path = tmp_path / "stage4_spine.json"

    first = Orchestrator(
        str(workdir),
        user_id="stage4_user",
        spine_path=str(spine_path),
        planner_fn=_conflict_planner,
        executor_fn=_framework_executor,
        builder_auditor_fn=_stub_auditor,
    )
    first_preview = first.build_plan_preview("choose a web framework")
    assert first_preview["wave_count"] == 1
    first_result = first.execute_approved_preview(first_preview)

    # Decoupling (2026-06-12): the held work:* conflict stays in the spine
    # (asserted below, unchanged) but the child's artifacts land and the
    # build proceeds to the verdict layer.
    assert [report["status"] for report in first_result["reports"]] == ["ok", "ok"]
    assert first_result["validation"]["status"] == "passed"
    assert first_result["overall_status"] == "success"
    assert first_result["reports"][1]["proposed_files"] == ["app.py"]
    assert first_result["reports"][1]["files"] == ["app.py"]
    assert (workdir / "app.py").read_text(encoding="utf-8") == "framework = 'fastapi'\n"

    beliefs = [b for b in first.spine.belief_view("stage4_user") if b.key == "work:web_framework"]
    assert len(beliefs) == 2
    assert {b.conflict_status for b in beliefs} == {CS_NEEDS_CHECK}
    assert first.spine.status_view("stage4_user", first._loaded_files())["unresolvedConflictSets"] == 1
    assert all("trace_reflexivity" in item for item in first.spine.shadow_traffic)

    second = Orchestrator(
        str(workdir),
        user_id="stage4_user",
        spine_path=str(spine_path),
        planner_fn=_confirm_planner,
        executor_fn=_framework_executor,
        builder_auditor_fn=_stub_auditor,
    )
    second_preview = second.build_plan_preview("resolve the framework choice")
    second_result = second.execute_approved_preview(second_preview)

    assert second_result["reports"][0]["status"] == "ok"
    assert second_result["validation"]["status"] == "passed"
    assert second_result["overall_status"] == "success"
    assert (workdir / "app.py").read_text(encoding="utf-8") == "framework = 'fastapi'\n"

    final_beliefs = [b for b in second.spine.belief_view("stage4_user") if b.key == "work:web_framework"]
    assert len(final_beliefs) == 1
    assert final_beliefs[0].conflict_status == CS_ACTIVE
    assert final_beliefs[0].value == "fastapi"

    history = second.spine.history_view("stage4_user", "work:web_framework")
    assert any(item.value == "flask" and item.conflict_status == CS_SUPERSEDED for item in history)
    assert second.spine.correction_events[-1].resolution_type == "resolve_needs_check"
