"""Positive integration — Stage 4 plan-preview happy path for non-XLSX classes.

The XLSX-shaped contract tests prove `eyecare_drift`-style attacks are caught
for the spreadsheet path. These tests pin the *positive* side for the two
remaining build classes that the live contract gate accepts:

  * tool_or_cli  — sound CLI contract  → gate proceeds → build_contract_plan
                   produces a CLI builder child → preview is non-empty
  * web_app      — sound web contract  → gate proceeds → build_contract_plan
                   produces a single-file web builder child → preview is non-empty

This guards against the inverse failure of the XLSX tests: a gate or planner
regression that silently rejects (or empties) a perfectly fine non-XLSX build
preview. Together with the XLSX tests, the contract-gate / plan-template / preview
seam is exercised across all three of artifact_generator, tool_or_cli, web_app.

Deterministic; no LLM, no live server. Goes through:
    `_stage4_contract_gate` -> `build_contract_plan` -> `build_task_plan_preview`

Run:  python tests/test_stage4_preview_class_paths.py
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_build_contract import (  # noqa: E402
    missing_class_specific_fields, missing_contract_fields,
)
from mercy_server import _stage4_contract_gate  # noqa: E402
from mercy_stage4_contracts import build_contract_plan  # noqa: E402
from mercy_stage4_scheduler import build_task_plan_preview  # noqa: E402


def _sound_cli_contract():
    return {
        "task_class": "tool_or_cli",
        "required_artifacts": ["expense_cli.py"],
        "required_features": ["add", "list", "csv_export"],
        "interface_shape": "cli",
        "review_policy": "export_directly",
        "artifact_formats": [],
        "allowed_libs": ["argparse"],
    }


def _sound_web_contract():
    return {
        "task_class": "web_app",
        "required_artifacts": ["calculator_app.html"],
        "required_features": ["add", "subtract", "multiply", "divide", "clear"],
        "interface_shape": {"dom_ids": ["display"]},
        "review_policy": "export_directly",
        "artifact_formats": ["html"],
    }


def run():
    checks = {}

    # =====================================================================
    # 1. CLI sound contract — gate proceeds, planner emits a CLI builder child
    # =====================================================================
    contract = _sound_cli_contract()
    # Pre-conditions: the contract is generic-complete AND class-complete
    checks["cli_contract_generic_complete"] = missing_contract_fields(contract) == []
    checks["cli_contract_class_complete"] = missing_class_specific_fields(contract) == []
    # Gate proceeds (returns None)
    spec = {"intent": "build", "build_contract": contract}
    refusal = _stage4_contract_gate(
        goal="Build an expense tracker CLI with add, list, and csv_export commands",
        spec=spec,
        discovery={},
        project_session_id="p_cli_pos",
        workdir="/tmp/p_cli_pos",
    )
    checks["cli_gate_proceeds"] = refusal is None
    # Planner emits a child whose owned_paths point at the contract-declared script
    plan = build_contract_plan("Build expense tracker CLI", contract)
    children = list(plan.get("children") or [])
    checks["cli_planner_produces_child"] = len(children) == 1
    cli_child = children[0] if children else {}
    checks["cli_child_owns_contract_script"] = (
        "expense_cli.py" in list(cli_child.get("owned_paths") or [])
        and "expense_cli.py" in list(cli_child.get("required_outputs") or [])
    )
    # The child task text surfaces every required feature by name so the worker
    # cannot silently drop one ("clarification_exporter"-style for cli).
    task_text = str(cli_child.get("task", "") or "").lower()
    checks["cli_child_task_mentions_features"] = all(
        feat in task_text for feat in ("add", "list", "csv_export")
    )
    # Preview comes back with checkpoints / waves; non-empty plan summary.
    preview = build_task_plan_preview("Build expense tracker CLI", plan, max_parallel=2)
    checks["cli_preview_pending_approval"] = preview.get("status") == "pending_approval"
    checks["cli_preview_has_children"] = preview.get("total_children") == 1
    checks["cli_preview_wave_count_positive"] = int(preview.get("wave_count", 0) or 0) >= 1
    checks["cli_preview_checkpoint_owns_script"] = (
        bool(preview.get("checkpoints"))
        and "expense_cli.py" in preview["checkpoints"][0].get("owned_paths", [])
    )

    # =====================================================================
    # 2. web_app sound contract — gate proceeds, planner emits a web builder child
    # =====================================================================
    contract = _sound_web_contract()
    checks["web_contract_generic_complete"] = missing_contract_fields(contract) == []
    checks["web_contract_class_complete"] = missing_class_specific_fields(contract) == []
    spec = {"intent": "build", "build_contract": contract}
    refusal = _stage4_contract_gate(
        goal="Build a single-file calculator web app with add/subtract/multiply/divide/clear",
        spec=spec,
        discovery={},
        project_session_id="p_web_pos",
        workdir="/tmp/p_web_pos",
    )
    checks["web_gate_proceeds"] = refusal is None
    plan = build_contract_plan("Build calculator web app", contract)
    children = list(plan.get("children") or [])
    checks["web_planner_produces_child"] = len(children) == 1
    web_child = children[0] if children else {}
    checks["web_child_owns_html"] = (
        "calculator_app.html" in list(web_child.get("owned_paths") or [])
        and "calculator_app.html" in list(web_child.get("required_outputs") or [])
    )
    task_text = str(web_child.get("task", "") or "").lower()
    checks["web_child_task_mentions_features"] = all(
        feat in task_text for feat in ("add", "subtract", "multiply", "divide", "clear")
    )
    preview = build_task_plan_preview("Build calculator web app", plan, max_parallel=2)
    checks["web_preview_pending_approval"] = preview.get("status") == "pending_approval"
    checks["web_preview_has_children"] = preview.get("total_children") == 1
    checks["web_preview_wave_count_positive"] = int(preview.get("wave_count", 0) or 0) >= 1
    checks["web_preview_checkpoint_owns_html"] = (
        bool(preview.get("checkpoints"))
        and "calculator_app.html" in preview["checkpoints"][0].get("owned_paths", [])
    )

    return checks


def main():
    checks = run()
    print("Stage 4 preview class paths (positive integration)\n")
    ok = True
    for name, passed in checks.items():
        ok &= passed
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    print("\nRESULT:",
          "sound CLI + web_app contracts flow through gate -> planner -> preview"
          if ok else "FAILURE -- a sound non-XLSX build was silently emptied")
    return 0 if ok else 1


def test_stage4_preview_class_paths():
    checks = run()
    failed = [n for n, ok in checks.items() if not ok]
    assert not failed, f"positive preview integration failed: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
