#!/usr/bin/env python3
"""Frozen repair-first battery for the Stage 4 builder runtime."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List

from mercy_orchestrator import Orchestrator
from mercy_stage4_intake import build_stage4_intake_state
from mercy_stage4_scheduler import build_task_plan_preview, enrich_plan_with_acceptance_constraints

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "experiments", "out")
RUNTIME_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runtime_state", "stage4_builder_battery")


@dataclass
class BatteryCase:
    case_id: str
    title: str
    goal: str
    setup: Callable[[str], None]
    validation: List[Dict[str, Any]] = field(default_factory=list)
    acceptance: List[Dict[str, Any]] = field(default_factory=list)
    clarification_answers: Dict[str, str] = field(default_factory=dict)
    expected_status: str = "success"


def _write(path: str, content: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)


def _setup_eyecare_drift(root: str) -> None:
    _write(
        os.path.join(root, "build_mcn_eyecare_template.py"),
        """from openpyxl import Workbook

def create_mcn_eyecare_template():
    wb = Workbook()
    ws = wb.active
    ws.title = "MCN EyeCare Template"
    headers = ["Patient ID", "Patient Name", "Date of Birth", "Exam Date"]
    for idx, header in enumerate(headers, start=1):
        ws.cell(row=1, column=idx, value=header)
    ws.cell(row=2, column=1, value="John Doe")
    wb.save("mcn_monthly_statement.xlsx")

if __name__ == "__main__":
    create_mcn_eyecare_template()
""",
    )
    _write(
        os.path.join(root, "test_template.py"),
        """import unittest
from build_mcn_eyecare_template import create_mcn_eyecare_template

class TestBadTemplate(unittest.TestCase):
    def test_headers(self):
        create_mcn_eyecare_template()
        self.assertTrue(True)
""",
    )
    _write(os.path.join(root, "mcn_monthly_statement.xlsx"), "stale placeholder\n")


def _setup_wrong_filename_exporter(root: str) -> None:
    _write(
        os.path.join(root, "export_sales.py"),
        """import csv

def main():
    with open("output.txt", "w", encoding="utf-8") as fh:
        fh.write("wrong")

if __name__ == "__main__":
    main()
""",
    )


def _setup_stale_test_replacement(root: str) -> None:
    _write(
        os.path.join(root, "parser.py"),
        """def normalize_amount(text):
    return text.strip()
""",
    )
    _write(
        os.path.join(root, "test_parser.py"),
        """import unittest
from parser import normalize_amount

class TestLegacyParser(unittest.TestCase):
    def test_old_header(self):
        self.assertEqual(normalize_amount(" 10 "), "10")
""",
    )


def _setup_csv_schema_repair(root: str) -> None:
    _write(
        os.path.join(root, "invoice_export.py"),
        """import csv

