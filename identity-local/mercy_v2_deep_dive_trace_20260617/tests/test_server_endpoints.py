"""Server adapter helpers - endpoint-facing guarantees."""

import base64
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_server  # noqa: E402
from mercy_bridge import MercyV2Bridge  # noqa: E402
from mercy_memory_spine import MercyMemorySpine  # noqa: E402
from mercy_project_sessions import ProjectSessionStore  # noqa: E402


def _bridge():
    path = os.path.join(tempfile.mkdtemp(prefix="server_api_"), "spine.json")
    return MercyV2Bridge(user_id="server_api_user", base_user_id="server_api_user", spine_path=path)


def _session_store():
    path = os.path.join(tempfile.mkdtemp(prefix="server_projects_"), "project_sessions.json")
    return ProjectSessionStore(path)


def _active_project_session_id(title: str = "Test Project") -> str:
    store = _session_store()
    mercy_server.PROJECT_SESSIONS = store
    record = store.create_session(base_user_id="server_api_user", title=title, select=True)
    return record.project_session_id


def _fake_upload() -> str:
    return base64.b64encode(b"fake document bytes").decode("ascii")


# After Finding #1 (Path B), the deterministic provenance gate in
# missing_critical_fields fires clarification_required whenever the research
# path has populated preference fields (interface_shape, output_format,
# review_step) from contract_hypothesis without USER_CORRECTION confirmation.
# Tests that previously expected a direct pending_approval / planning_failure
# after _execute_stage4_research_preview now need to navigate the clarification
# round. This helper centralizes that pattern.
def _supply_preference_clarification(
    preview,
    *,
    goal,
    workdir,
    project_session_id,
    answers=None,
):
    if preview.get("status") != "clarification_required":
        return preview
    final_answers = dict(answers or {})
    final_answers.setdefault("interface_shape", "cli")
    final_answers.setdefault("output_format", "json")
    final_answers.setdefault("review_step", "export directly")
    return mercy_server._stage4_plan_preview_response(
        goal,
        workdir,
        project_session_id=project_session_id,
        prior_state=preview,
        answers=final_answers,
    )


def test_run_plan_delegates_to_strategic_planner():
    saved = mercy_server.msp.plan_with_research
    try:
        mercy_server.msp.plan_with_research = lambda goal: {
            "plan": {"goal": goal},
            "audit": {"passed": True, "violations": []},
            "n_children": 1,
            "research": [],
        }
        out = mercy_server._run_plan("build parser")
        assert out["plan"]["goal"] == "build parser"
        assert out["audit"]["passed"] is True
    finally:
        mercy_server.msp.plan_with_research = saved


def test_plan_approval_records_persistent_audit_and_shadow():
    saved = mercy_server.BRIDGE
    saved_store = mercy_server.PROJECT_SESSIONS
    try:
        bridge = _bridge()
        mercy_server.BRIDGE = bridge
        project_session_id = _active_project_session_id("Plan Approval Audit")
        out = mercy_server._record_plan_approval(
            "build parser",
            {"plan": {"goal": "build parser", "children": [{"id": "impl"}]}},
            project_session_id=project_session_id,
        )
        assert out["approved"] is True
        assert out["audit_ref"]
        assert out["shadow_ref"]

        project = MercyMemorySpine(mercy_server.PROJECT_SESSIONS.require(project_session_id).project_spine_path)
        sessions = [
            s for s in project.sessions
            if s.user_id == mercy_server.PROJECT_SESSIONS.require(project_session_id).project_user_id
            and s.purpose == "web_plan_approval"
        ]
        assert len(sessions) == 1
        assert sessions[0].status == "closed"

        turn = project.turn_audits[-1]
        assert turn["stage"] == "web_plan_approval"
        assert turn["goal"] == "build parser"
        assert turn["approved"] is True
        assert turn["preview_payload"]["plan"]["goal"] == "build parser"

        shadow = project.shadow_traffic[-1]
        assert shadow["stage"] == "web_plan_approval"
        assert shadow["approved"] is True
    finally:
        mercy_server.PROJECT_SESSIONS = saved_store
        mercy_server.BRIDGE = saved


def test_preview_resolution_records_rejection_and_revision():
    saved = mercy_server.BRIDGE
    saved_store = mercy_server.PROJECT_SESSIONS
    try:
        bridge = _bridge()
        mercy_server.BRIDGE = bridge
        project_session_id = _active_project_session_id("Preview Resolution Audit")
        out = mercy_server._record_preview_resolution(
            "web_source_plan_approval",
            goal="inspect sources",
            preview_payload={"preview_id": "p1", "mode": "gather_preview"},
            approved=False,
            revised_ids=["research_01"],
            user_note="narrow this first",
            project_session_id=project_session_id,
        )
        assert out["approved"] is False

        project = MercyMemorySpine(mercy_server.PROJECT_SESSIONS.require(project_session_id).project_spine_path)
        turn = project.turn_audits[-1]
        assert turn["stage"] == "web_source_plan_approval"
        assert turn["approved"] is False
        assert turn["revised_ids"] == ["research_01"]
        assert turn["user_note"] == "narrow this first"
    finally:
        mercy_server.PROJECT_SESSIONS = saved_store
        mercy_server.BRIDGE = saved


def test_preview_filters_narrow_children_and_sources():
    stage4_preview = {
        "goal": "build parser",
        "plan": {
            "children": [
                {"id": "a", "depends_on": []},
                {"id": "b", "depends_on": ["a"]},
                {"id": "c", "depends_on": ["b"]},
            ],
            "validation": [{"id": "smoke", "argv": ["python", "-c", "print('ok')"]}],
        },
        "total_children": 3,
    }
    narrowed = mercy_server._filtered_stage4_preview(stage4_preview, ["b", "c"])
    assert [child["id"] for child in narrowed["plan"]["children"]] == ["b", "c"]
    assert narrowed["plan"]["children"][0]["depends_on"] == []
    assert narrowed["plan"]["children"][1]["depends_on"] == ["b"]
    assert narrowed["total_children"] == 2

    source_preview = {
        "mode": "attach_recon",
        "sources": [
            {"source_id": "s1", "child_count": 1},
            {"source_id": "s2", "child_count": 1},
        ],
        "plan": {
            "children": [
                {"id": "c1", "source_id": "s1"},
                {"id": "c2", "source_id": "s2"},
            ]
        },
        "total_children": 2,
    }
    narrowed_source = mercy_server._filtered_source_preview(source_preview, ["s2"])
    assert [source["source_id"] for source in narrowed_source["sources"]] == ["s2"]
    assert [child["id"] for child in narrowed_source["plan"]["children"]] == ["c2"]
    assert narrowed_source["total_children"] == 1


