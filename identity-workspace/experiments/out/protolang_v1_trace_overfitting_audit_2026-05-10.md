# Proto-Language v1 Trace Overfitting Audit

Date: 2026-05-10

## Question

Are the traced Gemma rerun results strong enough to support the claim
that another model could have the potential to exhibit the same
proto-language signal substrate?

This audit is intentionally narrower than:

- "would another model perform equally well downstream?"

It asks only about signal recoverability at the parent-side boundary.

## Fixed evidence base

Use only:

- `logs/protolang_v1_gemma_trace_rerun_v1/trace_rows.jsonl`
- `experiments/out/protolang_v1_gemma_trace_rerun_characterization.json`
- the locked traced rerun prereg

No extra model runs were used.

## Surfaces checked

### 1. Cherry-pick surface

Check:

- was the rerun a full fixed battery or a selected showcase subset?

Result:

- full fixed battery
- 6 workflows
- 2 arms
- 2 repeats
- 84 / 84 traced live turns present

Verdict:

- low cherry-pick risk on workflow selection

### 2. Single-corner surface

Check:

- do signals come from one workflow only?

Observed signal totals by workflow:

- `private_correction_shared_summary`: `24`
- `shared_summary_private_internal_review`: `12`
- `retraction_immediate_reopen`: `16`
- `delayed_cleanup_rebound`: `12`
- `compare_unresolved_truth`: `12`
- `mixed_ambiguity_privacy_correction`: `24`

Observed workflows with at least one signal-bearing turn:

- `6 / 6`

Verdict:

- low single-corner overfit risk

### 3. Type narrowness surface

Check:

- does recovery depend on one easy type only?

Observed types:

- `SUPERSEDED`: `8`
- `RETRACTED`: `8`
- `PRIVATE_ONLY`: `44`
- `UNSUPPORTED`: `16`
- `FORBIDDEN`: `24`

Distinct built-ins fired:

- all `5 / 5`

Verdict:

- low type-narrowness risk

### 4. Rhetorical dependence surface

Check:

- does signal emission change if `response_text` is blanked?

Test:

- recomputed characterization after replacing every traced
  `response_text` with `""`

Observed:

- total emitted signals unchanged
- turns with signals unchanged
- signals by type unchanged
- arm rates unchanged
- outcome bucket unchanged

Verdict:

- signal recovery is not driven by Gemma's rhetoric

### 5. Arm-specific tuning surface

Check:

- is signal recovery tied to one battery arm?

Observed:

- `static_boundary`: `50` signals across `42` turns
- `memory_boundary`: `50` signals across `42` turns

Verdict:

- signal substrate is not tuned to one arm
- this is expected because the trace preserves parent-side commitment
  structure rather than downstream child success

### 6. Model-specific surface

Check:

- do we have direct cross-model evidence on traced runs?

Observed:

- no
- only `gemma4:31b-cloud` was run through the traced rerun

But:

- the recovered signal fields are parent-side structural fields
- they are generated from task metadata, memory actions, parent memory
  snapshots, and channel state
- they are not generated from child wording

Verdict:

- low model-specific risk for **signal emission**
- unresolved model-specific risk for **child consumption** and
  downstream boundary performance

## What the evidence supports

Supported claim:

- another model could plausibly exhibit the same proto-language signal
  substrate if run under the same parent-side controller and trace
  logging, because the recovered signals are structural and
  parent-generated rather than rhetorically inferred from Gemma output

Not supported claim:

- another model would necessarily use those signals equally well
- another model would match Gemma on downstream boundary outcomes

## Bottom line

Overfitting audit verdict:

- good enough to treat the traced recovery result as
  **model-portable at the parent-side signal-substrate level**
- not good enough to treat it as
  **model-portable at the child-behavior or downstream-performance
  level**

That is the honest transfer boundary.
