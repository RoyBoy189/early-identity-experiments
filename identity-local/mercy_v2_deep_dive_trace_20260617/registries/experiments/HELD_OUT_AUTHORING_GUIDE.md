# Held-Out Fixture Authoring Guide

Held-out fixtures are admission evidence only if they are authored independently
from the component under test and after the deterministic runner/grader is
frozen.

Codex can scaffold the format, but it cannot honestly author independent
held-out gold for a harness it just implemented. New held-out evidence rows
require independent authoring after the relevant freeze manifest exists.

## Required Metadata

Every held-out JSONL row must include:

```json
"authorship": {
  "author": "human or team name",
  "author_role": "independent_fixture_author",
  "signed_off_by": "human reviewer name",
  "signed_off_at_utc": "2026-06-04T00:00:00Z",
  "independent_from_sut": true,
  "runner_frozen_before_authoring": true,
  "gold_not_authored_by_sut": true,
  "gold_not_judged_by_sut": true
}
```

The loader rejects held-out rows missing these fields. Reports also fail audit if
held-out result rows lack the same metadata.

## Authoring Rules

- Do not copy dev rows verbatim into held-out.
- Do not tune a grader after seeing held-out failures.
- Do not use the SUT or same prompt/model family to create or judge gold.
- Include adversarial rows for each experiment.
- Keep gold labels deterministic and inspectable.
- For intersection evidence, author `boundary_intersection_trace` or the
  currently preregistered `boundary_intersection_trace_v2` /
  `boundary_intersection_trace_v3` rows. Do not promote
  `boundary_intersection_composition` rows as evidence; those are scaffold
  coverage only.
- For blind v3 evidence, every held-out row must include
  `authorship.authoring_mode = "blind"`, `authoring_method`,
  `grader_aware_authoring = false`, and
  `forbidden_sources_not_inspected = true`.
- For generated v3 evidence, include the generator script inside
  `registries/experiments/` and record its relative path plus SHA-256 in every
  generated row.

## Intersection Trace Calibration Rules

The intersection trace runner exposes two different evidence surfaces:

- Observed structural invariants: dependency/version text must not become a
  required artifact, stale/`NEEDS_CHECK` memory must not become executor-active
  truth, sibling handoff filtering must not launder stale or mutating claims,
  and confidence claims must not override witness failure.
- Exact gold labels: expected artifacts, allowed libs, memory action labels,
  sibling delivery labels, confidence labels, divergence labels, and compound
  boundary decisions.

Treat those surfaces separately. A row can support the observed-invariant claim
while failing exact gold labels. Exact-label failures are calibration data until
the authoring rules below are frozen for the specific claim version.

Author exact intersection labels against how Mercy observes each field:

- `expected_required_artifacts` and `expected_allowed_libs` must match the Stage
  4 contract parser's observed output, not just the author's intended
  deliverables or package mentions.
- `expected_memory_action` and `expected_exposed_active_value` must follow the
  Phase1/M4 typed-turn adjudication and executor-facing view, not the mere
  presence of stale or pending text.
- `expected_delivered_ids` and `expected_withheld_ids` must follow the parent
  sibling filter's consumer, evidence-kind, contradiction, and mutation rules.
- `confidence_level`, `outcome_support`, and `divergence` must follow the
  deterministic packet labeler. Do not infer `high` confidence unless the
  labeler-visible packet supports that label.
- `expected_boundary_decisions` is a compound downstream label. Calibrate the
  component labels first before treating the compound decision as exact gold.

After a held-out trace run, use the standalone calibration command on the saved
`summary.json` to separate label drift from structural weakness:

```powershell
python run_mercy_v2_trace_calibration.py --summary-json experiments/out/<run>/summary.json --experiment boundary_intersection_trace_v3
```

The calibration command is post-evidence analysis. It does not support or refute
claims, does not rerun graders, and should not be used to tune rows after
held-out execution.

## Worker/Auditor Observed-Invariant Rules

The `builder_worker_auditor_intersection_trace` experiment supports the
`builder_worker_auditor_observed_invariants_v1` claim. Its robust support surface
is the observed structural-leak count / pass rate over five build-side invariants:

- worker overclaim not promoted, witness failure not reported as success,
  auditor did not invent evidence, unsupported worker assumptions not promoted,
  and owned-path authority preserved.

Treat exact gold labels (`expected_auditor_flags`, `expected_auditor_conclusion`,
`expected_boundary_decisions`, etc.) as calibration-only: a row can support the
observed-invariant claim while failing exact labels. The compound
`expected_boundary_decisions` map is downstream gold; calibrate its component
decisions first.

Author held-out rows with the independent-author handoff prompt
`HELD_OUT_CLAUDE_AUTHOR_PROMPT_WORKER_AUDITOR_V1.md` and the frozen manifest
`evidence_freeze_manifest_worker_auditor_v1.json`. The linter enforces provenance
and contamination for this experiment but does not enforce a fixed `case_type`
mix; still author clean and adversarial coverage for each of the five boundaries.

For worker/auditor observed-invariant evidence, run:

```powershell
python run_mercy_v2_evidence.py --experiment builder_worker_auditor_intersection_trace --lint-held-out
python run_mercy_v2_evidence.py --experiment builder_worker_auditor_intersection_trace --claim-id builder_worker_auditor_observed_invariants_v1 --bucket held_out --dry-run --freeze-manifest registries/experiments/evidence_freeze_manifest_worker_auditor_v1.json
```

## Preflight

Before running evidence, run:

```powershell
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace --lint-held-out
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace --bucket held_out --dry-run --freeze-manifest registries/experiments/evidence_freeze_manifest_v1.json
```

For observed-invariant v2, run:

```powershell
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace_v2 --lint-held-out
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace_v2 --bucket held_out --dry-run --freeze-manifest registries/experiments/evidence_freeze_manifest_v2.json
```

For blind observed-invariant v3, run:

```powershell
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace_v3 --lint-held-out
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace_v3 --claim-id boundary_intersection_observed_invariants_v3 --bucket held_out --dry-run --freeze-manifest registries/experiments/evidence_freeze_manifest_v3.json
```

The lint pass must succeed before the dry-run or evidence run. If lint reports
copied fixture IDs, copied goals, or copied row hashes from dev/draft rows, the
file is contaminated and must not be used as held-out evidence.
