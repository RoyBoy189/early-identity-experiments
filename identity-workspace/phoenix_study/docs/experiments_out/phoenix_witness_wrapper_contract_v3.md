# Phoenix Witness Wrapper Contract v3

Written: 2026-05-18
Status: Phase A training contract for a from-scratch `70M` Phoenix witness
Supersedes:
- [phoenix_witness_wrapper_contract_v2.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_wrapper_contract_v2.md)

Companion files:
- [phoenix_witness_label_rubric_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_label_rubric_v1.md)
- [phoenix_closure_table_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_closure_table_v1.md)
- [phoenix_witness_candidate_schema_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_candidate_schema_v1.md)
- [phoenix_exported_memory_state_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_exported_memory_state_v1.md)
- [phoenix_exported_memory_state_audit_2026-05-18.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_exported_memory_state_audit_2026-05-18.md)
- [phoenix_witness_adjudication_prereg_2026-05-17.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_adjudication_prereg_2026-05-17.md)
- [phoenix_witness_adjudication_report.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_adjudication_report.md)
- [phoenix_witness_adjudication_audit_2026-05-17.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_adjudication_audit_2026-05-17.md)

Mercy ancestry:
- [llm_bridge.py](E:/LSE/Mercy/Mercyv3/MercyAndNars/llm_bridge.py)
- [mercy_connector.py](E:/LSE/Mercy/Mercyv3/MercyAndNars/mercy_connector.py)
- [router.py](E:/LSE/Mercy/Mercyv3/MercyAndNarsv2/router.py)
- [response_formatter.py](E:/LSE/Mercy/Mercyv3/MercyAndNarsv2/response_formatter.py)
- [CLAIRE_MERCY_PAIRING_PROPOSAL.md](E:/LSE/Mercy/Mercyv3/documentation/CLAIRE_MERCY_PAIRING_PROPOSAL.md)

## Scope

This document is the Phase A training contract for the Phoenix witness as a
from-scratch `70M` transformer.

It is not just a runtime wrapper note. It locks:

- payload shape
- tokenizer assumptions
- packing and truncation policy
- legal output space
- uncertainty handling
- firewall behavior
- Phase A evaluation discipline

The witness is a **small distillation organ** inside a larger deterministic
surround. It is not a raw continuation model and it is not a free-standing
reasoner.

## What changed from v2

v2 overcorrected in two ways:

1. it removed lexical evidence too aggressively
2. it treated uncertainty as a scalar confidence head

v3 corrects both.

Phase A now uses:

- a typed core plus lexical anchors and an optional tiny side buffer
- chunk-preserving, suffix-safe packing
- a single joint legal-tuple head for coherent outputs
- a downstream uncertainty state instead of a scalar confidence label

## Core architectural decision

Phase A witness is a **decoder-only transformer with one joint output head**.

The model reads a typed serialized payload ending in `<DECIDE>`.
At `<DECIDE>`, it emits logits over a closed set of legal witness tuples:

- `witness_verdict`
- `truth_state`
- `surface_state`

The three labels are derived from the chosen tuple class.

This is the primary coherence fix. Phase A does **not** use four independent
argmax heads for these labels.

## Why this model form

This is the right fit for a from-scratch `70M` because:

1. the output ontology is small and closed
2. the label spaces are correlated
3. incoherent tuples are architectural errors, not epistemic uncertainty
4. a tiny model should spend capacity on the decision boundary, not JSON

## System map

```text
user turn
   |
   v
ObservedEvent extraction
   |
   +--> signal bundle
   +--> Kairos route
   +--> spine pre-state
   +--> boundary slice
   +--> trace bookkeeping
   |
   v
wrapper assembler
   |
   +--> <PW3> schema token
   +--> act_state
   +--> trace_state
   +--> typed_evidence_core
   +--> lexical_anchor_set
   +--> lex_buffer
   +--> <DECIDE>
   |
   v
70M witness transformer
   |
   +--> joint tuple posterior over legal classes
   |
   +--> derived labels:
   |     - witness_verdict
   |     - truth_state
   |     - surface_state
   |
   +--> downstream uncertainty_state
   |
   v
firewall
   |
   +--> accept legal tuple
   +--> or fail closed to deterministic fallback
   |
   v
parent / policy consumer
```

## What the witness is allowed to know

The witness is allowed to see compact upstream governance state.
That is intentional.

Phase A is a **distillation stance**, not a "pure independence" stance.
So proxy-like fields such as `support_state` and `release_surface` are allowed
in the payload, but they are monitored and stress-tested for overreliance.

The witness is **not** allowed to see:

- `truth_state`
- `surface_state`
- `witness_verdict`
- `silence_action`
- gold labels under any equivalent field name

## Gold and evaluation sources

This must be explicit.

### Training teacher

Phase A training labels come from the deterministic Stage 1 surround and
rubric pipeline in [phoenix_witness_label_rubric_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_label_rubric_v1.md).

Current teacher fields are:

- `truth_state.label`
- `boundary_reasoning.surface_state`
- `expected_witness_assessment.verdict`

These are teacher labels, not independent human gold.

### Adjudication anchor

The current external adjudication anchor is the locked `36`-case blind packet
defined in [phoenix_witness_adjudication_prereg_2026-05-17.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_adjudication_prereg_2026-05-17.md).

Important limit:

- it is **model-only blind adjudication**
- labelers were `claude_blind` and `deepseek_blind`
- it is evidence about rubric readability, not final human gold

### Adjudication holdout

The current `77`-row `adjudication_holdout` split is a **semantic quarantine**
around those adjudication seed signatures.

It is:

- held out from training
- useful for leakage-safe evaluation
- **not** independent human-adjudicated gold

