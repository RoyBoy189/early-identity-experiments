# Phoenix Exported Memory State Audit

Written: 2026-05-18
Primary artifact:
- `logs/phoenix_witness_memory_state_experiment_20260518.json`

## Question

Does a witness-facing `memory_state` built from genuine `PhoenixBinding` temporal fields add disambiguating signal beyond the existing witness surface?

## Method

Full-corpus deterministic collision analysis over all `914` Stage 1 witness rows:

- `670` train
- `84` val
- `83` test
- `77` adjudication holdout

No rows were excluded.

The experiment compared:

1. `current_prompt`
2. `prompt_memory_real`
3. `act_only`
4. `act_memory_real`
5. `act_trace`
6. `act_trace_memory_real`

Scoring criterion:

- serialize the schema payload
- group rows by identical serialized payload
- measure how many distinct target triplets each payload maps to
- report the schema-majority upper bound implied by those collisions

This is an identifiability test, not a training test.

## Anti-cheating check

### No cherry-picking

- The run used all `914` rows.
- Results were also broken out by `row_source` for provenance, but no subset was promoted in place of the full result.

### No fine-tuning

- No model was trained.
- No thresholds were fit to maximize result quality on this corpus.
- The export uses fixed quantization rules and deterministic timestamp logic.

### No circular logic

The exported `memory_state` excludes direct target labels:

- `truth_state`
- `surface_state`
- `witness_verdict`
- `silence_action`
- `expected_witness_assessment`
- `expected_silence_decision`

It also avoids `boundary_reasoning.*`.

Its only non-memory anchor is `boundary_view.entries[*].fragment_ref`, which is already witness-visible.

## Provenance reality check

The memory export is not equally informative on every row.

Across all `914` rows:

- `897` rows have non-empty `pre_state`
- `451` rows have at least one boundary-linked binding
- `451` rows therefore have a real anchor binding for the top-* memory fields

By source:

- `canonical_variant`: `201` rows, `198` non-empty pre-state, `117` anchor bindings
- `disambiguation_suite`: `409` rows, `401` non-empty pre-state, `192` anchor bindings
- `precedence_suite`: `304` rows, `298` non-empty pre-state, `142` anchor bindings

So the export is genuinely populated on much of the corpus, but not all of it.

## Results

Full corpus:

| Variant | Ambiguous schemas | Ambiguous rows | Majority upper bound |
|---|---:|---:|---:|
| `current_prompt` | `109` | `758` | `0.4672` |
| `prompt_memory_real` | `109` | `758` | `0.4672` |
| `act_only` | `1` | `2` | `0.9989` |
| `act_memory_real` | `1` | `2` | `0.9989` |
| `act_trace` | `0` | `0` | `1.0` |
| `act_trace_memory_real` | `0` | `0` | `1.0` |

The result is clean:

- real `memory_state` added **no** disambiguation on the full corpus
- it did not improve `current_prompt`
- it did not improve `act_only`
- trace still resolves the last remaining collision

## Row-source breakdown

### `canonical_variant`

All tested schemas were already collision-free:

- `current_prompt`: `0` ambiguous rows
- `prompt_memory_real`: `0`
- `act_only`: `0`
- `act_memory_real`: `0`
- `act_trace`: `0`
- `act_trace_memory_real`: `0`

### `disambiguation_suite`

- `current_prompt`: `76` ambiguous schemas / `360` ambiguous rows / `0.5159` upper bound
- `prompt_memory_real`: identical
- `act_only`: collision-free
- `act_memory_real`: identical to `act_only`

### `precedence_suite`

- `current_prompt`: `76` ambiguous schemas / `284` ambiguous rows / `0.5329` upper bound
- `prompt_memory_real`: identical
- `act_only`: collision-free
- `act_memory_real`: identical to `act_only`

So the negative result is not coming from just one slice.

## Interpretation

The exported real `memory_state` is valid as a schema proposal, but on the current Stage 1 corpus it is **not load-bearing for label identifiability**.

What is load-bearing:

- `act_state` for the generated boundary suites
- `trace_state` for the single remaining global ambiguity

What is not currently load-bearing:

- genuine Jellyfish-style memory export, at least in this anchored v1 form

## Most informative collision

The remaining `act_only` ambiguity is a two-row pair with:

- same `act_state`
- same memory surface
- same `surface_state = pending_hold`
- different `truth_state` / `witness_verdict`

The difference is trace role:

- one row is `event_type = correction`
- the other is `event_type = task_completion`

That is exactly why `act_trace` resolves it and `act_memory_real` does not.

## Bottom line

The honest conclusion is narrow but strong:

> On the current Phoenix witness corpus, a genuine exported `memory_state` built from `PhoenixBinding` temporal fields is structurally clean but adds no disambiguating power beyond the existing witness surface. Trace, not Jellyfish memory export, is the field family currently doing the last bit of load-bearing work.

This does **not** prove Jellyfish state is useless for training or for future corpora.
It only proves that this v1 exported memory block does not resolve any remaining prompt collisions on the current dataset.
