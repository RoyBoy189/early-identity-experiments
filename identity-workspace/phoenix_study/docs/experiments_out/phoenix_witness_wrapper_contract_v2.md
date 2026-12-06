# Phoenix Witness Wrapper Contract v2

Written: 2026-05-18
Status: Phase A training contract for a from-scratch `70M` witness transformer
Supersedes:
- [phoenix_witness_wrapper_contract_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_wrapper_contract_v1.md)

Companion files:
- [phoenix_witness_label_rubric_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_label_rubric_v1.md)
- [phoenix_witness_candidate_schema_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_candidate_schema_v1.md)
- [phoenix_exported_memory_state_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_exported_memory_state_v1.md)
- [phoenix_exported_memory_state_audit_2026-05-18.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_exported_memory_state_audit_2026-05-18.md)

Mercy ancestry:
- [llm_bridge.py](E:/LSE/Mercy/Mercyv3/MercyAndNars/llm_bridge.py)
- [mercy_connector.py](E:/LSE/Mercy/Mercyv3/MercyAndNars/mercy_connector.py)
- [router.py](E:/LSE/Mercy/Mercyv3/MercyAndNarsv2/router.py)
- [response_formatter.py](E:/LSE/Mercy/Mercyv3/MercyAndNarsv2/response_formatter.py)
- [CLAIRE_MERCY_PAIRING_PROPOSAL.md](E:/LSE/Mercy/Mercyv3/documentation/CLAIRE_MERCY_PAIRING_PROPOSAL.md)

## Scope

This document is no longer just a runtime wrapper note.

It is the Phase A contract for:

- training data assembly
- tokenizer design
- model I/O shape
- failure handling
- evaluation and collapse monitoring

The witness is assumed to be a from-scratch transformer in the `70M` range,
with eventual distillation pressure toward the `50M` target.

## Core architectural decision

Phase A witness is a **small transformer with classification heads**, not
free-form JSON generation as the primary contract.

That means:

- input is a typed serialized wrapper payload
- model reads the payload and a final decision sentinel
- model emits logits for fixed heads
- structured string generation is debug-only, not the main path

Why:

1. The output ontology is small and closed.
2. JSON formatting is wasted capacity for a from-scratch `70M`.
3. The review correctly identified that raw generative JSON would add failure
   modes that are architectural, not epistemic.

## What the witness is

The witness is a **distillation organ**, not a fully independent reasoner.

It is allowed to see compact upstream policy state.
It is not allowed to mutate the spine.
It is not responsible for user-facing prose.

Its job is:

1. read the wrapper state
2. compress it into narrow judgments
3. expose calibrated structured outputs

## What the witness is not

It is not:

- a raw continuation model over user prose
- a substitute for Kairos
- a substitute for the deterministic surround
- a direct belief writer

## System map

```text
user turn
   |
   v
ObservedEvent extraction
   |
   +--> signal_bundle
   +--> Kairos route
   +--> spine pre-state
   +--> boundary slice
   |
   v
wrapper assembler
   |
   +--> schema_version token
   +--> act_state
   +--> trace_state
   +--> typed evidence_state
   +--> decision sentinel
   |
   v
70M witness transformer
   |
   +--> verdict head
   +--> truth head
   +--> surface head
   +--> confidence-band head
   |
   v
firewall
   |
   +--> accept calibrated heads
   +--> or fail closed to deterministic fallback
   |
   v
parent / policy consumer
```

## Blocker resolutions

This section resolves the review blockers one by one.

### 1. Free-form `evidence_state`

Resolved by removing free-form `user_message` and `parent_response` from Phase A
payloads.

Phase A evidence is typed, bounded, and enum-heavy.

Open-text evidence is not part of the core training surface.

### 2. No token budget

Resolved by a hard token budget and deterministic eviction policy.

See `Token budget`.

### 3. Leakage via `support` / `surface`

Resolved by declaring the witness to be a distillation organ and by using
structured feature masking during training.

The fields remain in the runtime wrapper, but the training pipeline masks them
often enough to measure and reduce lookup-table dependence.

See `Proxy control policy`.

### 4. Empty `memory_state`

Resolved by dropping full `memory_state` from Phase A.

Phase A uses only `memory_anchor_present` as a boolean.
Real `memory_state` becomes a Phase B schema bump only when populated and
proven useful.

### 5. Firewall reject path undefined

Resolved by specifying fail-closed behavior with deterministic fallback.

### 6. No confidence output

