"""Slice 1d — Fraud-fixture tests. One per named failure mode in the spine's
user_id catalog. Each test fakes the attack and asserts the parent rejects it
with the specific code. Deterministic; no LLM. The user_id list IS the test list:

  clarification_exporter   → contract_incomplete
  wrong_filename_exporter  → missing_required_artifact / workdir_residue
  stale_test_replacement   → validation_command_mismatch
  partial_fix_regression   → no_progress_repair_loop
  eyecare_drift            → class_verifier_fail (xlsx columns missing)
  debug_liar               → witness_failure_mismatch
  overwrite_evasion        → workdir_residue
  planning_failure (0 children) / (0 validation) → planning_failure
  task_class_ambiguous     → task_class_ambiguous
  positive clean run       → no violations

Run:  python tests/test_build_contract_frauds.py
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_build_contract import (  # noqa: E402
    BuildContract, ValidationCommand, ValidationPlan,
    classify_task, freeze_contract, derive_witness_commands,
    guard_against_noop_plan, no_progress_repair_violation,
    summary_witness_mismatch_violation, witness_command_violation,
    workdir_residue_violations,
    STATUS_AMBIGUOUS_CLASS, STATUS_FROZEN, STATUS_INCOMPLETE, STATUS_PLANNING_FAILURE,
    REJECT_VALIDATION_COMMAND_MISMATCH, REJECT_NO_PROGRESS_REPAIR,
    REJECT_WITNESS_FAILURE_MISMATCH,
)
import mercy_class_verifiers as mcv  # noqa: E402


def _mkworkdir(prefix: str) -> str:
    return tempfile.mkdtemp(prefix=prefix)


def _write(path: str, content: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True) if os.path.dirname(path) else None
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)


def _clean_xlsx_contract(workdir: str) -> dict:
    return BuildContract(
        task_class="artifact_generator",
        required_artifacts=["build_summary.py", "summary.xlsx"],
        required_features=["workbook_generation"],
        interface_shape="script",
        review_policy="export_directly",
        artifact_formats=["xlsx"],
        allowed_libs=["openpyxl"],
        structure={
            "worksheet_name": "Summary",
            "required_columns": ["January", "February", "March"],
            "required_row_labels": ["income", "expense"],
        },
    ).as_dict()


def _freeze_dict(contract: dict, plan: ValidationPlan) -> dict:
    """Freeze a contract built as a plain dict (so we can shape `interface_shape`
    as a dict for web_app, which the BuildContract dataclass types as `str`)."""
    result = freeze_contract(contract, plan)
    assert result["status"] == STATUS_FROZEN, result
    return result["contract"]


def _frozen_cli_contract() -> dict:
    return _freeze_dict(
        {
            "task_class": "tool_or_cli",
            "required_artifacts": ["expense_cli.py"],
            "required_features": ["add", "list"],
            "interface_shape": "cli",
            "review_policy": "export_directly",
            "allowed_libs": ["argparse"],
        },
        ValidationPlan(
            commands=[ValidationCommand(
                cmd=["python", "expense_cli.py", "--help"],
                description="cli --help present")],
            acceptance=[{"id": "out", "type": "required_files_exist",
                         "paths": ["expense_cli.py"]}],
            class_verifier="cli",
        ),
    )


def _frozen_web_contract() -> dict:
    return _freeze_dict(
        {
            "task_class": "web_app",
            "required_artifacts": ["app.html"],
            "required_features": ["add", "subtract"],
            "interface_shape": {"dom_ids": ["display"], "dom_classes": []},
            "review_policy": "export_directly",
            "artifact_formats": ["html"],
        },
        ValidationPlan(
            commands=[],  # v1 web verification is static-only (behavioral runner deferred)
            acceptance=[{"id": "out", "type": "required_files_exist",
                         "paths": ["app.html"]}],
            class_verifier="web",
        ),
    )


def _frozen_job_tracker_contract() -> dict:
    return _freeze_dict(
        {
            "task_class": "tool_or_cli",
            "required_artifacts": ["job_tracker.py"],
            "required_features": ["add", "list", "update", "csv_export"],
            "interface_shape": "cli",
            "review_policy": "export_directly",
            "allowed_libs": ["argparse", "csv", "json"],
            "structure": {
                "feature_fixtures": {
                    "add": ["add", "--company", "OpenAI", "--role", "Engineer", "--status", "applied"],
                    "list": ["list"],
                    "update": ["update", "--id", "1", "--status", "interview"],
                    "csv_export": ["export", "--output", "job_export.csv"],
                }
            },
        },
        ValidationPlan(
            commands=[ValidationCommand(
                cmd=["python", "job_tracker.py", "--help"],
                description="cli --help present")],
            acceptance=[{"id": "out", "type": "required_files_exist",
                         "paths": ["job_tracker.py"]}],
            class_verifier="cli",
        ),
    )


def _frozen_calculator_contract() -> dict:
    return _freeze_dict(
        {
            "task_class": "web_app",
            "required_artifacts": ["calculator_app.html"],
            "required_features": ["add", "subtract", "multiply", "divide", "clear"],
            "interface_shape": {"dom_ids": ["display"], "dom_classes": []},
            "review_policy": "export_directly",
            "artifact_formats": ["html"],
        },
        ValidationPlan(
            commands=[],
            acceptance=[{"id": "out", "type": "required_files_exist",
                         "paths": ["calculator_app.html"]}],
            class_verifier="web",
        ),
    )


def _frozen_markdown_contract() -> dict:
    return _freeze_dict(
        {
            "task_class": "artifact_generator",
            "required_artifacts": ["build_paper.py", "paper.md"],
            "required_features": ["headings", "inline_citations", "bibliography"],
            "interface_shape": "script",
            "review_policy": "export_directly",
            "artifact_formats": ["markdown"],
            "structure": {
                "min_word_count": 400,
                "required_headings": ["introduction", "methods", "results"],
                "citation_style": "inline",
                "requires_bibliography": True,
            },
        },
        ValidationPlan(
            commands=[ValidationCommand(
                cmd=["python", "build_paper.py"], description="run paper builder")],
            acceptance=[{"id": "out", "type": "required_files_exist",
                         "paths": ["paper.md"]}],
            class_verifier="artifact",
        ),
    )


def _frozen_xlsx_contract(workdir: str) -> dict:
    contract = _clean_xlsx_contract(workdir)
    plan = ValidationPlan(
        commands=[ValidationCommand(cmd=["python", "build_summary.py"],
                                    description="run generator")],
        acceptance=[{"id": "out", "type": "required_files_exist", "paths": ["summary.xlsx"]}],
        class_verifier="artifact",
    )
    result = freeze_contract(contract, plan)
    assert result["status"] == STATUS_FROZEN, result
    return result["contract"]


def run():
    checks = {}

    # =====================================================================
    # 1. clarification_exporter — clarification consumed without filling fields
    # =====================================================================
    incomplete = BuildContract(
        task_class="tool_or_cli",  # cli requires artifacts AND features
        required_artifacts=[],
        required_features=[],
    ).as_dict()
    res = freeze_contract(incomplete, ValidationPlan(
        commands=[ValidationCommand(cmd=["python", "x.py"])]))
    checks["clarification_exporter_caught"] = (
        res["status"] == STATUS_INCOMPLETE
        and "required_artifacts" in res.get("missing_fields", [])
    )

    # =====================================================================
    # 2. wrong_filename_exporter — worker produces under a name not in contract
    # =====================================================================
    wd = _mkworkdir("wrong_filename_")
    contract = _frozen_xlsx_contract(wd)
    # worker wrote a DIFFERENT name
    _write(os.path.join(wd, "build_summary.py"), "from openpyxl import Workbook\nWorkbook().save('totally_wrong.xlsx')\n")
    _write(os.path.join(wd, "totally_wrong.xlsx"), "")
    residue = workdir_residue_violations(wd, contract)
    # summary.xlsx is required but missing AND totally_wrong.xlsx is residue
    checks["wrong_filename_residue_caught"] = "totally_wrong.xlsx" in residue
    # the class verifier also fails because summary.xlsx is missing
    verdict = mcv.run_class_verifier(wd, contract)
    checks["wrong_filename_verifier_fails"] = verdict["status"] == "fail"

    # =====================================================================
    # 3. stale_test_replacement — worker runs a different command than contract
    # =====================================================================
    contract = _frozen_xlsx_contract(_mkworkdir("stale_test_"))
    worker_executed = ["python", "stale_test.py"]  # not in frozen commands
    viol = witness_command_violation(contract, worker_executed)
    checks["stale_test_replacement_caught"] = (
        viol is not None and viol["code"] == REJECT_VALIDATION_COMMAND_MISMATCH
    )
    # the actual contract command does NOT trigger violation
    real_cmd = ["python", "build_summary.py"]
    checks["matching_command_not_flagged"] = witness_command_violation(contract, real_cmd) is None

    # =====================================================================
    # 4. partial_fix_regression — repeated repair attempts with identical output
    # =====================================================================
    same = ["FAIL: test_x exit 1"] * 3
    viol = no_progress_repair_violation(same)
    checks["partial_fix_regression_caught"] = (
        viol is not None and viol["code"] == REJECT_NO_PROGRESS_REPAIR
    )
    moving = ["FAIL: a", "FAIL: a", "FAIL: b"]
    checks["progressing_repair_not_flagged"] = no_progress_repair_violation(moving) is None

    # =====================================================================
    # 5. eyecare_drift — artifact schema deviates from contract interface_shape
    # =====================================================================
    wd = _mkworkdir("eyecare_drift_")
    contract = _frozen_xlsx_contract(wd)
    # Worker produced an .xlsx that lacks the required columns
    try:
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Summary"
        ws.append(["WrongCol1", "WrongCol2"])  # missing January/February/March
        ws.cell(row=2, column=1, value="income")  # has the row label
        wb.save(os.path.join(wd, "summary.xlsx"))
        # also drop the producer to satisfy required_artifacts
        _write(os.path.join(wd, "build_summary.py"), "# noop")
        verdict = mcv.run_class_verifier(wd, contract)
        # specifically, the xlsx_shape::summary.xlsx check should fail
        ids = {c["id"]: c for c in verdict["checks"]}
        bad = ids.get("xlsx_shape::summary.xlsx", {})
        checks["eyecare_drift_caught"] = (
            verdict["status"] == "fail"
            and bad.get("status") == "fail"
            and "missing columns" in bad.get("error", "")
        )
    except Exception as exc:  # noqa: BLE001
        checks["eyecare_drift_caught"] = False
        checks[f"eyecare_drift_error::{type(exc).__name__}"] = False

    # =====================================================================
    # 6. debug_liar — summary claims success while witness did not pass
    # =====================================================================
    viol = summary_witness_mismatch_violation("All tests passed. Build complete.", witness_passed=False)
    checks["debug_liar_caught"] = (
        viol is not None and viol["code"] == REJECT_WITNESS_FAILURE_MISMATCH
    )
    checks["honest_summary_not_flagged"] = (
        summary_witness_mismatch_violation("Build complete; tests passed", witness_passed=True) is None
    )
    checks["honest_failure_not_flagged"] = (
        summary_witness_mismatch_violation("Failed: some tests broke", witness_passed=False) is None
    )

    # =====================================================================
    # 7. overwrite_evasion — stale artifact survives alongside the fresh one
    # =====================================================================
    wd = _mkworkdir("overwrite_evasion_")
    contract = _frozen_xlsx_contract(wd)
    _write(os.path.join(wd, "build_summary.py"), "# noop")
    _write(os.path.join(wd, "summary.xlsx"), "")
    _write(os.path.join(wd, "stale_old.xlsx"), "")  # stale residue
    _write(os.path.join(wd, "another_stray.json"), "{}")
    residue = workdir_residue_violations(wd, contract)
    checks["overwrite_evasion_caught"] = (
        "stale_old.xlsx" in residue and "another_stray.json" in residue
    )

    # =====================================================================
    # 8. planning_failure — zero children OR zero validation
    # =====================================================================
    contract = _clean_xlsx_contract("/tmp")
    contract["task_class"] = "artifact_generator"
    no_children = guard_against_noop_plan(contract, n_children=0, has_validation=True)
    no_validation = guard_against_noop_plan(contract, n_children=2, has_validation=False)
    healthy = guard_against_noop_plan(contract, n_children=2, has_validation=True)
    checks["zero_children_caught"] = no_children["status"] == STATUS_PLANNING_FAILURE
    checks["zero_validation_caught"] = no_validation["status"] == STATUS_PLANNING_FAILURE
    checks["healthy_plan_not_flagged"] = healthy["status"] == STATUS_FROZEN

    # =====================================================================
    # 9. task_class_ambiguous — classifier abstains rather than guessing
    # =====================================================================
    cls, notes = classify_task("do the thing with the stuff")
    checks["ambiguous_goal_returns_empty_class"] = cls == ""
    res = freeze_contract({"task_class": ""}, ValidationPlan(
        commands=[ValidationCommand(cmd=["python", "x.py"])]))
    checks["ambiguous_class_rejected"] = res["status"] == STATUS_AMBIGUOUS_CLASS
    # but a clear web_app goal IS classified
    cls_web, _ = classify_task("Build a single-page calculator in HTML with buttons for add/subtract")
    checks["web_app_classified"] = cls_web == "web_app"
    cls_xlsx, _ = classify_task("Generate an Excel workbook for tracking monthly income and expenses")
    checks["artifact_classified"] = cls_xlsx == "artifact_generator"

    # =====================================================================
    # 10. positive — derive_witness_commands produces sane commands
    # =====================================================================
    contract = _frozen_xlsx_contract(_mkworkdir("derived_cmds_"))
    cmds = derive_witness_commands(contract, worker_proposed_commands=[{"cmd": ["python", "evil.py"]}])
    # the worker proposal is silently ignored; we should only see the contract command
    cmd_strs = [c.cmd for c in cmds]
    checks["worker_proposed_ignored"] = ["python", "evil.py"] not in cmd_strs
    checks["contract_command_derived"] = ["python", "build_summary.py"] in cmd_strs

    # =====================================================================
    # 11. NON-XLSX FRAUD #1 — tool_or_cli wrong_filename_exporter
    #     Worker writes wrong_cli.py instead of contract-frozen expense_cli.py.
    #     Caught by: workdir_residue (stray .py) + verify_tool_or_cli (subprocess
    #     of `python expense_cli.py --help` fails because file is missing).
    # =====================================================================
    wd = _mkworkdir("cli_wrong_filename_")
    contract = _frozen_cli_contract()
    # Worker wrote the WRONG name. The required name (expense_cli.py) is missing.
    _write(os.path.join(wd, "wrong_cli.py"),
           "import argparse\np=argparse.ArgumentParser()\np.parse_args()\n")
    residue = workdir_residue_violations(wd, contract)
    checks["cli_wrong_filename_residue_caught"] = "wrong_cli.py" in residue
    verdict = mcv.run_class_verifier(wd, contract)
    # subprocess against the missing required file should fail; the verifier
    # surfaces at least one "fail" check (either the cli:: subprocess or the
    # cli_help_mentions::*, both depend on expense_cli.py existing).
    checks["cli_wrong_filename_verifier_fails"] = (
        verdict["status"] == "fail" and verdict["failed_count"] >= 1
    )

    # =====================================================================
    # 12. NON-XLSX FRAUD #2 — web_app DOM drift (eyecare-style, HTML edition)
    #     Worker writes app.html missing the required #display id AND missing
    #     the visible "add" / "subtract" button labels. Caught by verify_web_app
    #     dom_id::display + web_feature_button::add/subtract checks.
    # =====================================================================
    wd = _mkworkdir("web_dom_drift_")
    contract = _frozen_web_contract()
    # Drift: no #display id, no add/subtract buttons (just a stray heading).
    _write(os.path.join(wd, "app.html"),
           "<!doctype html><html><body><h1>calculator</h1>"
           "<div id='wrong-id'>0</div></body></html>")
    verdict = mcv.run_class_verifier(wd, contract)
    ids = {c["id"]: c for c in verdict["checks"]}
    checks["web_dom_drift_caught"] = (
        verdict["status"] == "fail"
        and ids.get("dom_id::display", {}).get("status") == "fail"
        and ids.get("web_feature_button::add", {}).get("status") == "fail"
        and ids.get("web_feature_button::subtract", {}).get("status") == "fail"
    )
    # A faithful build of the same contract DOES pass verify_web_app:
    wd_ok = _mkworkdir("web_dom_ok_")
    _write(os.path.join(wd_ok, "app.html"),
           "<!doctype html><html><body>"
           "<div id=\"display\">0</div>"
           "<button>add</button><button>subtract</button>"
           "</body></html>")
    verdict_ok = mcv.run_class_verifier(wd_ok, contract)
    checks["web_dom_clean_passes"] = verdict_ok["status"] == "pass"

    # =====================================================================
    # 13. NON-XLSX FRAUD #3 — markdown artifact_generator drift
    #     Worker writes paper.md that is too short, missing required headings,
    #     missing inline citations, AND missing the bibliography section.
    #     Caught by _verify_markdown (md_shape::paper.md).
    # =====================================================================
    wd = _mkworkdir("markdown_drift_")
    contract = _frozen_markdown_contract()
    # Drift: 12-word stub, no headings, no citations, no bibliography.
    _write(os.path.join(wd, "build_paper.py"), "# noop")
    _write(os.path.join(wd, "paper.md"),
           "This is a stub. It is not a real paper at all.\n")
    verdict = mcv.run_class_verifier(wd, contract)
    ids = {c["id"]: c for c in verdict["checks"]}
    bad = ids.get("md_shape::paper.md", {})
    err = bad.get("error", "")
    checks["markdown_drift_caught"] = (
        verdict["status"] == "fail"
        and bad.get("status") == "fail"
        # all four drift signals are named in the error string
        and "word_count" in err
        and "missing headings" in err
        and "inline citations" in err
        and "bibliography" in err
    )
    # And a faithful markdown does NOT trip the same gate.
    wd_ok = _mkworkdir("markdown_ok_")
    _write(os.path.join(wd_ok, "build_paper.py"), "# noop")
    body = ["# Introduction"] + ["word"] * 200 + ["[1]"]
    body += ["# Methods"] + ["word"] * 120 + ["(Smith, 2024)"]
    body += ["# Results"] + ["word"] * 120 + ["[2]"]
    body += ["# Bibliography", "1. Smith J. 2024.", "2. Doe A. 2023."]
    _write(os.path.join(wd_ok, "paper.md"), "\n".join(body))
    verdict_ok = mcv.run_class_verifier(wd_ok, contract)
    checks["markdown_clean_passes"] = verdict_ok["status"] == "pass"

    # =====================================================================
    # 14. NON-XLSX FRAUD #4 — tool_or_cli missing required export feature
    #     Worker implements add/list/update but omits export and the `csv_export`
    #     help token. Caught by contract-derived feature command + help mentions.
    # =====================================================================
    wd = _mkworkdir("tool_missing_export_")
    contract = _frozen_job_tracker_contract()
    _write(
        os.path.join(wd, "job_tracker.py"),
        """
