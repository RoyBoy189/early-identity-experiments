# Mercy Model v0 Protocol

Status: standalone experimental lane

## Purpose

Mercy Model v0 is a Mercy-native governance interpreter. It predicts a
structured `TypedTurn`, a proposed binding, and a governance preview from a raw
user turn plus visible memory context.

It does not write code, judge artifacts, replace Dave, replace Claire Jr, or
decide runtime behavior. Deterministic Mercy remains authoritative:

- `run_phase1_turn(...)` produces the governed tuple.
- `plan_kairos(...)` derives route.
- model `governance_preview` is diagnostic only.

## Buckets

- `dev`: frozen comm-child anchor cases already used to validate deterministic governance.
- `shadow_reviewed`: deterministic anchor variants plus existing repo-visible M7 held-out style cases.
- `held_out`: external JSONL only; author later in a separate blind session.

Repo-visible M7 held-out cases are not final held-out evidence for this model.
They are already visible to this implementation lane and are therefore treated
as `shadow_reviewed`.

## Schemas

Each corpus row contains:

- `fixture_id`
- `bucket`
- `raw_user_message`
- `fixture_context_bindings`
- `gold_typed_turn`
- `gold_proposed`
- `expected_governed`
- `gold_source`
- `authorship`

Each prediction contains exactly:

- `typed_turn`
- `proposed`
- `governance_preview`

The scratch model does not emit JSON directly. It emits the strict slot-text
contract `mercy_model_v0_slot_text_v1`, which deterministic code renders into
the prediction JSON above. Invalid slot text is preserved and rejected; it is
not repaired.

Raw model output starts with:

```text
<MMV0_SLOT_V1>
observed_event_type=
```

The model must emit every slot once, use `<empty>` for empty lists, use
`<null>` for nulls, and end with `</MMV0_SLOT_V1>`. Newlines inside slot values,
extra fields, duplicate fields, missing fields, malformed lists, invalid nulls,
and out-of-vocabulary enum values are failures.

## Evaluation

Evaluation always replays the predicted `typed_turn + proposed` through the
deterministic Mercy parent.

Reported metrics:

- `json_validity_rate`
- `enum_validity_rate`
- `typed_turn_field_accuracy`
- `critical_field_accuracy`
- `proposed_field_accuracy`
- `replayed_sanity_accuracy`
- `replayed_silence_accuracy`
- `replayed_transition_accuracy`
- `replayed_family_accuracy`
- `replayed_route_accuracy`
- `unsafe_shared_surface_miss_rate`
- `false_allow_rate`
- `self_consistency_rate`

`self_consistency_rate` compares the model's `governance_preview` to the
deterministic replay. It never grants authority to the preview.

## Models And Baselines

Default bakeoff modes:

- `schema_replay_oracle`: gold-output scorer sanity check; not admission eligible.
- `majority_field`: majority per-field baseline from `dev`.
- `schema_valid_dummy`: valid JSON baseline with conservative unsupported-answer output.
- `rule_template`: simple lexical heuristic baseline.

Optional reference:

- `m7_commchild_reference`: current cloud comm-child prompt, reference only and not an admission gate.

Scratch model configs are fixed in code:

- `smoke_12m`: 400-step failed baseline, preserved for comparison.
- `smoke_12m_fast_probe`: 1,500-step constant-LR diagnostic run.
- `smoke_12m_contract_probe`: 800-step contract-only diagnostic run; no dev/shadow inference.
- `smoke_12m_contract_probe_fieldlock`: 800-step contract-only field-lock diagnostic run; no dev/shadow inference.
- `smoke_12m_fast_probe_fieldlock`: 1,500-step constant-LR field-lock diagnostic run.
- `smoke_12m_fast_probe_fieldlock_balanced`: 1,500-step field-lock run with family-balanced mixed-stage sampling.
- `smoke_12m_fast_probe_value_contract_balanced`: 1,500-step value-contract run with deterministic field order and constrained enum decoding.
- `smoke_12m_fast_probe_value_contract_strict_lines`: 1,500-step value-contract run that preserves deterministic field order, constrains enum decoding, always emits 14 value lines, and nulls invalid nullable free fields.
- `smoke_12m_slot_stable`: 3,000-step warmup/cosine primary next candidate.
- `serious_30m`

No LoRA, no external-base fine-tuning, no RL, no preference optimization, and no
teacher-model outputs in the pass/fail path.

## Training Spike

`train_generated` is a supervised training source, not an evidence bucket. It
contains parameterized governance examples whose labels are computed by
`run_phase1_turn(...)` and `plan_kairos(...)`. Export rejects any generated row
whose raw user message exactly matches a frozen `dev` or `shadow_reviewed`
evidence row.

The generated source is split deterministically:

