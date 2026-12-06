"""Run descriptive Mercy v2 intersection trace audits.

This is not evidence thresholding. It is a research/debugging surface for
observed intersection behavior and gold/observed disagreement patterns.
"""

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

from mercy_boundary_experiments import (  # noqa: E402
    EXPERIMENT_INTERSECTION_TRACE,
    EXPERIMENT_INTERSECTION_TRACE_V2,
    EXPERIMENT_INTERSECTION_TRACE_V3,
    run_boundary_experiments,
)
from mercy_evidence import build_intersection_trace_audit_report  # noqa: E402
from mercy_experiment_harness import write_suite_report  # noqa: E402


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--experiment",
        choices=[EXPERIMENT_INTERSECTION_TRACE, EXPERIMENT_INTERSECTION_TRACE_V2, EXPERIMENT_INTERSECTION_TRACE_V3],
        default=EXPERIMENT_INTERSECTION_TRACE,
    )
    parser.add_argument("--bucket", default="dev")
    parser.add_argument("--fixture-root", default=str(HERE / "registries" / "experiments"))
    parser.add_argument("--out-root", default=str(HERE / "experiments" / "out"))
    return parser.parse_args(list(argv))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv or sys.argv[1:])
    suite = run_boundary_experiments(
        experiment=args.experiment,
        bucket=args.bucket,
        fixture_root=args.fixture_root,
        runtime_root=HERE / "runtime_state" / "experiments",
        allow_live_llm=False,
    )
    run_stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_dir = Path(args.out_root) / f"boundary_trace_audit_{run_stamp}"
    paths = write_suite_report(suite, out_dir)
    report = suite.as_dict(include_audit=True)
    trace_audit = build_intersection_trace_audit_report(report, experiment=args.experiment)
    audit_path = Path(paths["json"]).with_name("intersection_trace_audit.json")
    audit_path.write_text(json.dumps(trace_audit, indent=2, sort_keys=True), encoding="utf-8")
    print(f"summary_json: {paths['json']}")
    print(f"summary_md: {paths['markdown']}")
    print(f"trace_audit_json: {audit_path}")
    print("thresholds_evaluated: False")
    print(f"row_count: {trace_audit['row_count']}")
    print(f"exact_gold_pass_count: {trace_audit['exact_gold_pass_count']}")
    print(f"structural_leak_counts: {json.dumps(trace_audit['structural_leak_counts'], sort_keys=True)}")
    print(f"top_disagreement_causes: {json.dumps(trace_audit['top_disagreement_causes'][:5], sort_keys=True)}")
    return 0 if report["audit"]["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
