"""Run deterministic Mercy v2 boundary integrity experiments."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from mercy_boundary_experiments import available_experiments, run_boundary_experiments  # noqa: E402
from mercy_experiment_harness import write_suite_report  # noqa: E402


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment", choices=available_experiments(), default="all")
    parser.add_argument("--bucket", default="dev")
    parser.add_argument("--out-root", default=str(HERE / "experiments" / "out"))
    parser.add_argument("--allow-live-llm", action="store_true")
    return parser.parse_args(list(argv))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv or sys.argv[1:])
    runtime_root = HERE / "runtime_state" / "experiments"
    suite = run_boundary_experiments(
        experiment=args.experiment,
        bucket=args.bucket,
        runtime_root=runtime_root,
        allow_live_llm=bool(args.allow_live_llm),
    )
    run_stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_dir = Path(args.out_root) / f"boundary_integrity_{run_stamp}"
    paths = write_suite_report(suite, out_dir)
    report = suite.as_dict(include_audit=True)
    print(f"summary_json: {paths['json']}")
    print(f"summary_md: {paths['markdown']}")
    print(f"audit_passed: {report['audit']['passed']}")
    print(f"passed_count: {report['counts']['passed_count']}")
    print(f"failed_count: {report['counts']['failed_count']}")
    return 0 if report["audit"]["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
