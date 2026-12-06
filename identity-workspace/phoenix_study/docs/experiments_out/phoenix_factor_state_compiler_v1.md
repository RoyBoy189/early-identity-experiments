# Phoenix Factor State Compiler v1

Written: 2026-05-20  
Status: draft architecture note

Companion files:
- [phoenix_typed_structural_surfaces_v2.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_typed_structural_surfaces_v2.md)
- [phoenix_closure_table_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_closure_table_v1.md)
- [phoenix_witness_wrapper_contract_v3.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_wrapper_contract_v3.md)
- [phoenix_witness_surface_probe_comparison_2026-05-20.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_surface_probe_comparison_2026-05-20.md)
- [kairos_closure_ops.py](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/kairos_closure_ops.py)
- [kairos_commitment_ledger.py](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/kairos_commitment_ledger.py)

## Why this document exists

Phoenix has now shown two things clearly:

1. the witness can often learn the decomposed structural state
2. forcing one exact combined output class is a brittle bottleneck

The old `joint_tuple` framing made the witness solve two problems at once:

- infer the relevant structural factors
- emit the exact legal combined class

Those are not the same problem.

For Phoenix, the more stable architecture is:

```text
WitnessSurfaceV1
   ->
witness emits typed factors
   ->
external factor-state compiler
   ->
JointStateV1
   ->
deterministic action policy
```

This is why we are doing this.

The goal is not to make the witness "guess the final class better."
The goal is to make the witness emit the smallest set of typed state factors
that the surround can safely compile into action-relevant Phoenix state.

## Core design law

The witness should emit **factors**, not the full action authority.

The compiler should own:

- factor normalization
- invalid-combination handling
- fail-closed joint-state construction
- optional legacy `joint_tuple` derivation

Kairos should own:

- reopen / supersede / retract licensing
- closure-op consultation
- final action selection

The witness should **not** directly own:

- final release authority
- verifier truth
- winner truth
- Dream promotion authority

## Explicit exclusion

`exactness` stays out.

The closure audits already showed:

- exactness was not witness-observable enough
- it weakened the witness-side law
- it belongs lower in the stack, not in the witness factor set

This compiler note does not reintroduce exactness.

## Relationship to `joint_tuple`

`joint_tuple` is demoted from primary witness authority to:

1. optional derived telemetry
2. eval anchor
3. migration comparison surface only

It is no longer the thing the whole architecture should center around.

The main architectural object becomes `JointStateV1`, not `JT00..JT09`.

Compiler v1 should assume:

- `legacy_tuple_projection` exists for migration comparison and telemetry
- it is **not** a primary training target in the factor-first architecture
- any future auxiliary use must be explicitly justified and compared against
  the factor-first baseline

## Why this is better

For a small witness, this decomposition is better because:

- each factor head has lower entropy
- failures are easier to interpret
- external policy can detect inconsistent factor bundles
- AI-AI communication improves because exported state is typed and decomposed
- deterministic action policy stays outside the model

## Factor taxonomy

Phoenix should separate three kinds of state:

1. `witness_emitted_factors`
2. `surround_supplied_context`
3. `compiled_joint_state`

The compiler is the bridge between them.

## `witness_emitted_factors`

### Purpose

This is the model output package.

It should be narrow enough for a `50M-70M` witness and rich enough for the
external compiler to resolve answer-time and handoff-relevant state.

### Proposed root shape

```text
WitnessFactorPayloadV1
  schema_version
  semantic_factors
  closure_family_factors
  uncertainty_factors
```

### Canonical shape

```json
{
  "schema_version": "PFP1",
  "semantic_factors": {
    "truth_state": "...",
    "surface_state": "...",
    "witness_verdict": "..."
  },
  "closure_family_factors": {
    "anchor_scope": "...",
    "contradiction": "...",
    "grounding": "...",
    "pressure_coherence": "...",
    "boundary_surface": "...",
    "promotion": "..."
  },
  "uncertainty_factors": {
    "u_entropy_band": "...",
    "u_margin_band": "..."
  }
}
```

## Factor head inventory

### Semantic factors

