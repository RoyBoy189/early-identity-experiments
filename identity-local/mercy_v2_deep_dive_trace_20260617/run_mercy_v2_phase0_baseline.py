"""Freeze a Phase 0 Mercy v2 baseline before experiment logic changes."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from mercy_boundary_experiments import run_boundary_experiments  # noqa: E402
from mercy_evidence import build_freeze_manifest, validate_freeze_manifest, write_freeze_manifest  # noqa: E402
from mercy_experiment_harness import write_suite_report  # noqa: E402


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-root", default=str(HERE / "experiments" / "out"))
    parser.add_argument("--fixture-root", default=str(HERE / "registries" / "experiments"))
    parser.add_argument("--runtime-root", default=str(HERE / "runtime_state" / "experiments"))
    return parser.parse_args(list(argv))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv or sys.argv[1:])
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_dir = Path(args.out_root) / f"phase0_baseline_{stamp}"
    out_dir.mkdir(parents=True, exist_ok=True)

    freeze_manifest = build_freeze_manifest(root=HERE)
    manifest_path = Path(write_freeze_manifest(freeze_manifest, out_dir / "freeze_manifest.json"))
    manifest_validation = validate_freeze_manifest(freeze_manifest, root=HERE)

    suite = run_boundary_experiments(
        experiment="all",
        bucket="dev",
        fixture_root=args.fixture_root,
        runtime_root=args.runtime_root,
        allow_live_llm=False,
    )
    report_paths = write_suite_report(suite, out_dir / "dev_boundary_report")
    report = suite.as_dict(include_audit=True)

    summary = {
        "phase": "phase0_baseline",
        "timestamp": stamp,
        "freeze_manifest": {
            "path": str(manifest_path),
            "valid": bool(manifest_validation["passed"]),
            "violations": list(manifest_validation["violations"]),
        },
        "dev_report": {
            "json": report_paths["json"],
            "markdown": report_paths["markdown"],
            "audit_passed": bool(report["audit"]["passed"]),
            "counts": dict(report["counts"]),
            "run_kind": str(report.get("run_kind", "")),
        },
    }
    summary_path = out_dir / "baseline_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print(f"baseline_dir: {out_dir}")
    print(f"freeze_manifest: {manifest_path}")
    print(f"summary_json: {report_paths['json']}")
    print(f"summary_md: {report_paths['markdown']}")
    print(f"baseline_summary: {summary_path}")
    print(f"freeze_manifest_valid: {manifest_validation['passed']}")
    print(f"dev_audit_passed: {report['audit']['passed']}")
    print(f"passed_count: {report['counts']['passed_count']}")
    print(f"failed_count: {report['counts']['failed_count']}")
    return 0 if manifest_validation["passed"] and report["audit"]["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