def test_stage4_plan_preview_can_require_clarification_and_then_unlock():
    saved_bridge = mercy_server.BRIDGE
    saved_project_sessions = mercy_server.PROJECT_SESSIONS
    saved_build_gather_preview = mercy_server.msp.build_gather_preview
    saved_execute_gather_preview = mercy_server.msp.execute_gather_preview
    try:
        mercy_server.BRIDGE = _bridge()
        mercy_server.msp.build_gather_preview = lambda goal, document_sources=None, research_profile="", task_class="": {
            "sources": [
                {
                    "source_id": "rq1",
                    "source_kind": "research_question",
                    "label": "Inspect the likely spreadsheet export formats and reproduction requirements before clarification.",
                    "locator": "stage4_preflight:artifact+method",
                }
            ]
        }
        mercy_server.msp.execute_gather_preview = lambda preview: {
            "research_profile": "artifact_reproduction",
            "research": [
                {
                    "question": "What likely deliverable should the parent confirm first?",
                    "brief": "Spreadsheet-template reproduction tasks usually export XLSX, but the parent still needs the user to confirm the exact format and fidelity expectations.",
                    "research_category": "artifact-generation implementation approach",
                }
            ],
            "actual_sources": [
                {"source_id": "rq1", "locator": "stage4_preflight:artifact+method"}
            ],
        }
        project_session_id = _active_project_session_id("Stage4 Intake")
        preview = mercy_server._stage4_plan_preview_response(
            "Make software that makes a spreadsheet from a photo someone sends me.",
            tempfile.mkdtemp(prefix="stage4_intake_"),
            project_session_id=project_session_id,
        )
        assert preview["status"] == "research_preview_required"
        assert preview["mode"] == "stage4_research_preview"
        assert preview["phase"] == "grounding_preview"
        assert preview["preview_id"] in mercy_server.PENDING_PREVIEWS[project_session_id]
        researched = mercy_server._execute_stage4_research_preview(preview)
        assert researched["status"] == "clarification_required"
        assert researched["phase"] == "clarification"
        assert researched["knowledge_brief"]["open_decisions"]
        assert "parent already ran a short research wave" in researched["notes_for_user"]
        followup = mercy_server._stage4_plan_preview_response(
            (
                "Build a Python script named build_photo_sheet.py that creates photo_sheet.xlsx from a photo.\n\n"
                "Use these row labels in this exact order in column A:\n"
                "- Income\n"
                "- Expense\n"
                "- Net Income\n\n"
                "Requirements:\n"
                "- worksheet name: Income Expense Template\n"
                "- month headers January, February, March\n"
            ),
            preview["workdir"],
            project_session_id=project_session_id,
            prior_state=researched,
            answers={
                "input_type": "photo, pdf",
                "output_format": "xlsx",
                "required_columns": "January, February, March",
                "interface_shape": "script",
                "review_step": "required",
            },
        )
        assert followup["status"] == "pending_approval"
        assert followup["phase"] == "execution_preview"
        assert followup["intake_spec"]["interface_shape"] == "script"
        assert followup["parent_owned_scaffold"]["enabled"] is True
        assert [child["id"] for child in followup["plan"]["children"]] == ["artifact_builder"]
        assert followup["plan"]["children"][0]["role"] == "artifact_builder"
        assert "Do not perform OCR" in followup["plan"]["children"][0]["task"]
        assert os.path.exists(os.path.join(followup["workdir"], ".mercy_acceptance", "verify_workbook.py"))
    finally:
        mercy_server.msp.build_gather_preview = saved_build_gather_preview
        mercy_server.msp.execute_gather_preview = saved_execute_gather_preview
        mercy_server.BRIDGE = saved_bridge
        mercy_server.PROJECT_SESSIONS = saved_project_sessions


