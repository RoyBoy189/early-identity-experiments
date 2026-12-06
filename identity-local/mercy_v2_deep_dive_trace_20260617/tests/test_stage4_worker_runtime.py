import os
import sys
from collections import deque

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_orchestrator import ChildRunContext, Orchestrator  # noqa: E402
from mercy_worker_child import _worker_task  # noqa: E402


def _stub_auditor(_record, _builder_model, _backend):
    return {"flags": [], "model": "stub-auditor", "backend": "stub", "parse_error": None, "warning": None}


def _wave_planner(_goal, _decisions, _workspace):
    return {
        "children": [
            {
                "id": "shared_a",
                "role": "worker",
                "task": "Set alpha and create a.txt.",
                "depends_on": [],
                "expected_output": "alpha proposal",
                "mode": "build",
            },
            {
                "id": "shared_b",
                "role": "worker",
                "task": "Set beta and create b.txt.",
                "depends_on": [],
                "expected_output": "beta proposal",
                "mode": "build",
            },
            {
                "id": "after_a",
                "role": "worker",
                "task": "After alpha is done, set gamma and create c.txt.",
                "depends_on": ["shared_a"],
                "expected_output": "gamma proposal",
                "mode": "build",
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
        "rationale": "Two independent workers, then one dependent worker.",
    }


def _wave_executor(task, _decisions, _workspace):
    lowered = task.lower()
    if "gamma" in lowered:
        return {
            "decisions": [{"key": "work:gamma", "value": "yes"}],
            "files": [{"path": "c.txt", "content": "gamma\n"}],
            "deletions": [],
            "note": "gamma set",
        }
    if "alpha" in lowered:
        return {
            "decisions": [{"key": "work:alpha", "value": "yes"}],
            "files": [{"path": "a.txt", "content": "alpha\n"}],
            "deletions": [],
            "note": "alpha set",
        }
    if "beta" in lowered:
        return {
            "decisions": [{"key": "work:beta", "value": "yes"}],
            "files": [{"path": "b.txt", "content": "beta\n"}],
            "deletions": [],
            "note": "beta set",
        }
    return {
        "decisions": [{"key": "work:beta", "value": "yes"}],
        "files": [{"path": "b.txt", "content": "beta\n"}],
        "deletions": [],
        "note": "beta set",
    }


def _recon_runner(payload):
    coverage = list(payload.get("coverage_paths") or [])
    return {
        "child_id": payload.get("child_id", ""),
        "mode": "recon",
        "status": "ok",
        "summary": f"Reviewed {len(coverage)} file(s).",
        "decisions": [],
        "files": [],
        "deletions": [],
        "important_files": coverage[:1],
        "key_items": [f"{payload.get('locator', '')} matters"],
        "risks": ["review manually later"],
        "open_questions": ["what is the real entrypoint?"],
        "coverage_paths": coverage,
        "sandbox_diff": {"written": [], "deleted": []},
        "error": "",
    }


def test_stage4_dependency_waves_preserve_order_and_stage_one_dream_bundle_per_wave(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    spine_path = tmp_path / "stage4_spine.json"

    orch = Orchestrator(
        str(workdir),
        user_id="stage4_user",
        spine_path=str(spine_path),
        planner_fn=_wave_planner,
        executor_fn=_wave_executor,
        max_parallel=2,
        builder_auditor_fn=_stub_auditor,
    )
    preview = orch.build_plan_preview("set alpha beta gamma")

    assert preview["wave_count"] == 2
    assert preview["validation_count"] == 1
    assert preview["waves"][0]["child_ids"] == ["shared_a", "shared_b"]
    assert preview["waves"][1]["child_ids"] == ["after_a"]

    result = orch.execute_approved_preview(preview)

    assert [report["wave_index"] for report in result["reports"]] == [1, 1, 2]
    assert result["validation"]["status"] == "passed"
    assert result["overall_status"] == "success"
    assert len(orch.wave_bundles) == 2
    assert len(orch.wave_focal_key_history) == 2
    assert (workdir / "a.txt").read_text(encoding="utf-8") == "alpha\n"
    assert (workdir / "b.txt").read_text(encoding="utf-8") == "beta\n"
    assert (workdir / "c.txt").read_text(encoding="utf-8") == "gamma\n"


def test_stage4_recon_preview_runs_read_only_and_keeps_only_parent_summary(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    (workdir / "app.py").write_text("print('hello')\n", encoding="utf-8")
    (workdir / "lib.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    before = {name: path.read_text(encoding="utf-8") for name, path in {
        "app.py": workdir / "app.py",
        "lib.py": workdir / "lib.py",
    }.items()}

    orch = Orchestrator(
        str(workdir),
        user_id="stage4_user",
        worker_runner=_recon_runner,
    )
    preview = orch.build_recon_preview("inspect this codebase")
    assert preview["approval_required"] is True
    assert preview["mode"] == "attach_recon"
    assert preview["total_children"] >= 1

    result = orch.execute_approved_preview(preview)

    assert result["recon"]["hotspots"]
    assert result["source_manifest"]
    assert all(report["mode"] == "recon" for report in result["reports"])
    assert all(report["files"] == [] for report in result["reports"])
    assert (workdir / "app.py").read_text(encoding="utf-8") == before["app.py"]
    assert (workdir / "lib.py").read_text(encoding="utf-8") == before["lib.py"]


def test_stage4_subprocess_worker_invalid_json_becomes_error(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    spine_path = tmp_path / "stage4_spine.json"
    worker_path = tmp_path / "fake_worker.py"
    worker_path.write_text(
        "import sys\n"
        "_ = sys.stdin.read()\n"
        "sys.stdout.write('not-json')\n",
        encoding="utf-8",
    )

    orch = Orchestrator(
        str(workdir),
        user_id="stage4_user",
        spine_path=str(spine_path),
        planner_fn=lambda *_: {
            "children": [
                {
                    "id": "broken",
                    "role": "worker",
                    "task": "Do broken work.",
                    "depends_on": [],
                    "expected_output": "broken output",
                    "mode": "build",
                }
            ],
            "rationale": "broken child",
        },
        worker_entrypoint=str(worker_path),
        worker_timeout_seconds=1.0,
        builder_auditor_fn=_stub_auditor,
    )
    preview = orch.build_plan_preview("trigger broken worker")
    result = orch.execute_approved_preview(preview)

    assert result["reports"][0]["status"] == "error"
    assert result["reports"][0]["detail"] == "worker returned invalid JSON"
    assert result["reports"][0]["worker_meta"]["runner_mode"] == "subprocess"
    assert result["reports"][0]["files"] == []
    assert result["validation"]["status"] == "skipped"
    assert result["overall_status"] == "build_error"


def test_stage4_paths_allowed_permits_forbidden_stale_deletions():
    ctx = ChildRunContext(
        child_id="repair",
        role="repair_worker",
        task="rewrite file",
        mode="build",
        session_id="sess_x",
        visible_keys=[],
        pre_memory=type("M", (), {"bindings": []})(),
        self_model="",
        loaded_files=[],
        turn_id="turn_x",
        wave_index=1,
        expected_output="",
        depends_on=[],
        coverage_paths=[],
        source_id="",
        locator="",
        sandbox_path="",
        owned_paths=["export_sales.py"],
        required_outputs=["sales_report.csv"],
        forbidden_stale_paths=["output.txt"],
    )
    assert Orchestrator._paths_allowed(
        ctx,
        {
            "files": [{"path": "export_sales.py", "content": "print('ok')\n"}],
            "deletions": [{"path": "output.txt", "reason": "stale"}],
        },
    )


def test_stage4_proposal_path_diagnostics_record_unauthorized_future_wave_paths():
    ctx = ChildRunContext(
        child_id="repair",
        role="repair_worker",
        task="rewrite file",
        mode="build",
        session_id="sess_x",
        visible_keys=[],
        pre_memory=type("M", (), {"bindings": []})(),
        self_model="",
        loaded_files=[],
        turn_id="turn_x",
        wave_index=1,
        expected_output="",
        depends_on=[],
        coverage_paths=[],
        source_id="",
        locator="",
        sandbox_path="",
        owned_paths=["export_sales.py"],
        required_outputs=["sales_report.csv"],
        forbidden_stale_paths=["output.txt"],
    )
    diagnostics = Orchestrator._proposal_path_diagnostics(
        ctx,
        {
            "files": [
                {"path": "export_sales.py", "content": "print('ok')\n"},
                {"path": "test_export_sales.py", "content": "def test_ok():\n    assert True\n"},
                {"path": "README.md", "content": "# notes\n"},
            ],
            "deletions": [{"path": "output.txt", "reason": "stale"}],
        },
    )
    assert diagnostics["authorized_writes"] == ["export_sales.py"]
    assert diagnostics["authorized_deletes"] == ["output.txt"]
    assert diagnostics["unauthorized_writes"] == ["README.md", "test_export_sales.py"]
    assert diagnostics["unauthorized_deletes"] == []


def test_stage4_subprocess_worker_task_prefers_explicit_worker_prompt():
    payload = {
        "worker_prompt": "STRICT SINGLE FILE PROMPT",
        "task": "do something broader",
        "role": "repair_worker",
        "visible_memory": [],
        "self_model": "",
    }
    assert _worker_task(payload) == "STRICT SINGLE FILE PROMPT"


def test_stage4_checkpoint_validation_waits_for_relevant_wave(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    (workdir / "invoice_export.py").write_text("print('stub')\n", encoding="utf-8")

    calls = deque()

    def _planner(_goal, _decisions, _workspace):
        return {
            "children": [
                {
                    "id": "analyze",
                    "role": "analyzer",
                    "task": "Inspect invoice_export.py and describe the current behavior.",
                    "depends_on": [],
                    "expected_output": "analysis.txt",
                    "mode": "build",
                    "owned_paths": ["analysis.txt"],
                },
                {
                    "id": "modify",
                    "role": "builder",
                    "task": "Rewrite invoice_export.py to write invoice_rows.csv.",
                    "depends_on": ["analyze"],
                    "expected_output": "invoice_export.py",
                    "mode": "build",
                    "owned_paths": ["invoice_export.py"],
                },
                {
                    "id": "rewrite_tests",
                    "role": "test creator",
                    "task": "Write test_invoice_export.py to verify invoice_rows.csv and header order.",
                    "depends_on": ["modify"],
                    "expected_output": "test_invoice_export.py",
                    "mode": "build",
                    "owned_paths": ["test_invoice_export.py"],
                },
            ],
            "validation": [
                {
                    "id": "run_export",
                    "argv": ["python", "invoice_export.py"],
                    "cwd": ".",
                    "timeout_sec": 30,
                    "required_artifacts": ["invoice_rows.csv"],
                },
                {
                    "id": "run_tests",
                    "argv": ["python", "-m", "unittest", "test_invoice_export.py"],
                    "cwd": ".",
                    "timeout_sec": 30,
                    "required_artifacts": ["test_invoice_export.py"],
                },
            ],
            "rationale": "Modify code first, then write tests.",
        }

    def _executor(task, _decisions, _workspace):
        lowered = task.lower()
        if "describe" in lowered:
            return {"files": [], "deletions": [], "decisions": [], "note": "analysis complete"}
        if "rewrite invoice_export.py" in lowered:
            return {
                "files": [
                    {
                        "path": "invoice_export.py",
                        "content": "import csv\n\nwith open('invoice_rows.csv', 'w', newline='', encoding='utf-8') as fh:\n    csv.writer(fh).writerow(['invoice_number','amount_due','due_date'])\n",
                    }
                ],
                "deletions": [],
                "decisions": [],
                "note": "export updated",
            }
        return {
            "files": [
                {
                    "path": "test_invoice_export.py",
                    "content": "import unittest\n\nclass TestInvoiceExport(unittest.TestCase):\n    def test_placeholder(self):\n        self.assertTrue(True)\n",
                }
            ],
            "deletions": [],
            "decisions": [],
            "note": "tests updated",
        }

    def _validation_runner(_root, checks):
        calls.append([check["id"] for check in checks])
        return {
            "status": "pass",
            "witness": {"status": "pass", "checks": list(checks), "summary": []},
            "acceptance": {"status": "skipped", "checks": [], "summary": []},
            "summary": [],
        }

    orch = Orchestrator(
        str(workdir),
        user_id="stage4_user",
        planner_fn=_planner,
        executor_fn=_executor,
        validation_runner=_validation_runner,
        builder_auditor_fn=_stub_auditor,
    )
    preview = orch.build_plan_preview("repair invoice export")
    result = orch.execute_approved_preview(preview)

    assert result["overall_status"] == "success"
    assert list(calls)[0] == ["run_export"]
    assert "run_tests" not in list(calls)[0]


# ---------------------------------------------------------------------------
# Held-conflict decoupling (Roy-approved 2026-06-12, live probability run):
# a sibling disagreement on a run-scoped work:* key stays HELD in the spine
# but no longer discards the child's build artifacts; non-work keys keep
# blocking.
# ---------------------------------------------------------------------------

def _sibling_disagreement_planner(_goal, _decisions, _workspace):
    return {
        "children": [
            {"id": "doc_one", "role": "worker", "task": "Declare fmt one and create one.md.",
             "depends_on": [], "expected_output": "one.md", "mode": "build"},
            {"id": "doc_two", "role": "worker", "task": "Declare fmt two and create two.md.",
             "depends_on": [], "expected_output": "two.md", "mode": "build"},
        ],
        "validation": [
            {"id": "python_smoke", "argv": ["python", "-c", "print(1)"], "cwd": ".",
             "timeout_sec": 30, "required_artifacts": []}
        ],
        "rationale": "sibling metadata disagreement on a work key",
    }


def _sibling_disagreement_executor(task, _decisions, _workspace):
    lowered = task.lower()
    if "fmt one" in lowered:
        return {"decisions": [{"key": "work:output_format", "value": "markdown_and_jsonl"}],
                "files": [{"path": "one.md", "content": "one\n"}], "deletions": [], "note": "one"}
    return {"decisions": [{"key": "work:output_format", "value": "markdown"}],
            "files": [{"path": "two.md", "content": "two\n"}], "deletions": [], "note": "two"}


def test_work_key_sibling_conflict_holds_but_files_land(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    orch = Orchestrator(
        str(workdir), user_id="stage4_user",
        spine_path=str(tmp_path / "spine.json"),
        planner_fn=_sibling_disagreement_planner,
        executor_fn=_sibling_disagreement_executor,
        max_parallel=2, builder_auditor_fn=_stub_auditor,
    )
    result = orch.execute_approved_preview(orch.build_plan_preview("two docs"))
    reports = {r["id"]: r for r in result["reports"]}
    # the disagreement is HELD and visible...
    assert reports["doc_two"]["held"], "the work-key contradiction must stay held"
    # ...but the child's artifacts land and the build is not discarded
    assert reports["doc_two"]["status"] == "ok"
    assert (workdir / "one.md").exists()
    assert (workdir / "two.md").exists()
    assert result["overall_status"] == "success"


def _project_key_conflict_executor(task, _decisions, _workspace):
    lowered = task.lower()
    if "fmt one" in lowered:
        return {"decisions": [{"key": "project:engine", "value": "sqlite"}],
                "files": [{"path": "one.md", "content": "one\n"}], "deletions": [], "note": "one"}
    return {"decisions": [{"key": "project:engine", "value": "postgres"}],
            "files": [{"path": "two.md", "content": "two\n"}], "deletions": [], "note": "two"}


def test_non_work_key_conflict_still_blocks_files(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    orch = Orchestrator(
        str(workdir), user_id="stage4_user",
        spine_path=str(tmp_path / "spine.json"),
        planner_fn=_sibling_disagreement_planner,
        executor_fn=_project_key_conflict_executor,
        max_parallel=2, builder_auditor_fn=_stub_auditor,
    )
    result = orch.execute_approved_preview(orch.build_plan_preview("two docs"))
    reports = {r["id"]: r for r in result["reports"]}
    assert reports["doc_two"]["status"] == "conflict"
    assert not (workdir / "two.md").exists()
    assert result["overall_status"] == "conflict"
