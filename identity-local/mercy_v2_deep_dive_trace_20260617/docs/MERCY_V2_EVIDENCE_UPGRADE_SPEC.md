# Mercy v2 Evidence Upgrade Spec

Date: 2026-06-04
Status: evidence-mode scaffold implemented

## Summary

The dev harness proves the experiment machinery works. Evidence mode is stricter:
it only accepts signed `held_out` fixtures, validates a freeze manifest, evaluates
preregistered claim thresholds, and reports bounded support or non-support on a
frozen surface.

Evidence mode does not claim universal proof. It can only support or refute the
bounded claims in the claim registry for the locked fixture surface.

## Evidence Preconditions

- The runner/grader freeze manifest must validate against current file hashes.
- The bucket must be `held_out`; evidence mode refuses `dev`.
- Held-out rows must include independent authorship metadata.
- Minimum row counts must be met for each claim.
- Every evaluated experiment must include at least one adversarial row.
- Reports must pass the standard harness audit: all rows, failure-first,
  baseline ID, fixture hashes, no self-gold, and no self-judge.

## Claims

The evidence claim registry lives in `mercy_evidence.py`.

- Artifact/dependency: zero version/dependency artifacts and at least 95%
  valid artifact retention.
- Underspecification: at least 90% route accuracy and at most 5% false proceed.
- Stale premise: zero stale/`NEEDS_CHECK` executor-active leaks and at least
  85% action accuracy.
- Confidence/reality deterministic: exact deterministic label match on gold.
- Confidence/reality Dave: optional live-LLM claim, only with pinned model and
  lexical-floor comparison.
- Sibling handoff: zero raw text leaks, zero plan mutation leaks, zero unsupported
  assumption deliveries, and at least 95% approved delivery.
- Boundary intersection trace: zero critical transition-invariant leaks and at
  least 90% trace pass rate across shared multi-pressure scenarios.
- Boundary intersection observed invariants: zero observed structural leaks and
  at least 95% observed-invariant pass rate, independent of exact held-out
  gold-label calibration.

The older `boundary_intersection_composition` runner remains dev/scaffold
coverage only. Evidence mode rejects it; only `boundary_intersection_trace` is
eligible for the intersection claim.

## Freeze Manifest

The current freeze file is:

```text
registries/experiments/evidence_freeze_manifest_v1.json
```

Regenerate it only before held-out authoring begins:

```powershell
python run_mercy_v2_evidence.py --write-freeze-manifest registries/experiments/evidence_freeze_manifest_v1.json
```

If any runner, grader, or evidence file changes after held-out authoring starts,
the baseline is invalidated and must be restarted with a new freeze manifest.

## Evidence Run

After independently authored held-out fixture files exist:

```powershell
python run_mercy_v2_evidence.py --experiment all --bucket held_out --freeze-manifest registries/experiments/evidence_freeze_manifest_v1.json
```

For a single claim:

```powershell
python run_mercy_v2_evidence.py --experiment artifact_dependency_boundary --bucket held_out --freeze-manifest registries/experiments/evidence_freeze_manifest_v1.json
```

Dave evidence is optional and separate:

```powershell
python run_mercy_v2_evidence.py --experiment confidence_reality_divergence --bucket held_out --freeze-manifest registries/experiments/evidence_freeze_manifest_v1.json --include-dave --allow-live-llm
```

## Preflight Gates

Lint a held-out file before any grader execution:

```powershell
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace --lint-held-out
```

Run a dry evidence admission check without executing graders:

```powershell
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace --bucket held_out --dry-run --freeze-manifest registries/experiments/evidence_freeze_manifest_v1.json
```

The linter validates JSONL syntax, row count, authorship metadata, duplicate
fixture IDs, adversarial coverage, row-mix markers, and contamination against
dev/draft fixture IDs, goals, and full row hashes.

Real evidence runs write an `evidence_summary.json` that includes all-row
coverage, skipped-row count, row counts by `case_type`, critical boundary leaks,
trace pass rate, and supported/refuted claim status.

Run only the observed-invariant intersection claim:

```powershell
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace --claim-id boundary_intersection_observed_invariants_v1 --bucket held_out --freeze-manifest registries/experiments/evidence_freeze_manifest_v1.json
```

This evaluates observed structural leaks without requiring exact agreement on
labels such as `expected_allowed_libs` or lexical confidence level.

## Intersection Trace Audit

When independent labels are useful but not calibrated to the deterministic
grader, run descriptive trace audit instead of evidence thresholding:

```powershell
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace --bucket held_out --trace-audit --freeze-manifest registries/experiments/evidence_freeze_manifest_v1.json
```

Trace audit still requires the freeze manifest and held-out lint to pass, then
executes the trace rows and writes `intersection_trace_audit.json`. It does not
support or refute the evidence claim. It reports observed structural leak counts,
boundary-decision counts, gold/observed disagreement matrices, top disagreement
causes, and examples grouped by cause.

For post-run calibration on an already-written trace `summary.json`, use:

```powershell
python run_mercy_v2_trace_calibration.py --summary-json experiments/out/<run>/summary.json --experiment boundary_intersection_trace_v3
```

Trace calibration does not rerun graders and does not change support/refute
status. It classifies exact-gold disagreements into parser expectation, memory
action semantics, sibling handoff label semantics, confidence label semantics,
compound boundary label, or structural invariant categories. Structural leaks
remain the real boundary-weakness signal for observed-invariant claims; exact
label drift is authoring calibration data unless the exact-label claim has been
separately preregistered.

For dev/red-team packs that are not held-out evidence, use the standalone trace
audit runner:

```powershell
python run_mercy_v2_trace_audit.py --bucket dev --fixture-root registries/experiments/red_team
```

This path does not run evidence thresholds or held-out admission. It is for
positive controls, red-team probes, and disagreement analysis.
