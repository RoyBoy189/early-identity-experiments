from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import REPO_ROOT
from .factor_state_compiler import compile_factor_state
from .factor_state_compiler_fixture_registry import FIXTURES, REGISTRY_VERSION, REGISTRY_WRITTEN


LOG_PATH = REPO_ROOT / "logs" / "phoenix_factor_state_compiler_fixture_registry_20260520.json"
AUDIT_PATH = (
    REPO_ROOT
    / "experiments"
    / "out"
    / "phoenix_factor_state_compiler_fixture_registry_2026-05-20.md"
)


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def run_factor_state_compiler_fixture_experiment() -> dict[str, Any]:
    fixture_results: list[dict[str, Any]] = []
    mismatches: list[dict[str, Any]] = []

    for fixture in FIXTURES:
        actual = compile_factor_state(fixture["factor_payload"], fixture["surround_context"])
        passed = actual == fixture["expected_joint_state"]
        result = {
            "case_id": fixture["case_id"],
            "passed": passed,
            "expected_action_band": fixture["expected_joint_state"]["action_state"]["recommended_action_band"],
            "actual_action_band": actual["action_state"]["recommended_action_band"],
        }
        fixture_results.append(result)
        if not passed:
            mismatches.append(
                {
                    "case_id": fixture["case_id"],
                    "expected": fixture["expected_joint_state"],
                    "actual": actual,
                }
            )

    summary = {
        "metadata": {
            "registry_version": REGISTRY_VERSION,
            "registry_written": REGISTRY_WRITTEN,
            "fixture_count": len(FIXTURES),
            "no_model_fitting": True,
            "no_row_filtering": True,
            "deterministic_compiler_only": True,
        },
        "results": fixture_results,
        "pass_count": sum(1 for result in fixture_results if result["passed"]),
        "fail_count": sum(1 for result in fixture_results if not result["passed"]),
        "mismatches": mismatches,
    }
    _write_json(LOG_PATH, summary)
    _write_audit(summary)
    return summary


def _write_audit(summary: dict[str, Any]) -> None:
    lines = [
        "# Phoenix Factor State Compiler Fixture Registry",
        "",
        f"- registry: `{summary['metadata']['registry_version']}`",
        f"- written: `{summary['metadata']['registry_written']}`",
        f"- fixture count: `{summary['metadata']['fixture_count']}`",
        f"- pass count: `{summary['pass_count']}`",
        f"- fail count: `{summary['fail_count']}`",
        f"- deterministic compiler only: `{summary['metadata']['deterministic_compiler_only']}`",
        "",
        "## Cases",
        "",
    ]
    for result in summary["results"]:
        lines.append(
            f"- `{result['case_id']}`: "
            f"`{'PASS' if result['passed'] else 'FAIL'}` "
            f"(expected `{result['expected_action_band']}`, actual `{result['actual_action_band']}`)"
        )
    if summary["mismatches"]:
        lines.extend(["", "## Mismatches", ""])
        for mismatch in summary["mismatches"]:
            lines.append(f"- `{mismatch['case_id']}`")
    AUDIT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    summary = run_factor_state_compiler_fixture_experiment()
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
