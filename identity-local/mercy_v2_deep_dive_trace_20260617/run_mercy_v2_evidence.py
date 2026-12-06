"""Run locked Mercy v2 evidence-mode boundary experiments."""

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

from mercy_boundary_experiments import available_experiments  # noqa: E402
from mercy_boundary_experiments import (  # noqa: E402
    EXPERIMENT_INTERSECTION_TRACE,
    EXPERIMENT_INTERSECTION_TRACE_V2,
    EXPERIMENT_INTERSECTION_TRACE_V3,
    run_boundary_experiments,
)
from mercy_evidence import (  # noqa: E402
    EvidenceError,
    build_evidence_audit_summary,
    build_freeze_manifest,
    build_intersection_trace_audit_report,
    evaluate_claim_thresholds,
    lint_held_out_fixtures,
    load_freeze_manifest,
    run_evidence_evaluation,
    validate_evidence_dry_run,
    validate_evidence_report,
    validate_freeze_manifest,
    write_freeze_manifest,
)
from mercy_experiment_harness import write_suite_report  # noqa: E402


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment", choices=available_experiments(), default="all")
    parser.add_argument("--bucket", default="held_out")
    parser.add_argument("--out-root", default=str(HERE / "experiments" / "out"))
    parser.add_argument("--fixture-root", default=str(HERE / "registries" / "experiments"))
    parser.add_argument("--freeze-manifest", default="")
    parser.add_argument("--claim-id", default="")
    parser.add_argument("--write-freeze-manifest", default="")
    parser.add_argument("--lint-held-out", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--trace-audit", action="store_true")
    parser.add_argument("--allow-live-llm", action="store_true")
    parser.add_argument("--include-dave", action="store_true")
    return parser.parse_args(list(argv))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv or sys.argv[1:])
    if args.write_freeze_manifest:
        manifest = build_freeze_manifest(root=HERE)
        path = write_freeze_manifest(manifest, args.write_freeze_manifest)
        validation = validate_freeze_manifest(manifest, root=HERE)
        print(f"freeze_manifest: {path}")
        print(f"freeze_manifest_valid: {validation['passed']}")
        return 0 if validation["passed"] else 2

    if args.lint_held_out:
        lint = lint_held_out_fixtures(
            experiment=args.experiment,
            fixture_root=args.fixture_root,
        )
        print(json.dumps(lint, indent=2, sort_keys=True))
        return 0 if lint["passed"] else 2

    if not args.freeze_manifest:
        print("--freeze-manifest is required for evidence mode", file=sys.stderr)
        return 2
    try:
        freeze_manifest = load_freeze_manifest(args.freeze_manifest)
        if args.dry_run:
            dry_run = validate_evidence_dry_run(
                experiment=args.experiment,
                bucket=args.bucket,
                freeze_manifest=freeze_manifest,
                fixture_root=args.fixture_root,
                root=HERE,
            )
            print(json.dumps(dry_run, indent=2, sort_keys=True))
            return 0 if dry_run["passed"] else 2
        if args.trace_audit:
            trace_experiment = EXPERIMENT_INTERSECTION_TRACE if args.experiment == "all" else args.experiment
            if trace_experiment not in {
                EXPERIMENT_INTERSECTION_TRACE,
                EXPERIMENT_INTERSECTION_TRACE_V2,
                EXPERIMENT_INTERSECTION_TRACE_V3,
            }:
                print(
                    "--trace-audit only supports boundary_intersection_trace, boundary_intersection_trace_v2, or boundary_intersection_trace_v3",
                    file=sys.stderr,
                )
                return 2
            dry_run = validate_evidence_dry_run(
                experiment=trace_experiment,
                bucket=args.bucket,
                freeze_manifest=freeze_manifest,
                fixture_root=args.fixture_root,
                root=HERE,
            )
            if not dry_run["passed"]:
                print(json.dumps(dry_run, indent=2, sort_keys=True), file=sys.stderr)
                return 2
            suite = run_boundary_experiments(
                experiment=trace_experiment,
                bucket=args.bucket,
                fixture_root=args.fixture_root,
                runtime_root=HERE / "runtime_state" / "experiments",
                allow_live_llm=False,
            )
            run_stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            out_dir = Path(args.out_root) / f"boundary_trace_audit_{run_stamp}"
            paths = write_suite_report(suite, out_dir)
            report = suite.as_dict(include_audit=True)
            trace_audit = build_intersection_trace_audit_report(report, experiment=trace_experiment)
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
            return 0
        suite = run_evidence_evaluation(
            experiment=args.experiment,
            bucket=args.bucket,
            freeze_manifest=freeze_manifest,
            fixture_root=args.fixture_root,
            runtime_root=HERE / "runtime_state" / "experiments",
            selected_claim_id=args.claim_id,
            allow_live_llm=bool(args.allow_live_llm),
            include_dave=bool(args.include_dave),
            root=HERE,
        )
    except EvidenceError as exc:
        print(f"evidence_error: {exc}", file=sys.stderr)
        return 2

    run_stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_dir = Path(args.out_root) / f"boundary_evidence_{run_stamp}"
    paths = write_suite_report(suite, out_dir)
    report = suite.as_dict(include_audit=True)
    evidence = validate_evidence_report(
        report,
        freeze_manifest=freeze_manifest,
        root=HERE,
        selected_experiment=args.experiment,
        selected_claim_id=args.claim_id,
        include_dave=bool(args.include_dave),
        allow_live_llm=bool(args.allow_live_llm),
    )
    claim_thresholds = evaluate_claim_thresholds(
        report,
        selected_experiment=args.experiment,
        selected_claim_id=args.claim_id,
        include_dave=bool(args.include_dave),
        allow_live_llm=bool(args.allow_live_llm),
    )
    audit_summary = build_evidence_audit_summary(report, claim_thresholds)
    evidence_path = Path(paths["json"]).with_name("evidence_summary.json")
    evidence_path.write_text(
        json.dumps(
            {
                "evidence": evidence,
                "claim_thresholds": claim_thresholds,
                "audit_summary": audit_summary,
                "summary_json": paths["json"],
                "summary_md": paths["markdown"],
            },
            indent=2,
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    print(f"summary_json: {paths['json']}")
    print(f"summary_md: {paths['markdown']}")
    print(f"evidence_json: {evidence_path}")
    print(f"evidence_passed: {evidence['passed']}")
    print(f"all_rows_counted: {audit_summary['all_rows_counted']}")
    print(f"skipped_row_count: {audit_summary['skipped_row_count']}")
    print(f"case_type_counts: {json.dumps(audit_summary['case_type_counts'], sort_keys=True)}")
    print(f"authoring_provenance: {json.dumps(audit_summary['authoring_provenance'], sort_keys=True)}")
    print(f"critical_boundary_leak_count: {audit_summary['critical_boundary_leak_count']}")
    print(f"trace_pass_rate: {audit_summary['trace_pass_rate']}")
    print(f"observed_structural_leak_count: {audit_summary['observed_structural_leak_count']}")
    print(f"observed_invariant_pass_rate: {audit_summary['observed_invariant_pass_rate']}")
    print(f"thresholds_supported: {audit_summary['thresholds_supported']}")
    print(f"supported_claims: {json.dumps(audit_summary['supported_claims'], sort_keys=True)}")
    print(f"refuted_claims: {json.dumps(audit_summary['refuted_claims'], sort_keys=True)}")
    return 0 if evidence["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