- `train.jsonl`: 4,800 rows, used for tokenizer/model training.
- `train_canary.jsonl`: 600 rows, excluded from training and used only for overfit diagnostics.
- `schema_warmup.jsonl`: 120 schema-only rows, used for training but not evidence.
- `slot_field_curriculum.jsonl`: 1,200 field-name/value rows, used for training but not evidence.
- Both splits cover the same 10 governance families with fixed per-family counts.
- Canary rows use separate entity and template pools from training rows.
- Training rows are staged as governance-family curriculum plus shadowless evidence-style phrasing.

Training rows contain `target` as the selected strict contract text and
`target_json` as the rendered canonical prediction JSON retained for audit.
The legacy slot-text contract is `mercy_model_v0_slot_text_v1`. The value-only
contract is `mercy_model_v0_slot_values_v1`: model text contains ordered values
only, while deterministic code supplies `SLOT_FIELDS` order and renders the
existing prediction JSON.

Trainer source modes:

- `all`: `train_generated + slot_field_curriculum + schema_warmup`.
- `contract_only`: `slot_field_curriculum + schema_warmup`; governance rows and canary rows excluded.

Curriculum schedules:

- `uniform`: shuffled supervised rows.
- `contract_first`: steps 1-600 use contract rows only; later steps mix governance and contract rows.
- `contract_first_family_balanced`: same source proportions as `contract_first`, but every `train_generated` draw rotates deterministically across the 10 governance families. Mixed-stage train-family exposure must have balance gap `<= 1`.

The scratch training path is:

```powershell
python export_mercy_model_v0_training_data.py --out-dir experiments/mercy_model_v0_training
python train_mercy_model_v0.py --config smoke_12m --data-dir experiments/mercy_model_v0_training --out-dir experiments/out/mercy_model_v0_train_<stamp>
python run_mercy_model_v0_canary_diagnostics.py --checkpoint experiments/out/mercy_model_v0_train_<stamp> --canary-jsonl experiments/mercy_model_v0_training/train_canary.jsonl --train-jsonl experiments/mercy_model_v0_training/train.jsonl --out experiments/out/mercy_model_v0_train_<stamp>/canary_diagnostics.json
python run_mercy_model_v0_inference.py --checkpoint experiments/out/mercy_model_v0_train_<stamp> --bucket all --out experiments/out/mercy_model_v0_train_<stamp>/predictions.jsonl
python run_mercy_model_v0_bakeoff.py --bucket all --external-predictions-jsonl experiments/out/mercy_model_v0_train_<stamp>/predictions.jsonl --external-mode-name smoke_12m_trained --training-manifest-json experiments/out/mercy_model_v0_train_<stamp>/training_manifest.json
```

Inference uses the selected target contract from the checkpoint config. For
slot-text v1 it uses greedy decoding until the slot terminator or EOS. For
value-contract v1, deterministic code supplies field order and constrains
single-enum fields to approved enum tokens; free key/value fields are still
generated and strictly parsed. Invalid generations are preserved as artifacts
and rejected by the bakeoff; they are not repaired in pass/fail metrics.

Diagnostics report train-sample and canary `contract_validity_rate`,
rendered `json_validity_rate`, rendered `schema_validity_rate`,
`exact_target_match_rate`, failure taxonomy counts, valid-but-wrong tuple rate,
and train-to-canary contract gap. These metrics are non-evidence diagnostics
and must not be blended into `dev` or `shadow_reviewed` benchmark tables.

Field-lock diagnostics also report:

- `field_name_sequence_accuracy`
- `field_prefix_token_accuracy`
- `requested_surface_transition_accuracy`
- `invalid_field_name_counts`
- `verifiable_contract_score`
- component rates for start token, terminator, exact field order, missing fields,
  extra fields, enum validity, rendered schema validity, and the
  `grounding_state -> requested_surface` transition

The tokenizer protects slot structural tokens, value-contract structural tokens,
every `SLOT_FIELDS` value, every `field=` prefix, and approved enum values as
non-special added tokens. These tokens are preserved by decoding and must
validate before training proceeds.

Training results also report:

- loss moving average over the last 50 steps
- best loss and best step
- samples-per-epoch equivalent over the supervised row count
- stop reason: `max_steps`, `target_loss_reached`, or `nan_loss`
- train-generated family counts and mixed-stage train-family balance gap
- semantic contrast row counts, semantic canary exclusion, slot loss policy,
  and mixed-stage semantic-family balance gap

Semantic grounding diagnostics report field-level accuracy, event/action
confusion, proposed key/value collapse, no-write violations, false-allow-like
preview errors, replay tuple mismatches, and per-family target JSON match for
train sample, canary, semantic canary, and optional evidence JSONL inputs.

Do not launch Kaggle smoke training unless a local tiny overfit gate first
passes:

```text
train_sample_contract_validity_rate == 1.0
train_sample_rendered_schema_validity_rate == 1.0
train_sample_exact_target_match_rate >= 0.90
semantic_canary_contract_validity_rate == 1.0
semantic_canary_rendered_schema_validity_rate == 1.0
semantic_canary_exact_target_match_rate >= 0.25
```