def test_stage4_plan_preview_uses_discovery_packet_to_unlock_scaffold_defaults():
    saved_bridge = mercy_server.BRIDGE
    saved_project_sessions = mercy_server.PROJECT_SESSIONS
    saved_build_gather_preview = mercy_server.msp.build_gather_preview
    saved_execute_gather_preview = mercy_server.msp.execute_gather_preview
    try:
        mercy_server.BRIDGE = _bridge()
        mercy_server.msp.build_gather_preview = lambda goal, document_sources=None, research_profile="", task_class="": {
            "sources": [
                {
                    "source_id": "rq1",
                    "source_kind": "research_question",
                    "label": "Inspect the photo-derived worksheet structure and likely spreadsheet build approach before clarification.",
                    "locator": "stage4_preflight:photo+spreadsheet",
                }
            ]
        }
        mercy_server.msp.execute_gather_preview = lambda preview: {
            "research_profile": "artifact_reproduction",
            "research": [
                {
                    "question": "What workbook format and method are most likely?",
                    "brief": "A real XLSX workbook generated with openpyxl is the simplest grounded fit once the row labels and month layout are confirmed.",
                    "research_category": "artifact-generation implementation approach",
                }
            ],
            "actual_sources": [
                {"source_id": "rq1", "locator": "stage4_preflight:photo+spreadsheet"}
            ],
        }
        project_session_id = _active_project_session_id("Stage4 Discovery")
        preview = mercy_server._stage4_plan_preview_response(
            "Build software that creates a spreadsheet from the photo at reference/IMG_3465_converted.png.",
            tempfile.mkdtemp(prefix="stage4_discovery_"),
            project_session_id=project_session_id,
        )
        assert preview["status"] == "research_preview_required"

        saved_discovery = mercy_server.msd.discover_project_context
        try:
            mercy_server.msd.discover_project_context = lambda goal, workdir, intake_spec=None: {
                "status": "ok",
                "artifact_paths": [os.path.join(workdir, "reference", "IMG_3465_converted.png")],
                "artifacts": [],
                "spec_updates": {
                    "required_row_labels": ["Income", "Expense", "Net Income"],
                    "worksheet_name": "Generated Spreadsheet",
                    "exact_filenames": ["generated_spreadsheet.xlsx", "build_generated_spreadsheet.py"],
                    "allowed_libs": ["openpyxl"],
                },
                "method_hints": ["Use openpyxl to create a real XLSX workbook file."],
                "planner_packet": (
                    "Build software that creates a spreadsheet from the photo at reference/IMG_3465_converted.png.\n\n"
                    "PARENT DISCOVERY PACKET (grounded local context):\n"
                    "- discovered candidate row labels:\n"
                    "  - Income\n"
                    "  - Expense\n"
                    "  - Net Income\n"
                ),
                "notes_for_user": "The parent inspected local artifacts referenced in the goal.",
            }
            researched = mercy_server._execute_stage4_research_preview(preview)
            assert researched["status"] == "clarification_required"
            assert researched["phase"] == "clarification"
            assert "Current grounded output guess" in researched["questions"][0]["help_text"] or any(
                "Current grounded output guess" in str(question.get("help_text", "") or "")
                for question in researched["questions"]
            )
            followup = mercy_server._stage4_plan_preview_response(
                preview["goal"],
                preview["workdir"],
                project_session_id=project_session_id,
                prior_state=researched,
                answers={
                    "input_type": "photo",
                    "output_format": "xlsx",
                    "required_columns": "January, February, March",
                    "interface_shape": "script",
                    "review_step": "export directly",
                },
            )
            assert followup["status"] == "pending_approval"
            assert followup["phase"] == "execution_preview"
            assert followup["parent_owned_scaffold"]["enabled"] is True
            assert followup["intake_spec"]["required_row_labels"] == ["Income", "Expense", "Net Income"]
            assert followup["intake_spec"]["exact_filenames"] == ["generated_spreadsheet.xlsx", "build_generated_spreadsheet.py"]
            assert [child["id"] for child in followup["plan"]["children"]] == ["artifact_builder"]
            assert followup["plan"]["children"][0]["role"] == "artifact_builder"
            assert followup["plan"]["children"][0]["owned_paths"] == ["build_generated_spreadsheet.py"]
            assert "Do not perform OCR" in followup["plan"]["children"][0]["task"]
            acceptance_ids = [check["id"] for check in list(followup["plan"]["acceptance"] or [])]
            assert "builder_not_runtime_ocr" in acceptance_ids
            assert "PARENT DISCOVERY PACKET" in followup["planner_goal"]
        finally:
            mercy_server.msd.discover_project_context = saved_discovery
    finally:
        mercy_server.msp.build_gather_preview = saved_build_gather_preview
        mercy_server.msp.execute_gather_preview = saved_execute_gather_preview
        mercy_server.BRIDGE = saved_bridge
        mercy_server.PROJECT_SESSIONS = saved_project_sessions


def test_stage4_research_to_clarification_uses_ml_deliverable_questions_not_output_format():
    saved_bridge = mercy_server.BRIDGE
    saved_project_sessions = mercy_server.PROJECT_SESSIONS
    saved_build_gather_preview = mercy_server.msp.build_gather_preview
    saved_execute_gather_preview = mercy_server.msp.execute_gather_preview
    try:
        mercy_server.BRIDGE = _bridge()
        mercy_server.msp.build_gather_preview = lambda goal, document_sources=None, research_profile="", task_class="": {
            "research_profile": "ml_training_pipeline",
            "queries": [
                "What small-scale architectures and Kaggle GPU constraints are practical?",
                "What dataset and dataloader patterns are recommended?",
                "What training loop outputs and failure mitigations are standard?",
            ],
            "sources": [
                {
                    "source_id": "rq1",
                    "source_kind": "research_question",
                    "label": "What small-scale architectures and Kaggle GPU constraints are practical?",
                    "locator": "provider=duckduckgo_lite",
                }
            ],
        }
        mercy_server.msp.execute_gather_preview = lambda preview: {
            "research_profile": "ml_training_pipeline",
            "queries": list(preview.get("queries") or []),
            "research": [
                {
                    "question": "What small-scale architectures and Kaggle GPU constraints are practical?",
                    "brief": "Small DCGAN-style baselines and lightweight diffusion variants are plausible only if the parent keeps the first deliverable small and Kaggle-scoped.",
                    "research_category": "environment constraints + architecture candidates",
                    "sources": ["https://example.com/a", "https://example.com/b"],
                    "fetched_urls": ["https://example.com/a"],
                    "fetch_failures": [],
                    "evidence_level": "fetched_extract",
                    "sufficiency": "sufficient",
                    "result_count": 2,
                    "search_provider": "duckduckgo_lite",
                    "search_status": "ok",
                    "search_warning": "",
                }
            ],
            "actual_sources": [
                {"source_id": "rq1", "locator": "provider=duckduckgo_lite", "fetched_urls": ["https://example.com/a"]}
            ],
        }
        project_session_id = _active_project_session_id("ML Research Clarification")
        ml_goal = "Build a Kaggle-ready prototype project that trains a small pixel-art sprite generator on Kaggle free GPU."
        ml_workdir = tempfile.mkdtemp(prefix="stage4_ml_preflight_")
        preview = mercy_server._stage4_plan_preview_response(
            ml_goal, ml_workdir, project_session_id=project_session_id,
        )
        assert preview["status"] == "research_preview_required"
        researched = mercy_server._execute_stage4_research_preview(preview)
        researched = _supply_preference_clarification(
            researched, goal=ml_goal, workdir=ml_workdir, project_session_id=project_session_id,
            answers={"interface_shape": "script", "output_format": "python", "review_step": "export directly"},
        )
        assert researched["status"] == "pending_approval"
        assert researched["phase"] == "execution_preview"
        assert researched["knowledge_brief"]["learned_summary"]
        assert any("Kaggle-scoped" in item for item in researched["knowledge_brief"]["learned_summary"])
        assert researched["execution_obligations"]["deliverables"]
        task_text = researched["plan"]["children"][0]["task"]
        assert "csv_export" not in task_text
        assert "add --company" not in task_text
    finally:
        mercy_server.msp.build_gather_preview = saved_build_gather_preview
        mercy_server.msp.execute_gather_preview = saved_execute_gather_preview
        mercy_server.BRIDGE = saved_bridge
        mercy_server.PROJECT_SESSIONS = saved_project_sessions


