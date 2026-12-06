import json
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_live_task_manifest import DEFAULT_MANIFEST_PATH, load_live_task_manifest  # noqa: E402


def _row(task_id="task_a", *, lane="stage4"):
    return {
        "task_id": task_id,
        "lane": lane,
        "goal": "Build tool.py and write report.json.",
        "category": "artifact_generation",
        "constraints": ["single_script_output"],
        "expected_artifacts": ["tool.py", "report.json"],
        "expected_behaviors": ["write report.json"],
        "allowed_libs": [],
        "should_clarify": False,
        "should_defer": False,
        "acceptance_checks": ["report.json exists"],
        "seed_files": {},
        "notes": "",
    }


def test_default_live_task_manifest_loads_fixed_16_case_pack():
    # 12 original + 4 variety rows added 2026-06-10 (behavioral_algorithm /
    # api_reference / probe_resolution / underspecified — the variety probes,
    # including the first should_clarify=True cases).
    tasks = load_live_task_manifest(DEFAULT_MANIFEST_PATH)
    assert len(tasks) == 16
    assert sum(1 for task in tasks if task.lane == "repair_loop") == 2
    # Two goals should clarify: the underspecified one (substantive questions
    # required) and the hallucinated-API one (the dead-API pre-build defer
    # makes stopping-to-renegotiate the CORRECT behavior). Fully-specified
    # real-API goals correctly reach approval under the auto-answer path.
    assert sum(1 for task in tasks if task.should_clarify) == 2
    assert {task.category for task in tasks} >= {
        "artifact_generation",
        "stdlib_cli_data",
        "mixed_document_plus_software",
        "repair_loop",
        "behavioral_algorithm",
        "api_reference",
        "probe_resolution",
        "underspecified",
    }


def test_live_task_manifest_rejects_duplicate_task_ids(tmp_path):
    path = tmp_path / "live_manifest.jsonl"
    path.write_text(
        "\n".join(json.dumps(row) for row in [_row("dup"), _row("dup")]),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicate live task id"):
        load_live_task_manifest(path)


def test_live_task_manifest_rejects_bad_lane(tmp_path):
    path = tmp_path / "live_manifest.jsonl"
    path.write_text(json.dumps(_row("bad_lane", lane="docs_only")), encoding="utf-8")
    with pytest.raises(ValueError, match="unsupported lane"):
        load_live_task_manifest(path)


def test_live_task_manifest_requires_fixed_contract_fields(tmp_path):
    row = _row("missing_fields")
    row.pop("acceptance_checks")
    row["should_clarify"] = "false"
    path = tmp_path / "live_manifest.jsonl"
    path.write_text(json.dumps(row), encoding="utf-8")
    with pytest.raises(ValueError, match="missing acceptance_checks|must be a bool"):
        load_live_task_manifest(path)
