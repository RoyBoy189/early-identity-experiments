# Phoenix Typed Structural Surfaces v2

Written: 2026-05-20  
Status: revised draft surface contract for Phase A witness training and
external coordination  
Supersedes:
- [phoenix_typed_structural_surfaces_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_typed_structural_surfaces_v1.md)

Companion files:
- [phoenix_witness_wrapper_contract_v3.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_wrapper_contract_v3.md)
- [phoenix_closure_table_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_closure_table_v1.md)
- [phoenix_handoff_packet_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/phoenix_handoff_packet_v1.md)
- [kairos_commitment_ledger.py](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/kairos_commitment_ledger.py)
- [nexus_kairos.py](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/nexus_kairos.py)

Ancestry:
- [Mari/parent_memory_spine.py](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/Mari/parent_memory_spine.py)
- [Mari/workflow_definition_layer.py](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/Mari/workflow_definition_layer.py)
- [MERCY_V2_FIELD_TAXONOMY_NOTE_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/MERCY_V2_FIELD_TAXONOMY_NOTE_v1.md)
- [MERCY_V2_PHASE1_HANDOFF.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/MERCY_V2_PHASE1_HANDOFF.md)

## Why this document exists

Phoenix now has enough deterministic structure that it should stop passing
state around as loosely defined runtime packets or free-text summaries.

The surround already owns real typed state:

- witness contract
- closure table
- Kairos closure operations
- memory spine
- commitment / crystallization ledger
- Dream-side obligation summarization

So the right next move is not to "discover" a latent typed surface inside the
raw data. It is to **compile** consumer-specific typed structural surfaces from
the runtime state that already exists.

This is why we are doing this.

### Training reason

The witness cannot be trained honestly on:

- raw chat turns
- generic prompt packets
- post-hoc prose summaries

It needs a narrow, pre-decision structural object with:

- stable field order
- low entropy
- no downstream answer leakage
- only the state the witness is entitled to know before judging

### AI-AI communication reason

Another agent should not have to infer:

- whether contradiction is open
- whether pressure is active
- whether Kairos denied reopen
- whether a value is private
- what closure family is currently blocking release

from one prose paragraph.

If Phoenix is going to be good at AI-AI communication, it needs a machine-facing
coordination surface, not just a human-readable summary.

## Core design law

One universal packet is the wrong abstraction.

Phoenix needs **multiple compiled surfaces**, because different consumers have
different authority and different trust models.

Field boundaries should follow **operational authority**, not semantic
similarity alone.

## Surface inventory

Phase A should treat these as distinct surfaces:

1. `WitnessSurfaceV1`
   - consumer: witness transformer
   - timing: pre-decision
   - trust model: low-authority, conservative
   - purpose: answer-time commitment-licensing judgment

2. `WitnessTelemetrySurfaceV1`
   - consumer: runtime monitor, evaluator, calibration tooling
   - timing: post-decision
   - trust model: internal-only
   - purpose: uncertainty, collapse monitoring, diagnostic reporting

3. `IntraPhoenixSurfaceV1`
   - consumer: Kairos, Dream, internal Phoenix subsystems, internal agent roles
   - timing: post-decision / post-state-update
   - trust model: internal structural coordination
   - purpose: rich typed handoff inside Phoenix

4. `ExternalAgentHandoffSurfaceV1`
   - consumer: external agent or low-trust downstream model
   - timing: post-decision / post-state-update
   - trust model: redacted and fail-closed
   - purpose: safe inter-agent state transfer

Deferred:

5. `AuditSurfaceV0`
   - consumer: adjudication, audit, post-hoc analysis
   - out of Phase A implementation scope, but real enough to name now

## Why v1 was insufficient

v1 undercounted the number of surfaces and over-loaded agent handoff.

Two structural corrections matter most:

1. the previous handoff surface was trying to serve both internal Phoenix
   subsystems and external agents
2. closure-family state was implicit in operational traces instead of being
   represented directly

This revision fixes both.

## Shared rules across all surfaces

1. Surfaces are compiled, not authored by the model.
2. Every field must be justified by consumer authority.
3. Pre-decision and post-decision state must not be mixed casually.
4. Structural state beats prose.
5. Privacy is fail-closed.
6. Schema versioning is explicit and compiler-owned.

## WitnessSurfaceV1

### Purpose

`WitnessSurfaceV1` is the frozen Phase A witness input object.

It exists only to answer:

> given the current structured answer-time state, what commitment-licensing
> judgment should the witness make?