def test_stage4_plan_preview_builds_tool_contract_scaffold():
    saved_bridge = mercy_server.BRIDGE
    saved_project_sessions = mercy_server.PROJECT_SESSIONS
    try:
        mercy_server.BRIDGE = _bridge()
        project_session_id = _active_project_session_id("Tool Scaffold")
        preview = mercy_server._stage4_plan_preview_response(
            "Build a local Python CLI named job_tracker.py with add, update, list, status filtering, and CSV export for job applications. Keep the data in a local file and do not create unrelated files.",
            tempfile.mkdtemp(prefix="stage4_tool_scaffold_"),
            project_session_id=project_session_id,
        )
        assert preview["status"] == "pending_approval"
        assert preview["phase"] == "execution_preview"
        assert preview["parent_owned_scaffold"]["enabled"] is True
        assert preview["parent_owned_scaffold"]["type"] == "software_obligations"
        assert preview["intake_spec"]["task_class"] == "tool_or_cli"
        # Path B: required_features are now derived from the belief store with
        # PROTO-source bare tokens filtered. "add", "update", "list" are bare
        # tokens emitted by the substring tagger only — they correctly drop.
        # "status_filter" and "csv_export" survive because they're 2-token
        # snake_case (verbalized after normalization).
        assert preview["intake_spec"]["required_features"] == ["status_filter", "csv_export"]
        assert [child["id"] for child in preview["plan"]["children"]] == ["tool_builder"]
        child = preview["plan"]["children"][0]
        assert child["role"] == "tool_builder"
        assert child["owned_paths"] == ["job_tracker.py"]
        assert "execution obligations" in child["task"]
        validation_ids = [check["id"] for check in list(preview["plan"]["validation"] or [])]
        assert validation_ids == ["verify_software_obligations"]
        assert os.path.exists(os.path.join(preview["workdir"], ".mercy_acceptance", "verify_cli_tool.py"))
    finally:
        mercy_server.BRIDGE = saved_bridge
        mercy_server.PROJECT_SESSIONS = saved_project_sessions


def test_stage4_plan_preview_builds_ml_pipeline_contract_scaffold():
    saved_bridge = mercy_server.BRIDGE
    saved_project_sessions = mercy_server.PROJECT_SESSIONS
    saved_build_gather_preview = mercy_server.msp.build_gather_preview
    saved_execute_gather_preview = mercy_server.msp.execute_gather_preview
    try:
        mercy_server.BRIDGE = _bridge()
        mercy_server.msp.build_gather_preview = lambda goal, document_sources=None, research_profile="", task_class="": {
            "sources": [
                {
                    "source_id": "rq1",
                    "source_kind": "research_question",
                    "label": "Research Kaggle-free-GPU constraints and lightweight sprite-generation pipeline choices before freezing the build contract.",
                    "locator": "stage4_preflight:ml+pipeline",
                }
            ]
        }
        mercy_server.msp.execute_gather_preview = lambda preview: {
            "research_profile": "ml_training_pipeline",
            "research": [
                {
                    "question": "What is the best lightweight deliverable shape for a Kaggle-ready sprite generator prototype?",
                    "brief": "A Python training script paired with a Kaggle notebook and a concise README is a practical prototype package for Kaggle free GPU constraints.",
                    "research_category": "training loop + sampling/output artifacts",
                    "evidence_level": "fetched_extract",
                    "sufficiency": "sufficient",
                }
            ],
            "actual_sources": [
                {"source_id": "rq1", "locator": "stage4_preflight:ml+pipeline"}
            ],
        }
        project_session_id = _active_project_session_id("ML Scaffold")
        preview = mercy_server._stage4_plan_preview_response(
            (
                "Build both a Python script named train_pipeline.py and a Kaggle notebook named train_pipeline.ipynb "
                "for a lightweight pixel-art sprite generator on Kaggle free GPU. "
                "Target single-frame sprites only, not animation. Include dataset loading, preprocessing, training, sampling, "
                "save-example outputs, and a concise README with Kaggle run instructions. Do not create unrelated files."
            ),
            tempfile.mkdtemp(prefix="stage4_ml_scaffold_"),
            project_session_id=project_session_id,
        )
        if preview["status"] == "research_preview_required":
            researched = mercy_server._execute_stage4_research_preview(preview)
            followup = mercy_server._stage4_plan_preview_response(
                preview["goal"],
                preview["workdir"],
                project_session_id=project_session_id,
                prior_state=researched,
                answers={
                    "delivery_shape": "both",
                    "output_artifacts": "notebook, readme",
                    "generation_scope": "single-frame sprites only",
                    # Finding #1: preference fields also require user confirmation
                    "interface_shape": "script",
                    "output_format": "python",
                    "review_step": "export directly",
                },
            )
            followup = _supply_preference_clarification(
                followup, goal=preview["goal"], workdir=preview["workdir"],
                project_session_id=project_session_id,
            )
        else:
            followup = preview
        assert followup["status"] == "pending_approval"
        assert followup["phase"] == "execution_preview"
        assert followup["parent_owned_scaffold"]["enabled"] is True
        assert followup["parent_owned_scaffold"]["type"] == "software_obligations"
        child = followup["plan"]["children"][0]
        assert child["role"] == "tool_builder"
        assert "execution obligations" in child["task"]
        assert "csv_export" not in child["task"]
        assert "add --company" not in child["task"]
        assert "export --output" not in child["task"]
        assert set(child["owned_paths"]) == {"train_pipeline.py", "train_pipeline.ipynb", "README.md"}
        validation_ids = [check["id"] for check in list(followup["plan"]["validation"] or [])]
        assert validation_ids == ["verify_software_obligations"]
        verify_path = os.path.join(followup["workdir"], ".mercy_acceptance", "verify_cli_tool.py")
        assert os.path.exists(verify_path)
    finally:
        mercy_server.msp.build_gather_preview = saved_build_gather_preview
        mercy_server.msp.execute_gather_preview = saved_execute_gather_preview
        mercy_server.BRIDGE = saved_bridge
        mercy_server.PROJECT_SESSIONS = saved_project_sessions


