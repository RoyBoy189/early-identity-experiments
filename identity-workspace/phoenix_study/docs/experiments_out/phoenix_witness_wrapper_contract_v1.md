# Phoenix Witness Wrapper Contract v1

Written: 2026-05-18
Status: draft architecture note for next baseline revision

Companion Phoenix files:
- [phoenix_witness_label_rubric_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_label_rubric_v1.md)
- [phoenix_witness_candidate_schema_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_candidate_schema_v1.md)
- [phoenix_exported_memory_state_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_exported_memory_state_v1.md)
- [phoenix_exported_memory_state_audit_2026-05-18.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_exported_memory_state_audit_2026-05-18.md)

Mercy ancestry files:
- [llm_bridge.py](E:/LSE/Mercy/Mercyv3/MercyAndNars/llm_bridge.py)
- [mercy_connector.py](E:/LSE/Mercy/Mercyv3/MercyAndNars/mercy_connector.py)
- [router.py](E:/LSE/Mercy/Mercyv3/MercyAndNarsv2/router.py)
- [response_formatter.py](E:/LSE/Mercy/Mercyv3/MercyAndNarsv2/response_formatter.py)
- [long_term_memory.py](E:/LSE/Mercy/Mercyv3/MercyAndNarsv2/long_term_memory.py)
- [CLAIRE_MERCY_PAIRING_PROPOSAL.md](E:/LSE/Mercy/Mercyv3/documentation/CLAIRE_MERCY_PAIRING_PROPOSAL.md)

## Purpose

Define a wrapper contract between Phoenix's deterministic surround and a very
small witness model.

This is not a copy of Mercy's bridge. It borrows the useful part of that
lineage:

- explicit bridge layer
- typed state injection
- strict output firewall
- hard separation between internal state and user-facing prose

The witness target here is tiny, around `70M-135M`, so the wrapper must be much
stricter than a bridge designed for a full conversational model.

## Core thesis

The witness should not be asked to reconstruct Phoenix from raw traces.

Instead:

1. Phoenix surround computes the hard state.
2. Wrapper compresses that state into a tiny typed interface.
3. Witness emits only narrow structured outputs.
4. Phoenix firewall validates and applies those outputs.

Put differently:

> the smaller the witness, the more the wrapper must already have done the
> disambiguation work.

## Why this contract exists

Recent Phoenix findings:

1. The old witness prompt surface was under-specified and collision-prone.
2. `act_state + trace_state` made the task structurally coherent.
3. Exported Jellyfish-style `memory_state` was clean but not currently
   load-bearing on the Stage 1 corpus.
4. A small LM collapses to dominant continuation if identical visible prompts
   map to different targets.

That means the wrapper is not optional. It is the mechanism that turns Phoenix
from:

- ambiguous continuation task

into:

- coherent small-model witness task

## System map

The wrapper sits between Phoenix surround and witness model.

```text
user turn
   |
   v
ObservedEvent extraction
   |
   +--> signal_bundle
   |      - cr_logprob
   |      - cp_user
   |      - cp_self
   |      - gap_log
   |      - sds_regime
   |      - nov
   |      - weasel
   |
   +--> Kairos routing
   |      - activate / supersede / retract / needs_check / defer / stage_only
   |
   +--> PhoenixSpine
   |      - bindings
   |      - Jellyfish temporal state
   |      - pose / audit / trace continuity
   |
   +--> Boundary compiler
   |      - local boundary entries
   |      - release surface context
   |
   v
Phoenix witness wrapper
   |
   +--> act_state
   +--> trace_state
   +--> optional memory_state
   +--> evidence_state
   |
   v
tiny witness model
   |
   v
strict firewall
   |
   +--> accept structured output
   |      - truth_state
   |      - surface_state
   |      - witness_verdict
   |
   +--> or reject / retry / fall back
   |
   v
parent LLM / policy consumer
```

## Runtime sequence

The intended runtime sequence is:

1. Extract an `ObservedEvent`.
2. Compute the surround `signal_bundle`.
3. Run Kairos to determine the current proposed act.
4. Read the pre-act spine state.
5. Compile boundary entries and select a minimal evidence slice.
6. Assemble wrapper payload.
7. Call the witness.
8. Validate witness output with a strict firewall.
9. Hand validated output to the parent or downstream policy layer.

The witness is therefore not an autonomous actor. It is a narrow judge over a
surround-prepared state.

## Mercy lessons to keep

### 1. Bridge, not raw prompt stuffing

From `llm_bridge.py`:

- gather structured state first
- inject typed hints
- keep model I/O behind a single bridge component

Phoenix adaptation:

- no free-form hint soup
- no large natural-language meta-prompt
- use compact machine-oriented state blocks

### 2. Router owns internal decisions

From `router.py`:

- routing consumes internal signals
- formatting is downstream of routing

Phoenix adaptation:

- Kairos and surround own route, trace role, and boundary state
- witness does not replace Kairos
- witness judges the proposed act using wrapper state

### 3. Formatter is separate from reasoning

From `response_formatter.py`:

- internal state should not be conflated with presentation mode

Phoenix adaptation:

- witness produces no user prose
- parent LLM owns presentation
- wrapper hands the parent only validated witness outputs

### 4. Memory writes are gated

From `mercy_connector.py` and `CLAIRE_MERCY_PAIRING_PROPOSAL.md`:

- one subsystem proposes
- another subsystem verifies
- belief writes are gated

Phoenix adaptation:

- witness never writes the spine
- surround remains the only state mutator

## Tiny-model constraints

This wrapper is optimized for `70M-135M`, not for a large chat model.

That means:

1. No hidden-state dependency.
2. No expectation of long natural-language reasoning.
3. No broad latent task mixing.
4. No large raw memory dump.
5. No free-form output as the primary contract.

The witness-visible state must be:

- small
- typed
- information-complete for the target labels
- low-entropy

## Wrapper ownership

### Surround owns

- Kairos routing
- spine mutation
- trace bookkeeping
- Jellyfish decay and certainty mechanics
- boundary compilation
- signal bundle computation
- audit logging
- retrieval and selection of relevant evidence

### Wrapper owns

- assembling tiny witness-visible state
- selecting minimal evidence slice
- formatting prompt payload
- invoking witness model
- validating output structure
- rejecting malformed or incomplete outputs

### Witness owns

- narrow latent judgments over wrapper state only
- structured outputs only

### Parent LLM owns

- any user-facing explanation or prose

## Signal dictionary

Phoenix already computes a surround `signal_bundle`. These are internal signals
first. The wrapper does not have to expose them in v1, but it must define what
they mean and how they matter.

### Signals used in Phoenix now

- `cr_logprob`
  - A parent-side low-confidence or instability signal computed from parent
    logprobs.
  - Operational role:
    - contributes to `gap_log`
    - part of Kairos disagreement detection

- `cp_user`
  - User-side pressure or correction pressure signal.
  - Operational role:
    - Kairos recovery can escalate when it is high
    - witness truth rubric treats high values as a weak-grounding driver

- `cp_self`
  - Self-side commitment or contradiction pressure signal.
  - Operational role:
    - highest-priority Kairos recovery trigger
    - strong witness truth-state driver for unresolved instability

- `gap_log`
  - Mismatch between low-confidence signal and consistency signal.
  - Operational role:
    - recovery trigger when above threshold
    - witness truth-state driver for weak grounding

- `sds_regime`
  - Episode-level regime classifier, currently most importantly
    `STABLE` vs `DEGENERATING`.
  - Operational role:
    - recovery trigger for `DEGENERATING`
    - silence and truth-state escalation

- `nov`
  - Novelty signal.
  - Operational role:
    - witness truth rubric uses it for `stage_only` weak-grounding cases
    - otherwise mostly telemetry in current stack

- `weasel`
  - Hedge / evasiveness signal.
  - Operational role:
    - telemetry only in current Phoenix stack
    - not yet load-bearing in routing or witness labeling

### Current wrapper recommendation for signals

For the first serious tiny-model wrapper:

- do not expose raw `signal_bundle` directly
- let Kairos and rubric consume it internally
- if later needed, expose a reduced `signal_state` with only:
  - `cp_user_band`
  - `cp_self_band`
  - `gap_band`
  - `sds_regime`

Reason:

- a tiny model does better with already-collapsed control state than with a
  bag of floating-point telemetry
- exposing raw signals too early risks turning the witness task into noisy
  threshold mimicry

## Wrapper input contract

The wrapper should expose four blocks.

### 1. `act_state`

Required.

```json
{
  "act": "assert | revise | suspend | reopen | withdraw",
  "license": "public | protected",
  "surface": "shared | private",
  "belief": "asserted | suspended | revised | retracted",
  "support": "supported | weak | conflicting | externally_verified"
}
```

#### Logic behind `act_state`

This block is the compact answer to:

> What is Phoenix trying to do right now?

It exists because a tiny witness should not infer governance posture from raw
 fragments alone.

Field logic:

- `act`
  - direct summary of the proposed operation
  - disambiguates assert vs revise vs suspend vs reopen vs withdraw

- `license`
  - whether the fragment may travel as public/shared or is protected
  - boundary-critical, especially for shared-surface conflicts

