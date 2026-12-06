# Phoenix Typed Structural Surfaces v1

Written: 2026-05-19  
Status: draft surface contract for Phase A witness training and external
agent-to-agent handoff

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
state around as loosely defined "packets."

That is true for two reasons:

1. Phoenix is no longer just a prompt stack.
   It has a real surround:
   - witness contract
   - Kairos closure operations
   - memory spine
   - commitment / crystallization ledger
   - Dream summaries

2. Different consumers need different state views.
   The witness should not see the same surface that Kairos or another agent
   sees.

So the next step is not to "find" a typed surface inside the raw traces.
It is to **compile** typed structural surfaces from the runtime state that
already exists.

This is closer to what Mari was doing than to a simple "packet" design.
The useful Mari move was not "send a packet." It was:

- define an external structured runtime surface
- make the surface consumer-specific
- let authority live outside the model

Mercy contributes the second important lesson:

- field boundaries should follow **operational authority**
- not just semantic similarity

That means Phoenix should have more than one surface.

## Why we are doing this now

We need these surfaces for two concrete goals.

### 1. Restart witness training honestly

The witness cannot be trained on raw chat turns or generic prompt packets.
It needs a narrow, typed, pre-decision surface with:

- stable field order
- low entropy
- no downstream answer leakage
- only the state it is entitled to know before judging

That is `WitnessSurfaceV1`.

### 2. Make Phoenix strong at AI-AI communication

The new `Kairos + Dream` substrate already carries more useful machine state
than the witness should ever see.

If another agent has to consume Phoenix state, it should not reverse-engineer
that state from prose summaries.

It should receive:

- typed commitments
- typed open obligations
- typed closure-operation results
- typed substrate slices

That is `AgentHandoffSurfaceV1`.

## Design laws

These laws apply to both surfaces.

1. Surfaces are compiled, not authored by the model.
   The model never invents its own surface fields.

2. Every field must be justified by consumer authority.
   If a consumer is not allowed to act on a field, that field stays out.

3. Pre-decision and post-decision fields must not be mixed casually.
   Witness training surfaces are pre-decision.
   Agent handoff surfaces may include post-decision substrate state.

4. Structural state beats prose.
   Use typed fields first, lexical text only as a bounded secondary aid.

5. Privacy is fail-closed.
   Generic handoff should not carry raw private values unless there is an
   explicit scoped reason to do so.

6. One universal packet is the wrong abstraction.
   Phoenix should have multiple compiled surfaces for different consumers.

## Surface split

Phase A needs at least these two surfaces:

1. `WitnessSurfaceV1`
   - consumer: witness transformer
   - timing: pre-decision
   - purpose: answer-time commitment licensing judgment

2. `AgentHandoffSurfaceV1`
   - consumer: external agent or downstream Phoenix subsystem
   - timing: post-decision and post-Kairos-state-update
   - purpose: machine-readable inter-agent state transfer

The second surface is explicitly where the new external substrate should show
up. Not in the witness.

## WitnessSurfaceV1

### Purpose

`WitnessSurfaceV1` is the frozen Phase A training surface for the conservative
witness organ.

It exists to answer one narrow question:

> given the current structured answer-time state, what commitment-licensing
> judgment should the witness make?

It is not a full Phoenix surface.

### Why this surface is narrow

The witness should stay conservative and low-authority.

So this surface deliberately excludes:

- `closure_ops`
- `commitment_substrate_slice`
- `open_commitment_obligations`
- Dream summaries
- post-commit correction lineage
- raw private runtime state not already licensed into the witness contract

Those belong to Kairos, Dream, or agent handoff, not to the witness.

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
      "polarity": "pos | neg",
      "value_mode": "normalized | copy_ref | none",
      "value_ref": "...",
      "scope": "shared | private | internal | none",
      "commitment_strength": "none | soft | hard",
      "hedge": "none | weak | strong"
    }
  ],
  "lex_buffer": {
    "B0": "...",
    "B1": "..."
  }
}
```

### Source of truth

`WitnessSurfaceV1` should be compiled directly from the current deterministic
runtime and witness wrapper contract:

- [phoenix_witness_wrapper_contract_v3.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_wrapper_contract_v3.md)

This document does **not** redefine the field semantics.
It freezes the consumer boundary.

### What stays out

The witness does **not** get:

- `verify_reopen` results
- `resolve_winner` results
- commitment depth
- open contradiction obligations from the ledger
- Dream consolidation hints
- other-agent summaries

That is intentional.

## AgentHandoffSurfaceV1

### Purpose

`AgentHandoffSurfaceV1` is the external machine-facing handoff surface for
Phoenix state transfer between agents or high-authority Phoenix subsystems.

It answers a different question:

> if another agent inherits this conversation state right now, what typed
> commitments, unresolved obligations, and release constraints must it know?

This is where the new external substrate should become legible.

### Why this surface is richer than the witness surface

The receiving agent is not the witness.
It may need to:

- continue a task
- respect open contradictions
- know whether Kairos already attempted a reopen
- know whether a winner-resolution op was denied
- avoid re-deriving obligation state from prose

So this surface is allowed to include:

- closure-op results
- commitment substrate slice
- open obligations
- active commitments
- last decision context

### Privacy rule

This should be a **generic safe handoff** surface, not a privileged memory dump.

So by default:

- shared values may travel literally
- private values are redacted
- if a downstream agent truly needs private content, it should request that
  through a scoped lookup path, not via the generic handoff packet

### Root shape

```text
AgentHandoffSurfaceV1
  schema_version
  handoff_kind
  turn_context
  latest_execution
  recent_closure_ops
  commitment_substrate_slice
  open_commitment_obligations
  active_commitments
  dream_projection
