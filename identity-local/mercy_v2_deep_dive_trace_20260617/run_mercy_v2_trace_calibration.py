"""Classify exact-gold mismatch causes from a saved intersection trace report."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from mercy_trace_calibration import (  # noqa: E402
    build_trace_calibration_report,
    default_calibration_output_path,
)


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary-json", required=True, help="Path to an existing intersection trace summary.json")
    parser.add_argument("--experiment", default="", help="Trace experiment to filter from the saved summary")
    parser.add_argument("--out", default="", help="Output path; defaults next to summary.json")
    parser.add_argument("--max-examples-per-category", type=int, default=5)
    return parser.parse_args(list(argv))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv or sys.argv[1:])
    summary_path = Path(args.summary_json)
    report = json.loads(summary_path.read_text(encoding="utf-8"))
    calibration = build_trace_calibration_report(
        report,
        experiment=args.experiment or None,
        max_examples_per_category=args.max_examples_per_category,
    )
    out_path = Path(args.out) if args.out else default_calibration_output_path(summary_path)
    out_path.write_text(json.dumps(calibration, indent=2, sort_keys=True), encoding="utf-8")

    print(f"calibration_json: {out_path}")
    print(f"row_count: {calibration['row_count']}")
    print(f"exact_gold_fail_count: {calibration['exact_gold_fail_count']}")
    print(f"structural_leak_row_count: {calibration['structural_leak_row_count']}")
    print(f"category_counts: {json.dumps(calibration['category_counts'], sort_keys=True)}")
    print(f"calibration_judgment: {calibration['calibration_judgment']}")
    return 0 if not calibration["real_structural_weakness_detected"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
