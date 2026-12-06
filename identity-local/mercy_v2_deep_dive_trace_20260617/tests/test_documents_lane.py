"""Bet C (Move 4): the documents lane.

Held-out finding: a research-deliverables job (markdown + jsonl) had no
interface option — answering "script" made the gate demand entry_script, and
no scaffold matched, so validation_count==0 tripped planning_failure. The lane:
interface_shape gains `documents` (task_class stays research_delivery), the
gate gets a documents branch with no script demands, every deliverable gets a
deterministic per-file verification check, and the scaffold preserves
multi-child plans (Bet D interlock).
"""

import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_build_contract import (  # noqa: E402
    _interface_shape as bc_interface_shape,
    classify_task,
    missing_class_specific_fields,
)
from mercy_class_verifiers import _verify_jsonl, _verify_text  # noqa: E402
from mercy_stage4_intake import _interface_shape as intake_interface_shape  # noqa: E402
from mercy_stage4_intake import merge_clarification_answers  # noqa: E402
from mercy_stage4_scaffold import (  # noqa: E402
    CONTRACT_MANIFEST_REL,
    VERIFY_DOCS_REL,
    _documents_scaffold_config,
    apply_parent_owned_scaffold,
)

DOC_DELIVERABLES = ["research_brief.md", "disagreement_taxonomy_v1.md", "pilot_benchmark.jsonl"]


# ---------------------------------------------------------------------------
# Vocabulary (both copies + answer normalization)
# ---------------------------------------------------------------------------

def test_interface_shape_documents_in_both_copies():
    for fn in (intake_interface_shape, bc_interface_shape):
        assert fn("a set of documents") == "documents"
        assert fn("markdown deliverables and a data file") == "documents"
        assert fn("documents") == "documents"
        # bare "document" must NOT trigger (input-type collision)
        assert fn("parse the document the user provides") != "documents"


def test_documents_answer_normalizes_crisply():
    merged = merge_clarification_answers({"clarification_transcript": []},
                                         {"interface_shape": "documents"})
    assert merged["interface_shape"] == "documents"


def test_classify_task_research_delivery_signals_additive():
    assert classify_task("Produce a research brief and annotation guidelines.")[0] == "research_delivery"
    # the three verified lanes keep their classifications (regression)
    assert classify_task("Build a single-file calculator web app named calculator_app.html.")[0] == "web_app"
    assert classify_task("Build a CLI tool that tracks expenses and exports CSV.")[0] == "tool_or_cli"


# ---------------------------------------------------------------------------
# Contract gate
# ---------------------------------------------------------------------------

def test_gate_documents_branch_demands_no_scripts():
    contract = {
        "task_class": "research_delivery",
        "interface_shape": "documents",
        "deliverables": DOC_DELIVERABLES,
        "required_behaviors": ["summarize the handout"],
        "review_policy": "export_directly",
        "artifact_formats": ["markdown"],
    }
    assert missing_class_specific_fields(contract) == []


def test_gate_documents_branch_requires_a_document():
    contract = {
        "task_class": "research_delivery",
        "interface_shape": "documents",
        "deliverables": ["validate.py"],  # only code, no document
        "required_behaviors": ["x"],
        "review_policy": "export_directly",
        "artifact_formats": [],
    }
    assert "output_artifact" in missing_class_specific_fields(contract)


def test_gate_documents_allows_accompanying_script():
    contract = {
        "task_class": "research_delivery",
        "interface_shape": "documents",
        "deliverables": DOC_DELIVERABLES + ["validate_benchmark.py"],
        "required_behaviors": ["x"],
        "review_policy": "export_directly",
        "artifact_formats": [],
    }
    assert missing_class_specific_fields(contract) == []


# ---------------------------------------------------------------------------
# Deterministic document verifiers
# ---------------------------------------------------------------------------

def test_verify_jsonl_table(tmp_path):
    good = tmp_path / "good.jsonl"
    good.write_text('{"a": 1}\n{"a": 2}\n', encoding="utf-8")
    assert _verify_jsonl(str(tmp_path), "good.jsonl", {})["status"] == "pass"

    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"a": 1}\nnot json\n', encoding="utf-8")
    assert _verify_jsonl(str(tmp_path), "bad.jsonl", {})["status"] == "fail"

    assert _verify_jsonl(str(tmp_path), "missing.jsonl", {})["status"] == "fail"
    # row-count floor from the goal ("20 cases")
    assert _verify_jsonl(str(tmp_path), "good.jsonl", {"jsonl_min_rows": 20})["status"] == "fail"
    assert _verify_jsonl(str(tmp_path), "good.jsonl", {"jsonl_min_rows": 2})["status"] == "pass"