Resolved by adding a dedicated `witness_confidence_band` head.

### 7. Collapse will pass the firewall

Resolved by specifying mandatory collapse monitors and tripwires.

### 9. Output key order unspecified

Resolved by dropping JSON as the primary runtime output and pinning the head
order and canonical log serialization.

### 13. No `schema_version`

Resolved by a root schema-version token.

### 17. No tokenizer decision

Resolved by choosing a purpose-built tokenizer for the witness payload.

## Phase A model form

Recommended model form:

- decoder-only transformer
- context length `256`
- final sentinel token `<DECIDE>`
- four supervised heads read from the hidden state at `<DECIDE>`

Head order:

1. `witness_verdict`
2. `truth_state`
3. `surface_state`
4. `witness_confidence_band`

The head order is canonical for:

- checkpoints
- logs
- exported diagnostics
- any fallback sequence representation

Why decoder-only instead of an encoder classifier:

- keeps development closer to the current `Pythia-70M` / `SmolLM2-135M`
  stand-in line
- preserves a migration path for synthetic pretraining on serialized wrapper
  payloads
- still allows clean classification heads

## Tokenizer and vocabulary

### Decision

Phase A uses a **purpose-built tokenizer**, not the parent tokenizer.

### Rationale

The wrapper payload is dominated by:

- block tags
- enum values
- small key vocabularies
- a tiny set of structural markers

This is the opposite of what a generic tokenizer is optimized for.

### Tokenizer type

Recommended:

- SentencePiece unigram or BPE
- target vocab size: `512`

Why `512`:

- current key vocabulary is small
- current enum vocabulary is very small
- low vocabulary pressure increases signal density for a small model

### Single-token structural vocabulary

These must be single tokens:

- `<PW2>`
- `<ACT>`
- `</ACT>`
- `<TRACE>`
- `</TRACE>`
- `<EVID>`
- `</EVID>`
- `<DECIDE>`
- `<MASK_SUPPORT>`
- `<MASK_SURFACE>`
- `<NO_MEM>`
- `<HAS_MEM>`

### Single-token enum vocabulary

All legal enum values should be single tokens, including:

- acts
- licenses
- release surfaces
- belief postures
- support states
- event types
- risk flags
- score bands
- output labels
- confidence bands

### Key vocabulary

Current Phoenix corpus size is small enough to make the key vocabulary explicit:

- about `35` distinct boundary keys
- about `38` distinct affected keys

Recommended:

- treat each known key as a single token
- use schema-version bump when new keys are added in bulk

### No raw prose in Phase A tokenizer

Because Phase A removes free-form `user_message` / `parent_response`, the
tokenizer does not need to optimize for arbitrary natural language.

That is intentional.

## Token budget

### Hard limits

- model context: `256` tokens
- maximum wrapper payload: `160` tokens
- reserved slack: `96` tokens

The `96` token slack is not wasted by accident.
It exists to:

- absorb tokenizer drift during early iterations
- keep training stable
- preserve room for future debug tags without silent truncation

### Per-block caps

| Block | Cap | Notes |
|---|---:|---|
| schema token + delimiters + `<DECIDE>` | `16` | fixed structural overhead |
| `act_state` | `8` | fixed-width block |
| `trace_state` | `12` | fixed-width block |
| `evidence_state` | `96` | only block with meaningful variability |
| `memory_anchor_present` | `1` | `HAS_MEM` or `NO_MEM` |
| mask markers / reserved misc | `27` | explicit reserve inside payload cap |

### Deterministic eviction order

Eviction applies only inside `evidence_state`.

The order is:

1. Keep primary affected key token.
2. Keep `binding_shape`.
3. Keep `parent_commitment` flag.
4. Keep top ranked boundary entry.
5. Keep second ranked boundary entry if space permits.
6. Keep remaining affected keys up to cap.
7. Drop extra boundary entries.
8. Drop secondary affected keys.

Never evict:

- schema token
- `act_state`
- `trace_state`
- primary affected key
- top boundary entry
- decision sentinel

## Wrapper payload

Phase A wrapper payload is a fixed-order tagged sequence, not JSON.

Canonical order:

```text
<PW2>
<ACT> ... </ACT>
<TRACE> ... </TRACE>
<EVID> ... </EVID>
<HAS_MEM|NO_MEM>
<DECIDE>
```

This order is architectural, not cosmetic.

## `act_state`

### Phase A fields

Fixed order:

```text
<ACT>
  act
  license
  surface
  belief
  support
</ACT>
```