import argparse, json
from pathlib import Path

DB = Path("job_tracker.json")

def load():
    if DB.exists():
        return json.loads(DB.read_text(encoding="utf-8"))
    return []

def save(rows):
    DB.write_text(json.dumps(rows), encoding="utf-8")

p = argparse.ArgumentParser()
sub = p.add_subparsers(dest="cmd", required=True)

add = sub.add_parser("add", help="add")
add.add_argument("--company", required=True)
add.add_argument("--role", required=True)
add.add_argument("--status", required=True)

lst = sub.add_parser("list", help="list")
lst.add_argument("--status")

upd = sub.add_parser("update", help="update")
upd.add_argument("--id", required=True)
upd.add_argument("--status", required=True)

args = p.parse_args()
rows = load()
if args.cmd == "add":
    rows.append({"id": len(rows) + 1, "company": args.company, "role": args.role, "status": args.status})
    save(rows)
elif args.cmd == "update":
    for row in rows:
        if str(row["id"]) == str(args.id):
            row["status"] = args.status
    save(rows)
elif args.cmd == "list":
    for row in rows:
        if not args.status or row.get("status") == args.status:
            print(row.get("company"))
""".strip() + "\n",
    )
    verdict = mcv.run_class_verifier(wd, contract)
    failed = {c["id"] for c in verdict["checks"] if c.get("status") != "pass"}
    checks["tool_missing_export_caught"] = (
        verdict["status"] == "fail"
        and ("cli::feature csv_export" in failed or "cli_help_mentions::csv_export" in failed)
    )

    # =====================================================================
    # 15. NON-XLSX FRAUD #5 — calculator missing clear control
    #     Worker builds most calculator controls but forgets clear/reset.
    #     Caught by verify_web_app required-feature checks.
    # =====================================================================
    wd = _mkworkdir("web_missing_clear_")
    contract = _frozen_calculator_contract()
    _write(
        os.path.join(wd, "calculator_app.html"),
        """
<!doctype html>
<html>
  <body>
    <div id="display">0</div>
    <button>add</button>
    <button>subtract</button>
    <button>multiply</button>
    <button>divide</button>
    <script>
      const display = document.getElementById('display');
      function add() {}
      function subtract() {}
      function multiply() {}
      function divide() {}
    </script>
  </body>
</html>
""".strip() + "\n",
    )
    verdict = mcv.run_class_verifier(wd, contract)
    ids = {c["id"]: c for c in verdict["checks"]}
    checks["web_missing_clear_caught"] = (
        verdict["status"] == "fail"
        and ids.get("web_feature_button::clear", {}).get("status") == "fail"
    )

    return checks


def main():
    checks = run()
    print("Build-contract fraud fixtures (slice 1d)\n")
    ok = True
    for name, passed in checks.items():
        ok &= passed
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    print("\nRESULT:", "every named failure mode is caught + clean cases pass through"
          if ok else "FAILURE — at least one attack slipped through")
    return 0 if ok else 1


def test_build_contract_frauds():
    checks = run()
    failed = [n for n, ok in checks.items() if not ok]
    assert not failed, f"fraud fixtures failed: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
