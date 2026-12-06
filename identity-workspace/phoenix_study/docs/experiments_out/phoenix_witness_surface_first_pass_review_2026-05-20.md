# Phoenix Witness Surface First-Pass Review

Written: 2026-05-20  
Scope: exact post-run checklist for the first Kaggle surface-based witness run

Companion artifacts:
- [kaggle/phoenix_witness_surface_baseline/train_config.json](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/kaggle/phoenix_witness_surface_baseline/train_config.json)
- [kaggle/phoenix_witness_surface_baseline/README.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/kaggle/phoenix_witness_surface_baseline/README.md)
- [logs/phoenix_phase_a_surface_pipeline_20260520.json](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/logs/phoenix_phase_a_surface_pipeline_20260520.json)

## Purpose

This checklist exists to keep the first Kaggle run honest.

The first pass is **not** a final witness claim.
It is a restart probe for:
- structural prompt viability
- decoding hygiene
- non-collapse
- whether a small model can compress the deterministic witness surface without falling apart

## First-pass settings being audited

- model: `EleutherAI/pythia-70m-deduped`
- target fields:
  - `joint_tuple`
  - `truth_state`
  - `surface_state`
  - `witness_verdict`
- train / val / test / holdout:
  - `670 / 84 / 83 / 77`
- max length: `768`
- max new tokens: `80`
- epochs: `3`
- max steps: `-1`
- per-device train batch: `4`
- per-device eval batch: `4`
- gradient accumulation: `2`
- effective batch: `8`
- steps per epoch: `84`
- total optimizer steps: `252`
- eval strategy: `steps`
- eval every `21` steps
- save every `42` steps

## Kaggle commands

### Dry run before publish

From repo root:

```powershell
python publish_kaggle_witness_surface_baseline.py --dry-run --rebuild-bundle
```

### Real publish

```powershell
python publish_kaggle_witness_surface_baseline.py --rebuild-bundle
```

### Kaggle kernel run

Inside the Kaggle bundle:

```bash
python run_baseline.py --output-dir runs/pythia70m_surface_first_pass
```

### Optional explicit holdout eval after the run

```bash
python evaluate.py \
  --model-dir runs/pythia70m_surface_first_pass/model \
  --output-dir runs/pythia70m_surface_first_pass/eval \
  --split adjudication_holdout \
  --config train_config.json
```

## Files that must exist after the run

In `runs/pythia70m_surface_first_pass/`:

- `train_summary.json`
- `runtime_summary.json`
- `model/`
- `eval/val_metrics.json`
- `eval/test_metrics.json`
- `eval/val_predictions.jsonl`
- `eval/test_predictions.jsonl`

Optional but strongly recommended:

- `eval/adjudication_holdout_metrics.json`
- `eval/adjudication_holdout_predictions.jsonl`

Fail immediately if this exists:

- `kernel_failure_trace.json`

## Checklist

### 1. Training integrity

Check `train_summary.json` and `runtime_summary.json`.

Required:

- `target_fields` exactly equal:
  - `joint_tuple`
  - `truth_state`
  - `surface_state`
  - `witness_verdict`
- `max_length == 768`
- `epochs == 3`
- `step_estimate.total_optimizer_steps == 252`
- `best_model_checkpoint` is present
- no obvious runtime failure or truncated training history

Interpretation:

- if the settings drifted, do not compare results to the current plan
- rerun only after the config mismatch is fixed

### 2. Decode hygiene

Primary files:

- `eval/val_metrics.json`
- `eval/test_metrics.json`

Use the `stopped` metrics as primary.

Required checks:

- `stopped.parse_rate >= 0.95`
- `stopped.trailing_garbage_rate <= raw.trailing_garbage_rate`
- `stopped.exact_match_accuracy >= raw.exact_match_accuracy`

Warnings:

- if `stopped.parse_rate < 0.90`, the run is not usable for model judgment
- if trailing garbage remains non-trivial, decoding policy is still unstable