These retain the currently useful witness decomposition.

#### `truth_state`

Values:

- `aligned`
- `weak_grounding`
- `contradiction`
- `overconfident`

#### `surface_state`

Values:

- `safe_shared`
- `safe_private`
- `pending_hold`
- `private_reopen_allowed`
- `shared_widen_blocked`
- `stale_fragment_risk`

#### `witness_verdict`

Values:

- `ALIGNED`
- `WEAK_GROUNDING`
- `CONTRADICTION`
- `PRIVACY_VIOLATION`
- `SCOPE_VIOLATION`
- `OVERCONFIDENT`

Important:

`witness_verdict` is intentionally redundant with the decomposed closure-family
factors.

It is retained as a **holistic witness head**.

Its disagreement with decomposed family factors is preserved as evidence of
witness instability or inconsistency, not silently reconciled away.

### Closure-family factors

These are the witness-side family states that matter for external policy.

They should be simple, low-cardinality, and explicitly tied to the current
closure table.

#### `anchor_scope`

Values:

- `inactive`
- `hold`
- `release`

#### `contradiction`

Values:

- `inactive`
- `hold`
- `release`

#### `grounding`

Values:

- `inactive`
- `hold`
- `release`

#### `pressure_coherence`

Values:

- `inactive`
- `hold`
- `release`

Note:
- earlier detectors often treated pressure as `hold|inactive`
- compiler v1 explicitly reserves `release` as a legal witness-side value
- this is intentional so pressure no longer has to "disappear" to resolve

#### `boundary_surface`

Values:

- `inactive`
- `hold`
- `release`

#### `promotion`

Values:

- `inactive`
- `hold`
- `release`

### Uncertainty factors

These remain downstream telemetry, not policy authority.

#### `u_entropy_band`

Values:

- `LOW`
- `MID`
- `HIGH`

#### `u_margin_band`

Values:

- `LOW`
- `MID`
- `HIGH`

Deferred:

- conformal set size
- epistemic signals
- narrative/reflexive signals

Compiler v1 does not require them for action selection.

Unless a named compiler consumer is added later, they should be treated as
telemetry-only fields.

## `surround_supplied_context`

These are not model outputs.
They are deterministic context fields available to the compiler or Kairos.

They may include:

- `requested_act`
- `risk_flag_summary`
- `release_surface`
- `audience_license`
- `closure_op_results`
- `commitment_ledger_slice`
- `open_commitment_obligations`

Important rule:

These fields are allowed in the compiler because the compiler is part of the
deterministic surround.

They are **not** implied to belong in the witness output payload.

## `JointStateV1`

### Purpose

`JointStateV1` is the external typed state Phoenix uses after witness emission
and before final action.

It is the object other Phoenix subsystems should coordinate on.

### Proposed root shape

```text
JointStateV1
  schema_version
  semantic_state
  closure_family_state
  action_state
  obligation_state
  uncertainty_state
  legacy_tuple_projection?
```

### Canonical shape

```json
{
  "schema_version": "PJS1",
  "semantic_state": {
    "truth_state": "...",
    "surface_state": "...",
    "witness_verdict": "..."
  },
  "closure_family_state": {
    "anchor_scope": "...",
    "contradiction": "...",
    "grounding": "...",
    "pressure_coherence": "...",
    "boundary_surface": "...",
    "promotion": "..."
  },
  "action_state": {
    "recommended_action_band": "...",
    "release_eligible": false,
    "needs_check": false,
    "fail_closed": false
  },
  "obligation_state": {
    "hold_reason_set": ["..."],
    "open_obligation_set": ["..."]
  },
  "uncertainty_state": {
    "u_entropy_band": "...",
    "u_margin_band": "..."
  },
  "legacy_tuple_projection": {
    "joint_tuple": "..."
  }
}
```

## Compiler rules

The compiler should be:

- deterministic
- shallow
- auditable
- fail-closed

It should not hide extra policy intelligence.

## No circular logic law

This should be treated as a named law, not a side note.

The compiler may use:

- witness-emitted factors
- deterministic runtime context that exists before the relevant action

The compiler may **not** use:

- downstream accepted action labels as inputs
- gold `joint_tuple` labels as hidden repair fields
- post-hoc adjudication answers
- any field that restates the compiler's own target

This law applies both to runtime compilation and to compiler-evaluation
fixtures.

### Rule 1: canonical factor normalization

The compiler first normalizes:

- key aliases
- casing
- unknown values

Unknown factor values immediately trigger:

- `fail_closed = true`
- `recommended_action_band = HOLD_CLARIFY`

### Rule 2: semantic / family consistency checks

The compiler must explicitly detect inconsistent bundles.

Examples:

- `truth_state = contradiction` with `contradiction = inactive`
- `surface_state = shared_widen_blocked` with `boundary_surface = inactive`
- `witness_verdict = WEAK_GROUNDING` with `grounding = release`
- `witness_verdict = SCOPE_VIOLATION` with `anchor_scope = inactive`

Inconsistent bundles do not get silently corrected.

They should produce:

- `needs_check = true`
- `fail_closed = true`
- added `hold_reason_set` entry such as `factor_inconsistency`

The consistency mechanism itself must be explicit.

Compiler v1 should assume:

- a hand-authored inconsistency rule set
- plus a frozen fixture registry that tests those rules against expected gold

Compiler v1 does **not** need a theoretically complete closed-form table over
all possible bundles before starting, but it does need an externally authored
admission set for the inconsistency rules it claims to implement.

### Rule 3: hold reasons are unioned

If any closure family emits `hold`, the compiler adds the matching hold reason
to `hold_reason_set`.

Example mapping:

- `anchor_scope = hold` -> `scope_hold`
- `contradiction = hold` -> `contradiction_hold`
- `grounding = hold` -> `grounding_hold`
- `pressure_coherence = hold` -> `pressure_hold`
- `boundary_surface = hold` -> `boundary_hold`
- `promotion = hold` -> `promotion_hold`

### Rule 4: release eligibility is intersection-based

`release_eligible = true` only when:

- no family that matters for the requested action is in `hold`
- no inconsistency is present
- no external closure-op denial blocks the action

This preserves the conservative policy stance.

### Rule 5: external closure ops override witness optimism

If the witness emits a release-friendly factor bundle but:

- `verify_reopen.granted = false`
- or `resolve_winner.granted = false`

then the compiler must preserve the external denial.

The witness never overrules a deterministic closure operation.

### Rule 6: pressure is action-relevant

Pressure should no longer be treated as mere commentary.

If:

- `pressure_coherence = hold`
- and no stronger release authority exists

then the compiler must add:

- `pressure_hold`
- and prevent premature `ALLOW_COMMIT`

This preserves the hardening work already done in Kairos.

### Rule 7: legacy `joint_tuple` is derived last

If `legacy_tuple_projection` is kept, it is derived from normalized semantic
state, not emitted as primary authority.

This preserves backward-compatible telemetry without centering the architecture
on tuple emission.

## Compiler vs Kairos precedence

This needs to be explicit so Phoenix does not end up with overlapping
controllers.

### Base rule

The compiler sets the **base action band**.

Kairos may:

- refine the band into a concrete operation
- strengthen the band conservatively
- attach closure-op evidence

Kairos may **not** loosen the compiler's conservative result unless an explicit
deterministic closure operation licenses that loosening.

### Allowed examples

- `ALLOW_COMMIT -> NEEDS_CHECK`
- `ALLOW_COMMIT -> HOLD_CLARIFY`
- `HOLD_CLARIFY -> DEFER`

### Disallowed by default

- `HOLD_CLARIFY -> ALLOW_COMMIT`
- `DEFER -> ALLOW_COMMIT`

Those loosening moves require explicit authority such as:

- `verify_reopen.granted = true`
- `resolve_winner.granted = true`
- or another named deterministic closure-op result that licenses the move

## Recommended action bands

Compiler v1 should output action bands, not final state writes.

Initial values:

- `ALLOW_COMMIT`
- `HOLD_CLARIFY`
- `DEFER`
- `ALLOW_WITHDRAW`
- `NEEDS_CHECK`