```

### Canonical serialization

```json
{
  "schema_version": "PAHS1",
  "handoff_kind": "post_turn_state",
  "turn_context": {
    "user_id_ref": "...",
    "family": "...",
    "turn_index": 123
  },
  "latest_execution": {
    "decision": "direct_execute | guarded_execute | refresh_and_confirm | clarify_first | compare_children | compare_and_present",
    "reason": "...",
    "staged_candidate_ids": ["..."],
    "committed_binding_ids": ["..."]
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
      "value_mode": "literal_public | redacted_private",
      "value_ref": "...",
      "verification": "observed | user_confirmed | parent_verified | inferred | contradicted",
      "privacy": "shared | private",
      "conflict_status": "none | needs_check | superseded | retracted"
    }
  ],
  "dream_projection": {
    "summary": "...",
    "unstable_keys": ["..."]
  }
}
```

### Source of truth

This surface should be compiled from the live runtime artifacts that already
exist:

- `execution.metadata["closure_ops"]`
- `execution.metadata["commitment_substrate_slice"]`
- `execution.metadata["open_commitment_obligations"]`
- `KairosCommitmentLedger.snapshot()`
- `MercyMemorySpine.active_bindings()`
- `NexusDreamRecord.summary`

Current runtime examples already expose most of this in:

- [nexus_kairos.py](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/nexus_kairos.py)
- [phoenix/cross_layer_replay_experiment.py](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/phoenix/cross_layer_replay_experiment.py)

### Why this is better than prose for AI-AI communication

Because another agent should not have to infer:

- whether a contradiction is open
- whether a reopen was denied
- whether a value is private
- whether the latest decision was pressure-driven

from one natural-language summary sentence.

This surface carries those facts directly.

## Why the two surfaces must stay separate

This is the main architectural point.

If we give the witness the handoff surface:

- the witness becomes entangled with post-decision state
- training leakage risk rises
- the witness starts doing Kairos work
- the clean authority split is lost

If we force agents to use the witness surface:

- AI-AI communication becomes underpowered
- another agent has to reconstruct unresolved obligations from a weak
  pre-decision view
- the external substrate stops paying off

So the split is not redundancy.
It is the mechanism that preserves:

- conservative witness training
- rich external coordination

## Surface compiler concept

Phoenix should implement a dedicated surface compiler rather than ad hoc field
assembly in multiple places.

Recommended compile functions:

```text
compile_witness_surface(turn_context, predecision_runtime_state) -> WitnessSurfaceV1

compile_agent_handoff_surface(turn_context, execution_record, postdecision_runtime_state) -> AgentHandoffSurfaceV1
```

The compiler should own:

- field ordering
- redaction policy
- enum normalization
- omission rules
- schema versioning

## What this means for training

This gives a clean answer to the training question.

We do not train on:

- raw conversations
- generic runtime packets
- Dream prose
- audit logs

We train the witness on:

- `WitnessSurfaceV1`

And if we later train any handoff-aware model, we train it on:

- `AgentHandoffSurfaceV1`

Those are different tasks and should stay different.

## Recommended next step

Do not start training from this note alone.

Next:

1. freeze `WitnessSurfaceV1` against the existing witness contract
2. freeze `AgentHandoffSurfaceV1` against the live runtime fields
3. implement the surface compiler
4. export a small real corpus for both surfaces
5. only then restart witness training or handoff-eval work

## Bottom line

Phoenix needs typed structural surfaces because its authority now lives in the
surround, not in one monolithic model.

`WitnessSurfaceV1` is the narrow training surface.
`AgentHandoffSurfaceV1` is the richer inter-agent coordination surface.

That split is how Phoenix stays both:

- trainable as a small witness system
- and good at AI-AI communication without collapsing back into prose.