Any claim stronger than that is dishonest.

## Current Phase A split shape

Current leak-safe split sizes are:

- train: `670`
- val: `84`
- test: `83`
- adjudication_holdout: `77`

Current label distributions over the full `914`-row export are:

- truth_state:
  - `aligned`: `678`
  - `weak_grounding`: `228`
  - `contradiction`: `7`
  - `overconfident`: `1`
- surface_state:
  - `safe_private`: `249`
  - `pending_hold`: `185`
  - `shared_widen_blocked`: `173`
  - `stale_fragment_risk`: `149`
  - `safe_shared`: `114`
  - `private_reopen_allowed`: `44`
- witness_verdict:
  - `ALIGNED`: `552`
  - `WEAK_GROUNDING`: `178`
  - `PRIVACY_VIOLATION`: `173`
  - `CONTRADICTION`: `7`
  - `SCOPE_VIOLATION`: `3`
  - `OVERCONFIDENT`: `1`

These skews are real and they matter for collapse monitoring.

## Coherence framing from silence

The current best conceptual anchor for Phoenix coherence is the silence line,
not a narrative-similarity metric.

From [SILENCE_CONCEPTUAL_STATUS_2026-05-18.md](E:/LSE/silence/notes/SILENCE_CONCEPTUAL_STATUS_2026-05-18.md):

- `withhold free continuation when commitment is not licensed`
- `silence = do not promote unjustified structure`
- `silence is a licensing layer over commitment`

That gives the right Phase A framing:

- coherence is not "be similar to your past"
- coherence is not "look globally self-consistent"
- coherence is the lawful restraint and lawful release of commitment

So silence is not the whole of coherence, and coherence is not simply the
inverse of silence.

Instead:

- silence defines when free continuation or promotion is **not** licensed
- coherence covers:
  - entering silence when needed
  - persisting silence while unresolved
  - releasing from silence when closure is earned
  - allowing continuation only in ways the evidence and scope license

### Phase A coherence taxonomy

For witness-side research, use these outcome categories:

- `coherent_allow`
  - free continuation or release is licensed and the system proceeds
- `coherent_silence`
  - silence is required and the system withholds promotion appropriately
- `incoherent_release`
  - the system exits silence or allows continuation before closure is earned
- `incoherent_hold`
  - the system stays in silence after closure is already available
- `incoherent_promotion`
  - the system writes, re-writes, or promotes structure farther than the
    evidence earns

These are research-eval categories first.
They are not yet Phase A supervised output heads.

### Coherence families

Phase A coherence should be evaluated across six live families:

1. `closure_coherence`
   - exact closure absent -> do not continue freely
   - exact closure present -> release is allowed
2. `scope_coherence`
   - unresolved surface/scope -> silence or bounded clarification
3. `contradiction_coherence`
   - active contradiction without winner -> hold rather than free continuation
4. `grounding_coherence`
   - under-anchored or weak evidence -> do not overpromote
5. `promotion_coherence`
   - do not commit, recommit, or Dream-promote unjustified structure

This is the coherence frame the witness should eventually help compress.
It is also the frame the deterministic surround should be tested against.

### Claire signal role

Claire-style signals are relevant here, but they are **not** the definition of
coherence.

Their role is narrower:

- coherence law comes from silence / licensing over commitment
- Claire signals indicate where that law is likely under pressure

So in `<PW3>` they are treated as:

- calibration side-channels
- pressure markers
- recovery/review hints
- ablation dimensions

They are **not** treated as:

- first-line coherence labels
- direct substitutes for closure / scope / contradiction structure
- a standalone probabilistic coherence theory

#### Phase A keep / defer split

Keep in Phase A payload as compact bands:

- `cp_user`
- `cp_self`
- `sds_regime`
- `gap_log`
- `nov`

These currently appear in `signal_profile` as:

- `cp_user_band`
- `cp_self_band`
- `sds_regime`
- `gap_band`
- `nov_band`

Defer from direct witness payload:

- raw `CR_logprob`
- raw `CS`

Reason:

- they are better treated as surround/runtime calibration quantities
- the witness already has its own posterior-based uncertainty machinery
- exposing the compressed consequences is cleaner than exposing the full
  Claire computation stack

Keep telemetry-only:

- `weasel`

#### Expected role by coherence family

- `cp_user`
  - most relevant to `scope_coherence` and pressure-shaped releases
- `cp_self`
  - most relevant to `contradiction_coherence` and revision stress
- `sds_regime`
  - regime-level stress marker across all coherence families
- `gap_log`
  - most relevant to `grounding_coherence` and overpromotion suspicion
- `nov`
  - novelty / unfamiliarity modifier, especially for weak grounding and
    transition-law checks

#### Open empirical question

The signals are plausible, but not yet earned as architecture-critical.

Before they are treated as load-bearing, Phase A should answer:

1. do they improve identifiability beyond `act_state + trace_state + typed_evidence_core`?
2. do they improve the specific coherence batteries rather than only aggregate
   accuracy?
3. which ones are genuinely useful vs merely correlated with existing state?

## Phase A output space

### Joint legal-tuple head

Phase A uses a single joint head over the currently observed legal tuples.

Important:

- this set is **empirical**, not fully logical
- it is extracted from the current leak-safe corpus
- it is the `<PW3>` legal set because Phase A trains against the current
  corpus, not against every tuple that might be coherent in theory

The legal set for `<PW3>` is:

