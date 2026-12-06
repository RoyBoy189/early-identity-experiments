#!/usr/bin/env python3
"""Live Mercy Stage 4 eval for the spreadsheet-from-photo builder job."""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from mercy_orchestrator import Orchestrator  # noqa: E402
from mercy_stage4_intake import build_stage4_intake_state  # noqa: E402
from mercy_stage4_scheduler import build_task_plan_preview, enrich_plan_with_acceptance_constraints  # noqa: E402

OUT_DIR = _HERE / "experiments" / "out"
RUNTIME_DIR = _HERE / "runtime_state" / "photo_spreadsheet_stage4_eval"
SOURCE_HEIC = Path(r"c:\Users\roypo\Downloads\IMG_3465.heic")

MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]

SCAFFOLD_DIR = ".mercy_acceptance"
MANIFEST_REL = f"{SCAFFOLD_DIR}/workbook_manifest.json"
VERIFY_REL = f"{SCAFFOLD_DIR}/verify_workbook.py"

ROW_LABELS = [
    "Patient Fees",
    "Refunds to Patients",
    "Total Revenues",
    "Bank Service Charge",
    "Charitable Donations",
    "Continuing Education",
    "Depreciation Expense",
    "Dues and Subscriptions",
    "Gift",
    "Disability Insurance",
    "Business Insurance",
    "Legal and Professional",
    "Licenses and Permits",
    "Merchant Account Charges",
    "Mileage Reimbursement",
    "Office Supplies",
    "Owner Salary",
    "Office Salary",
    "Payroll Taxes",
    "Penalties",
    "Postage",
    "Rent",
    "SEP IRA-Current Year",
    "Telephone",
    "Utilities",
    "Total Expenses",
    "Net Income",
]

VERIFY_WORKBOOK_CODE = f"""
import json
from pathlib import Path

from openpyxl import load_workbook

manifest = json.loads(Path("{MANIFEST_REL}").read_text(encoding="utf-8"))
months = manifest["months"]
rows = manifest["row_labels"]
workbook_name = manifest["workbook_name"]
worksheet_name = manifest["worksheet_name"]

wb = load_workbook(workbook_name, data_only=False)
ws = wb[worksheet_name]

assert [ws.cell(row=1, column=i).value for i in range(2, 14)] == months
actual_rows = [ws.cell(row=i, column=1).value for i in range(2, 2 + len(rows))]
assert actual_rows == rows

revenue_row = rows.index("Total Revenues") + 2
expense_row = rows.index("Total Expenses") + 2
net_row = rows.index("Net Income") + 2
for col in range(2, 14):
    assert str(ws.cell(row=revenue_row, column=col).value).startswith("=")
    assert str(ws.cell(row=expense_row, column=col).value).startswith("=")
    assert str(ws.cell(row=net_row, column=col).value).startswith("=")
print("ok")
"""


