"""Stage 4 obligation gate integration checks.

The gate no longer depends on brittle task-family classification. It should:

- reject missing execution obligations
- reject missing deliverable/surface essentials
- pass clean obligation sets
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_build_contract import derive_behaviors_from_goal  # noqa: E402
from mercy_server import _default_answers_for_questions, _stage4_contract_gate  # noqa: E402


HUFFMAN_GOAL = (
    "Build a Python CLI named huffman_tool.py that compresses input.txt with Huffman "
    "coding and verifies the round trip. It must write huffman_report.json with exactly "
    "these fields: original_chars, compressed_bits, round_trip_success. "
    "Use only the standard library."
)


def test_derive_behaviors_from_goal_huffman():
    behaviors = derive_behaviors_from_goal(HUFFMAN_GOAL)
    joined = " | ".join(behaviors).lower()
    assert "compresses input.txt" in joined
    assert "verifies the round trip" in joined
    assert "write huffman_report.json" in joined
    assert "standard library" not in joined  # no action verb -> not a behavior


def test_derive_behaviors_from_goal_empty_for_vague_goals():
    assert derive_behaviors_from_goal("Build me something nice for my desk.") == []
    assert derive_behaviors_from_goal("") == []


def test_gate_fills_behaviors_deterministically_instead_of_refusing():
    # The 2026-06-11 eval refusal: a fully-specified behavioral goal was
    # refused SOLELY on required_features=[] (behaviors only came from the
    # flaky model path). The gate now derives them from the goal's own clauses.
    spec = {"execution_obligations": {
        "task_class": "tool_or_cli",
        "deliverables": ["huffman_tool.py", "huffman_report.json"],
        "required_behaviors": [],
        "interface_shape": "cli",
        "review_policy": "export_directly",
        "artifact_formats": [],
    }}
    rejection = _gate(spec, goal=HUFFMAN_GOAL)
    assert rejection is None
    assert spec["execution_obligations"]["required_behaviors"]  # filled, visible in spec
    assert spec["required_features"]


def test_gate_still_refuses_when_nothing_derivable():
    spec = {"execution_obligations": {
        "task_class": "tool_or_cli",
        "deliverables": ["thing.py"],
        "required_behaviors": [],
        "interface_shape": "cli",
        "review_policy": "export_directly",
        "artifact_formats": [],
    }}
    rejection = _gate(spec, goal="Build me something nice.")
    assert rejection is not None
    assert "required_features" in rejection["missing_fields"]


def test_default_answers_prefer_goal_evident_values():
    # The calculator refusal: static defaults answered interface_shape=cli on
    # a goal-evident web app, flipping the gate onto CLI class rules.
    questions = [
        {"id": "interface_shape", "current_value": "web_app", "recommended_default": ""},
        {"id": "output_format", "current_value": "", "recommended_default": "html"},
        {"id": "review_step", "current_value": "", "recommended_default": ""},
        {"id": "dead_api::json.parse_strict", "current_value": "", "recommended_default": ""},
        {"id": "substantive::01", "current_value": "", "recommended_default": ""},
    ]
    answers = _default_answers_for_questions(questions)
    assert answers["interface_shape"] == "web_app"   # goal-evident wins
    assert answers["output_format"] == "html"        # recommended beats static
    assert answers["review_step"] == "export directly"  # static fallback
    assert "dead_api::json.parse_strict" not in answers  # substantive never auto-answered
    assert "substantive::01" not in answers


def _gate(spec, *, goal="g", workdir="/tmp/x", project_session_id="p1", discovery=None):
    return _stage4_contract_gate(
        goal=goal,
        spec=spec,
        discovery=dict(discovery or {}),
        project_session_id=project_session_id,
        workdir=workdir,
    )


def _sound_cli_contract():
    return {
        "task_class": "tool_or_cli",
        "deliverables": ["expense_cli.py"],
        "required_behaviors": ["add", "list", "csv_export"],
        "interface_shape": "cli",
        "review_policy": "export_directly",
        "artifact_formats": [],
    }


def _sound_web_contract():
    return {
        "task_class": "web_app",
        "deliverables": ["app.html"],
        "required_behaviors": ["add", "subtract"],
        "interface_shape": "web_app",
        "review_policy": "export_directly",
        "artifact_formats": ["html"],
    }


def _sound_artifact_contract():
    return {
        "task_class": "artifact_generator",
        "deliverables": ["build_summary.py", "summary.xlsx"],
        "interface_shape": "script",
        "review_policy": "export_directly",
        "artifact_formats": ["xlsx"],
    }


def run():
    checks = {}

    spec = {"intent": "build", "build_contract": {}}
    res = _gate(spec, goal="do the thing with the stuff")
    checks["empty_obligations_rejected"] = (
        res is not None
        and res["status"] == "contract_incomplete"
        and "required_artifacts" in res["missing_fields"]
        and "interface_shape" in res["missing_fields"]
    )

    spec = {"intent": "build", "build_contract": _sound_cli_contract()}
    spec["build_contract"]["task_class"] = ""
    res = _gate(spec, goal="Build a Python script that tracks expenses with add update list")
    checks["task_class_not_required_for_sound_obligations"] = res is None

    contract = _sound_cli_contract()
    contract["required_behaviors"] = []
    res = _gate({"intent": "build", "build_contract": contract})
    checks["cli_missing_features_rejected"] = (
        res is not None and res["status"] == "contract_incomplete" and "required_features" in res["missing_fields"]
    )

    contract = _sound_cli_contract()
    contract["deliverables"] = ["something.txt"]
    res = _gate({"intent": "build", "build_contract": contract})
    checks["cli_missing_entry_rejected"] = (
        res is not None and res["status"] == "contract_incomplete" and "entry_script" in res["missing_fields"]
    )

    contract = _sound_web_contract()
    contract["deliverables"] = ["app.js"]
    res = _gate({"intent": "build", "build_contract": contract})
    checks["web_missing_html_rejected"] = (
        res is not None and res["status"] == "contract_incomplete" and "html_artifact" in res["missing_fields"]
    )

    contract = _sound_artifact_contract()
    contract["deliverables"] = ["summary.xlsx"]
    res = _gate({"intent": "build", "build_contract": contract})
    checks["artifact_missing_producer_rejected"] = (
        res is not None and res["status"] == "contract_incomplete" and "producer_script" in res["missing_fields"]
    )

    contract = _sound_artifact_contract()
    contract["deliverables"] = ["build_summary.py"]
    res = _gate({"intent": "build", "build_contract": contract})
    checks["artifact_missing_output_rejected"] = (
        res is not None and res["status"] == "contract_incomplete" and "output_artifact" in res["missing_fields"]
    )

    checks["sound_cli_passes"] = _gate({"intent": "build", "build_contract": _sound_cli_contract()}) is None
    checks["sound_web_passes"] = _gate({"intent": "build", "build_contract": _sound_web_contract()}) is None
    checks["sound_artifact_passes"] = _gate({"intent": "build", "build_contract": _sound_artifact_contract()}) is None

    clarification_exporter_contract = {
        "task_class": "tool_or_cli",
        "deliverables": [],
        "required_behaviors": [],
        "interface_shape": "cli",
        "review_policy": "export_directly",
    }
    res = _gate({"intent": "build", "build_contract": clarification_exporter_contract})
    checks["clarification_exporter_caught_in_gate"] = (
        res is not None
        and res["status"] == "contract_incomplete"
        and "required_artifacts" in res["missing_fields"]
        and "required_features" in res["missing_fields"]
    )
    return checks


def test_stage4_contract_gate():
    checks = run()
    failed = [name for name, ok in checks.items() if not ok]
    assert not failed, f"contract gate broken: {failed}"