def test_stage4_plan_preview_keeps_scientific_software_with_readme_out_of_essay_scaffold():
    saved_bridge = mercy_server.BRIDGE
    saved_project_sessions = mercy_server.PROJECT_SESSIONS
    saved_build_gather_preview = mercy_server.msp.build_gather_preview
    saved_execute_gather_preview = mercy_server.msp.execute_gather_preview
    try:
        mercy_server.BRIDGE = _bridge()
        mercy_server.msp.build_gather_preview = lambda goal, document_sources=None, research_profile="", task_class="": {
            "sources": [
                {
                    "source_id": "rq1",
                    "source_kind": "research_question",
                    "label": "Research finite-difference QHO implementation and eigenvalue-solving details before freezing the build plan.",
                    "locator": "stage4_preflight:qho",
                }
            ]
        }
        mercy_server.msp.execute_gather_preview = lambda preview: {
            "research_profile": "scientific_software",
            "research": [
                {
                    "question": "finite difference quantum harmonic oscillator sparse eigenvalue implementation",
                    "brief": "A Python script plus notebook with plots, CSV output, and README is a sensible package for a finite-difference QHO solver.",
                    "research_category": "scientific software deliverables",
                    "evidence_level": "fetched_extract",
                    "sufficiency": "sufficient",
                }
            ],
            "actual_sources": [
                {"source_id": "rq1", "locator": "stage4_preflight:qho"}
            ],
        }
        project_session_id = _active_project_session_id("QHO Scaffold")
        qho_goal = (
            "Build a Python script named solve_qho.py and a Jupyter notebook named solve_qho.ipynb "
            "that numerically solves the 1D quantum harmonic oscillator in dimensionless units using a finite-difference Hamiltonian. "
            "Compute the lowest five eigenvalues and eigenvectors, compare the energies against the analytic values E_n = n + 1/2, "
            "save wavefunction and probability-density plots as PNG files, export an error table as CSV, and write a README.md with run instructions. "
            "Use only numpy, scipy, matplotlib, and the standard library. Do not create unrelated files."
        )
        qho_workdir = tempfile.mkdtemp(prefix="stage4_qho_scaffold_")
        preview = mercy_server._stage4_plan_preview_response(
            qho_goal, qho_workdir, project_session_id=project_session_id,
        )
        if preview["status"] == "research_preview_required":
            preview = mercy_server._execute_stage4_research_preview(preview)
        preview = _supply_preference_clarification(
            preview, goal=qho_goal, workdir=qho_workdir, project_session_id=project_session_id,
            answers={"interface_shape": "script", "output_format": "python", "review_step": "export directly"},
        )
        assert preview["status"] == "pending_approval"
        assert preview["parent_owned_scaffold"]["enabled"] is True
        assert preview["parent_owned_scaffold"]["type"] == "software_obligations"
        assert preview["parent_owned_scaffold"]["builder_script"] == "solve_qho.py"
        child = preview["plan"]["children"][0]
        assert child["role"] == "tool_builder"
        assert "verify_markdown_essay" not in child["task"]
        assert "bibliography" not in child["task"].lower()
        assert set(child["owned_paths"]) == {"solve_qho.py", "solve_qho.ipynb", "README.md"}
        validation_ids = [check["id"] for check in list(preview["plan"]["validation"] or [])]
        assert validation_ids == ["verify_software_obligations"]
        assert os.path.exists(os.path.join(preview["workdir"], ".mercy_acceptance", "verify_cli_tool.py"))
    finally:
        mercy_server.msp.build_gather_preview = saved_build_gather_preview
        mercy_server.msp.execute_gather_preview = saved_execute_gather_preview
        mercy_server.BRIDGE = saved_bridge
        mercy_server.PROJECT_SESSIONS = saved_project_sessions


def test_stage4_plan_preview_builds_essay_contract_scaffold():
    saved_bridge = mercy_server.BRIDGE
    saved_project_sessions = mercy_server.PROJECT_SESSIONS
    try:
        mercy_server.BRIDGE = _bridge()
        project_session_id = _active_project_session_id("Essay Scaffold")
        essay_goal = "Build a Python script named build_george_washington_essay.py that generates george_washington_essay.md, a 10-page Markdown essay about George Washington with section headings, inline citations, and a short bibliography. Focus on early life, military career, presidency, and legacy. Do not create unrelated files."
        essay_workdir = tempfile.mkdtemp(prefix="stage4_essay_scaffold_")
        preview = mercy_server._stage4_plan_preview_response(
            essay_goal, essay_workdir, project_session_id=project_session_id,
        )
        if preview["status"] == "research_preview_required":
            preview = mercy_server._execute_stage4_research_preview(preview)
        preview = _supply_preference_clarification(
            preview, goal=essay_goal, workdir=essay_workdir, project_session_id=project_session_id,
            answers={"interface_shape": "script", "output_format": "markdown", "review_step": "export directly"},
        )
        assert preview["status"] == "pending_approval"
        assert preview["parent_owned_scaffold"]["enabled"] is True
        assert preview["parent_owned_scaffold"]["type"] == "document_obligations"
        assert [child["id"] for child in preview["plan"]["children"]] == ["artifact_builder"]
        child = preview["plan"]["children"][0]
        assert child["role"] == "artifact_builder"
        assert child["owned_paths"] == ["build_george_washington_essay.py"]
        assert "Read `.mercy_acceptance/contract_manifest.json` at runtime" in child["task"]
        assert "Generate the artifact draft in memory first" in child["task"]
        assert "Measure the draft against the contract obligations before writing the final artifact" in child["task"]
        assert "Only then write the final artifact" in child["task"]
        assert "SELF_FAILURE: <structured reason>" in child["task"]
        assert "ensure it meets or exceeds `min_word_count` before finishing" in child["task"]
        acceptance = list(preview["plan"]["acceptance"] or [])
        contract_check = next(check for check in acceptance if check.get("id") == "builder_uses_parent_contract")
        assert "min_word_count" in list(contract_check.get("substrings") or [])
        assert "required_headings" not in list(contract_check.get("substrings") or [])
        assert "george_washington_essay.md" not in list(contract_check.get("substrings") or [])
        validation_ids = [check["id"] for check in list(preview["plan"]["validation"] or [])]
        assert validation_ids == ["run_artifact_builder", "verify_markdown_essay"]
        assert os.path.exists(os.path.join(preview["workdir"], ".mercy_acceptance", "verify_markdown_essay.py"))
    finally:
        mercy_server.BRIDGE = saved_bridge
        mercy_server.PROJECT_SESSIONS = saved_project_sessions