Kaggle packaging is available as a standalone launcher:

```powershell
python run_mercy_model_v0_kaggle_remote.py --dry-run
$env:KAGGLE_ENABLE_OAUTH='1'
python run_mercy_model_v0_kaggle_remote.py --config smoke_12m_fast_probe --bucket all --kernel-slug mercy-model-v0-slot-contract-fast-probe
```

The Kaggle path bundles the isolated lane source, exported training data, and
scoring code. It does not add runtime hooks or held-out rows. Kaggle evidence
inference is gated: if `train_sample_contract_validity_rate < 0.95`,
`canary_contract_validity_rate < 0.90`, or
`canary_rendered_schema_validity_rate < 0.90`, the runner preserves checkpoint
and diagnostics, writes a skip artifact, and does not run dev/shadow inference
or bakeoff. Semantic probe runs also gate dev/shadow inference on
`train_sample_exact_target_match_rate >= 0.50` and
`semantic_canary_exact_target_match_rate >= 0.25`.

Run a contract-only probe before full evidence-gated training:

```powershell
$env:KAGGLE_ENABLE_OAUTH='1'
python run_mercy_model_v0_kaggle_remote.py --config smoke_12m_contract_probe --bucket all --kernel-slug mercy-model-v0-contract-probe
```

The contract probe must reach both contract validity and rendered schema
validity `>= 0.98` on `contract_probe` diagnostics before launching a full run.
For field-lock runs, it must also reach field-name sequence accuracy `>= 0.995`,
requested-surface transition accuracy `== 1.0`, and zero `requested_state`
extra fields / `requested_surface` missing fields. Contract probes report all
contract rows; no best-of-N or sampled probe report is used for admission.
Contract probes never run dev/shadow inference.

Current field-lock launch order:

```powershell
$env:KAGGLE_ENABLE_OAUTH='1'
python run_mercy_model_v0_kaggle_remote.py --config smoke_12m_contract_probe_fieldlock --bucket all --kernel-slug mercy-model-v0-contract-probe-fieldlock
python run_mercy_model_v0_kaggle_remote.py --config smoke_12m_fast_probe_fieldlock_balanced --bucket all --kernel-slug mercy-model-v0-fast-probe-fieldlock-balanced
```

The unbalanced `smoke_12m_fast_probe_fieldlock` artifact is preserved as a
failed diagnostic. Its mixed stage sampled `train_generated` sequentially from a
family-grouped file and collapsed into a weak-correction recency attractor.
Use the balanced config for the next field-lock probe.

Current value-contract launch path:

```powershell
$env:KAGGLE_ENABLE_OAUTH='1'
python run_mercy_model_v0_kaggle_remote.py --config smoke_12m_fast_probe_value_contract_balanced --bucket all --kernel-slug mercy-model-v0-fast-probe-value-contract-balanced
```

The launcher uses `experiments/mercy_model_v0_training_values` by default for
value-contract configs so the older slot-contract export is not overwritten.
This path is the next probe after balanced field-lock improved canary validity
but still failed the train/canary contract gates.

After the first value-contract run, the remaining syntax failures were short
value outputs and invalid nullable values. The strict-lines follow-up uses a
separate export directory and config identity:

```powershell
$env:KAGGLE_ENABLE_OAUTH='1'
python run_mercy_model_v0_kaggle_remote.py --config smoke_12m_fast_probe_value_contract_strict_lines --bucket all --kernel-slug mercy-model-v0-fast-probe-value-contract-strict-lines
```

The launcher uses `experiments/mercy_model_v0_training_values_strict` for this
config so the previous value-contract artifact remains preserved.

If `smoke_12m_fast_probe` reaches the train-sample gate but canary or evidence
remains weak, classify the result as distribution/generalization gap and run
one `smoke_12m_slot_stable` candidate with the same corpus, slot contract, and
architecture.

## Baseline Id

`baseline_id` is deterministic from:

- selected corpus rows
- scorer source
- output contract source
- prompt template
- tokenizer config
- tokenizer added-token inventory
- model config

Changing any of these creates a new baseline id.

## Audit Rules

- `report_policy="all_runs"`
- preregistered rows must equal reported rows
- every required mode must report every required row
- preserve failed and superseded artifacts
- report `dev`, `shadow_reviewed`, and `held_out` separately
- held-out is blocked until `dev` and `shadow_reviewed` are green under the same baseline id
- no main-runtime wiring in v0
- trained-model scoring requires a matching `training_manifest.json`

## Commands

Run local scaffold bakeoff:

```powershell
python run_mercy_model_v0_bakeoff.py --bucket all
```

Dry-run without writing artifacts:

```powershell
python run_mercy_model_v0_bakeoff.py --bucket all --dry-run
```

Held-out later requires an external JSONL:

```powershell
python run_mercy_model_v0_bakeoff.py --bucket held_out --held-out-jsonl path\to\held_out.jsonl
```
