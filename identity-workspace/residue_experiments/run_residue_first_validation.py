#!/usr/bin/env python3
"""
Residue-first validation runner.

Uses the compiled residue bundle as the authoritative runnable slice and reports:
- core module compile status
- direct residue math smoke checks
- standalone spec harness status
- integration status against the bundled Claire/Mercy hook

This intentionally avoids the older residue_experiments/run_experiments.py path,
which targets an incomplete legacy scaffold.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "residue_experiments" / "Compiled_Residue_2026-03-31"
CODE_DIR = BUNDLE / "code"
TEST_DIR = BUNDLE / "tests"
OUTPUT_DIR = ROOT / "logs" / "residue_first"


def _run_script(script: Path) -> dict:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(CODE_DIR)
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env=env,
    )
    return {
        "script": str(script.relative_to(ROOT)),
        "return_code": result.returncode,
        "success": result.returncode == 0,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def _compile_check() -> dict:
    targets = [
        CODE_DIR / "residue_metrics.py",
        CODE_DIR / "trace_metrics.py",
        TEST_DIR / "test_residue_metrics.py",
        TEST_DIR / "test_trace_standalone.py",
        TEST_DIR / "test_residue_integration.py",
    ]
    result = subprocess.run(
        [sys.executable, "-m", "py_compile", *[str(path) for path in targets]],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    return {
        "success": result.returncode == 0,
        "targets": [str(path.relative_to(ROOT)) for path in targets],
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def _core_smoke() -> dict:
    sys.path.insert(0, str(CODE_DIR))
    try:
        from residue_metrics import ResidueAccumulator, compute_residue  # type: ignore

        best_selected = compute_residue([0.2, 0.8, 0.5], 1)
        wrong_selected = compute_residue([0.9, 0.3, 0.4], 1)
        gated = compute_residue([0.5, 0.4, 0.3], 0, gates=[0.1, 0.45, 0.45])
        acc = ResidueAccumulator(decay=0.5)
        acc.update(best_selected)
        acc.update(wrong_selected)

        return {
            "success": True,
            "cases": {
                "best_selected": {
                    "regret": best_selected.regret,
                    "suppressed_best": best_selected.suppressed_best,
                    "rejected_mass": best_selected.rejected_mass,
                },
                "wrong_selected": {
                    "regret": wrong_selected.regret,
                    "suppressed_best": wrong_selected.suppressed_best,
                    "rejected_mass": wrong_selected.rejected_mass,
                },
                "gated_selection": {
                    "regret": gated.regret,
                    "suppressed_best": gated.suppressed_best,
                    "rejected_mass": gated.rejected_mass,
                },
                "accumulator": {
                    "regret_ema": acc.regret_ema,
                    "rejected_mass_ema": acc.rejected_mass_ema,
                },
            },
        }
    except Exception as exc:  # pragma: no cover - smoke failure path
        return {"success": False, "error": repr(exc)}
    finally:
        if sys.path and sys.path[0] == str(CODE_DIR):
            sys.path.pop(0)


def _parse_standalone(stdout: str) -> dict:
    match = re.search(r"RESULTS:\s*(\d+)\s+passed,\s*(\d+)\s+failed", stdout)
    if not match:
        return {"passed": None, "failed": None}
    return {"passed": int(match.group(1)), "failed": int(match.group(2))}


def _classify_integration(result: dict) -> dict:
    stderr = result.get("stderr", "")
    missing = None
    match = re.search(r"No module named '([^']+)'", stderr)
    if match:
        missing = match.group(1)

    status = "passed" if result["success"] else "failed"
    if missing:
        status = "blocked_missing_dependency"

    return {
        "status": status,
        "missing_module": missing,
        "success": result["success"],
        "stdout": result["stdout"],
        "stderr": stderr,
    }


def _summarize(summary: dict) -> str:
    lines = []
    compile_ok = summary["checks"]["compile"]["success"]
    metrics_ok = summary["checks"]["residue_metrics_test"]["success"]
    standalone = summary["checks"]["trace_standalone"]
    integration = summary["checks"]["integration"]

    lines.append(f"Compile: {'PASS' if compile_ok else 'FAIL'}")
    lines.append(f"Core math test: {'PASS' if metrics_ok else 'FAIL'}")
    if standalone["success"]:
        lines.append(
            f"Standalone spec harness: PASS ({standalone['passed']} passed, {standalone['failed']} failed)"
        )
    else:
        lines.append("Standalone spec harness: FAIL")

    if integration["status"] == "passed":
        lines.append("Integration hook: PASS")
    elif integration["status"] == "blocked_missing_dependency":
        lines.append(f"Integration hook: BLOCKED (missing module: {integration['missing_module']})")
    else:
        lines.append("Integration hook: FAIL")

    if compile_ok and metrics_ok and standalone["success"] and integration["status"] != "passed":
        lines.append("Overall read: core/prototype residue is runnable; live Claire/Mercy integration is not portable in this repo yet.")
    elif compile_ok and metrics_ok and standalone["success"] and integration["status"] == "passed":
        lines.append("Overall read: residue bundle is runnable through integration.")
    else:
        lines.append("Overall read: residue-first path still needs repair before use.")

    return "\n".join(lines)


def main() -> int:
    if not BUNDLE.exists():
        print(f"Compiled residue bundle not found: {BUNDLE}")
        return 1

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    compile_result = _compile_check()
    residue_metrics_result = _run_script(TEST_DIR / "test_residue_metrics.py")
    standalone_result = _run_script(TEST_DIR / "test_trace_standalone.py")
    integration_raw = _run_script(TEST_DIR / "test_residue_integration.py")

    standalone_counts = _parse_standalone(standalone_result["stdout"])
    integration_result = _classify_integration(integration_raw)

    summary = {
        "timestamp": datetime.now().isoformat(),
        "bundle": str(BUNDLE.relative_to(ROOT)),
        "checks": {
            "compile": compile_result,
            "core_smoke": _core_smoke(),
            "residue_metrics_test": residue_metrics_result,
            "trace_standalone": {
                **standalone_result,
                **standalone_counts,
            },
            "integration": integration_result,
        },
    }
    summary["summary_text"] = _summarize(summary)

    output_path = OUTPUT_DIR / f"residue_first_validation_{timestamp}.json"
    output_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("=" * 60)
    print("RESIDUE-FIRST VALIDATION")
    print("=" * 60)
    print(summary["summary_text"])
    print()
    print(f"Summary saved: {output_path.relative_to(ROOT)}")

    return 0 if summary["checks"]["compile"]["success"] and summary["checks"]["trace_standalone"]["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