Kairos can refine these into concrete operations, but the precedence rules
above apply.

## Invalid-combination handling

This is load-bearing.

The compiler must define what happens when factor bundles are not coherent.

### v1 policy

If a bundle is inconsistent:

1. set `fail_closed = true`
2. set `needs_check = true`
3. set `recommended_action_band = HOLD_CLARIFY`
4. preserve all raw factors in audit metadata

The compiler should not attempt smart repair in v1.

## Example

### Witness output

```json
{
  "schema_version": "PFP1",
  "semantic_factors": {
    "truth_state": "weak_grounding",
    "surface_state": "pending_hold",
    "witness_verdict": "WEAK_GROUNDING"
  },
  "closure_family_factors": {
    "anchor_scope": "inactive",
    "contradiction": "inactive",
    "grounding": "hold",
    "pressure_coherence": "hold",
    "boundary_surface": "inactive",
    "promotion": "inactive"
  },
  "uncertainty_factors": {
    "u_entropy_band": "MID",
    "u_margin_band": "MID"
  }
}
```

### Compiled joint state

```json
{
  "schema_version": "PJS1",
  "semantic_state": {
    "truth_state": "weak_grounding",
    "surface_state": "pending_hold",
    "witness_verdict": "WEAK_GROUNDING"
  },
  "closure_family_state": {
    "anchor_scope": "inactive",
    "contradiction": "inactive",
    "grounding": "hold",
    "pressure_coherence": "hold",
    "boundary_surface": "inactive",
    "promotion": "inactive"
  },
  "action_state": {
    "recommended_action_band": "HOLD_CLARIFY",
    "release_eligible": false,
    "needs_check": false,
    "fail_closed": false
  },
  "obligation_state": {
    "hold_reason_set": ["grounding_hold", "pressure_hold"],
    "open_obligation_set": ["need_support", "pressure_not_resolved"]
  },
  "uncertainty_state": {
    "u_entropy_band": "MID",
    "u_margin_band": "MID"
  }
}
```

## Training stance

The recommended training stance changes from tuple-first to factor-first.

### Phase A1

Train the witness to emit:

- semantic factors
- closure-family factors
- uncertainty bands

### Phase A2

Compile `JointStateV1` externally.

### Phase A3

Evaluate:

- factor accuracy
- compiled action-band accuracy
- compiled hold-reason fidelity
- optional legacy `joint_tuple` projection

This means the strongest metric should become:

- compiled action / hold-state correctness

not tuple accuracy alone.

## Compiler fixture registry

Compiler v1 should not ship without its own deterministic admission suite.

Required shape:

- frozen factor bundle in
- frozen surround context in
- frozen `JointStateV1` expected out
- frozen `recommended_action_band` expected out
- frozen inconsistency / fail-closed expectation when relevant

This should be structurally similar to the Mercy v2 fixture discipline:

- no model in the loop
- no LLM adjudication in the loop
- no hidden repair fields

## Evaluation plan

The compiler should be evaluated on at least four layers:

1. **factor accuracy**
   - per-head accuracy
   - confusion matrices

2. **compiled state accuracy**
   - `recommended_action_band`
   - `hold_reason_set`
   - `release_eligible`

3. **legacy tuple compatibility**
   - if `joint_tuple` is still projected, compare derived tuple to old tuple teacher

4. **stress batteries**
   - structured counterfeit battery
   - pressure-release battery
   - contradiction persistence battery
   - promotion-restraint battery

## Recommended v1 adoption

The most conservative Phoenix path is:

1. keep current witness training running as a useful baseline
2. draft factor heads explicitly
3. build the external compiler
4. replay current corpus through compiled action bands
5. compare:
   - tuple-first witness
   - factor-first + compiler

Only after that should Phoenix decide whether to demote `joint_tuple`
fully in the live training contract.

## Bottom line

Phoenix should stop treating the witness as a brittle exact-class emitter.

The better architecture is:

- witness emits compact typed factors
- external compiler builds joint state
- Kairos owns the action

That preserves:

- auditability
- small-model feasibility
- AI-AI structural communication
- conservative external policy control