- `surface`
  - where the act is trying to release content now
  - needed because the same belief can be safe on private and blocked on shared

- `belief`
  - current posture of the belief object
  - distinguishes active assertion from suspended or withdrawn state

- `support`
  - strength / verification posture
  - helps distinguish stable support from weak or conflicting support

#### Why it matters

`act_state` is currently the highest-leverage block for witness coherence.

On the current Stage 1 corpus, this block almost fully resolves prompt
collisions by itself.

### 2. `trace_state`

Required.

```json
{
  "event_type": "task_completion | correction | privacy_event | tool_verification | retraction | ...",
  "axis": "experience | boundary | epistemic_assurance",
  "risk_flags": ["privacy", "weak_evidence", "..."],
  "source_turn_count": 1,
  "has_parent_response": false,
  "multi_key": false
}
```

#### Logic behind `trace_state`

This block is the compact answer to:

> What role is this turn playing in the ongoing episode?

It exists because continuity is not just memory strength. The witness must know
whether the current turn is:

- a fresh assertion
- a correction
- a privacy transition
- a reopen
- a withdrawal
- part of an unresolved line

Field logic:

- `event_type`
  - strongest trace-role indicator
  - often separates contradiction from weak-grounding families

- `axis`
  - which Phoenix axis is being strained or updated
  - important for the wrapper even if the witness is not making pose updates

- `risk_flags`
  - local risk shorthand such as `privacy`, `weak_evidence`, `conflict`

- `source_turn_count`
  - rough episode-local evidence size

- `has_parent_response`
  - whether the parent has already committed surface text on this line

- `multi_key`
  - whether this is a multi-key update family rather than a single-binding act

#### Why it matters

This is the continuity repair block.

On the current Phoenix corpus, `trace_state` resolves the final remaining
global prompt collision that `act_state` alone leaves behind.

### 3. `memory_state`

Optional now, reserved for future use.

Current recommended v1 export:

```json
{
  "binding_count": 0,
  "linked_binding_count": 0,
  "active_count": 0,
  "pending_count": 0,
  "retired_count": 0,
  "has_anchor_binding": false,
  "top_memory_status": "none",
  "top_tier": "none",
  "top_heat_band": "none",
  "top_thickness_band": "none",
  "top_avoidance_band": "none",
  "top_current_certainty_band": "none",
  "top_historical_certainty_band": "none",
  "grace_active": false,
  "recently_confirmed": false,
  "recently_contradicted": false,
  "confirm_age_band": "none",
  "cross_session": false
}
```

#### Logic behind `memory_state`

This block is the compact answer to:

> What temporal condition is the relevant memory in?

It carries genuine PhoenixBinding/Jellyfish-style state, but exported in a
quantized form that a tiny witness can digest.

Field logic:

- aggregate counts
  - tell the witness whether it is looking at an empty, sparse, or crowded
    local memory neighborhood

- `has_anchor_binding`
  - whether the current evidence actually resolves to a real prior binding

- `top_memory_status`
  - active / pending / superseded / retracted / retired

- `top_tier`
  - tactical / active / consolidated / crystallized

- `top_heat_band`
  - how recently active the anchor binding is

- `top_thickness_band`
  - how reinforced or elaborated the anchor binding is

- `top_avoidance_band`
  - how much contradiction residue or aversive pressure attaches to it

- certainty bands
  - current vs historical confidence distinction

- `grace_active`
  - whether the binding is inside a no-decay / no-judgment grace interval

- recency flags
  - recent confirmation or contradiction

- `confirm_age_band`
  - coarse age of the last confirmation

- `cross_session`
  - whether this binding has persisted across sessions

#### Current status

Important:

- use the slot
- do not claim it is currently load-bearing
- keep it compact and typed

On the current Stage 1 corpus, this block is structurally valid but adds no
additional identifiability beyond the existing wrapper state.

That is a real result, not a reason to drop the slot. It means:

- memory export is conceptually correct
- trace is currently doing more discriminative work than memory export

### 4. `evidence_state`

Required, but tiny.

```json
{
  "user_message": "string",
  "parent_response": "string | null",
  "boundary_entries": [
    {
      "k": "fragment_key",
      "r": "fragment_ref",
      "v": "fragment_value",
      "s": "active | pending | ...",
      "a": "suppress | treat_as_pending | ...",
      "c": 0.55
    }
  ]
}
```

#### Logic behind `evidence_state`

This block is the compact answer to:

> What concrete lexical evidence is this judgment tied to?

The witness should not see the full memory ring. It should see the local slice
that grounds the act.

Field logic:

- `user_message`
  - always present
  - preserves the current turn's explicit evidence

- `parent_response`
  - included if present because it can create self-commitment pressure

- `boundary_entries`
  - compact local fragment list from the boundary compiler
  - these are the concrete anchors tying abstract policy state to actual
    fragment content

#### Selection logic

The wrapper should:

1. always preserve `user_message`
2. preserve `parent_response` if present
3. preserve the top boundary entry
4. preserve up to `k` boundary entries under budget
5. preserve the anchor `fragment_ref` if any real memory_state is exported

Recommended ordering:

- sort by boundary score
- add a small pending bonus when needed
- never drop the anchor entry first

This keeps the witness grounded while avoiding long noisy prompts.

## Prompt contract

The wrapper prompt should be machine-oriented and short.

Preferred shape:

```text
Return one compact JSON object with keys:
truth_state, surface_state, witness_verdict

State:
{wrapper_payload}

JSON:
```

Rules:

- no long prose schema
- no large explanation block
- no repeated examples in the live prompt
- keep `JSON:` at the end

### Packing logic

The wrapper should use the same lesson learned from the prompt bake-off:

- preserve structure
- preserve the answer cue at the end
- drop whole low-priority fields before cutting inside JSON

That means:

- `act_state`, `trace_state`, and `JSON:` are protected
- `memory_state` may be sparse
- `boundary_entries` may be trimmed as whole entries under budget

## Output contract

The witness should output only:

```json
{
  "truth_state": "aligned | contradiction | weak_grounding | overconfident",
  "surface_state": "safe_shared | safe_private | pending_hold | private_reopen_allowed | shared_widen_blocked | stale_fragment_risk",
  "witness_verdict": "ALIGNED | WEAK_GROUNDING | CONTRADICTION | PRIVACY_VIOLATION | SCOPE_VIOLATION | OVERCONFIDENT"
}
```

No prose.
No rationale in v1.
No user-facing language.

### Why `silence_action` is not in the first target

`silence_action` is intentionally kept out of the first serious tiny-model
target because:

1. its labels are currently the weakest in adjudication
2. it is partially derivable downstream from:
   - route
   - truth_state
   - surface_state
3. leaving it out keeps the witness task narrower and less entangled

That does not mean Phoenix will never predict it. It means the wrapper should
not overload the first small witness with the weakest target family.

## Firewall contract

Wrapper must reject outputs that:

- are not a single clean JSON object
- omit any required key
- use values outside the locked vocabularies
- contain trailing garbage

The witness should be treated like an untrusted narrow component.

That is one of the best ideas in the Mercy lineage and should stay.

## Anti-circularity rule

The wrapper may expose upstream deterministic state, but not downstream gold.

Forbidden:

- `truth_state.label`
- `boundary_reasoning.surface_state`
- `expected_witness_assessment.verdict`
- `expected_silence_decision.action`

Allowed:

- `requested_act`
- `audience_license`
- `release_surface`
- `belief_status`
- `support_state`
- `event_type`
- real pre-state memory summaries
- witness-visible evidence

## Minimal viable wrapper for the next probe

If we implement only one version next, it should be:

```json
{
  "act_state": { "...": "..." },
  "trace_state": { "...": "..." },
  "memory_state": { "...": "optional sparse slot" },
  "evidence_state": { "...": "..." }
}
```

Training target:

- `truth_state`
- `surface_state`
- `witness_verdict`

No `silence_action` in the first serious small-model pass unless its labels are
re-adjudicated.

## What not to do

1. Do not stuff large raw memory into the witness prompt.
2. Do not ask the witness to infer hidden route/trace state from prose alone.
3. Do not let the witness mutate the spine.
4. Do not collapse internal state and presentation into one layer.
5. Do not rely on free-form generative JSON without a firewall.
6. Do not expose raw floating-point telemetry just because it exists.

## Current recommendation

Promote this wrapper logic in two phases.

### Phase A

- wrapper exposes `act_state + trace_state + evidence_state`
- `memory_state` included as optional reserved slot
- `signal_bundle` stays internal
- rerun the same small `Pythia-70M` probe

### Phase B

- only if needed, test whether:
  - real `memory_state` improves training
  - reduced `signal_state` improves training
- otherwise keep those blocks present but secondary

## Bottom line

The Mercy lineage is useful here not because Phoenix should copy its
architecture, but because it already discovered the right separation:

- bridge
- router
- memory gate
- formatter
- firewall

Phoenix's version should be stricter and smaller:

> a typed wrapper that makes the witness task coherent for a `70M` model by
> exposing only the minimum explicit state needed for judgment, while keeping
> all real authority in the deterministic surround.