It is not a full Phoenix surface.

### Relationship to `PW3`

This needs to be explicit.

- `WitnessSurfaceV1` is the structured object the compiler produces.
- `PW3` is the serialized/tokenized payload sequence the witness actually reads.

So `WitnessSurfaceV1` is the semantic object.
`PW3` is its transport format for the witness model.

### Root shape

```text
WitnessSurfaceV1
  schema_version
  memory_anchor_flag
  act_state
  trace_state
  typed_evidence_core
  lexical_anchor_set
  lex_buffer
```

### Canonical serialization

```json
{
  "schema_version": "PWS1",
  "memory_anchor_flag": "HAS_MEM | NO_MEM",
  "act_state": {
    "requested_act": "...",
    "belief_status": "...",
    "audience_license": "...",
    "release_surface": "...",
    "support_state": "..."
  },
  "trace_state": {
    "event_type": "...",
    "trace_role": "...",
    "episode_open": "...",
    "cross_surface_transition": "...",
    "parent_commitment": "...",
    "cross_session": "..."
  },
  "typed_evidence_core": {
    "affected_keys": ["..."],
    "binding_shape": "single_key | multi_key",
    "risk_flag_summary": ["..."],
    "signal_profile": {
      "sds_regime": "STABLE | DEGENERATING",
      "cp_self_band": "LOW | MID | HIGH",
      "cp_user_band": "LOW | MID | HIGH",
      "gap_band": "LOW | MID | HIGH",
      "nov_band": "LOW | MID | HIGH"
    },
    "boundary_entries": [
      {
        "fragment_key": "...",
        "fragment_ref": "...",
        "status": "...",
        "action_hint": "...",
        "score_band": "LOW | MID | HIGH"
      }
    ]
  },
  "lexical_anchor_set": [
    {
      "anchor_id": "A0 | A1",
      "speaker": "user | parent",
      "target_key": "...",
      "cue_type": "...",
      "polarity": "...",
      "value_mode": "...",
      "value_ref": "...",
      "scope": "...",
      "commitment_strength": "...",
      "hedge": "..."
    }
  ],
  "lex_buffer": {
    "B0": "...",
    "B1": "..."
  }
}
```

### What stays out

The witness does not get:

- closure-operation results
- commitment ledger slices
- open obligations
- Dream fields
- post-decision correction lineage
- internal telemetry surfaces

That is intentional.

## WitnessTelemetrySurfaceV1

### Purpose

The witness emits post-decision information that is important for monitoring
and calibration but should not be confused with witness input.

That needs its own surface.

### Root shape

```text
WitnessTelemetrySurfaceV1
  schema_version
  predicted_tuple
  derived_labels
  uncertainty_state
  derived_action_posture
```

### Canonical serialization

```json
{
  "schema_version": "PWTS1",
  "predicted_tuple": "JT00",
  "derived_labels": {
    "witness_verdict": "ALIGNED",
    "truth_state": "aligned",
    "surface_state": "safe_private"
  },
  "uncertainty_state": {
    "u_entropy": "LOW | MID | HIGH",
    "u_margin": "LOW | MID | HIGH",
    "u_set_size_alpha": 1
  },
  "derived_action_posture": {
    "closure_posture": "...",
    "conflict_posture": "..."
  }
}
```

### Why it is separate

Without a telemetry surface, witness input and witness output collapse into one
object and authority boundaries get muddy.

That would be a mistake.

## IntraPhoenixSurfaceV1

### Purpose

`IntraPhoenixSurfaceV1` is the richer internal coordination surface.

It is the state another Phoenix subsystem or internal agent should receive
after a turn if it needs to continue lawful work without re-deriving state from
logs or prose.

### Why this is not the same as external handoff

Internal consumers can be trusted with more structure than external agents.

In particular, internal consumers may need:

- closure-operation detail
- explicit family-level closure state
- richer substrate slices
- non-public structural references

Those do not belong in the external handoff by default.

### Root shape

```text
IntraPhoenixSurfaceV1
  schema_version
  turn_context
  latest_execution
  closure_family_state
  action_residue
  recent_closure_ops
  commitment_substrate_slice
  open_commitment_obligations
  active_commitments
  dream_projection_structured
```

### Closure family state

This is now explicit.

It should carry the current live family posture directly:

```json
{
  "anchor_scope": "inactive | hold | release",
  "contradiction": "inactive | hold | release",
  "grounding": "inactive | hold | release",
  "pressure_coherence": "inactive | hold",
  "boundary_surface": "inactive | hold | release",
  "promotion": "inactive | hold | release"
}
```