def test_verify_text(tmp_path):
    (tmp_path / "ok.txt").write_text("real content here", encoding="utf-8")
    (tmp_path / "empty.txt").write_text("   ", encoding="utf-8")
    assert _verify_text(str(tmp_path), "ok.txt", {})["status"] == "pass"
    assert _verify_text(str(tmp_path), "empty.txt", {})["status"] == "fail"
    assert _verify_text(str(tmp_path), "absent.txt", {})["status"] == "fail"


# ---------------------------------------------------------------------------
# Scaffold lane (per-deliverable checks; multi-child plans preserved)
# ---------------------------------------------------------------------------

def _docs_spec():
    return {
        "interface_shape": "documents",
        "execution_obligations": {
            "task_class": "research_delivery",
            "interface_shape": "documents",
            "deliverables": list(DOC_DELIVERABLES),
            "required_behaviors": ["cover the major disagreement families"],
            "review_policy": "export_directly",
            "structure": {"jsonl_min_rows": 20},
        },
    }


def test_documents_scaffold_config_detection():
    config = _documents_scaffold_config(_docs_spec())
    assert config is not None
    assert config["type"] == "document_set_obligations"
    assert config["artifact_paths"] == DOC_DELIVERABLES
    assert config["jsonl_min_rows"] == 20
    # software specs do not match
    assert _documents_scaffold_config({"interface_shape": "cli", "execution_obligations": {
        "deliverables": ["tool.py"]}}) is None


def test_documents_scaffold_preserves_children_and_checks_per_deliverable(tmp_path):
    preview = {
        "goal": "produce the research documents",
        "plan": {
            "children": [
                {"id": "docs_a", "role": "document_builder", "task": "t1", "depends_on": [],
                 "owned_paths": DOC_DELIVERABLES[:2], "required_outputs": DOC_DELIVERABLES[:2]},
                {"id": "docs_b", "role": "document_builder", "task": "t2", "depends_on": ["docs_a"],
                 "owned_paths": DOC_DELIVERABLES[2:], "required_outputs": DOC_DELIVERABLES[2:]},
            ],
            "validation": [],
            "acceptance": [],
        },
    }
    updated = apply_parent_owned_scaffold(preview, workdir=str(tmp_path), intake_spec=_docs_spec())
    plan = updated["plan"]
    assert [c["id"] for c in plan["children"]] == ["docs_a", "docs_b"]  # NOT squashed
    check_ids = [c["id"] for c in plan["validation"]]
    assert check_ids == [f"verify_document::{p}" for p in DOC_DELIVERABLES]
    for check in plan["validation"]:
        assert check["argv"][:2] == ["python", VERIFY_DOCS_REL]
        assert "--only" in check["argv"]
    assert updated["validation_count"] == len(DOC_DELIVERABLES)
    assert updated["parent_owned_scaffold"]["type"] == "document_set_obligations"
    # scaffold files written
    assert (tmp_path / CONTRACT_MANIFEST_REL).exists()
    assert (tmp_path / VERIFY_DOCS_REL).exists()
    manifest = json.loads((tmp_path / CONTRACT_MANIFEST_REL).read_text(encoding="utf-8"))
    assert manifest["jsonl_min_rows"] == 20


def test_verify_documents_script_runs(tmp_path):
    import subprocess
    preview = {"goal": "g", "plan": {"children": [], "validation": [], "acceptance": []}}
    apply_parent_owned_scaffold(preview, workdir=str(tmp_path), intake_spec=_docs_spec())
    # write one good doc and run the verifier against it
    (tmp_path / "research_brief.md").write_text("# Brief\n\nA real research brief body.", encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, VERIFY_DOCS_REL, "--only", "research_brief.md"],
        cwd=str(tmp_path), capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    # the jsonl deliverable is absent -> verifying it must fail
    proc2 = subprocess.run(
        [sys.executable, VERIFY_DOCS_REL, "--only", "pilot_benchmark.jsonl"],
        cwd=str(tmp_path), capture_output=True, text=True, timeout=30,
    )
    assert proc2.returncode != 0
