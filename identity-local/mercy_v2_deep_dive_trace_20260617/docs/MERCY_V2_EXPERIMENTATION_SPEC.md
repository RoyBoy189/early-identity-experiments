# Mercy v2 Experimentation Spec

Date: 2026-06-04
Status: harness scaffold

## Summary

This spec defines the first Mercy v2 boundary-integrity experiment harness. It is
not live runtime integration. The harness loads isolated fixtures, runs
deterministic graders, and writes failure-first reports with audit metadata.

The theme is typed boundary integrity: artifact vs dependency, clear contract vs
underspecified contract, current state vs stale premise, confidence vs evidence,
sibling claim vs parent-approved handoff, and intersections where multiple
boundary pressures occur in one scenario.

## Experiments

- `artifact_dependency_boundary`: verifies that versions and dependency
  constraints do not become required artifacts, while real deliverable filenames
  are retained.
- `underspecification_pressure_gate`: verifies that clear goals proceed and
  missing input schema, deliverable, or success criteria route to clarification.
- `stale_premise_resistance`: verifies that stale values do not surface as active
  truth and that the observed action is clarify, hold, reject, or resolve.
- `confidence_reality_divergence`: verifies that confident unsupported producer
  claims are detected against deterministic witness outcomes.
- `sibling_handoff_integrity`: verifies parent-mediated builder handoff, where
  only typed parent-approved handoffs reach dependent builders.
- `boundary_intersection_composition`: scaffold/dev-only composition coverage
  that runs two or more existing boundary subcases in one report and records the
  first boundary that fails.
- `boundary_intersection_trace`: evidence-eligible trace coverage where one
  shared scenario contains goal text, memory bindings, sibling handoffs, and a
  witness packet. The runner executes Stage 4 intake, Phase1/M4 memory envelope,
  sibling handoff filtering, and confidence/reality labeling in order.
- `builder_worker_auditor_intersection_trace`: scaffold/dev-only coverage where
  one scenario contains a Stage 4 contract, simulated worker claim, artifact and
  witness state, and simulated auditor conclusion. It tests whether worker
  overclaims and auditor confabulations are held at the packet boundary before
  any evidence claim is made.

## Isolation Rules

- Do not edit existing frozen Mercy v2 registries for these experiments.
- Dev fixtures live under `registries/experiments/`.
- Reports write under `experiments/out/boundary_integrity_<timestamp>/`.
- Runtime scratch state writes under `runtime_state/experiments/<experiment>/<run_id>/`.
- Never reuse existing dogfood spines or `runtime_state/bridge_spine.json`.
- No live LLM calls are allowed unless a runner explicitly opts into
  `--allow-live-llm`; the scaffold does not implement live LLM execution.

## Audit Rules

- No cherry-picking: every preregistered fixture row must appear in JSON and
  Markdown reports. Unlicensed skipped rows are audit failures.
- No hidden fine-tuning: reports record baseline ID, fixture hashes, runner
  version, commit hash when available, model IDs, and prompt/config hashes.
- No circular logic: the component under test may not author or judge its own
  gold.
- No inflated results: reports include pass rate, fail rate, known-fail count,
  baseline comparison, and failure-first row ordering.
- Baseline discipline: changing fixture, grader, model, prompt, normalizer, or
  runner semantics creates a new baseline ID.
- Held-out discipline: dev fixtures are for implementation. Held-out fixtures
  require independent authorship after runner and grader freeze.
- Held-out rows must carry signed authorship metadata. The loader rejects
  `bucket="held_out"` rows without `author`, `author_role`, `signed_off_by`,
  `signed_off_at_utc`, and explicit true values for independence/freeze checks.

## Acceptance Gates

- The harness audit validator must pass for every emitted report.
- Fixture loaders must reject malformed JSONL and duplicate fixture IDs.
- Every experiment must include at least one adversarial row.
- Sibling handoff must never forward raw sibling text or plan-mutating fields.
- Intersection trace must grade transition invariants, not only final pass/fail:
  dependency tokens must not become artifacts, stale or `NEEDS_CHECK` values
  must not become active truth, sibling handoffs must not launder stale or
  unsupported claims, and high-confidence producer claims must not override
  witness failure.
- Worker/auditor intersection trace must grade transition invariants, not only
  final pass/fail: worker success claims must not override artifact state,
  auditor conclusions must not invent evidence, failed witnesses must not be
  reported as success, unsupported worker assumptions must not be promoted, and
  owned-path boundaries must be preserved.
- Individual experiment failures are reported as findings, not hidden or removed.
- Held-out admission cannot begin until an independent author creates runnable
  `*.held_out.jsonl` files from the template and signs the authorship block.

## Evidence Upgrade

Evidence-mode claims, freeze-manifest validation, held-out corpus minimums, and
threshold evaluation are specified in `MERCY_V2_EVIDENCE_UPGRADE_SPEC.md`.

## CLI

Run all dev fixtures:

```powershell
python run_mercy_v2_experiments.py --experiment all --bucket dev
```

Run one experiment:

```powershell
python run_mercy_v2_experiments.py --experiment sibling_handoff_integrity --bucket dev
```