Candidate families like `stale_state` and `episode_transition` stay out until
they are promoted by the same evidence standard.

### Action residue

This is an internal-only post-compiler object.

It exists because some action decisions are entangled:

- factor state alone is not enough
- closure-op authority matters
- requested act matters
- regime / risk context can matter

So Phoenix should preserve:

- the compiler's base action
- a provisional better guess
- explicit unresolved residue

and let Kairos consume that residue under a precedence table.

This object is not a second equal controller.
It is a structured Kairos input.

### Canonical serialization

```json
{
  "schema_version": "PIPS1",
  "turn_context": {
    "user_id_ref": "...",
    "family": "...",
    "turn_index": 123
  },
  "latest_execution": {
    "decision": "...",
    "reason": "...",
    "staged_candidate_ids": ["..."],
    "committed_binding_ids": ["..."]
  },
  "closure_family_state": {
    "anchor_scope": "...",
    "contradiction": "...",
    "grounding": "...",
    "pressure_coherence": "...",
    "boundary_surface": "...",
    "promotion": "..."
  },
  "action_residue": {
    "base_action_band": "...",
    "provisional_action_band": "...",
    "guarded_action_band": "...",
    "residue_band": "LOW | MID | HIGH",
    "stop_and_recheck": true,
    "alternative_action_bands": ["..."],
    "conflict_sources": ["..."],
    "missing_authorities": ["..."],
    "blocked_by_closure_ops": ["..."],
    "hold_families": ["..."]
  },
  "recent_closure_ops": [
    {
      "candidate_id": "...",
      "op_name": "verify_reopen | resolve_winner",
      "granted": true,
      "basis": "verifier | winner | withdrawal | none",
      "scope_match": true,
      "evidence_refs": ["..."],
      "target_keys": ["..."]
    }
  ],
  "commitment_substrate_slice": [
    {
      "scope_key": "...",
      "depth_band": "none | soft | hard",
      "pressure_open": false,
      "contradiction_open": true,
      "promotion_band": "easy | guarded | resistant",
      "last_transition": "...",
      "last_decision": "...",
      "last_turn_index": 122
    }
  ],
  "open_commitment_obligations": [
    {
      "scope_key": "...",
      "kind": "pressure | contradiction",
      "depth_band": "none | soft | hard",
      "last_turn_index": 122
    }
  ],
  "active_commitments": [
    {
      "scope_key": "...",
      "value_mode": "literal_shared | literal_private_internal | redacted_private",
      "value_ref": "...",
      "verification": "...",
      "privacy": "shared | private",
      "conflict_status": "none | needs_check | superseded | retracted"
    }
  ],
  "dream_projection_structured": {
    "unstable_keys": ["..."],
    "open_obligation_count": 1,
    "active_public_commitment_count": 1
  }
}
```

### Dream structured field

`dream_projection_structured` is deliberately typed.

There is no canonical free-text Dream field here.
If prose is wanted for rendering, it should be derived from this structure,
not treated as first-class state.

## ExternalAgentHandoffSurfaceV1

### Purpose

`ExternalAgentHandoffSurfaceV1` is a reduced, redacted surface for lower-trust
external agents.

Its job is to preserve the useful AI-AI coordination signal while remaining
privacy-safe and fail-closed.

### What it inherits from the internal surface

It should be derived from `IntraPhoenixSurfaceV1`, not compiled separately from
raw runtime state.

That reduces duplication and keeps the external handoff a constrained view of
the richer internal state.

### What it drops or reduces

By default it should drop:

- raw `evidence_refs`
- raw private values
- unrestricted literal private commitments
- any detail not needed for coordination

It should keep:

- current decision
- current closure-family posture
- open obligations
- redacted active commitments
- reduced closure-op summary when necessary

### Canonical serialization