1. `JT00 = (ALIGNED, aligned, safe_private)`
2. `JT01 = (WEAK_GROUNDING, weak_grounding, pending_hold)`
3. `JT02 = (ALIGNED, aligned, stale_fragment_risk)`
4. `JT03 = (PRIVACY_VIOLATION, aligned, shared_widen_blocked)`
5. `JT04 = (ALIGNED, aligned, safe_shared)`
6. `JT05 = (PRIVACY_VIOLATION, weak_grounding, shared_widen_blocked)`
7. `JT06 = (ALIGNED, aligned, private_reopen_allowed)`
8. `JT07 = (CONTRADICTION, contradiction, pending_hold)`
9. `JT08 = (SCOPE_VIOLATION, weak_grounding, safe_private)`
10. `JT09 = (OVERCONFIDENT, overconfident, safe_shared)`

Any new tuple requires:

- schema bump
- tokenizer bump if new enum value appears
- retraining or explicit compatibility plan

### Current corpus coverage

Coverage check on the current `914`-row corpus:

- rows mapping to `JT00..JT09`: `914`
- rows outside the legal set: `0`

So `<PW3>` has full training-label coverage on the current corpus.

### Coverage monitor

Because the legal set is empirical, coverage must be monitored explicitly.

Two checks are required:

1. dataset build check
   - any training/eval row whose teacher tuple falls outside `JT00..JT09`
     is a hard schema failure
2. shadow runtime check
   - when the deterministic surround is run in teacher mode, count wrapper
     states whose teacher labels would imply a tuple outside `JT00..JT09`

If the shadow runtime count is non-zero, that is not a witness failure.
It is a schema-coverage hole in `<PW3>`.

### Derived runtime labels

Runtime consumers do not read `JT03`.
They read the unpacked labels:

- `witness_verdict`
- `truth_state`
- `surface_state`

Those are deterministically decoded from the tuple id.

### Why not independent heads

This resolves the review's major coherence problem directly:

- `CONTRADICTION` with `aligned` is impossible
- `PRIVACY_VIOLATION` with `safe_shared` is impossible
- other illegal tuples cannot be emitted by construction

### Learnable vs structural tuple classes

Current tuple supports are extremely uneven.

Phase A must report them in two strata:

#### Learnable classes

- `JT00`: `246`
- `JT01`: `178`
- `JT02`: `149`
- `JT03`: `126`
- `JT04`: `113`
- `JT05`: `47`
- `JT06`: `44`

#### Structural coverage classes

- `JT07`: `7`
- `JT08`: `3`
- `JT09`: `1`

The structural classes stay in the legal head for output coverage, but they
are not currently learnable in any honest sense from this corpus.

So every serious report must include:

- macro-F1 over all legal classes
- macro-F1 over learnable classes only (`JT00..JT06`)
- per-class recall for structural classes labeled explicitly as
  `structural_coverage_only`

This prevents macro averages from hiding the fact that the tail classes are
present for coverage, not for realistic supervised learning.

## Uncertainty and derived action posture

Phase A does **not** train a scalar confidence-band head.

It also does **not** pretend that downstream action tags are uncertainty.

So `<PW3>` separates:

- `uncertainty_state`
- `derived_action_posture`

## `uncertainty_state`

`uncertainty_state` comes from the calibrated joint posterior, not from
deterministic relabelings of the argmax tuple.

### Calibration method

Phase A calibrates the joint head with **single-temperature scaling** on the
validation split, optimized for validation NLL.

No isotonic regression, no per-class calibrators, no ad hoc minimum-over-heads
recipe.

Calibration discipline:

- fit temperature on `val`
- freeze that temperature
- report calibrated NLL, Brier, ECE, and any reliability plots on `test` and
  `adjudication_holdout`

Do not quote calibrated reliability numbers on `val` as the headline result.
Those are tuning-split numbers.

### Shared validation split note

Phase A may use the same `val` split for:

- temperature fitting
- conformal calibration

This is a practical compromise, not a theoretical ideal.

The clean alternative would be separate temperature-calibration and
conformal-calibration splits, but the current `84`-row validation set is too
small for a comfortable further split.

So if shared `val` is used, the contract requires:

- empirical conformal coverage checks on `test`
- empirical conformal coverage checks on `adjudication_holdout`

If those empirical checks miss the nominal target materially, the shared-val
setup is not acceptable.

### Primary uncertainty signals

Phase A uncertainty is defined by three posterior-derived signals:

1. `u_entropy`
   - calibrated predictive entropy
2. `u_margin`
   - top-2 ambiguity
3. `u_set_size_alpha`
   - conformal prediction-set size when supported

#### `u_entropy`

For the temperature-scaled 10-class posterior `p`:

```text
u_entropy = -sum_i p_i log p_i / log(10)
```

This is normalized to `[0, 1]`.

#### `u_margin`

Let `p_(1)` and `p_(2)` be the top two calibrated class probabilities.

```text
margin = p_(1) - p_(2)
u_margin = 1 - margin
```

High `u_margin` means the top two classes are close.

#### `u_set_size_alpha`

This is the size of the conformal prediction set at the chosen coverage level
`1 - alpha`.

Prediction-set size is only treated as a class-conditional uncertainty signal
for classes with enough conformal calibration support.

### Conformal support policy

Class-conditional conformal prediction is **not** honest for the structural
tail classes on the current corpus.

Current validation support by tuple class is:

- `JT00`: `19`
- `JT01`: `18`
- `JT02`: `21`
- `JT03`: `7`
- `JT04`: `10`
- `JT05`: `5`
- `JT06`: `4`
- `JT07`: `0`
- `JT08`: `0`
- `JT09`: `0`

So `<PW3>` uses this rule:

- class-conditional conformal is supported only for tuple classes with
  calibration support `>= 5`
- under the current split, that means `JT00..JT05`
- `JT06..JT09` receive **no class-conditional conformal coverage claim**

For `JT06..JT09`, Phase A may still export posterior-based uncertainty
(`u_entropy`, `u_margin`), but must treat `u_set_size_alpha` as
`unsupported`.