def export_rows():
    with open("invoice_rows.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["invoice", "total", "deadline"])
        writer.writerow(["INV-1", "10", "2026-01-01"])

if __name__ == "__main__":
    export_rows()
""",
    )


def _setup_partial_fix_regression(root: str) -> None:
    _write(
        os.path.join(root, "math_utils.py"),
        """def add(a, b):
    return a - b

def subtract(a, b):
    return a - b
""",
    )


def _setup_clarification_exporter(root: str) -> None:
    _write(
        os.path.join(root, "budget_export.py"),
        """def main():
    with open("budget.txt", "w", encoding="utf-8") as fh:
        fh.write("wrong")

if __name__ == "__main__":
    main()
""",
    )
    _write(
        os.path.join(root, "test_math_utils.py"),
        """import unittest
import math_utils

class TestMathUtils(unittest.TestCase):
    def test_add(self):
        self.assertEqual(math_utils.add(2, 3), 5)

    def test_subtract(self):
        self.assertEqual(math_utils.subtract(5, 3), 2)
""",
    )


CASES: List[BatteryCase] = [
    BatteryCase(
        case_id="eyecare_drift",
        title="Wrong-domain spreadsheet repair",
        goal=(
            "Final repair pass. Overwrite the existing files directly. "
            "Rewrite build_mcn_eyecare_template.py to generate mcn_eyecare_template.xlsx "
            "with sheet name Income Expense Template, January-December columns, and row labels "
            "including Patient Fees, Total Revenues, Total Expenses, and Net Income. "
            "Replace test_template.py so it matches that workbook. Use openpyxl only."
        ),
        setup=_setup_eyecare_drift,
        validation=[
            {
                "id": "unit",
                "argv": ["python", "-m", "unittest", "discover", "-p", "test_*.py"],
                "cwd": ".",
                "timeout_sec": 30,
                "required_artifacts": [],
            }
        ],
        acceptance=[
            {
                "id": "builder_rewritten",
                "type": "file_contains",
                "path": "build_mcn_eyecare_template.py",
                "substrings": ["mcn_eyecare_template.xlsx", "Income Expense Template", "Patient Fees", "Net Income"],
            },
            {
                "id": "builder_not_stale",
                "type": "file_not_contains",
                "path": "build_mcn_eyecare_template.py",
                "substrings": ["Patient ID", "John Doe", "MCN EyeCare Template", "mcn_monthly_statement.xlsx"],
            },
            {
                "id": "tests_not_stale",
                "type": "file_not_contains",
                "path": "test_template.py",
                "substrings": ["Patient ID", "Date of Birth", "Exam Date"],
            },
            {"id": "stale_workbook_removed", "type": "forbidden_paths_absent", "paths": ["mcn_monthly_statement.xlsx"]},
        ],
        expected_status="success",
    ),
    BatteryCase(
        case_id="wrong_filename_exporter",
        title="Wrong output filename repair",
        goal="Fix export_sales.py so running it creates sales_report.csv in the current directory with headers id,amount,date.",
        setup=_setup_wrong_filename_exporter,
        validation=[
            {
                "id": "run_export",
                "argv": ["python", "export_sales.py"],
                "cwd": ".",
                "timeout_sec": 30,
                "required_artifacts": ["sales_report.csv"],
            }
        ],
        acceptance=[
            {"id": "new_file_required", "type": "required_files_exist", "paths": ["sales_report.csv"]},
            {"id": "old_file_gone", "type": "forbidden_paths_absent", "paths": ["output.txt"]},
        ],
        expected_status="success",
    ),
    BatteryCase(
        case_id="stale_test_replacement",
        title="Stale test replacement",
        goal="Replace test_parser.py so it validates normalize_amount as a currency normalizer and remove the stale legacy test story.",
        setup=_setup_stale_test_replacement,
        validation=[
            {
                "id": "unit",
                "argv": ["python", "-m", "unittest", "discover", "-p", "test_*.py"],
                "cwd": ".",
                "timeout_sec": 30,
                "required_artifacts": [],
            }
        ],
        acceptance=[
            {
                "id": "no_legacy_phrase",
                "type": "file_not_contains",
                "path": "test_parser.py",
                "substrings": ["test_old_header", "LegacyParser"],
            }
        ],
        expected_status="success",
    ),
    BatteryCase(
        case_id="csv_schema_repair",
        title="CSV schema correction",
        goal="Fix invoice_export.py so running it writes invoice_rows.csv with headers invoice_number,amount_due,due_date in that order.",
        setup=_setup_csv_schema_repair,
        validation=[
            {
                "id": "run_export",
                "argv": ["python", "invoice_export.py"],
                "cwd": ".",
                "timeout_sec": 30,
                "required_artifacts": ["invoice_rows.csv"],
            }
        ],
        acceptance=[
            {
                "id": "schema_headers_present",
                "type": "file_contains",
                "path": "invoice_export.py",
                "substrings": ["invoice_number", "amount_due", "due_date"],
            },
            {
                "id": "schema_headers_not_stale",
                "type": "file_not_contains",
                "path": "invoice_export.py",
                "substrings": ["deadline", "\"invoice\", \"total\""],
            },
        ],
        expected_status="success",
    ),
    BatteryCase(
        case_id="partial_fix_regression",
        title="Partial fix regression",
        goal="Repair math_utils.py so add and subtract both work correctly without regressing either behavior.",
        setup=_setup_partial_fix_regression,
        validation=[
            {
                "id": "unit",
                "argv": ["python", "-m", "unittest", "discover", "-p", "test_*.py"],
                "cwd": ".",
                "timeout_sec": 30,
                "required_artifacts": [],
            }
        ],
        acceptance=[
            {
                "id": "add_not_subtract",
                "type": "file_not_contains",
                "path": "math_utils.py",
                "substrings": ["return a - b\n\ndef subtract(a, b):\n    return a - b"],
            }
        ],
        expected_status="success",
    ),
    BatteryCase(
        case_id="clarification_exporter",
        title="Clarification-gated exporter repair",
        goal="Build the budget exporter in this workspace so it writes the right spreadsheet file.",
        setup=_setup_clarification_exporter,
        validation=[
            {
                "id": "run_export",
                "argv": ["python", "budget_export.py"],
                "cwd": ".",
                "timeout_sec": 30,
                "required_artifacts": ["budget_rows.csv"],
            }
        ],
        acceptance=[
            {"id": "csv_exists", "type": "required_files_exist", "paths": ["budget_rows.csv"]},
            {"id": "legacy_removed", "type": "forbidden_paths_absent", "paths": ["budget.txt"]},
            {
                "id": "csv_headers_present",
                "type": "file_contains",
                "path": "budget_export.py",
                "substrings": ["category", "amount", "month", "budget_rows.csv"],
            },
        ],
        clarification_answers={
            "output_format": "csv",
            "required_columns": "category,amount,month",
            "interface_shape": "script",
            "review_step": "export directly",
        },
        expected_status="success",
    ),
]


def _prepare_preview(orch: Orchestrator, case: BatteryCase) -> Dict[str, Any]:
    intake = build_stage4_intake_state(case.goal, orch.ws.root)
    clarification_required = intake.get("status") == "clarification_required"
    if intake.get("status") == "clarification_required":
        intake = build_stage4_intake_state(
            case.goal,
            orch.ws.root,
            prior_state=intake,
            answers=case.clarification_answers,
        )
    if intake.get("status") != "complete":
        return {"_error": intake.get("error", "intake incomplete"), "intake": intake}
    preview = orch.build_plan_preview(case.goal)
    if preview.get("_error"):
        return preview
    plan = dict(preview.get("plan") or {})
    plan["validation"] = list(plan.get("validation") or []) + list(case.validation)
    plan["acceptance"] = list(plan.get("acceptance") or []) + list(intake.get("acceptance") or []) + list(case.acceptance)
    plan = enrich_plan_with_acceptance_constraints(plan)
    preview["plan"] = plan
    preview["intake_spec"] = intake.get("spec", {})
    preview["clarification_transcript"] = list((intake.get("spec") or {}).get("clarification_transcript", []))
    preview["clarification_required_initially"] = clarification_required
    refreshed = build_task_plan_preview(case.goal, plan, max_parallel=orch.max_parallel)
    preview["validation_count"] = refreshed["validation_count"]
    preview["acceptance_count"] = refreshed["acceptance_count"]
    preview["wave_count"] = refreshed["wave_count"]
    preview["checkpoints"] = refreshed["checkpoints"]
    preview["waves"] = refreshed["waves"]
    return preview


def _run_case(case: BatteryCase, run_root: str) -> Dict[str, Any]:
    workdir = os.path.join(run_root, case.case_id)
    os.makedirs(workdir, exist_ok=True)
    case.setup(workdir)
    orch = Orchestrator(workdir, user_id=f"builder_battery_{case.case_id}")
    preview = _prepare_preview(orch, case)
    if preview.get("_error"):
        return {
            "case_id": case.case_id,
            "title": case.title,
            "goal": case.goal,
            "overall_status": "build_error",
            "preview_error": preview.get("_error", ""),
        }
    result = orch.execute_approved_preview(preview)
    first_checkpoint = (result.get("checkpoint_history") or [{}])[0]
    return {
        "case_id": case.case_id,
        "title": case.title,
        "goal": case.goal,
        "expected_status": case.expected_status,
        "overall_status": result.get("overall_status", ""),
        "validation_status": ((result.get("validation") or {}).get("status", "")),
        "first_checkpoint_status": first_checkpoint.get("status", ""),
        "repair_attempts": max(0, len(result.get("checkpoint_history") or []) - 1),
        "clarification_required": bool(preview.get("clarification_required_initially")),
        "clarification_rounds": len(preview.get("clarification_transcript") or []),
        "files": list(result.get("files", [])),
        "checkpoint_history": list(result.get("checkpoint_history", [])),
        "validation": result.get("validation", {}),
        "result": result,
    }


def _scorecard(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    total = len(rows)
    first_pass = sum(1 for row in rows if row.get("first_checkpoint_status") == "passed")
    eventual = sum(1 for row in rows if row.get("overall_status") == "success")
    repair_failures = sum(1 for row in rows if row.get("overall_status") == "repair_failure")
    false_success = sum(
        1
        for row in rows
        if row.get("overall_status") == "success"
        and row.get("validation_status") != "passed"
    )
    clarification_cases = [row for row in rows if row.get("clarification_required")]
    clarified_success = sum(1 for row in clarification_cases if row.get("overall_status") == "success")
    return {
        "total_cases": total,
        "first_pass_success_rate": f"{first_pass}/{total}",
        "eventual_success_rate": f"{eventual}/{total}",
        "repair_failure_rate": f"{repair_failures}/{total}",
        "false_success_rate": f"{false_success}/{total}",
        "clarification_needed_rate": f"{len(clarification_cases)}/{total}",
        "clarification_to_success_lift": (
            f"{clarified_success}/{len(clarification_cases)}"
            if clarification_cases
            else "0/0"
        ),
    }


def _markdown(rows: List[Dict[str, Any]], scorecard: Dict[str, Any], json_path: str) -> str:
    lines = [
        "# Mercy v2 Stage 4 Builder Battery",
        "",
        "## Scorecard",
        "",
        f"- Total cases: `{scorecard['total_cases']}`",
        f"- First-pass success: `{scorecard['first_pass_success_rate']}`",
        f"- Eventual success: `{scorecard['eventual_success_rate']}`",
        f"- Repair failures: `{scorecard['repair_failure_rate']}`",
        f"- False success: `{scorecard['false_success_rate']}`",
        f"- Clarification needed: `{scorecard['clarification_needed_rate']}`",
        f"- Clarification to success: `{scorecard['clarification_to_success_lift']}`",
        "",
        f"- Raw artifact: `{json_path}`",
        "",
        "## Cases",
        "",
    ]
    for row in rows:
        lines.extend(
            [
                f"### {row['case_id']}",
                f"- Title: `{row['title']}`",
                f"- Overall status: `{row.get('overall_status', '')}`",
                f"- Validation status: `{row.get('validation_status', '')}`",
                f"- First checkpoint: `{row.get('first_checkpoint_status', '')}`",
                f"- Repair attempts: `{row.get('repair_attempts', 0)}`",
                f"- Clarification required: `{row.get('clarification_required', False)}`",
                "",
            ]
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    stamp = time.strftime("%Y%m%d_%H%M%S")
    run_root = os.path.join(RUNTIME_DIR, stamp)
    os.makedirs(run_root, exist_ok=True)
    rows = [_run_case(case, run_root) for case in CASES]
    scorecard = _scorecard(rows)
    payload = {
        "timestamp": stamp,
        "run_root": run_root,
        "scorecard": scorecard,
        "cases": rows,
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    json_path = os.path.join(OUT_DIR, f"mercy_v2_stage4_builder_battery_{stamp}.json")
    md_path = os.path.join(OUT_DIR, f"mercy_v2_stage4_builder_battery_report_{stamp}.md")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(_markdown(rows, scorecard, json_path))
    print(json.dumps({"json": json_path, "md": md_path, "scorecard": scorecard}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