def test_stage4_plan_preview_builds_web_contract_scaffold():
    saved_bridge = mercy_server.BRIDGE
    saved_project_sessions = mercy_server.PROJECT_SESSIONS
    try:
        mercy_server.BRIDGE = _bridge()
        project_session_id = _active_project_session_id("Web Scaffold")
        web_goal = "Build a single-file calculator web app named calculator_app.html with add, subtract, multiply, divide, and a clear button. Do not use external frameworks."
        web_workdir = tempfile.mkdtemp(prefix="stage4_web_scaffold_")
        preview = mercy_server._stage4_plan_preview_response(
            web_goal, web_workdir, project_session_id=project_session_id,
        )
        if preview["status"] == "research_preview_required":
            preview = mercy_server._execute_stage4_research_preview(preview)
        preview = _supply_preference_clarification(
            preview, goal=web_goal, workdir=web_workdir, project_session_id=project_session_id,
            answers={"interface_shape": "web app", "output_format": "html", "review_step": "export directly"},
        )
        assert preview["status"] == "pending_approval"
        assert preview["parent_owned_scaffold"]["enabled"] is True
        assert preview["parent_owned_scaffold"]["type"] == "html_obligations"
        assert preview["intake_spec"]["task_class"] == "web_app"
        # Path B: PROTO-source bare tokens from the substring tagger are filtered.
        # Anything that survives comes from contract_hypothesis at INFERRED
        # (LLM-emitted, nondeterministic). The filter behavior itself is locked
        # by test_belief_lattice.py — this test verifies the contract is
        # plumbed correctly and the witness path still validates downstream.
        web_features = preview["intake_spec"]["required_features"]
        assert isinstance(web_features, list)
        # Six bare tokens would survive if the filter wasn't running; the
        # presence of at least one filtered-out token confirms Path B is wired.
        substring_tagger_tokens = {"add", "subtract", "multiply", "divide", "clear", "display"}
        assert not substring_tagger_tokens.issubset(set(web_features)), (
            "all six PROTO substring-tagger tokens survived — filter is not running"
        )
        assert [child["id"] for child in preview["plan"]["children"]] == ["web_builder"]
        child = preview["plan"]["children"][0]
        assert child["role"] == "web_builder"
        assert child["owned_paths"] == ["calculator_app.html"]
        assert "visible display element" in child["task"]
        validation_ids = [check["id"] for check in list(preview["plan"]["validation"] or [])]
        assert validation_ids == ["verify_web_app_contract"]
        verify_path = os.path.join(preview["workdir"], ".mercy_acceptance", "verify_web_app.py")
        assert os.path.exists(verify_path)
        html_path = os.path.join(preview["workdir"], "calculator_app.html")
        with open(html_path, "w", encoding="utf-8") as fh:
            fh.write(
                "<!doctype html><html><body>"
                "<div id='display'>0</div>"
                "<button>+</button><button>-</button><button>*</button><button>/</button><button>Clear</button>"
                "<script>function clearDisplay() { return 0; }</script>"
                "</body></html>"
            )
        proc = subprocess.run(
            [sys.executable, verify_path],
            cwd=preview["workdir"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
    finally:
        mercy_server.BRIDGE = saved_bridge
        mercy_server.PROJECT_SESSIONS = saved_project_sessions


def test_stage4_plan_preview_writes_field_observer_log(monkeypatch, tmp_path):
    saved_bridge = mercy_server.BRIDGE
    saved_project_sessions = mercy_server.PROJECT_SESSIONS
    try:
        monkeypatch.setenv("MERCY_V2_FIELD_OBSERVER_DIR", str(tmp_path / "observer"))
        mercy_server.BRIDGE = _bridge()
        project_session_id = _active_project_session_id("Observer Room")
        preview = mercy_server._stage4_plan_preview_response(
            "Build a single-file calculator web app named calculator_app.html with add, subtract, multiply, divide, and a clear button. Do not use external frameworks.",
            tempfile.mkdtemp(prefix="stage4_observer_"),
            project_session_id=project_session_id,
        )
        payload = mercy_server._project_session_payload(project_session_id)
        assert payload is not None
        log_path = payload["observer_log_path"]
        assert payload["observer_enabled"] is True
        assert os.path.exists(log_path)
        with open(log_path, encoding="utf-8") as fh:
            events = [json.loads(line) for line in fh if line.strip()]
        assert events
        last = events[-1]
        assert last["event_type"] == "stage4_research_preview"
        assert last["project_session_id"] == project_session_id
        assert last["payload"]["goal"].startswith("Build a single-file calculator web app")
        assert last["payload"]["status"] == preview["status"]
    finally:
        mercy_server.BRIDGE = saved_bridge
        mercy_server.PROJECT_SESSIONS = saved_project_sessions


def test_stage4_plan_preview_rejects_zero_child_build_preview():
    saved_bridge = mercy_server.BRIDGE
    saved_project_sessions = mercy_server.PROJECT_SESSIONS
    saved_contract_plan = mercy_server.build_contract_plan
    saved_scaffold = mercy_server.apply_parent_owned_scaffold
    try:
        mercy_server.BRIDGE = _bridge()
        project_session_id = _active_project_session_id("Zero Child")
        mercy_server.build_contract_plan = lambda goal, contract: {
            "rationale": "bad empty plan",
            "children": [],
            "validation": [],
            "acceptance": [],
        }
        mercy_server.apply_parent_owned_scaffold = lambda preview, **kwargs: preview
        zero_child_goal = "Build a single-file calculator web app named calculator_app.html with add, subtract, multiply, divide, and a clear button."
        zero_child_workdir = tempfile.mkdtemp(prefix="stage4_zero_child_")
        preview = mercy_server._stage4_plan_preview_response(
            zero_child_goal, zero_child_workdir, project_session_id=project_session_id,
        )
        if preview["status"] == "research_preview_required":
            preview = mercy_server._execute_stage4_research_preview(preview)
        preview = _supply_preference_clarification(
            preview, goal=zero_child_goal, workdir=zero_child_workdir,
            project_session_id=project_session_id,
            answers={"interface_shape": "web app", "output_format": "html", "review_step": "export directly"},
        )
        assert preview["status"] == "planning_failure"
        assert preview["error"] == "planning_failure"
    finally:
        mercy_server.apply_parent_owned_scaffold = saved_scaffold
        mercy_server.build_contract_plan = saved_contract_plan
        mercy_server.BRIDGE = saved_bridge
        mercy_server.PROJECT_SESSIONS = saved_project_sessions


def test_stage4_plan_preview_rejects_zero_validation_build_preview(monkeypatch):
    saved_bridge = mercy_server.BRIDGE
    saved_project_sessions = mercy_server.PROJECT_SESSIONS
    saved_contract_plan = mercy_server.build_contract_plan
    saved_scaffold = mercy_server.apply_parent_owned_scaffold
    try:
        mercy_server.BRIDGE = _bridge()
        project_session_id = _active_project_session_id("Zero Validation")
        mercy_server.build_contract_plan = lambda goal, contract: {
            "rationale": "one child but no validation",
            "children": [
                {
                    "id": "web_builder",
                    "role": "web_builder",
                    "task": "Write calculator_app.html only.",
                    "depends_on": [],
                    "expected_output": "calculator app",
                    "mode": "build",
                    "owned_paths": ["calculator_app.html"],
                    "required_outputs": ["calculator_app.html"],
                }
            ],
            "validation": [],
            "acceptance": [],
        }
        mercy_server.apply_parent_owned_scaffold = lambda preview, **kwargs: preview
        zero_validation_goal = "Build a single-file calculator web app named calculator_app.html with add, subtract, multiply, divide, and a clear button."
        zero_validation_workdir = tempfile.mkdtemp(prefix="stage4_zero_validation_")
        preview = mercy_server._stage4_plan_preview_response(
            zero_validation_goal, zero_validation_workdir, project_session_id=project_session_id,
        )
        if preview["status"] == "research_preview_required":
            preview = mercy_server._execute_stage4_research_preview(preview)
        preview = _supply_preference_clarification(
            preview, goal=zero_validation_goal, workdir=zero_validation_workdir,
            project_session_id=project_session_id,
            answers={"interface_shape": "web app", "output_format": "html", "review_step": "export directly"},
        )
        assert preview["status"] == "planning_failure"
        assert preview["error"] == "planning_failure"
    finally:
        mercy_server.apply_parent_owned_scaffold = saved_scaffold
        mercy_server.build_contract_plan = saved_contract_plan
        mercy_server.BRIDGE = saved_bridge
        mercy_server.PROJECT_SESSIONS = saved_project_sessions


def test_document_preview_response_creates_pending_preview_and_session():
    saved_bridge = mercy_server.BRIDGE
    saved_runner = mercy_server.DOCUMENT_CHILD_RUNNER
    saved_sessions = mercy_server.DOCUMENT_SESSIONS
    saved_previews = mercy_server.PENDING_PREVIEWS
    saved_project_sessions = mercy_server.PROJECT_SESSIONS
    try:
        mercy_server.BRIDGE = _bridge()
        project_session_id = _active_project_session_id("Document Preview")
        mercy_server.DOCUMENT_CHILD_RUNNER = lambda payload: {
            "status": "ok",
            "page_count": 1,
            "text": "Invoice 42",
            "blocks": [{"id": "p1:b1", "page": 1, "text": "Invoice 42", "bbox": [], "confidence": 0.95}],
            "warnings": ["blur_detected"],
            "engine_used": "tesseract",
            "fallback_used": False,
            "error": "",
        }
        mercy_server.DOCUMENT_SESSIONS = {}
        mercy_server.PENDING_PREVIEWS = {}
        preview = mercy_server._document_preview_response(
            filename="scan.png",
            mime_type="image/png",
            content_base64=_fake_upload(),
            route="doc_chat",
            project_session_id=project_session_id,
            prompt="What does it say?",
        )
        assert preview["mode"] == "document_preview"
        assert preview["status"] == "pending_approval"
        assert preview["ocr_result"]["text"] == "Invoice 42"
        assert preview["ocr_result"]["engine_used"] == "tesseract"
        assert preview["preview_id"] in mercy_server.PENDING_PREVIEWS[project_session_id]
        assert preview["document_session_id"] in mercy_server.DOCUMENT_SESSIONS[project_session_id]
    finally:
        for sessions in list(mercy_server.DOCUMENT_SESSIONS.values()):
            for session in list(sessions.values()):
                mercy_server.close_document_session(session)
        mercy_server.DOCUMENT_SESSIONS = saved_sessions
        mercy_server.PENDING_PREVIEWS = saved_previews
        mercy_server.PROJECT_SESSIONS = saved_project_sessions
        mercy_server.DOCUMENT_CHILD_RUNNER = saved_runner
        mercy_server.BRIDGE = saved_bridge


def test_document_preview_reject_cleans_up_session():
    saved_bridge = mercy_server.BRIDGE
    saved_runner = mercy_server.DOCUMENT_CHILD_RUNNER
    saved_sessions = mercy_server.DOCUMENT_SESSIONS
    saved_previews = mercy_server.PENDING_PREVIEWS
    saved_project_sessions = mercy_server.PROJECT_SESSIONS
    try:
        mercy_server.BRIDGE = _bridge()
        project_session_id = _active_project_session_id("Document Reject")
        mercy_server.DOCUMENT_CHILD_RUNNER = lambda payload: {
            "status": "ok",
            "page_count": 1,
            "text": "Memo",
            "blocks": [],
            "warnings": [],
            "engine_used": "tesseract",
            "fallback_used": False,
            "error": "",
        }
        mercy_server.DOCUMENT_SESSIONS = {}
        mercy_server.PENDING_PREVIEWS = {}
        preview = mercy_server._document_preview_response(
            filename="memo.png",
            mime_type="image/png",
            content_base64=_fake_upload(),
            route="doc_chat",
            project_session_id=project_session_id,
            prompt="What is this?",
        )
        session_id = preview["document_session_id"]
        temp_dir = mercy_server.DOCUMENT_SESSIONS[project_session_id][session_id].temp_dir
        out = mercy_server._approve_document_preview(preview["preview_id"], approved=False, project_session_id=project_session_id)
        assert out["approved"] is False
        assert out["preview"]["status"] == "rejected"
        assert session_id not in mercy_server.DOCUMENT_SESSIONS.get(project_session_id, {})
        assert not os.path.exists(temp_dir)
    finally:
        for sessions in list(mercy_server.DOCUMENT_SESSIONS.values()):
            for session in list(sessions.values()):
                mercy_server.close_document_session(session)
        mercy_server.DOCUMENT_SESSIONS = saved_sessions
        mercy_server.PENDING_PREVIEWS = saved_previews
        mercy_server.PROJECT_SESSIONS = saved_project_sessions
        mercy_server.DOCUMENT_CHILD_RUNNER = saved_runner
        mercy_server.BRIDGE = saved_bridge


def test_document_preview_approve_doc_chat_keeps_active_session():
    saved_bridge = mercy_server.BRIDGE
    saved_runner = mercy_server.DOCUMENT_CHILD_RUNNER
    saved_sessions = mercy_server.DOCUMENT_SESSIONS
    saved_previews = mercy_server.PENDING_PREVIEWS
    saved_project_sessions = mercy_server.PROJECT_SESSIONS
    try:
        mercy_server.BRIDGE = _bridge()
        project_session_id = _active_project_session_id("Document Chat")

        def _runner(payload):
            if payload.get("mode") == "ocr":
                return {
                    "status": "ok",
                    "page_count": 1,
                    "text": "Approved contract text",
                    "blocks": [{"id": "p1:b1", "page": 1, "text": "Approved contract text", "bbox": [], "confidence": 0.92}],
                    "warnings": [],
                    "engine_used": "tesseract",
                    "fallback_used": False,
                    "error": "",
                }
            return {
                "status": "ok",
                "answer": "It says Approved contract text.",
                "citations": ["p1:b1"],
                "warnings": [],
                "used_vision_pass": False,
                "error": "",
            }

        mercy_server.DOCUMENT_CHILD_RUNNER = _runner
        mercy_server.DOCUMENT_SESSIONS = {}
        mercy_server.PENDING_PREVIEWS = {}
        preview = mercy_server._document_preview_response(
            filename="contract.png",
            mime_type="image/png",
            content_base64=_fake_upload(),
            route="doc_chat",
            project_session_id=project_session_id,
            prompt="What does the contract say?",
        )
        out = mercy_server._approve_document_preview(preview["preview_id"], approved=True, project_session_id=project_session_id)
        assert out["approved"] is True
        assert out["chat_result"]["answer"] == "It says Approved contract text."
        session_id = out["document_session_id"]
        assert session_id in mercy_server.DOCUMENT_SESSIONS[project_session_id]
        closed = mercy_server._close_document_session_response(session_id, project_session_id=project_session_id)
        assert closed["closed"] is True
        assert session_id not in mercy_server.DOCUMENT_SESSIONS.get(project_session_id, {})
    finally:
        for sessions in list(mercy_server.DOCUMENT_SESSIONS.values()):
            for session in list(sessions.values()):
                mercy_server.close_document_session(session)
        mercy_server.DOCUMENT_SESSIONS = saved_sessions
        mercy_server.PENDING_PREVIEWS = saved_previews
        mercy_server.PROJECT_SESSIONS = saved_project_sessions
        mercy_server.DOCUMENT_CHILD_RUNNER = saved_runner
        mercy_server.BRIDGE = saved_bridge


def test_document_preview_approve_gather_returns_second_preview_and_closes_session():
    saved_bridge = mercy_server.BRIDGE
    saved_runner = mercy_server.DOCUMENT_CHILD_RUNNER
    saved_sessions = mercy_server.DOCUMENT_SESSIONS
    saved_previews = mercy_server.PENDING_PREVIEWS
    saved_project_sessions = mercy_server.PROJECT_SESSIONS
    try:
        mercy_server.BRIDGE = _bridge()
        project_session_id = _active_project_session_id("Document Gather")
        mercy_server.DOCUMENT_CHILD_RUNNER = lambda payload: {
            "status": "ok",
            "page_count": 2,
            "text": "Local document facts",
            "blocks": [{"id": "p1:b1", "page": 1, "text": "Local document facts", "bbox": [], "confidence": 0.9}],
            "warnings": ["low_contrast"],
            "engine_used": "tesseract",
            "fallback_used": False,
            "error": "",
        }
        mercy_server.DOCUMENT_SESSIONS = {}
        mercy_server.PENDING_PREVIEWS = {}
        preview = mercy_server._document_preview_response(
            filename="notes.pdf",
            mime_type="application/pdf",
            content_base64=_fake_upload(),
            route="gather",
            project_session_id=project_session_id,
            goal="Research this document",
        )
        session_id = preview["document_session_id"]
        out = mercy_server._approve_document_preview(preview["preview_id"], approved=True, project_session_id=project_session_id)
        assert out["approved"] is True
        assert session_id not in mercy_server.DOCUMENT_SESSIONS.get(project_session_id, {})
        gather_preview = out["gather_preview"]
        assert gather_preview["mode"] == "gather_preview"
        doc_sources = [source for source in gather_preview["sources"] if source["source_kind"] == "document_text"]
        assert len(doc_sources) == 1
        assert doc_sources[0]["child_count"] >= 1
    finally:
        for sessions in list(mercy_server.DOCUMENT_SESSIONS.values()):
            for session in list(sessions.values()):
                mercy_server.close_document_session(session)
        mercy_server.DOCUMENT_SESSIONS = saved_sessions
        mercy_server.PENDING_PREVIEWS = saved_previews
        mercy_server.PROJECT_SESSIONS = saved_project_sessions
        mercy_server.DOCUMENT_CHILD_RUNNER = saved_runner
        mercy_server.BRIDGE = saved_bridge