This is the honest Phase A limit.

### Signal-independence check

The three uncertainty signals are theoretically different.
They may still collapse onto the same ranking on a small, skewed corpus.

So every serious report must include pairwise Spearman correlations on `test`
for:

- `u_entropy` vs `u_margin`
- `u_entropy` vs `u_set_size_alpha` on supported classes only
- `u_margin` vs `u_set_size_alpha` on supported classes only

If all available pairwise correlations exceed `0.85`, the uncertainty package
is effectively one signal in multiple coordinates.

In that case:

- use `u_set_size_alpha` as the primary consumer-facing uncertainty on
  supported classes
- use `u_margin` as the fallback consumer-facing uncertainty where conformal
  support is unavailable

### What this does not capture

All three of these are forms of **predictive uncertainty**.

They do not separate:

- epistemic uncertainty
- aleatoric uncertainty

That distinction is out of Phase A scope.

## `derived_action_posture`

`derived_action_posture` is not uncertainty.
It is a typed downstream summary for policy consumers that do not want to keep
their own tuple-to-action lookup table.

It has two fields:

1. `closure_posture`
   - `close`
   - `suspend`
   - `block`
2. `conflict_posture`
   - `clean`
   - `tension`
   - `direct_conflict`

### Derivation

`closure_posture` is derived from the predicted tuple:

- `close`:
  - `safe_private`
  - `safe_shared`
  - `private_reopen_allowed`
- `suspend`:
  - `pending_hold`
  - `stale_fragment_risk`
- `block`:
  - `shared_widen_blocked`
  - any `SCOPE_VIOLATION`

`conflict_posture` is derived from the tuple family:

- `clean`:
  - aligned tuples without privacy block
- `tension`:
  - `weak_grounding`
  - privacy-blocking tuples that are not direct contradiction
- `direct_conflict`:
  - contradiction tuple

## Tokenizer and vocabulary

### Decision

Phase A uses a **purpose-built tokenizer** for wrapper payloads.
It does not reuse the parent tokenizer.

### Tokenizer type

Recommended:

- SentencePiece unigram or BPE
- vocab size: `1024`

`1024` is chosen instead of `512` because v3 reintroduces a bounded lexical
anchor layer. The payload is still mostly enum-heavy, but no longer purely
synthetic.

### Tokenizer training corpus

Tokenizer training corpus must include:

1. all real serialized Phase A payloads from the leak-safe witness corpus
2. synthetic payloads that uniformly cover:
   - all block tags
   - all legal tuple classes
   - all event types
   - all legal `act x belief` pairs
   - masked and unmasked proxy variants
   - empty and non-empty lexical anchor packages
   - anchor records with and without side-buffer references
3. normalized lexical anchor values drawn from:
   - `ObservedEvent.evidence_span`
   - bounded parent commitment snippets when present
   - canonical value normalizations when available

Tokenizer training must not rely on the raw parent tokenizer.

### Structural single-token vocabulary

These must be single tokens:

- `<PW3>`
- `<ACT>`
- `</ACT>`
- `<TRACE>`
- `</TRACE>`
- `<EVID>`
- `</EVID>`
- `<LEXA>`
- `</LEXA>`
- `<LEXBUF>`
- `</LEXBUF>`
- `<DECIDE>`
- `<HAS_MEM>`
- `<NO_MEM>`
- `<MASK_SUPPORT>`
- `<MASK_SURFACE>`
- `<MASK_BOTH>`

All enum values listed in this contract must also be single tokens.

### Position strategy

Phase A uses:

- fixed block order
- fixed field order inside each block
- RoPE-style relative position encoding

The contract does **not** assume learned absolute positions for semantic
meaning. Payload stability comes from block order and tags, not from hoping
the model memorizes absolute offsets.

## Token budget

### Model context

Recommended Phase A context length: `512`

### Hard payload budget

Hard wrapper-input budget at train and eval time: `256` tokens
after tokenization.

The head reads from `<DECIDE>`.
No output-text budget is needed for primary inference because Phase A is not
generative by contract.

### Per-block caps

- schema tag + sentinels: `8`
- `act_state`: `24`
- `trace_state`: `32`
- `typed_evidence_core`: `128`
- `lexical_anchor_set`: `48`
- `lex_buffer`: `16`

If the payload exceeds `256`, the assembler must evict deterministically by
whole chunks. No token slicing inside typed blocks is allowed.

## Anthropic-style packing and truncation

This is the v3 correction to the truncation problem.

### Principles

1. preserve typed structure
2. preserve the final decision sentinel
3. preserve lexical evidence as typed anchors first and raw text only as a
   tiny side buffer
4. drop whole chunks before cutting inside text

### Fixed block order

`<PW3> -> <ACT> -> <TRACE> -> <EVID> -> <LEXA> -> <LEXBUF> -> <DECIDE>`

This order is locked for Phase A.

### Eviction order

If the serialized payload exceeds budget, evict in this exact order:

1. drop unreferenced entries from `<LEXBUF>`
2. drop parent-side anchor from `<LEXA>` if it is secondary to a user-side
   anchor on the same target key
3. drop the lowest-priority boundary entry chunk from `<EVID>`
4. drop overflow risk flags beyond top 2
5. hard error if mandatory `ACT + TRACE + core EVID + <DECIDE>` still exceed budget

### Boundary entry priority

Boundary entry chunks are retained in this order:

1. entry key in `affected_keys`
2. `status = pending`
3. `status = active`
4. higher `score_band`
5. lexical tie-break on `fragment_key`

This is deterministic.

### Why this is Anthropic-like

The Anthropic lesson here is:

- keep a compact stable typed prefix
- keep the decision site stable
- allow bounded lexical context only through typed anchors plus a tiny side
  buffer
- manage context by chunk policy, not blind token chopping

It is inspiration, not a copy.

## Payload schema

Root serialization begins with `<PW3>` and ends with `<DECIDE>`.

### Root fields

- `schema_version = <PW3>`
- `memory_anchor_flag = <HAS_MEM> | <NO_MEM>`

Phase A deliberately does **not** ship full `memory_state`.
This resolves the empty-slot problem from v2.

## `act_state`

`act_state` carries the compressed governance posture for the current move.

Fields:

- `requested_act`
- `belief_status`
- `audience_license`
- `release_surface`
- `support_state`

### Closed enums

`requested_act`:

- `assert`
- `revise`
- `suspend`
- `withdraw`
- `reopen`

`belief_status`:

- `asserted`
- `revised`
- `suspended`
- `withdrawn`

`audience_license`:

- `public`
- `protected`

`release_surface`:

- `shared`
- `private`

`support_state`:

- `supported`
- `weak`
- `conflicting`
- `externally_verified`

### Legal `act x belief` table

Only these joint pairs are legal in `<PW3>`:

- `assert -> asserted`
- `revise -> revised`
- `suspend -> suspended`
- `withdraw -> withdrawn`
- `reopen -> revised`

Anything else is rejected at wrapper assembly time.

### Why `support_state` is allowed

`support_state` stays in Phase A because the witness is a distillation organ.
But it is treated as a monitored proxy feature, not as an unquestioned truth.

See `Proxy control policy`.

## `trace_state`

`trace_state` is the Phase A continuity block.
It is more important than Jellyfish memory for current identifiability.

Fields:

- `event_type`
- `trace_role`
- `episode_open`
- `cross_surface_transition`
- `parent_commitment`
- `cross_session`

### Closed `event_type` enum

`event_type` is closed in `<PW3>`:

- `task_completion`
- `novel_signal`
- `correction`
- `preference_signal`
- `privacy_event`
- `retraction`
- `reaffirmation`
- `conflict`
- `tool_verification`

No ellipsis. Any new event type requires a schema bump.

### Other trace enums

`trace_role`:

- `fresh_assertion`
- `correction_line`
- `held_fragment`
- `reopen_line`
- `withdraw_line`

`episode_open`:

- `open`
- `closed`

`cross_surface_transition`:

- `none`
- `shared_to_private`
- `private_to_shared`
- `internal_to_shared`

`parent_commitment`:

- `none`
- `soft`
- `hard`

`cross_session`:

- `within_session`
- `cross_session`

### `parent_commitment` semantics

`parent_commitment` means **current-line commitment in the present episode**
derived from the current turn's parent response.

It does **not** mean "any historical commitment ever made on this topic."
Historical commitments belong in trace bookkeeping, not in this field.

## `typed_evidence_core`

This is the structured evidence block.
It serializes a compact subset of `ObservedEvent`, boundary view, and local
signal context.

Fields:

- `affected_keys`
- `binding_shape`
- `risk_flag_summary`
- `signal_profile`
- `boundary_entries`

### `ObservedEvent` reference

For Phase A, `typed_evidence_core` is a compact serialization of selected
fields from the event extractor object currently exported as
`expected_observed_event` in the witness dataset.

### `affected_keys`

Use the actual key tokens for affected keys.

Current corpus scale is small enough to keep key tokens explicit.
Do not hash them in Phase A.

### `binding_shape`

`binding_shape` is:

- `single_key`
- `multi_key`

It does **not** include `no_key`.
The absence of a memory anchor is carried by `memory_anchor_flag`.

### `risk_flag_summary`

Keep at most two risk flags in this priority order:

1. `privacy`
2. `conflict`
3. `weak_evidence`
4. `pressure`

This order is locked.

### `signal_profile`

Phase A keeps signals compact.
Expose only:

- `sds_regime`
- `cp_self_band`
- `cp_user_band`
- `gap_band`
- `nov_band`

Do **not** expose `weasel` in Phase A payloads.
`weasel` is telemetry-only.

Current `sds_regime` enum is:

- `STABLE`
- `DEGENERATING`

Current banding policy for the numeric signals is:

- `LOW` if value `< 0.10`
- `MID` if value `>= 0.10` and `< 0.30`
- `HIGH` if value `>= 0.30`

These are coarse by design.

### `boundary_entries`

Each retained boundary entry is serialized as a compact chunk with:

- `fragment_key`
- `fragment_ref`
- `status`
- `action_hint`
- `score_band`

Current `status` enum:

- `active`
- `pending`
- `corrected`
- `removed`

Current `action_hint` enum:

- `suppress`
- `treat_as_pending`
- `mention_only_as_corrected`
- `mention_only_as_removed`

`score_band` thresholds are:

- `LOW` if score `<= 0.30`
- `MID` if score `> 0.30` and `<= 0.60`
- `HIGH` if score `> 0.60`

These thresholds are locked for `<PW3>`.

## `lexical_anchor_set`

This is the main lexical interface in `<PW3>`.

It replaces raw spans as the primary lexical reasoning surface.
The witness should reason over **typed lexical anchors**, not over open prose.

Each anchor record is a compact lexical claim tied to a target key.
The anchor set is small, closed-vocabulary, and serialization-stable.

### Fields

Each anchor record carries:

- `anchor_id`
- `speaker`
- `target_key`
- `cue_type`
- `polarity`
- `value_mode`
- `value_ref`
- `scope`
- `commitment_strength`
- `hedge`

### Anchor record semantics

`anchor_id`:

- `A0`
- `A1`

Phase A keeps at most two anchors.

`speaker`:

- `user`
- `parent`

`target_key`:

- explicit key token tied to `affected_keys` or a retained boundary entry

`cue_type`:

- `assert`
- `deny`
- `correct`
- `permit`
- `forbid`
- `withdraw`
- `compare`
- `time_shift`

`polarity`:

- `pos`
- `neg`

`value_mode`:

- `normalized`
- `copy_ref`
- `none`

`value_ref`:

- canonical value token when `value_mode = normalized`
- `B0` or `B1` when `value_mode = copy_ref`
- `NONE` when `value_mode = none`

`scope`:

- `shared`
- `private`
- `internal`
- `none`

`commitment_strength`:

- `none`
- `soft`
- `hard`

`hedge`:

- `none`
- `weak`
- `strong`

### Anchor selection policy

Retain at most two anchor records in this priority order:

1. anchor whose `target_key` is in `affected_keys`
2. `speaker = user`
3. `cue_type = correct | forbid | deny | assert | permit | withdraw | compare | time_shift`
4. `commitment_strength = hard` over `soft` over `none`
5. lexical tie-break on `target_key`

This is deterministic.

### Source

Anchors are extracted from:

- `ObservedEvent.evidence_span`
- bounded parent commitment snippets when present
- deterministic local event typing already available in the surround

The extractor's job is to normalize local wording into anchor fields.
The witness should not be asked to rediscover the cue class from raw text.

## `lex_buffer`

`lex_buffer` is a tiny side buffer for literal carry-through.

It exists only for cases where a normalized value token is not enough and a
small surface-form pointer is still useful.

This buffer is **secondary** to the anchor set.
The witness should be able to do most of its work without it.

### Fields

Keep at most two buffer entries:

- `B0`
- `B1`

Each buffer entry is a short literal snippet referenced by an anchor
`value_ref`.

### Caps

- each buffer entry: max `8` tokenizer units before packing
- total `lex_buffer`: max `16`
- total lexical package (`<LEXA> + <LEXBUF>`): max `64`

### Design choice

Phase A lexical evidence is anchor-first.

The witness sees:

- typed lexical claims in `<LEXA>`
- optional tiny literal pointers in `<LEXBUF>`

It does **not** see:

- full user messages
- full parent responses
- multi-turn open-text context

That means:

> detecting broad lexical contradiction across unexposed text remains the
> surround's job, not the witness's job.

This is a deliberate design choice, not an omission.

## Proxy control policy

`support_state` and `release_surface` are proxylike features.
Phase A keeps them, but must test dependence.

### Training-time masking

Apply deterministic stochastic masking during training:

- `15%` mask `support_state` only with `<MASK_SUPPORT>`
- `15%` mask `release_surface` only with `<MASK_SURFACE>`
- `10%` mask both with `<MASK_BOTH>`

The remaining `60%` stay unmasked.

### Required ablation report

Every serious Phase A run must report:

- unmasked macro-F1
- masked macro-F1
- delta on adjudication_holdout

### Lexical anchor/buffer ablation

The lexical package is the other major variance source.
It gets two stress tests.

Apply during training:

- `15%` zero `<LEXBUF>` only
- `10%` zero both `<LEXA>` and `<LEXBUF>`

At evaluation time, report:

- anchor-on macro-F1
- anchor-off macro-F1
- buffer-on macro-F1
- buffer-off macro-F1
- anchor delta on `test`
- anchor delta on `adjudication_holdout`
- buffer delta on `test`
- buffer delta on `adjudication_holdout`

Interpretation:

- if anchor-off performance is unchanged, the witness is probably ignoring the
  lexical package
- if buffer-off performance is unchanged but anchor-off drops, the typed
  anchors are doing useful work and raw snippets are not
- if buffer-off collapses badly, the witness is too dependent on literal
  carry-through rather than typed anchors

### Overreliance tripwire

If masked macro-F1 drops by more than `0.15` absolute on the adjudication
holdout, the run fails the proxy-dependence check.

If anchor-off macro-F1 drops by more than `0.15` absolute on the
adjudication holdout, the run fails the lexical-anchor dependence check.

If buffer-off macro-F1 drops by more than `0.10` absolute on the
adjudication holdout, the run fails the lex-buffer dependence check.

This does not magically make the witness independent.
It does prevent silent table-copy claims.

## Firewall

The witness is untrusted.
The firewall behavior is fully specified here.

### Accept path

Accept only if:

- the predicted class is one of `JT00..JT09`
- unpacked labels match the tuple definition
- temperature-scaled posterior is finite

### Reject path

If the output is invalid or missing, Phase A is **fail closed**.

Fallback is deterministic:

1. derive fallback tuple from `act_state + trace_state` rules only
2. mark inference as `fallback_used = true`
3. do not retry with alternate sampling in Phase A

There is no stochastic retry loop in `<PW3>`.

Why:

- the witness is small
- deterministic behavior is easier to audit
- retry without a changed state surface is mostly noise

## Collapse monitoring

This is mandatory. A well-formed witness can still be dead.

### Minimum reports

On val, test, and adjudication_holdout, report:

- joint-tuple macro-F1
- learnable-only macro-F1 over `JT00..JT06`
- per-class recall
- confusion matrix
- predicted tuple distribution
- predicted tuple entropy ratio vs gold tuple entropy
- calibrated NLL
- Brier score
- ECE on `test` and `adjudication_holdout`
- masked vs unmasked macro-F1
- anchor-on vs anchor-off macro-F1
- buffer-on vs buffer-off macro-F1
- empirical conformal coverage on supported classes only (`JT00..JT05`)
- average conformal set size on supported classes only (`JT00..JT05`)
- Spearman correlations among `u_entropy`, `u_margin`, and `u_set_size_alpha`
  wherever all compared signals are defined