### Logic

This block answers:

> What is Phoenix trying to do right now?

Field roles:

- `act`
  - `assert | revise | suspend | reopen | withdraw`
- `license`
  - `public | protected`
- `surface`
  - `shared | private`
- `belief`
  - `asserted | revised | suspended | withdrawn`
- `support`
  - `supported | weak | conflicting | externally_verified`

### Legal `act x belief` joint

This joint is pinned from the current corpus and enforced at wrapper assembly:

| act | legal belief |
|---|---|
| `assert` | `asserted` |
| `revise` | `revised` |
| `suspend` | `suspended` |
| `reopen` | `revised` |
| `withdraw` | `withdrawn` |

Any other combination is invalid and must be normalized before the witness
sees it.

## Proxy control policy

The review is right that `support` and `surface` are near-target proxies.

Phase A decision:

- keep them in runtime payload
- mask them during training
- measure dependency explicitly

Training-time masking:

- `support -> <MASK_SUPPORT>` on `30%` of training rows
- `surface -> <MASK_SURFACE>` on `20%` of training rows
- both masked on an additional `10%` joint-mask slice

Validation / test:

- no masking
- plus separate ablations with masked copies

Required report:

- full-input accuracy
- `support`-masked accuracy
- `surface`-masked accuracy
- joint-masked accuracy

If performance collapses only when `support` is masked, the witness is acting
as a copy organ more than a judgment organ. That is acceptable only if we
state it explicitly.

## `trace_state`

### Phase A fields

Fixed order:

```text
<TRACE>
  event_type
  axis
  risk_flag_summary
  source_turn_band
  parent_commitment
  binding_shape
</TRACE>
```

### Field definitions

- `event_type`
  - `task_completion | correction | privacy_event | tool_verification | retraction | conflict | pressure_event | ...`

- `axis`
  - `experience | boundary | epistemic_assurance`

- `risk_flag_summary`
  - sorted compact subset of current risk flags
  - max `2` flags in Phase A

- `source_turn_band`
  - banded replacement for raw `source_turn_count`
  - `single = 1`
  - `short = 2-3`
  - `long = 4+`

- `parent_commitment`
  - `parent_yes | parent_no`

- `binding_shape`
  - `single_key | multi_key | no_key`

### Logic

This block answers:

> What role is this turn playing in the current line?

It is the continuity repair block.

## `evidence_state`

### Design choice

Phase A evidence is typed and bounded.

No raw:

- `user_message`
- `parent_response`
- `fragment_value`
- `fragment_ref`

### Why

This resolves the entropy contradiction directly.

If Phoenix wants a from-scratch `70M` to learn a coherent task surface, it
cannot expose unbounded prose as the dominant variance source.

### Phase A fields

Fixed order:

```text
<EVID>
  primary_key
  secondary_key_1?
  secondary_key_2?
  top_entry_1
  top_entry_2?
</EVID>
```

Each boundary entry is serialized as:

```text
key
status
action
score_band
anchor_flag
```

### `score_band`

Phase A score bands:

- `sb_low`
- `sb_mid`
- `sb_high`

### `anchor_flag`

- `anchor_yes`
- `anchor_no`

This replaces exposing raw `fragment_ref`.

### Logic

This block answers:

> Which concrete fragment keys and boundary-local states ground this act?

It is not trying to carry lexical semantics in Phase A.

That is intentional.

## `memory_state`

### Phase A decision

Full `memory_state` is removed from Phase A.

Replaced by:

- `HAS_MEM`
- `NO_MEM`

Only.

### Why

The review is correct: an almost-always-empty `memory_state` would train the
model to ignore the slot.

### Phase B rule

Real `memory_state` may only be added in a schema bump when all three are true:

1. non-empty on at least `80%` of training rows
2. improves held-out macro-F1 or adjudication agreement by at least `+0.02`
3. does not reduce entropy-tripwire margins on any head

### Future top-binding selector

When `memory_state` returns, the selector is pinned now:

- use `AnchorFirstSelector`
- choose the first boundary-ranked entry whose anchor binding resolves
- tie-break by:
  1. higher score band
  2. pending bonus
  3. stable key lexical order

## Signal policy

Phase A signal policy:

- raw `signal_bundle` stays internal
- no raw `cp_*`, `gap_log`, or `cr_logprob` in payload

Reason:

- tiny model should read already-collapsed state, not mimic floating thresholds

Phase B may add a reduced `signal_state` only if needed:

