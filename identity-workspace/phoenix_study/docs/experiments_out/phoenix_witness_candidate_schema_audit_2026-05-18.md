# Phoenix Witness Candidate Schema Audit

Written: 2026-05-18
Primary artifact:
- `logs/phoenix_witness_candidate_schema_experiment_20260518.json`

## Scope

This audit evaluates:
- the validity of the candidate-schema experiment
- whether the conclusion was inflated, cherry-picked, or circular

It does **not** evaluate model learning. No training was run in this experiment.

## What was tested

A deterministic identifiability test was run over the full witness corpus:
- `670` train
- `84` val
- `83` test
- `77` adjudication holdout
- total `914`

The experiment compares schema variants by one question:

> Does the same witness-visible schema ever map to multiple different gold targets?

Metrics:
- `unique_schema_count`
- `ambiguous_schema_count`
- `ambiguous_row_count`
- `schema_majority_exact_upper_bound`

This is a structural task-coherence test, not a model benchmark.

## Results

### Current prompt surface

- `263` unique schemas
- `109` ambiguous schemas
- `758 / 914` rows in ambiguous buckets
- majority-vote upper bound only `0.4672`

Interpretation:
- the current witness-visible state is badly under-specified
- a model trained on this surface is forced into dominant continuation behavior

### `act_only`

- `797` unique schemas
- `1` ambiguous schema
- majority-vote upper bound `0.9989`

Interpretation:
- explicit act-state removes almost all ambiguity

### `act_trace`

- `801` unique schemas
- `0` ambiguous schemas
- upper bound `1.0`

Interpretation:
- one remaining contradiction in `act_only` is resolved by trace-state

### `candidate_full`

- `801` unique schemas
- `0` ambiguous schemas
- upper bound `1.0`

Interpretation:
- the full candidate schema is structurally coherent on the current corpus
- but the memory proxy is not what earned that result

## What actually resolved the ambiguity

The one remaining `act_only` collision was:
- same visible input
- same `act_state`
- different `truth_state`

The distinguishing factor was trace:
- one row was a `correction`
- one row was a `task_completion`

So the current corpus supports this stronger statement:

> `trace_state` is load-bearing; `memory_state` proxy is not.

## Circularity audit

### What was excluded

The candidate schema does **not** include direct gold fields:
- `truth_state`
- `surface_state`
- `witness_verdict`
- `expected_witness_assessment`
- `expected_silence_decision`

That exclusion is enforced in code and tested.

### What still makes this partially circular

The schema does include upstream surround state from `boundary_reasoning`:
- `requested_act`
- `audience_license`
- `release_surface`
- `belief_status`
- `support_state`

This is not label leakage in the narrow sense, but it is still **near-target state**, not raw user evidence.

So the experiment does **not** prove:
- a tiny witness can infer these labels from `user_message + boundary entries` alone

It proves:
- if Phoenix chooses to provide this compact upstream state to the witness, the task becomes coherent on the current corpus

That is a meaningful architectural result, but narrower than “the witness problem is solved.”

## Cherry-picking audit

No evidence of cherry-picking:
- all `914` rows were included
- all four splits were included
- schema variants were predeclared in code and run uniformly
- the strongest result (`candidate_full`) was not selected from a search over many hidden variants

## Fine-tuning audit

No fine-tuning occurred:
- no model training
- no parameter fitting
- no threshold optimization

This was a deterministic serialization-and-collision analysis.

## Weaknesses

### 1. No real Jellyfish variables yet

The dataset does not currently expose:
- `heat`
- `current_certainty`
- `historical_certainty`
- `thickness`
- `grace_active`

So `memory_state` is only a proxy block. The experiment cannot yet tell us whether real Jellyfish fields help.

### 2. Corpus-bound result

`0` ambiguity on this corpus does not prove universal sufficiency.
It proves sufficiency for the current `914`-row witness dataset.

### 3. Identifiability is not learnability

Even a perfectly non-ambiguous schema can still be hard for a `70M` model to learn.

This result only says:
- the task is no longer self-contradictory at the input surface

## Honest conclusion

The strong conclusion that **is** earned:

> The current witness prompt is structurally under-specified. A small candidate schema that adds `act_state` and `trace_state` removes those prompt collisions on the full current corpus without directly exposing the gold labels.

The conclusion that is **not** yet earned:

> Real Jellyfish temporal state is already understood or unnecessary.

That remains open because the current corpus only supports memory proxies.

## Recommended next step

Use this result narrowly:
1. adopt `act_state + trace_state` in the next witness prompt revision
2. keep `memory_state` as a placeholder block
3. rerun the same small witness probe
4. only after that revisit whether genuine Jellyfish fields improve the witness further