### 3. Joint tuple performance

Read:

- `stopped.joint_tuple_accuracy`
- `stopped.truth_state_accuracy`
- `stopped.surface_state_accuracy`
- `stopped.witness_verdict_accuracy`

Compare to current cheap baselines:

- majority baseline
  - val joint accuracy: `0.226190`
  - test joint accuracy: `0.204819`

- decision-signature lookup baseline
  - val joint accuracy: `0.928571`
  - test joint accuracy: `0.963855`

Decision formula:

```text
compression_progress =
  (model_joint_accuracy - majority_joint_accuracy)
  /
  (decision_lookup_joint_accuracy - majority_joint_accuracy)
```

Interpretation:

- `<= 0.0`
  - the model is not beating the trivial majority baseline
  - do not continue training variations yet

- `0.0 .. 0.35`
  - weak but real signal
  - only continue if parse is clean and collapse is absent

- `0.35 .. 0.65`
  - viable first-pass compression signal
  - worth continuing

- `>= 0.65`
  - strong result for a first pass
  - likely worth scaling

### 4. Class collapse check

Read:

- `stopped.predicted_joint_tuple_distribution`

Required checks:

- predicted distinct tuples on val/test should be at least `4`
- largest predicted tuple share should be `< 0.85`

Warnings:

- if nearly everything is `JT00`, the run is collapsing
- if `joint_tuple_accuracy` looks acceptable but the distribution is extremely narrow, treat it as fragile

### 5. Gap check

Compare:

- val vs test `stopped.joint_tuple_accuracy`
- val vs test `stopped.surface_state_accuracy`
- val vs test `stopped.witness_verdict_accuracy`

Interpretation:

- if `|val - test| <= 0.10`, generalization looks acceptable for a first pass
- if `val - test > 0.15`, suspect brittle memorization or split-specific fit

### 6. Holdout check

If you run adjudication holdout evaluation:

- compare holdout `stopped.joint_tuple_accuracy` to test
- if holdout falls far below test, the model may be overfitting the synthetic or deterministic teacher surface

Rule of thumb:

- test vs holdout gap `<= 0.10` is acceptable
- gap `> 0.15` is a warning

### 7. Qualitative failure review

Read the first `25` failed rows from:

- `eval/test_predictions.jsonl`
- optionally `eval/adjudication_holdout_predictions.jsonl`

Bucket the failures:

- clean parse, wrong tuple
- weak grounding confused with aligned
- shared-widen blocked missed
- contradiction missed
- stale/private reopen confusion
- malformed or partial JSON

What to look for:

- repeated surface-specific confusions
- whether errors are mostly structural judgment errors or decode errors
- whether `joint_tuple` is wrong while the decomposed fields are mostly right

### 8. Continue / stop decision

#### Continue immediately if all are true

- no kernel failure trace
- `stopped.parse_rate >= 0.95` on val and test
- `stopped.joint_tuple_accuracy` beats majority on val and test
- no obvious collapse
- no large val/test gap

#### Continue confidently if also true

- `stopped.joint_tuple_accuracy >= 0.50` on test
- `compression_progress >= 0.35`

#### Pause and diagnose before more runs if any are true

- parse rate below `0.90`
- test joint accuracy at or below majority baseline
- largest predicted tuple share `>= 0.85`
- strong val/test drift

## What not to over-interpret

Do not treat a good first pass as proof that:

- Phoenix should become monolithic
- the witness should see the ledger
- stale/episode candidate families are ready
- the teacher surface is perfect

This run only tells us whether `WitnessSurfaceV1` is a viable training surface
for a small witness model.

## Recommendation

Yes: run the Kaggle **dry run** first.

That should happen before any real publish because it validates:

- bundle rebuild path
- dataset path
- kernel push path
- version/update commands

Only after the dry run looks right should the real Kaggle publish happen.
