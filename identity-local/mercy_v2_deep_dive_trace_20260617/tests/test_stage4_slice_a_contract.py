import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_orchestrator import Orchestrator  # noqa: E402


def _stub_auditor(_record, _builder_model, _backend):
    return {"flags": [], "model": "stub-auditor", "backend": "stub", "parse_error": None, "warning": None}


def _single_child_planner(_goal, _decisions, _workspace):
    return {
        "children": [
            {
                "id": "store_language",
                "role": "language_worker",
                "task": "Set the project language to python and create notes.txt.",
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
        "rationale": "One worker is enough for this contract check.",
    }


def _single_child_executor(task, _decisions, _workspace):
    assert "one parent Mercy runtime" in task
    assert "Shared active memory:" in task
    return {
        "decisions": [{"key": "work:language", "value": "python"}],
        "files": [{"path": "notes.txt", "content": "python\n"}],
        "deletions": [],
        "note": "Stored the shared language decision.",
    }


def test_stage4_children_share_parent_identity_and_persist_across_restart(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    spine_path = tmp_path / "stage4_spine.json"

    orch = Orchestrator(
        str(workdir),
        user_id="stage4_user",
        spine_path=str(spine_path),
        planner_fn=_single_child_planner,
        executor_fn=_single_child_executor,
        builder_auditor_fn=_stub_auditor,
    )
    preview = orch.build_plan_preview("set the language")
    assert preview["approval_required"] is True
    assert preview["total_children"] == 1
    assert preview["validation_count"] == 1
    result = orch.execute_approved_preview(preview)

    assert result["reports"][0]["status"] == "ok"
    assert result["validation"]["status"] == "passed"
    assert result["overall_status"] == "success"
    assert (workdir / "notes.txt").read_text(encoding="utf-8") == "python\n"

    sessions = [s for s in orch.spine.sessions if s.user_id == "stage4_user"]
    assert len(sessions) == 6
    assert {s.purpose for s in sessions} == {
        "stage4_planner_preview",
        "stage4_child:store_language:language_worker",
        "stage4_checkpoint_01_wave_01_checkpoint",
        "stage4_validation_witness",
        "stage4_builder_auditor",
        "stage4_witness",
    }
    assert all(s.user_id == "stage4_user" for s in sessions)
    assert all(s.status == "closed" for s in sessions)
    assert len(orch.spine.turn_audits) == 6
    assert len(orch.spine.shadow_traffic) == 6
    assert result["witness"]["report"]["child_count"] == 1

    restarted = Orchestrator(
        str(workdir),
        user_id="stage4_user",
        spine_path=str(spine_path),
        planner_fn=_single_child_planner,
        executor_fn=_single_child_executor,
        builder_auditor_fn=_stub_auditor,
    )
    assert restarted._decisions() == ["work:language = python"]
    assert restarted.spine.status_view("stage4_user", restarted._loaded_files())["beliefCount"] == 1