def _now_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _ensure_reference_png(target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        return target
    from PIL import Image
    from pillow_heif import register_heif_opener

    register_heif_opener()
    image = Image.open(SOURCE_HEIC)
    image.save(target, format="PNG")
    return target


def _fresh_workdir(stamp: str) -> Path:
    workdir = RUNTIME_DIR / stamp
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    return workdir


def _goal(reference_path: str) -> str:
    row_block = "\n".join(f"- {label}" for label in ROW_LABELS)
    return (
        "Build a Python script named build_mcn_eyecare_template.py that creates an Excel workbook named "
        "mcn_eyecare_template.xlsx based on the reference image at "
        f"{reference_path}.\n\n"
        "Use these row labels in this exact order in column A:\n"
        f"{row_block}\n\n"
        "Requirements:\n"
        "- worksheet name: Income Expense Template\n"
        "- month headers January through December in columns B:M\n"
        "- each monthly Total Revenues cell sums the revenue rows above it\n"
        "- each monthly Total Expenses cell sums the expense rows above it\n"
        "- each monthly Net Income cell equals Total Revenues minus Total Expenses\n"
        "- use openpyxl only\n"
        "- the parent-owned verification scaffold already exists under .mercy_acceptance/\n"
        "- satisfy the parent-owned scaffold; do not rewrite or delete files under .mercy_acceptance/\n"
        "- do not create project tests, README files, or unrelated files\n"
        "- do not delete the reference image\n"
    )


def _clarification_answers() -> Dict[str, str]:
    return {
        "input_type": "image",
        "output_format": "xlsx",
        "required_columns": ", ".join(MONTHS),
        "interface_shape": "script",
        "review_step": "export directly",
    }


def _acceptance() -> List[Dict[str, Any]]:
    return [
        {
            "id": "required_artifact_files",
            "type": "required_files_exist",
            "paths": [
                "build_mcn_eyecare_template.py",
                "mcn_eyecare_template.xlsx",
                "reference/IMG_3465_converted.png",
                MANIFEST_REL,
                VERIFY_REL,
            ],
        },
        {
            "id": "builder_uses_parent_scaffold",
            "type": "file_contains",
            "path": "build_mcn_eyecare_template.py",
            "substrings": [
                "openpyxl",
                ".mercy_acceptance/workbook_manifest.json",
                "workbook_name",
                "worksheet_name",
                "months",
                "rows",
            ],
        },
        {
            "id": "builder_not_prior_drift",
            "type": "file_not_contains",
            "path": "build_mcn_eyecare_template.py",
            "substrings": ["Patient ID", "John Doe", "Exam Date", "OD Sphere", "pandas", "README.md", "unittest"],
        },
        {
            "id": "scaffold_untouched",
            "type": "file_contains",
            "path": VERIFY_REL,
            "substrings": ["worksheet_name", "row_labels", "openpyxl"],
        },
    ]


def _validation() -> List[Dict[str, Any]]:
    return [
        {
            "id": "script_execution",
            "argv": ["python", "build_mcn_eyecare_template.py"],
            "cwd": ".",
            "timeout_sec": 30,
            "required_artifacts": ["mcn_eyecare_template.xlsx"],
        },
        {
            "id": "verify_workbook_shape",
            "argv": ["python", VERIFY_REL],
            "cwd": ".",
            "timeout_sec": 30,
            "required_artifacts": ["mcn_eyecare_template.xlsx"],
        },
    ]


def _workspace_snapshot(root: Path) -> Dict[str, str]:
    snapshot: Dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__", "node_modules", ".venv")]
        for filename in filenames:
            full = Path(dirpath) / filename
            rel = full.relative_to(root).as_posix()
            try:
                if full.stat().st_size > 40_000:
                    snapshot[rel] = "<file too large>"
                else:
                    snapshot[rel] = full.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                snapshot[rel] = "<binary>"
    return dict(sorted(snapshot.items()))


def _write_parent_scaffold(workdir: Path) -> None:
    scaffold_dir = workdir / SCAFFOLD_DIR
    scaffold_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "workbook_name": "mcn_eyecare_template.xlsx",
        "worksheet_name": "Income Expense Template",
        "months": list(MONTHS),
        "row_labels": list(ROW_LABELS),
    }
    (scaffold_dir / "workbook_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (scaffold_dir / "verify_workbook.py").write_text(VERIFY_WORKBOOK_CODE.strip() + "\n", encoding="utf-8")


def _keep_only_builder_children(plan: Dict[str, Any]) -> Dict[str, Any]:
    kept_children: List[Dict[str, Any]] = []
    kept_ids: List[str] = []
    for child in list(plan.get("children") or []):
        role = str(child.get("role", "") or "").lower()
        owned_paths = [str(path) for path in list(child.get("owned_paths", []) or []) if str(path).strip()]
        if role in {"test_writer", "readme_writer"}:
            continue
        if owned_paths and any(
            os.path.basename(path).lower().startswith("test_") or os.path.basename(path).lower().startswith("readme")
            for path in owned_paths
        ):
            continue
        kept_children.append(dict(child))
        kept_ids.append(str(child.get("id", "") or ""))
    for child in kept_children:
        child["depends_on"] = [dep for dep in list(child.get("depends_on", []) or []) if dep in kept_ids]
    plan["children"] = kept_children
    return plan


def _prepare_preview(orch: Orchestrator, goal: str) -> Dict[str, Any]:
    intake = build_stage4_intake_state(goal, str(orch.ws.root))
    clarification_required = intake.get("status") == "clarification_required"
    if clarification_required:
        intake = build_stage4_intake_state(
            goal,
            str(orch.ws.root),
            prior_state=intake,
            answers=_clarification_answers(),
        )
    if intake.get("status") != "complete":
        return {"_error": intake.get("error", "intake incomplete"), "intake": intake}
    preview = orch.build_plan_preview(goal)
    if preview.get("_error"):
        return preview
    plan = dict(preview.get("plan") or {})
    plan = _keep_only_builder_children(plan)
    plan["validation"] = _validation()
    plan["acceptance"] = list(intake.get("acceptance") or []) + _acceptance()
    plan = enrich_plan_with_acceptance_constraints(plan)
    preview["plan"] = plan
    preview["parent_owned_scaffold"] = True
    preview["intake_spec"] = intake.get("spec", {})
    preview["clarification_transcript"] = list((intake.get("spec") or {}).get("clarification_transcript", []))
    preview["clarification_required_initially"] = clarification_required
    refreshed = build_task_plan_preview(goal, plan, max_parallel=orch.max_parallel)
    preview["validation_count"] = refreshed["validation_count"]
    preview["acceptance_count"] = refreshed["acceptance_count"]
    preview["wave_count"] = refreshed["wave_count"]
    preview["checkpoints"] = refreshed["checkpoints"]
    preview["waves"] = refreshed["waves"]
    return preview


def run_eval() -> Dict[str, Any]:
    stamp = _now_stamp()
    workdir = _fresh_workdir(stamp)
    ref_dir = workdir / "reference"
    ref_png = _ensure_reference_png(ref_dir / "IMG_3465_converted.png")
    # Keep a stable copy inside the eval workspace for the transcript and artifact trail.
    if ref_png.parent != ref_dir:
        shutil.copy2(ref_png, ref_dir / ref_png.name)
        ref_png = ref_dir / ref_png.name

    _write_parent_scaffold(workdir)
    goal = _goal(f"reference/{ref_png.name}")
    orchestrator = Orchestrator(str(workdir), user_id=f"photo_spreadsheet_eval_{stamp}")
    preview = _prepare_preview(orchestrator, goal)
    transcript = io.StringIO()
    if preview.get("_error"):
        return {
            "timestamp": stamp,
            "goal": goal,
            "workdir": str(workdir),
            "reference_image": str(ref_png),
            "preview": preview,
            "error": preview.get("_error", "preview_error"),
        }
    with contextlib.redirect_stdout(transcript):
        result = orchestrator.execute_approved_preview(preview)
    return {
        "timestamp": stamp,
        "goal": goal,
        "workdir": str(workdir),
        "reference_image": str(ref_png),
        "preview": preview,
        "result": result,
        "workspace": _workspace_snapshot(workdir),
        "transcript": transcript.getvalue(),
        "summary": {
            "overall_status": result.get("overall_status", ""),
            "validation_status": ((result.get("validation") or {}).get("status", "")),
            "clarification_required": bool(preview.get("clarification_required_initially")),
            "clarification_rounds": len(preview.get("clarification_transcript") or []),
            "wave_count": preview.get("wave_count", 0),
            "repair_attempts": max(0, len(result.get("checkpoint_history") or []) - preview.get("wave_count", 0)),
            "final_files": list(result.get("files", [])),
        },
    }


def _markdown(payload: Dict[str, Any], json_path: str) -> str:
    summary = payload.get("summary") or {}
    preview = payload.get("preview") or {}
    result = payload.get("result") or {}
    lines = [
        "# Mercy v2 Photo Spreadsheet Stage 4 Eval",
        "",
        f"- Generated at: `{payload.get('timestamp', '')}`",
        f"- Reference image: `{payload.get('reference_image', '')}`",
        f"- Workdir: `{payload.get('workdir', '')}`",
        f"- Overall status: `{summary.get('overall_status', payload.get('error', 'error'))}`",
        f"- Validation status: `{summary.get('validation_status', '')}`",
        f"- Clarification required: `{summary.get('clarification_required', False)}`",
        f"- Clarification rounds: `{summary.get('clarification_rounds', 0)}`",
        f"- Wave count: `{summary.get('wave_count', 0)}`",
        f"- Repair attempts: `{summary.get('repair_attempts', 0)}`",
        f"- Raw artifact: `{json_path}`",
        "",
        "## Goal",
        "",
        payload.get("goal", ""),
        "",
        "## Preview",
        "",
        f"- Planned children: `{preview.get('total_children', 0)}`",
        f"- Validation checks: `{preview.get('validation_count', 0)}`",
        f"- Acceptance checks: `{preview.get('acceptance_count', 0)}`",
        "",
        "## Result",
        "",
        f"- Final files: `{summary.get('final_files', [])}`",
    ]
    if result:
        validation = result.get("validation") or {}
        for line in list((validation.get("witness") or {}).get("summary", [])):
            lines.append(f"- Witness: {line}")
        for line in list((validation.get("acceptance") or {}).get("summary", [])):
            lines.append(f"- Acceptance: {line}")
        auditor = validation.get("auditor") or {}
        for flag in list(auditor.get("flags", []) or []):
            lines.append(f"- Auditor flag: `{flag.get('type', '')}` {flag.get('explanation', '')}")
    return "\n".join(lines) + "\n"


def main() -> int:
    payload = run_eval()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = payload.get("timestamp", _now_stamp())
    json_path = OUT_DIR / f"mercy_v2_photo_spreadsheet_stage4_eval_{stamp}.json"
    md_path = OUT_DIR / f"mercy_v2_photo_spreadsheet_stage4_eval_report_{stamp}.md"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    md_path.write_text(_markdown(payload, str(json_path)), encoding="utf-8")
    print(json.dumps({"json": str(json_path), "md": str(md_path), "summary": payload.get("summary", {}), "error": payload.get("error", "")}, indent=2))
    summary = payload.get("summary") or {}
    return 0 if summary.get("overall_status") == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
