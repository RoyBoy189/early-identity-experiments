from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Sequence

from claire_jr_translation_bakeoff_lib import assert_dev_shadow_green, baseline_id, load_bakeoff_payload
from claire_jr_translation_corpus import (
    HELD_OUT_TARGET_BY_FAMILY,
    HELD_OUT_TARGET_ROW_COUNT,
    family_counts,
    load_held_out_fixtures,
)


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--held-out-jsonl", required=True, help="Signed held-out JSONL path")
    parser.add_argument("--baseline-json", required=True, help="Existing Claire baseline or merged comparison JSON path")
    return parser.parse_args(list(argv))


def _preflight_report(held_out_jsonl: Path, baseline_json: Path) -> Dict[str, Any]:
    violations: list[str] = []
    baseline_payload = load_bakeoff_payload(baseline_json)
    if str(baseline_payload.get("baseline_id", "") or "") != baseline_id():
        violations.append(
            f"baseline_id_mismatch: expected {baseline_id()!r}, got {baseline_payload.get('baseline_id')!r}"
        )
    else:
        try:
            assert_dev_shadow_green(baseline_payload)
        except RuntimeError as exc:
            violations.append(str(exc))

    fixtures = []
    if not violations:
        fixtures = load_held_out_fixtures(held_out_jsonl)
    else:
        try:
            fixtures = load_held_out_fixtures(held_out_jsonl)
        except Exception as exc:
            violations.append(str(exc))

    counts = family_counts(fixtures) if fixtures else {}
    if fixtures and len(fixtures) != HELD_OUT_TARGET_ROW_COUNT:
        violations.append(f"held_out_row_count_mismatch:{len(fixtures)}")
    if fixtures and counts != dict(sorted(HELD_OUT_TARGET_BY_FAMILY.items())):
        violations.append(
            "held_out_family_count_mismatch:"
            + json.dumps({"observed": counts, "expected": dict(sorted(HELD_OUT_TARGET_BY_FAMILY.items()))}, sort_keys=True)
        )

    authors = sorted({str((fixture.authorship or {}).get("author", "") or "") for fixture in fixtures if fixture.authorship})
    authoring_lanes = sorted(
        {str((fixture.authorship or {}).get("authoring_lane", "") or "") for fixture in fixtures if fixture.authorship}
    )
    signoffs = sorted(
        {str((fixture.authorship or {}).get("signed_off_by", "") or "") for fixture in fixtures if fixture.authorship}
    )
    return {
        "passed": not violations,
        "baseline_id": str(baseline_payload.get("baseline_id", "") or ""),
        "expected_baseline_id": baseline_id(),
        "held_out_jsonl": str(held_out_jsonl),
        "baseline_json": str(baseline_json),
        "row_count": len(fixtures),
        "expected_row_count": HELD_OUT_TARGET_ROW_COUNT,
        "family_counts": counts,
        "expected_family_counts": dict(sorted(HELD_OUT_TARGET_BY_FAMILY.items())),
        "authors": authors,
        "authoring_lanes": authoring_lanes,
        "signed_off_by": signoffs,
        "violations": violations,
    }


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv or sys.argv[1:])
    report = _preflight_report(Path(args.held_out_jsonl).resolve(), Path(args.baseline_json).resolve())
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