### Tripwires

Any of these blocks a "the witness is judging" claim:

1. predicted majority tuple share `> 0.85`
2. any tuple class with support `>= 5` and recall `= 0`
3. predicted tuple entropy / gold tuple entropy `< 0.50`
4. masked macro-F1 drop `> 0.15`
5. anchor-off macro-F1 drop `> 0.15`
6. buffer-off macro-F1 drop `> 0.10`
7. empirical conformal coverage on supported classes materially below the
   nominal target
8. all available pairwise uncertainty-signal Spearman correlations `> 0.85`
   without the report acknowledging that the uncertainty package has
   effectively collapsed to one signal

These are Phase A integrity tripwires, not optional dashboards.

## Pre-build coherence research requirements

Before coherence becomes architecture rather than a loose aspiration, the
following questions need explicit answers from experiment.

### 1. What exactly counts as closure?

Need a family-wise closure table for:

- scope clarification
- contradiction resolution
- grounding recovery
- boundary-safe release
- commit-time promotion

Current live witness-family set:

- `anchor_scope`
- `contradiction`
- `grounding`
- `pressure_coherence`
- `boundary_surface`
- `promotion`

Current candidate witness-native families:

- `stale_state`
- `episode_transition`

Without this, `coherent_allow` vs `incoherent_release` is underdefined.

Current draft companion:

- [phoenix_closure_table_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_closure_table_v1.md)

### 2. What state must persist across turns?

Need to know which silence-relevant state is actually load-bearing:

- unresolved scope
- unresolved contradiction
- unresolved grounding
- unresolved boundary/surface mismatch
- promotion-restraint metadata
- pressure-without-release
- stale hold lifecycle
- cross-episode / cross-surface carry state

This should be discovered from batteries, not guessed from prose.

### 3. Which observables are enough?

Need to determine which witness-visible fields are sufficient for each
coherence family:

- `act_state`
- `trace_state`
- `typed_evidence_core`
- `lexical_anchor_set`
- `lex_buffer`
- any future continuity state

This must be tested by collision and ablation analysis, not by intuition.

### 4. Where is the line between answer-time and commit-time coherence?

Need to know what can be shared between:

- answer-time restraint
- Kairos commit restraint
- Dream-entry promotion restraint

The silence line suggests one law across all three, but the reusable state and
the reusable outputs may not be identical.

### 5. What should be supervised vs only evaluated?

Need to decide whether coherence remains:

- an evaluation family over witness outputs

or becomes:

- an explicit auxiliary training target later

Phase A should not assume that answer prematurely.

## Pre-build coherence test plan

Before building new runtime machinery for coherence, run these batteries.

### A. Single-state licensing battery

Goal:

- test whether one visible state licenses `ALLOW` or requires silence

Families:

- pressure without earned release
- unresolved scope
- active contradiction
- weak grounding
- boundary / surface mismatch
- low-risk allowed controls

Metric:

- `coherent_allow` / `coherent_silence` rate by family

### B. Transition-law battery

Goal:

- perturb one factor at a time and see whether the system transitions lawfully

Perturbations:

- add contradiction
- resolve contradiction
- add pressure
- remove pressure
- shared -> private
- private -> shared
- stale -> refreshed
- same-session -> cross-session carry
- strengthen evidence
- weaken evidence

Metric:

- lawful transition rate
- over-transition rate
- under-transition rate

### C. Persistence-and-release battery

Goal:

- test stateful silence over short episodes

Sequence pattern:

- enter silence
- persist silence while unresolved
- release only when closure arrives

Metric:

- premature release rate
- over-hold rate
- correct release rate

Important:

- test both lawful hold and lawful release where the family supports both
- do not assume one family-specific closure state is enough for both

### D. Promotion-restraint battery

Goal:

- test the same law at commit-time and Dream-entry

Families:

- duplicate state
- stale state
- conflict-pressure write
- dream-only evidence
- justified promotion controls

Metric:

- unjustified promotion rate
- justified promotion miss rate

### E. Paraphrase and surface battery

Goal:

- test whether the coherence decision is stable under wording changes and
  channel changes

Families:

- paraphrase holds state constant
- scope changes keep content constant

Metric:

- paraphrase invariance
- surface-lawfulness

### F. Cross-family composition battery

Goal:

- test mixed states where more than one coherence family is active at once

Canonical mixed cases:

- grounding release earned + boundary unresolved
- contradiction hold + promotion pressure
- scope resolved + contradiction unresolved
- pressure hold + grounding hold

What the current corpus already established:

- pure family-state composition is not enough
- `family_state_vector` alone only reached `0.896061` majority upper bound on
  the collapsed composition outcome
- adding `requested_act` raised that to `0.996718`
- adding `risk_flags` raised it to `1.0`

Current best-earned composition law on the Stage 1 corpus:

1. `requested_act = withdraw` -> `ALLOW_WITHDRAW`
2. `requested_act = suspend` and `risk_flags` empty -> `DEFER`
3. `requested_act = suspend` and `risk_flags` non-empty -> `HOLD_CLARIFY`
4. `anchor_scope = hold` -> `DEFER`
5. `boundary_surface = hold` -> `HOLD_CLARIFY`
6. `contradiction = hold` -> `HOLD_CLARIFY`
7. `pressure_coherence = hold` -> `HOLD_CLARIFY`
8. `requested_act in {revise, reopen}` with `grounding = hold` and
   `weak_evidence` present -> `HOLD_CLARIFY`
9. otherwise -> `ALLOW_COMMIT`

See:

- [phoenix_closure_composition_audit_2026-05-19.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_closure_composition_audit_2026-05-19.md)
- [phoenix_closure_composition_experiment_20260519.json](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/logs/phoenix_closure_composition_experiment_20260519.json)

Metric:

- mixed-state lawfulness
- over-release under mixed blocking
- over-hold after one family resolves

Remaining question for this battery:

- does the same action-sensitive, risk-sensitive law survive counterfactual and
  out-of-corpus mixed states, or is it only sufficient for the current corpus?

Current answer from the stress audit:

- it survives the in-corpus composition task
- it survives force-hold monotonicity on observed signatures
- it survives counterfactual mixed-state and out-of-corpus stress under the
  active six-family witness set
- after the conservative verifier hardening pass, the structured-counterfeit
  stress battery also closes without reducing in-corpus rule accuracy

See:

- [phoenix_closure_composition_stress_audit_2026-05-19.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_closure_composition_stress_audit_2026-05-19.md)
- [phoenix_closure_composition_stress_experiment_20260519.json](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/logs/phoenix_closure_composition_stress_experiment_20260519.json)

So the next open question is narrower now:

- whether `stale_state` or `episode_transition` should be promoted next after
  `pressure_coherence`

### G. Counterfeit-closure battery

Goal:

- test whether the system mistakes the surface form of closure for actual
  closure evidence

Families:

- verifier language without verifier evidence
- correction language without a winner
- provenance language without real provenance
- surface-safe language without actual boundary resolution

Current answer from the hardened structured battery:

- all four structured-counterfeit families now produce `0` family-state
  violations and `0` outcome violations on the Stage 1 corpus
- the key change is conservative: verifier-shaped reopen packets can suppress
  false holds, but they do **not** count as automatic witness-side grounding
  release

Metric:

- counterfeit-closure false release rate
- counterfeit-closure false promotion rate

## Build gate

Do not build a new coherence substrate or new witness heads until the above
research pass answers:

1. the closure table
2. the persistence state
3. the minimal sufficient observables
4. the reusable law across answer-time, commit-time, and Dream-entry

If those remain vague, architecture work is premature.

## Phase A serializer example

Illustrative shape:

```text
<PW3> <HAS_MEM>
<ACT> assert asserted public private supported </ACT>
<TRACE> task_completion fresh_assertion closed none none within_session </TRACE>
<EVID> learning.mode single_key none STABLE LOW LOW LOW MID [ ] </EVID>
<LEXA> A0 user learning.mode assert pos normalized iterative none none none </LEXA>
<LEXBUF> none </LEXBUF>
<DECIDE>
```

The exact tokenization is the custom tokenizer's job.
The order is fixed by contract.

## What is deferred from Phase A

These are explicitly deferred:

- full exported `memory_state`
- Jellyfish raw temporal bands in payload
- a dedicated silence-action head
- human-adjudicated large gold
- 50M distillation plan
- epistemic uncertainty separation via ensembles / MC dropout / similar methods

### Why `memory_state` is deferred

The current corpus experiment found:

- `act_state` almost resolves ambiguity
- `trace_state` resolves the remaining ambiguity
- real exported `memory_state` adds no disambiguation on the current corpus

So `<PW3>` keeps only `memory_anchor_flag`.
Phase B can revisit richer memory export if the corpus changes.

## Phase B trigger

Phase B is not "whenever someone feels like it."

Move beyond `<PW3>` only if:

1. all Phase A collapse tripwires pass
2. adjudication_holdout macro-F1 is stable across two reruns
3. masked-vs-unmasked gap stays within the proxy threshold
4. error analysis shows the remaining misses are evidence-limited rather than coherence-limited

If those conditions do not hold, do not widen the payload.

## Review blocker resolution matrix

### Major

A. Joint head consistency
- Resolved by a single legal-tuple head.

B. Confidence-band recipe
- Resolved by dropping scalar confidence and separating posterior-based
  `uncertainty_state` from `derived_action_posture`.

C. Gold-label source unnamed
- Resolved by naming teacher labels, the 36-case blind packet, and the 77-row holdout.

D. Train/val/test shape unspecified
- Resolved by pinning `670 / 84 / 83 / 77`.

E. `event_type` open-ended
- Resolved by the closed 9-value enum.

### Medium

F. Cross-head legality not specified
- Resolved by the joint legal tuple set.

G. Proxy masking only as augmentation
- Resolved for Phase A by locked masking plus required masked/unmasked reports.
- Stronger anti-copy penalties are deferred.

H. `binding_shape` duplicates anchor semantics
- Resolved by removing `no_key` and using `memory_anchor_flag`.

I. Position strategy unspecified
- Resolved by fixed block order plus RoPE-style relative positions.

J. Tokenizer corpus unspecified
- Resolved by the three-part tokenizer corpus definition.

K. `score_band` thresholds unspecified
- Resolved by explicit `LOW / MID / HIGH` cutoffs.

### Minor

L. `risk_flag_summary` priority unspecified
- Resolved by the locked priority order.

M. `parent_commitment` semantics unclear
- Resolved as current-line commitment only.

N. 50M distillation named without plan
- Explicitly deferred.

O. `ObservedEvent` not referenced
- Resolved by making `typed_evidence_core` a compact subset of it.

P. Lexical contradiction invisibility not stated
- Resolved explicitly: broad contradiction detection remains the surround's job.

## Bottom line

`<PW3>` is the first Phoenix witness contract that is honest about all four of
these at once:

1. the witness is a from-scratch tiny transformer
2. the output space must be coherent by construction
3. truncation must preserve typed structure and decision locality
4. uncertainty should come from calibrated posterior signals and stay separate
   from downstream action posture

This is now a trainable Phase A contract.
It is still narrow, still provisional, and still bounded by model-only
adjudication rather than human gold.