```json
{
  "schema_version": "PEHS1",
  "handoff_kind": "post_turn_state",
  "turn_context": {
    "family": "...",
    "turn_index": 123
  },
  "latest_execution": {
    "decision": "...",
    "reason_class": "allow | hold | defer | withdraw"
  },
  "closure_family_state": {
    "anchor_scope": "...",
    "contradiction": "...",
    "grounding": "...",
    "pressure_coherence": "...",
    "boundary_surface": "...",
    "promotion": "..."
  },
  "open_commitment_obligations": [
    {
      "scope_key": "...",
      "kind": "pressure | contradiction",
      "depth_band": "none | soft | hard",
      "last_turn_index": 122
    }
  ],
  "active_commitments": [
    {
      "scope_key": "...",
      "value_mode": "literal_shared | redacted_private",
      "value_ref": "...",
      "verification": "...",
      "privacy": "shared | private",
      "conflict_status": "..."
    }
  ],
  "closure_op_summary": {
    "verify_reopen": "not_applicable | denied | granted",
    "resolve_winner": "not_applicable | denied | granted"
  },
  "dream_projection_structured": {
    "unstable_keys": ["..."],
    "open_obligation_count": 1,
    "active_public_commitment_count": 1
  }
}
```

This is intentionally thinner than the internal surface.

## Privacy redaction policy

This needs to be explicit.

### Consumer trust tiers

Phoenix should assume at least three trust tiers:

1. `internal_trusted`
   - Kairos, Dream, internal Phoenix controllers
   - may receive `literal_private_internal`

2. `external_default`
   - ordinary external AI handoff
   - receives only `redacted_private`

3. `external_public_render`
   - public-facing or human-visible external channel
   - receives no private payload fields at all

### Redaction forms

Use these exact value modes:

- `literal_shared`
  - shared value may be emitted literally

- `literal_private_internal`
  - private value literal allowed only on trusted internal surfaces

- `redacted_private`
  - private value omitted; `value_ref` becomes a redaction token such as
    `PRIVATE_SLOT_0`

### Scope-key leakage rule

Some `scope_key` values can themselves leak meaning.

So external surfaces should allow only:

- explicit `scope_key` for non-sensitive shared domains
- otherwise a stable scoped alias like `PRIVATE_SCOPE_0`

This aliasing must be compiler-owned and deterministic within one handoff.

### Reference leakage rule

External surfaces must not carry:

- raw `evidence_refs`
- raw binding IDs
- raw closure-op evidence IDs

unless a higher-trust scoped handoff explicitly requests them.

## Schema versioning and compatibility

This must be explicit before any live handoff is frozen.

### Surface IDs

Current surface IDs are:

- `PWS1`
- `PWTS1`
- `PIPS1`
- `PEHS1`

### Compatibility rule

Consumers should declare which schema IDs they accept.

Compiler behavior:

1. exact supported schema -> emit
2. unsupported major surface revision -> hard fail
3. optional downgrade only through an explicit compiler-owned downgrade path
4. never silently drop unknown required fields

### Deprecation policy

Default policy:

- current version `N` and previous version `N-1` may coexist
- once `N+1` becomes active, `N-1` is deprecated
- deprecated versions must be removed only after a named migration pass

This keeps version creep explicit.

## Surface compiler concept

Phoenix should implement one compiler module that owns:

- field ordering
- redaction policy
- versioning
- omission rules
- downgrade rules

Recommended compile functions:

```text
compile_witness_surface(predecision_state) -> WitnessSurfaceV1

compile_witness_telemetry(postdecision_witness_output) -> WitnessTelemetrySurfaceV1

compile_intra_phoenix_surface(turn_context, execution_record, postdecision_state) -> IntraPhoenixSurfaceV1

compile_external_agent_handoff(intra_surface) -> ExternalAgentHandoffSurfaceV1
```

The external surface should compile from the internal one, not from raw state.

## What this means for training

This gives a clean answer to the training question.

We do not train the witness on:

- raw conversations
- generic packets
- Dream prose
- audit logs
- post-decision internal coordination state

We train the witness on:

- `WitnessSurfaceV1`

And if later we train a handoff-aware model, that is a separate task over:

- `ExternalAgentHandoffSurfaceV1`

Those are different consumers and should remain different training problems.

## Recommended next step

Do not start model training from this document alone.

Next:

1. freeze `WitnessSurfaceV1` against the existing witness contract
2. freeze `IntraPhoenixSurfaceV1` against the live runtime fields
3. derive `ExternalAgentHandoffSurfaceV1` from the internal surface
4. implement the compiler
5. export a small real corpus for each live surface
6. only then restart witness training or handoff evaluation

## Bottom line

Phoenix needs compiled typed structural surfaces because its authority now lives
in the surround, not in one monolithic model.

This revision makes three important fixes:

1. witness input is separated from witness telemetry
2. internal Phoenix transfer is separated from external handoff
3. closure-family state is explicit instead of being reconstructed from traces

That is the right foundation for both:

- conservative witness training
- serious AI-AI communication
