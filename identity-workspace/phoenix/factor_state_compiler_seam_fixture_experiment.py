from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import REPO_ROOT
from .factor_state_compiler import compile_factor_state
from .factor_state_compiler_seam_fixture_registry_v2 import (
    FIXTURES,
    REGISTRY_VERSION,
    REGISTRY_WRITTEN,
)


LOG_PATH = REPO_ROOT / "logs" / "phoenix_factor_state_compiler_seam_fixture_registry_v2_20260520.json"
AUDIT_PATH = (
    REPO_ROOT
    / "experiments"
    / "out"
    / "phoenix_factor_state_compiler_seam_fixture_registry_v2_2026-05-20.md"
)


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def run_factor_state_compiler_seam_fixture_experiment() -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    seam_reproduced_count = 0
    for fixture in FIXTURES:
        actual = compile_factor_state(fixture["factor_payload"], fixture["surround_context"])
        actual_action = actual["action_state"]["recommended_action_band"]
        seam_reproduced = (
            actual_action == fixture["expected_current_compiler_action_band"]
            and actual_action != fixture["expected_live_action_band"]
        )
        seam_reproduced_count += int(seam_reproduced)
        results.append(
            {
                "case_id": fixture["case_id"],
                "seam_family": fixture["seam_family"],
                "expected_live_action_band": fixture["expected_live_action_band"],
                "expected_current_compiler_action_band": fixture["expected_current_compiler_action_band"],
                "actual_compiler_action_band": actual_action,
                "seam_reproduced": seam_reproduced,
                "open_obligation_set": actual["obligation_state"]["open_obligation_set"],
            }
        )

    summary = {
        "metadata": {
            "registry_version": REGISTRY_VERSION,
            "registry_written": REGISTRY_WRITTEN,
            "fixture_count": len(FIXTURES),
            "deterministic_compiler_only": True,
            "registry_role": "freeze_current_policy_seams_without pretending compiler passes them",
        },
        "results": results,
        "seam_reproduced_count": seam_reproduced_count,
        "all_seams_reproduced": seam_reproduced_count == len(FIXTURES),
    }
    _write_json(LOG_PATH, summary)
    _write_audit(summary)
    return summary


def _write_audit(summary: dict[str, Any]) -> None:
    lines = [
        "# Phoenix Factor State Compiler Seam Fixture Registry v2",
        "",
        f"- registry: `{summary['metadata']['registry_version']}`",
        f"- written: `{summary['metadata']['registry_written']}`",
        f"- fixture count: `{summary['metadata']['fixture_count']}`",
        f"- seam reproduced count: `{summary['seam_reproduced_count']}`",
        f"- all seams reproduced: `{summary['all_seams_reproduced']}`",
        "",
        "## Cases",
        "",
    ]
    for result in summary["results"]:
        lines.append(
            f"- `{result['case_id']}`: live `{result['expected_live_action_band']}`, "
            f"current compiler `{result['actual_compiler_action_band']}`, "
            f"reproduced=`{result['seam_reproduced']}`"
        )
    AUDIT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    summary = run_factor_state_compiler_seam_fixture_experiment()
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
