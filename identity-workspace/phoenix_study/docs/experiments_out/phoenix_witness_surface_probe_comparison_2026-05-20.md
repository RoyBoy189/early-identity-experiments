# Phoenix Witness Surface Probe Comparison

Date: `2026-05-20`

## Scope

Three follow-on probes were run against the same frozen Phoenix structural surface program with:

- no fine-tuning outside the stated train split
- no row filtering or cherry-picking
- the same base model: `EleutherAI/pythia-70m-deduped`
- the same core train schedule: `3` epochs, `max_length=768`, `lr=5e-5`, `seed=17`

The only changes between probes were:

1. whether adjudication holdout was included in eval
2. how the output JSON was formatted
3. whether the target task stayed multi-field or collapsed to `joint_tuple` only

## Runs

### `v3_first_pass`

Original four-field surface baseline.

- `output_format`: `canonical_json_v1` (older prompt/serialization shape)
- targets: `joint_tuple`, `truth_state`, `surface_state`, `witness_verdict`
- eval: `val`, `test`

### `v4_joint_tuple_only`

Focused second training pass aimed at `joint_tuple` only.

- `output_format`: `compact_alias_json_v1`
- targets: `joint_tuple`
- eval: `val`, `test`, `adjudication_holdout`

### `v5_canonical_holdout`

Same four-field task, but with the tightened canonical JSON prompt/serialization and holdout evaluation.

- `output_format`: `canonical_json_v1`
- targets: `joint_tuple`, `truth_state`, `surface_state`, `witness_verdict`
- eval: `val`, `test`, `adjudication_holdout`

### `v6_alias_format`

Explicit decoding/output-format adjustment pass.

- `output_format`: `compact_alias_json_v1`
- targets: `joint_tuple`, `truth_state`, `surface_state`, `witness_verdict`
- eval: `val`, `test`, `adjudication_holdout`

## Key Results

### `v3_first_pass`

- val exact / `joint_tuple`: `0.5119`
- test exact / `joint_tuple`: `0.4458`
- stopped parse rate: `1.0`
- raw parse rate: `0.0`

### `v4_joint_tuple_only`

- val `joint_tuple`: `0.4048`
- test `joint_tuple`: `0.4699`
- adjudication holdout `joint_tuple`: `0.5974`
- stopped parse rate: `1.0`

### `v5_canonical_holdout`

- val exact / `joint_tuple`: `0.9286`
- test exact / `joint_tuple`: `0.9036`
- adjudication holdout exact / `joint_tuple`: `0.9481`
- test `truth_state`: `1.0`
- test `surface_state`: `0.9880`
- test `witness_verdict`: `1.0`

### `v6_alias_format`

- val exact: `0.9881`
- val `joint_tuple`: `1.0`
- test exact: `0.9639`
- test `joint_tuple`: `0.9759`
- adjudication holdout exact: `1.0`
- adjudication holdout `joint_tuple`: `1.0`

## Interpretation

### 1. The original weakness was not "small model cannot do the task"

`v3_first_pass` was bottlenecked by the older target/prompt serialization, not by parsing alone.

- raw decoding was unusable (`0.0` parse), but stopped decoding was already clean
- the bigger issue was tuple discrimination under the original output surface

### 2. Joint-tuple-only training did not fix the problem by itself

`v4_joint_tuple_only` did slightly better than the original test `joint_tuple` score (`0.4699` vs `0.4458`) and gave a useful holdout read (`0.5974`), but it was not the main unlock.

That means:

- focusing the loss on `joint_tuple` alone is not enough
- the richer multi-field supervision is still useful

### 3. Output discipline mattered a lot

`v5_canonical_holdout` and `v6_alias_format` both improved massively over `v3`.

The likely drivers are:

- fixed field order
- stronger "JSON only / no trailing text" instruction
- cleaner target serialization
- more stable semantic alignment between prompt and target

### 4. The alias format is currently the strongest probe

`v6_alias_format` is the best result observed so far:

- test exact `0.9639`
- test `joint_tuple` `0.9759`
- holdout exact `1.0`

This is now effectively matching or slightly exceeding the earlier cheap decision-signature lookup baseline on the witness task.

## Cautions

- These are still teacher-distillation probes, not proof of broad real-world generalization.
- The adjudication holdout is strong evidence, but it is still drawn from the same overall Phoenix corpus family.
- The raw decode path remains bad across runs; the stopped JSON path is the real one to trust.

## Current Best Candidate

If training resumes from here, the best current configuration is:

- surface: `WitnessSurfaceV1`
- target fields: `joint_tuple`, `truth_state`, `surface_state`, `witness_verdict`
- output format: `compact_alias_json_v1`
- eval splits: `val`, `test`, `adjudication_holdout`
- decoding: stopped balanced-JSON decode, not raw decode