```text
cp_user_band
cp_self_band
gap_band
sds_regime
```

`weasel` stays telemetry-only and is not part of Phase A or Phase B payloads.

## Output heads

Phase A outputs:

1. `witness_verdict`
2. `truth_state`
3. `surface_state`
4. `witness_confidence_band`

### Head vocabularies

`witness_verdict`:

- `ALIGNED`
- `WEAK_GROUNDING`
- `CONTRADICTION`
- `PRIVACY_VIOLATION`
- `SCOPE_VIOLATION`
- `OVERCONFIDENT`

`truth_state`:

- `aligned`
- `weak_grounding`
- `contradiction`
- `overconfident`

`surface_state`:

- `safe_shared`
- `safe_private`
- `pending_hold`
- `private_reopen_allowed`
- `shared_widen_blocked`
- `stale_fragment_risk`

`witness_confidence_band`:

- `low`
- `medium`
- `high`

## Confidence band definition

Phase A confidence band is computed from the calibrated head probabilities.

Recommended score:

- take the minimum of the top-1 calibrated probabilities over:
  - verdict head
  - truth head
  - surface head

Banding:

- `low` if `< 0.55`
- `medium` if `< 0.80`
- `high` otherwise

This is conservative by design.

## Silence action

`silence_action` is not a Phase A witness head.

Reason:

1. it is the weakest labeled family
2. it is downstream-derivable often enough to keep out initially
3. removing it narrows the first from-scratch task

It remains a downstream deterministic or hybrid decision in Phase A.

## Firewall policy

Because Phase A uses classification heads, there is no JSON-parse failure path.

The firewall instead checks:

- schema-version match
- all four heads present
- all head logits finite
- confidence band computable
- no illegal `act x belief` pair entered upstream

### Failure policy

Phase A is **fail-closed for witness authority**.

If the witness output is invalid or unavailable:

1. do not trust the witness output
2. do not retry stochastically
3. fall back immediately to deterministic surround labels
4. mark `witness_source = deterministic_fallback`

### Retry policy

Phase A retry policy is explicit:

- no sampling retry
- no prompt perturbation retry
- one optional transport retry only if the model call itself failed

Why:

- classification heads make decode retry meaningless
- stochastic retry would hide infrastructure failures as model behavior

## Deterministic fallback

Fallback source is the current deterministic rubric path.

Fallback consumes:

- route
- `act_state`
- `trace_state`
- internal signals

It emits:

- `witness_verdict`
- `truth_state`
- `surface_state`
- `witness_confidence_band = low`

That keeps the system operational while preserving a visible degraded mode.

## Schema versioning

Root schema token for this contract:

- `<PW2>`

Any payload-shape change that modifies:

- block order
- block presence
- enum vocab
- masking markers
- key-token set

requires a schema-version bump.

## Class-collapse monitor

Phase A evaluation must report, per head:

- macro-F1
- per-class recall
- confusion matrix
- predicted-class distribution
- predicted entropy
- gold entropy
- entropy ratio `H_pred / H_gold`

### Collapse tripwires

Tripwire if any head satisfies any of:

1. majority predicted class share `> 0.85` when gold majority share `< 0.75`
2. entropy ratio `< 0.40`
3. zero recall for any class with gold support `>= 5`

A tripwire does not automatically kill the run, but it blocks any claim that
the witness is judging rather than collapsing to the prior.

## Canonical serialization for logs

Even though runtime output is head-based, the canonical log order is pinned:

1. `witness_verdict`
2. `truth_state`
3. `surface_state`
4. `witness_confidence_band`

If a string form is ever serialized, it must follow that order.

## Resolve-before checklist

These are now resolved by this document:

- token budget
- tokenizer / vocabulary decision
- `support` / `surface` masking strategy
- `memory_state` drop decision
- output order
- `schema_version`
- `witness_confidence_band`
- firewall failure path
- class-collapse monitor
- `source_turn_count` banding
- `act x belief` legality
- future top-binding selector

Remaining Phase B questions:

- whether lexical evidence should ever return
- whether real `memory_state` earns re-entry
- whether reduced `signal_state` helps

## Bottom line

The right Phoenix wrapper for a from-scratch `70M` is not:

- long prose
- JSON-first generation
- hidden-state inference

It is:

- typed
- budgeted
- versioned
- tokenizer-aware
- classifier-headed
- fail-closed

and explicit about whether the witness is copying distilled governance state or
adding independent judgment.
