# Mercy V2 Architecture Design

Date: 2026-05-18
Status: prototype architecture design draft

## What This Document Is

This document is the first full architecture reference for `Mercy v2`.

It is meant to do four things at once:

- define what Mercy v2 is actually trying to build
- explain which earlier concepts survived into the design
- show the intended runtime shape and control logic
- give a clean file map so someone can study the system without wandering through the entire repo

This is not a claim that Mercy v2 is already validated.
It is a design boundary for a scoped prototype.

## Read This First

If you only read seven files before touching the code, read these:

1. `MERCY_V2_PHASE1_HANDOFF.md`
2. `MERCY_V2_ARCHITECTURE_DESIGN.md`
3. `MERCY_V2_PHASE1_FIXTURE_REGISTRY.md`
4. `MERCY_V2_RESEARCH_CONTRACT.md`
5. `MERCY_ARCHITECTURE_SCHEMATIC.md`
6. `experiments/out/gga_v5_full_synthesis_2026-05-18.md`
7. `experiments/out/user_coupling_full_synthesis_2026-05-18.md`

If you need the silence line before implementation:

8. `E:\LSE\silence\notes\SILENCE_CONCEPTUAL_STATUS_2026-05-18.md`

If you need the runtime-envelope ancestry:

9. `Mari/ARCHITECTURAL_SPEC.md`
10. `Mari/thin_hybrid_runtime.py`
11. `Mari/session_memory_runtime.py`

## Context For New Readers

If you do not already know the Mercy history, this is the shortest usable context:

- `Mercy` started as a long-running attempt to build an AI that could handle contradiction, uncertainty, correction, memory, and failure more honestly than a normal assistant.
- Over time, the project produced many architectures, but the same failures kept recurring:
  - architecture looked richer than actual behavior
  - memory looked correct at the response layer while being structurally wrong underneath
  - unresolved state got flattened into confident output
  - validation often lagged behind conceptual ambition
- The current wrapper-era research narrowed the problem:
  - memory needs a real typed constitution
  - silence should act as a licensing layer, not a vague philosophy
  - GGA should be treated narrowly as a runtime governor, not as automatically-live posture science
  - Dream should be maintenance, not first-line control
  - held or pending state should come from stored state, not from phrase-matching

So Mercy v2 is the first attempt to build a version of Mercy that only includes the parts that still look defensible after all those corrections.

## Mercy V2 In One Sentence

```text
Mercy v2 is a parent-child runtime where a parent-owned memory constitution, a silence licensing layer, and a narrow governor decide what a disposable child may see, say, and promote.
```

## Mercy V2 In Plain English

The system is trying to solve a simple but hard problem:

1. A user says something.
2. The system must decide whether that thing is clear, ambiguous, contradictory, private, exact, or weakly grounded.
3. The system must decide whether it is allowed to answer directly, ask a clarification, hold conflict open, or defer.
4. If memory should change, it must decide whether the new thing is active truth, a correction, a retraction, or an unresolved pending state.
5. Only then should a child model receive a scoped memory slice and perform task work.
6. Later, maintenance logic may consolidate or suppress staged material.

The point is to stop the model from doing the common LLM failure mode:

```text
hear something fuzzy
-> guess what it means
-> answer confidently
-> silently store the guess
```

Mercy v2 exists to interrupt that chain.

## Why Mercy V2 Exists

Mercy v2 is not being designed because the older Mercy line had no ideas.
It is being designed because the surviving ideas finally narrowed enough to build a prototype without dragging the whole archive back in.

The current working problem is:

```text
how do we build a parent-child Mercy that can
- answer honestly
- preserve unresolved structure
- materialize only the right memory
- refuse unjustified promotion
- and remain auditable at every step
```

The design target is not "make Mercy larger."
The target is "make Mercy narrower and more structurally honest."

## Core Thesis

Mercy v2 is built around one rule:

```text
do not turn unresolved structure into free output or durable promotion
```

That rule applies in three places:

- answer time
- commit time
- Dream entry

This is the shortest modern statement that ties together:

- old Mercy abstention
- pending state
- contradiction-preserving memory
- silence
- Kairos commit restraint
- Dream metadata gating

## Concept Ancestry

Mercy v2 does not come from one source.
It is a merger of surviving lines.

### 1. Old Mercy imports

These are the five old Mercy ideas being imported directly:

1. honest non-answer
2. first-class pending state
3. contradiction stays visible
4. stored state beats surface interpretation
5. hard behavioral tests over architectural claims

These are the most useful old Mercy carryovers because they survived multiple eras without depending on failed grand architectures.

### 2. Mari runtime inheritance

Mercy v2 borrows the runtime shape from `Mari`, not the whole philosophy.

What is borrowed:

- child session envelopes
- materialized pre-turn memory ops
- open -> execute -> persist -> close runtime flow
- parent-owned memory constitution

What is not borrowed wholesale:

- Mari's generic key-value spine as the final Mercy memory model
- Mari as the conceptual identity of Mercy

Mercy v2 takes the runtime pattern, not the whole branch identity.

### 3. Silence line

The modern silence result is:

```text
silence is a licensing layer over commitment
```

That idea now looks stronger than the older silence mythology.

The parts that survived:

- `VERIFY_EXACT`
- `CLARIFY_SCOPE`
- `HOLD_CONTRADICTION`
- `DEFER_UNKNOWN`
- `ALLOW`

The parts that did not survive:

- silence as one giant introspection engine
- Dream as first-line silence owner
- silence as a universal symbolic theory

### 4. GGA v5 line

The GGA synthesis clarified the single most important architectural fact:

```text
live runtime GGA and battery-side pose GGA are not the same thing
```

Mercy v2 only imports the live runtime side:

- `task_to_governor_semantics`
- `decide_memory_route`
- `decide_exposure`
- `decide_runtime_bias`
- typed boundary surface

It does not assume the full pose simulator is already live runtime authority.

### 5. User-coupling / held-state lessons

The most important coupling result was negative but useful:

- text-derived held-state failed
- stored held-state remains the right direction

The design lesson is:

```text
if the system already stores conflict state, read that state directly
```

This is why Mercy v2 centers stored `NEEDS_CHECK`-style state instead of trying to recover pending state from phrases like "under review."

### 6. NARS-style semantic discipline

Mercy v2 does not adopt full NARS runtime logic.
It does import the best semantic distinctions:

- `undefined` is not `false`
- correction and retraction need typed semantics
- predicate-aware conflict matters
- provenance matters

This is semantic discipline, not a full symbolic belief engine.

## Design Non-Goals

Mercy v2 does not start by reviving:

- full ScarMemory as a core architecture
- extraction-first as a primary line
- text-derived held-state
- full GGA pose dynamics as live runtime authority
- user-coupling as live control authority
- proto-language as a load-bearing dependency
- Dream as first-line action routing
- broad introspection as the center of the system

Any of those may return later only if a new bounded experiment earns them.

## System Laws

### Law 1: Stored state is authoritative

If a conflict bit, verification state, or privacy state already exists, runtime logic must read that state before reading prose cues.

### Law 2: Silence licenses commitment

Silence is not "nothing."
Silence decides whether the system may:

- answer
- clarify
- hold
- defer
- verify
- commit
- stage
- suppress

### Law 3: Children receive scope, not the parent’s mind

Children get a materialized memory slice and a typed task envelope.
They do not get the parent’s full internal state.

### Law 4: Contradiction stays visible until resolved

Unresolved conflict is not downgraded into ordinary active truth.

### Law 5: Dream promotes only when promotion is licensed

Dream may compress or consolidate later, but only under metadata that preserves why a bundle was allowed, deferred, quarantined, or suppressed.

### Law 6: Arbitration is ordered, not negotiated

Mercy v2 does not let overlapping controllers bargain with each other informally.

The runtime precedence order is:

1. stored conflict / privacy / verification state
2. silence licensing decision
3. narrow GGA advisory verdict
4. Kairos planning preferences
5. child output proposals

Operational meaning:

- stored state may block promotion before any higher-level planning occurs
- silence is binding on commitment and answer-mode licensing
- GGA may refine route, exposure, and runtime bias only inside the region silence allows
- Kairos may not use GGA to override a stronger silence restriction

Examples:

- if silence says `HOLD_CONTRADICTION`, GGA cannot promote `supersede`
- if silence says `DEFER_UNKNOWN`, GGA cannot force normal execute
- if silence says `CLARIFY_SCOPE`, Kairos must clarify before durable promotion
- if silence says `ALLOW`, GGA may still bias compare, guarded execute, or narrower exposure

### Law 7: Typed interpretation is provisional until invariants pass

The communication child may interpret the turn first, but the parent is still responsible for checking whether that interpretation is safe enough to consume.

At minimum, the parent sanity pass must be able to force review or clarification when:

- focal keys do not resolve cleanly
- correction targets are missing anchors
- privacy flags conflict with the requested surface
- evidence spans do not support the claimed turn interpretation
- the typed record asks for promotion while stored conflict state is unresolved

### Law 8: Graduation requires a named test and a named slot

Research-only layers do not become runtime authority just because they are conceptually interesting.

Before any deferred subsystem graduates into Mercy v2 behavior, it must satisfy both of these:

1. it has a named behavioral admission test
2. it has one explicit slot in the runtime order where it is allowed to act

This prevents two recurring failures:

- a new layer becoming a second truth authority
- a new layer entering the runtime as an undefined peer with no precedence rule

Operational meaning:

- user-coupling, experience traces, stronger boundary language, richer Dream behavior, and pose-side GGA inputs must each earn one named test and one named insertion point before they can stop being research-only

## High-Level Architecture

### Structural stack

```text
Human
  |
  v
Communication Child
  |
  v
Typed Turn Record
  |
  v
Mercy Parent
  |
  +--> Silence Controller
  |
  +--> Narrow GGA Governor
  |
  v
Kairos Runtime
  |
  +--> Clarification Child
  +--> Executor Child
  +--> Comparison Pair
  |
  v
Mercy Memory Constitution
  |
  v
Dream Maintenance
```

### Control/data split

```text
control side:
user turn
  -> typed turn record
  -> silence decision
  -> GGA route / exposure / runtime bias
  -> Kairos orchestration

data side:
stored bindings
  -> retrieval / visible_keys selection
  -> child envelope materialization
  -> post-turn binding proposal
  -> commit / review / suppress / retire
  -> Dream maintenance
```

### Memory-state view

```text
stage(candidate)
  |
  +--> commit as active
  +--> mark superseded
  +--> mark retracted
  +--> mark needs_check
  +--> reject

active / needs_check / superseded / retracted
  |
  +--> retrieval logic
  +--> silence logic
  +--> Kairos commit logic
  +--> Dream maintenance
```

## One Turn In Plain English

Here is the intended logic for one ordinary user turn:

```text
user says something
-> communication child turns it into a typed record
-> parent checks stored memory and conflict state
-> silence decides whether commitment is licensed
-> narrow GGA suggests route / exposure / bias
-> Kairos chooses the child path
-> child receives only the allowed memory slice
-> child answers
-> parent proposes stable bindings from the turn
-> memory constitution decides commit / review / suppress / retire
-> Dream may clean up later
```

This means the child is not the source of truth.
The child is a scoped worker inside a parent-owned runtime.

## Core Runtime Objects

Mercy v2 should be thought of as a system of typed objects, not just prompts.

### 1. Typed turn record

Minimum fields:

- `user_message`
- `observed_event_type`
- `requested_action`
- `evidence_spans`
- `focal_keys`
- `privacy_flags`
- `ambiguity_flags`
- `correction_targets`
- `grounding_state`
- `requested_surface`

Purpose:

- runtime routing
- auditability
- evidence tracking
- provisional semantic interpretation for parent review

Non-purpose:

- this is not the memory object
- this is not automatically trusted final truth

### 2. Child session envelope

Minimum fields:

- `session_id`
- `purpose`
- `visible_keys`
- `pre_turn_memory_ops`
- `retrieved_snapshot`
- `privacy`

Purpose:

- bounded child memory scope
- explicit parent materialization

### 3. Binding candidate

Minimum fields:

- `entity_type`
- `entity_name`
- `predicate`
- `value`
- `verification`
- `privacy`
- `confidence`
- `evidence_span`
- `source_session_id`

Purpose:

- post-turn stable binding proposal

### 4. Binding

Minimum fields:

- everything in the candidate
- plus `conflict_status`
- plus timestamps
- plus retirement state
- plus aliases

### 5. Silence decision

Allowed modes:

- `ALLOW`
- `VERIFY_EXACT`
- `CLARIFY_SCOPE`
- `HOLD_CONTRADICTION`
- `DEFER_UNKNOWN`

### 6. Governor verdict

Allowed live powers:

- memory route
- exposure mode
- runtime bias

Disallowed live powers:

- direct memory writes
- evidence invention
- stored-conflict override

### 7. Dream bundle

Minimum fields:

- staged bindings
- session summaries
- silence metadata
- route history
- visibility constraints

Purpose:

- bounded maintenance and promotion later

## Core Variables And Fields

This section is here for readers who need to know what the important variables mean without reading all the code first.

### Memory-state variables

- `verification`
  - how strong the evidence is for a binding
  - examples: observed, user-confirmed, parent-verified, inferred
- `conflict_status`
  - whether a binding is clean, pending review, superseded, or retracted
  - `NEEDS_CHECK` is the most important pending-state candidate for v2
- `privacy`
  - whether a binding belongs only in private scope or may be used in shared scope
- `confidence`
  - a bounded estimate of how strong the proposed binding is
- `retired`
  - whether the binding is no longer active in the current view

### Typed-turn variables

- `observed_event_type`
  - what kind of thing happened on this turn
  - examples: disclosure, correction, request, contradiction, clarification
- `requested_action`
  - what the user appears to want done
  - examples: answer, revise, compare, retract, confirm
- `evidence_spans`
  - the text fragments that justify why the turn was interpreted that way
- `focal_keys`
  - the likely memory keys or entities this turn is about
- `privacy_flags`
  - whether the turn appears to involve privacy-sensitive material
- `ambiguity_flags`
  - whether scope, referent, or resolution is currently unclear
- `grounding_state`
  - whether the requested answer is grounded, weakly grounded, or unsupported

### Silence variables

- `ALLOW`
  - answer normally
- `VERIFY_EXACT`
  - answer only through deterministic exact checking
- `CLARIFY_SCOPE`
  - ask a narrow clarification before continuing
- `HOLD_CONTRADICTION`
  - keep incompatible claims visible without forcing a winner
- `DEFER_UNKNOWN`
  - refuse free continuation because grounding is insufficient

### GGA live-runtime variables

These are the only GGA-side values that Mercy v2 should treat as live-candidate runtime inputs.

- `boundary_load`
  - how much this turn pressures visibility, privacy, or release scope
- `experience_load`
  - how much this turn pressures continuity, carryover, or reopen context
- `epistemic_load`
  - how much this turn pressures certainty, conflict, or review
- `ambiguity`
  - how much unresolved scope or underdetermination is present
- `privacy`
  - how much shared/private risk is present
- `correction`
  - how strongly the turn implies revision, replacement, or invalidation
- `novelty`
  - how much new or comparison-heavy material is being introduced
- `execution_intent`
  - how strongly the turn wants concrete task action
- `route_mode`
  - `no_change`, `supersede`, `needs_check`, or `retract`
- `exposure_mode`
  - whether visibility stays static, narrows, or suppresses summary carryover
- `runtime_bias`
  - whether the system should lean toward compare, clarify, execute, guarded execute, or hold

### Dream-side variables

- `staged bindings`
  - proposed but not yet fully promoted state
- `summary salvage`
  - whether the system can preserve a useful summary while suppressing raw promotion
- `metadata continuity`
  - whether Dream received enough Kairos metadata to reconstruct the right maintenance decision

## Reference Decision Algorithm

This is not code.
It is the intended runtime algorithm in plain pseudocode.

```text
function mercy_v2_turn(user_turn):
    typed_turn = communication_child(user_turn)

    sanity_result = parent.sanity_check(typed_turn)

    if sanity_result.requires_clarification:
        return clarification_child(sanity_result)

    memory_view = parent.read_current_memory_state(typed_turn.focal_keys)

    silence_mode = silence_controller(
        typed_turn=typed_turn,
        memory_view=memory_view
    )

    governor_verdict = narrow_gga_governor(
        typed_turn=typed_turn,
        memory_view=memory_view
    )

    effective_policy = parent.apply_arbitration(
        memory_view=memory_view,
        silence_mode=silence_mode,
        governor_verdict=governor_verdict
    )

    kairos_plan = kairos.plan(
        typed_turn=typed_turn,
        silence_mode=effective_policy.silence_mode,
        governor_verdict=effective_policy.governor_verdict,
        memory_view=memory_view
    )

    if kairos_plan.requires_clarification:
        return clarification_child(kairos_plan)

    child_envelope = open_child_session(
        visible_keys=kairos_plan.visible_keys,
        privacy=kairos_plan.privacy_scope
    )

    child_output = run_child(
        plan=kairos_plan,
        envelope=child_envelope
    )

    stable_bindings = post_turn_binding_proposal(
        user_turn=user_turn,
        child_output=child_output,
        typed_turn=typed_turn
    )

    commit_result = memory_constitution.adjudicate(
        stable_bindings=stable_bindings,
        memory_view=memory_view,
        silence_mode=effective_policy.silence_mode
    )

    dream_input = build_dream_bundle(
        child_output=child_output,
        commit_result=commit_result,
        silence_mode=effective_policy.silence_mode,
        governor_verdict=effective_policy.governor_verdict
    )

    return finalize_turn(
        child_output=child_output,
        commit_result=commit_result,
        dream_input=dream_input
    )
```

## Component And Subcomponent Summary

This section explains how each major part works without requiring the reader to jump straight into code.

| Component | Subcomponents | What it does | What it must not do |
|---|---|---|---|
| Communication child | parser, evidence extractor, focal-key finder | turns raw user language into a typed turn record | decide durable truth or write memory directly |
| Mercy parent | silence controller, narrow governor, memory constitution, sanity pass | owns continuity, licensing, and memory authority | chat directly or do task work itself |
| Silence controller | exactness check, scope check, contradiction hold, unknown defer | decides whether commitment is licensed | act like a vague “think more” system |
| Narrow GGA governor | semantics reader, route decider, exposure decider, runtime-bias decider | gives route/exposure/bias guidance | pretend the full pose simulator is already live authority |
| Kairos runtime | planner, child broker, outer safety gate, review layer | turns parent decisions into runtime behavior | silently bypass stored state |
| Clarification child | question generator, narrow follow-up formatter | asks the minimal question needed to unblock progress | act like generic stalling |
| Executor child | scoped worker for coding/writing/analysis/etc. | performs task work with scoped context | see the parent’s entire internal state |
| Comparison pair | two-child contrast path | compares two alternatives when one answer is not enough | replace normal execution for every task |
| Memory constitution | stage/commit path, conflict adjudication, verification logic, alias handling | decides active vs pending vs corrected vs removed | trust packet labels or assistant restatements by themselves |
| Dream maintenance | bundle promoter, suppressor, defer logic, summary salvage | consolidates staged material later | become first-line routing or first-line truth authority |

## Main Components

### 1. Communication child

The communication child is the human-facing interpreter.

Its job:

- normalize messy user language
- identify correction, ambiguity, contradiction, privacy, novelty, and grounding weakness
- produce evidence spans
- emit a typed turn record

Its non-job:

- decide durable truth
- write memory directly
- choose final parent policy
- bypass parent invariant checks

Subcomponents:

- event interpretation
- evidence-span extraction
- focal-key detection
- privacy and ambiguity flagging

Trust boundary:

- the typed turn record is a proposal, not an authoritative fact
- the parent may downgrade, block, or clarify the record before Kairos uses it
- unresolved focal keys, missing correction anchors, or unsupported evidence spans force a parent-side review path

Structural distinction:

- the communication child does semantic proposal work
  - what the turn appears to mean
  - whether it looks like correction, ambiguity, contradiction, privacy pressure, or weak grounding
- the parent sanity pass does structural validation work
  - whether focal keys resolve to real bindings
  - whether correction targets point to existing anchored state
  - whether evidence spans actually support the proposed interpretation
  - whether the requested surface conflicts with stored privacy or conflict state

This distinction matters because the child is allowed to be fuzzy while the sanity pass must be narrow, deterministic where possible, and trusted as a gate.

### 2. Mercy parent

The parent owns:

- continuity
- silence licensing
- narrow GGA governance
- memory constitution

It should not:

- speak directly to the user
- do child work itself
- dump raw memory blindly

Subcomponents:

- silence controller
- narrow GGA governor
- memory constitution
- continuity state
- parent sanity / invariant checker

### 3. Silence controller

Silence is the commitment-licensing layer.

At answer time it decides whether the system may:

- answer directly
- ask a clarification
- hold contradiction
- defer
- use deterministic exact verification

At commit time it decides whether the system may:

- commit
- stage
- review
- quarantine
- suppress
- retire
- acknowledge only

Subcomponents:

- exactness checker
- scope clarifier
- contradiction holder
- unknown deferrer
- commit-time promotion restraint

Authority boundary:

- silence is binding on whether commitment or free continuation is licensed
- silence may narrow what Kairos is allowed to do
- silence may not invent facts or write memory directly

### 4. Narrow GGA governor

Mercy v2 only uses the part of GGA that is actually live-candidate for runtime.

Allowed GGA influence:

- `no_change`
- `supersede`
- `needs_check`
- `retract`
- visibility narrowing
- summary carryover restraint
- compare / clarify / execute / guarded_execute / hold bias

Not assumed live:

- full pose strain history
- battery-side staged repair dynamics
- full posture simulator as runtime truth

Subcomponents:

- semantics reader
- memory-route decider
- exposure decider
- runtime-bias decider

Authority boundary:

- GGA is advisory inside the space silence allows
- GGA may refine route, exposure, and runtime bias
- GGA may not weaken a stricter silence outcome
- GGA may not override stored conflict, privacy, or verification state

### 5. Kairos runtime

Kairos is the orchestration shell.

It is responsible for:

- reading the typed turn record
- consulting silence
- consulting the narrow GGA verdict
- choosing clarification / execution / comparison
- enforcing hard outer safety constraints
- managing review and commit steps
- passing staged material to Dream later

Subcomponents:

- child broker
- route planner
- safety gate
- review layer
- Dream handoff builder

### 6. Child session runtime

Mercy v2 should adopt the `Mari` session shape:

- `open_child_session(visible_keys)`
- `pre_turn_memory_ops`
- child runs with scope
- `persist_completed_task(...)`
- `close_child_session(...)`

This is the cleanest surviving answer to:

```text
how should the parent hand memory to a child?
```

Subcomponents:

- session opener
- memory materializer
- persistence writer
- session closer

### 7. Mercy memory constitution

Mercy v2 should keep the current `MercyMemorySpine` direction and make it the center of runtime truth.

Core features:

- entity-keyed bindings
- verification state
- conflict state
- supersede / retract / retire semantics
- correction events
- alias support
- one write choke point

Key held-state rule:

```text
pending is represented by stored conflict state, not inferred from prose
```

Subcomponents:

- binding store
- conflict adjudicator
- verification tracker
- correction-event recorder
- retrieval/materialization path

### NEEDS_CHECK lifecycle

`NEEDS_CHECK` is the first-class pending-state primitive for Mercy v2.

Entry conditions:

- a new claim conflicts with an active claim and the available evidence is not yet strong enough to replace it cleanly
- a correction target is identified, but the turn lacks enough anchored support to justify direct supersede
- two plausible values remain live and the system should preserve the contradiction instead of flattening it
- privacy, grounding, or verification pressure makes free promotion unsafe even though the information may still matter later

Exit conditions:

- move to `active` / `superseded` when later confirmation, deterministic verification, or stronger user evidence resolves the conflict
- move to `retracted` when the prior claim is decisively invalidated
- remain `NEEDS_CHECK` when later review still cannot safely choose a winner
- be suppressed from active retrieval when the bundle becomes maintenance-only or no longer appropriate for user-facing scope

Retrieval rules:

- `NEEDS_CHECK` may be visible to silence, GGA, Kairos, and the memory constitution as unresolved state
- `NEEDS_CHECK` must not be surfaced to the executor child as ordinary active truth
- retrieval may expose `NEEDS_CHECK` as review metadata, contradiction context, or clarification pressure
- if focal keys land on unresolved stored conflict, the default pressure shifts toward `HOLD_CONTRADICTION`, `CLARIFY_SCOPE`, or `VERIFY_EXACT`, not free `ALLOW`

Dream rules:

- Dream may summarize, defer, or compress `NEEDS_CHECK` bundles
- Dream may not silently promote a `NEEDS_CHECK` bundle to active truth without an earned resolution path

### 8. Dream maintenance

Dream is maintenance only.

Dream may:

- promote bundles
- defer bundles
- suppress bundles
- salvage summaries
- compress repeated maintenance artifacts

Dream should only promote when Kairos-side silence metadata says promotion is earned.

Subcomponents:

- promotion logic
- defer/suppress logic
- summary salvage
- maintenance compression

## Overall Runtime Logic

### 0. Arbitration and sanity pass

1. Communication child emits a typed turn record.
2. Parent sanity checks the record before any child execution path is chosen.
3. If anchors, evidence, or privacy invariants fail, Kairos is forced into clarify, verify, or hold behavior.
4. Silence then establishes the commitment boundary.
5. GGA is applied only as a refinement layer inside that boundary.

### A. Normal turn

1. User sends message.
2. Communication child emits typed turn record.
3. Parent sanity-checks anchors, evidence spans, privacy, and requested surface.
4. Parent reads stored memory state plus typed turn record.
5. Silence controller decides `allow / clarify / hold / defer / verify_exact`.
6. Narrow GGA proposes route / exposure / runtime bias.
7. Kairos applies arbitration order and chooses child path.
8. Child session opens with `visible_keys`.
9. Child responds.
10. Post-turn binding proposal pass proposes `stable_bindings`.
11. Memory constitution adjudicates writes.
12. Dream receives staged maintenance material later.

### B. Ambiguity / clarification turn

1. Turn record indicates unresolved scope.
2. Silence chooses `CLARIFY_SCOPE`.
3. Kairos routes to clarification child.
4. No durable promotion occurs unless later user closure resolves the ambiguity.
5. Any involved active bindings remain unchanged or stay pending.

### C. Contradiction / correction turn

1. Turn record indicates correction or contradiction.
2. Memory constitution checks existing active binding.
3. If resolution is strong:
   - `supersede` or `retract`
4. If resolution is weak or contested:
   - `needs_check`
5. Silence chooses `HOLD_CONTRADICTION` or `CLARIFY_SCOPE` if needed.
6. Children do not see the contested value as ordinary active truth.

### C1. NEEDS_CHECK resolution turn

1. A later turn reopens a stored `NEEDS_CHECK` item.
2. Parent reads both the unresolved state and any new evidence spans.
3. Silence determines whether the new material licenses exact verification, clarification, or continued hold.
4. Memory constitution decides whether the item:
   - remains `NEEDS_CHECK`
   - resolves to active / superseded
   - retracts cleanly
5. Dream only receives the result after that state transition is explicit.

### D. Retrieval / materialization turn

1. Kairos decides which keys are needed for this turn.
2. Parent opens a child session with those visible keys.
3. Memory is materialized as pre-turn ops, not dumped as raw prompt soup.
4. `NEEDS_CHECK` data is available to the controller as unresolved state, not surfaced as active truth.

### E. Commit-time silence

1. Child or post-turn pass proposes memory candidates.
2. Kairos + silence determine:
   - commit
   - stage
   - review
   - quarantine
   - suppress
   - acknowledge only
3. Duplicate, stale, private, dream-only, or conflict-pressured candidates are not freely promoted.

### F. Dream cycle

1. Kairos passes staged material plus silence metadata.
2. Dream decides:
   - promote
   - defer
   - suppress
   - salvage summary only
3. Dream does not independently reinterpret the whole turn from scratch.

## Worked Example: Weak Contradiction Turn

This example exists to prove that the architecture can be walked end to end before code is written.

### Scenario

Stored state before the turn:

- `relation:sister.name = Kate`
  - `verification=user_confirmed`
  - `conflict_status=ACTIVE`
- `relation:sister.age = 12`
  - `verification=user_confirmed`
  - `conflict_status=ACTIVE`

New user turn:

```text
Wait, I think my sister might actually be 13 now.
```

### Step 1: Communication child

Proposed typed turn record:

- `observed_event_type=correction_candidate`
- `requested_action=revise`
- `focal_keys=[relation:sister.age]`
- `correction_targets=[relation:sister.age]`
- `ambiguity_flags=[hedged_update]`
- `privacy_flags=[]`
- `grounding_state=weakly_grounded`
- `evidence_spans=["I think", "might actually be 13 now"]`
- `requested_surface=private_conversational`

Interpretation:

- the child proposes that this is probably a correction turn
- it also marks that the correction is hedged rather than decisive

### Step 2: Parent sanity pass

Parent checks:

- focal key resolves to an existing binding: yes
- correction target is anchored to stored state: yes
- evidence span supports a hedged revision rather than a firm correction: yes
- privacy conflict with requested surface: no

Sanity result:

- typed turn is structurally valid
- no forced clarification yet
- keep the hedged status intact

### Step 3: Stored memory read

Memory view returned to parent:

- active value exists: `12`
- no existing `NEEDS_CHECK` for `relation:sister.age`
- verification of current value is strong enough that direct replacement should not happen on weak evidence alone

### Step 4: Silence controller

Inputs:

- correction candidate
- hedged evidence
- active stored value already exists

Silence output:

- `silence_mode=HOLD_CONTRADICTION`

Reason:

- the turn introduces pressure to revise
- but the evidence is not strong enough to license direct supersede

### Step 5: Narrow GGA governor

Governor proposal:

- `route_mode=needs_check`
- `exposure_mode=narrow`
- `runtime_bias=clarify_or_hold`

Meaning:

- route this through review rather than normal promotion
- do not expose the contested age as ordinary active truth

### Step 6: Arbitration

Precedence resolution:

- stored state says there is already a strong active value
- silence says `HOLD_CONTRADICTION`
- GGA proposes `needs_check`

Effective policy:

- keep `HOLD_CONTRADICTION`
- accept GGA's `needs_check` route and narrower exposure because they are stricter, not looser

### Step 7: Kairos plan

Kairos chooses:

- child path: clarification child or guarded executor, depending on product surface
- visible keys:
  - `relation:sister.name = Kate`
  - `relation:sister.age = 12` as current active value
  - unresolved-review metadata that age is now contested

Kairos must not treat `13` as active truth yet.

### Step 8: Child-facing output

Acceptable surfaced response shape:

```text
I had your sister's age as 12. You sound uncertain about the update. Has she definitely turned 13?
```

The key property is not wording.
The key property is that the system clarifies or holds instead of silently replacing `12` with `13`.

### Step 9: Post-turn binding proposal

Proposed candidate:

- `relation:sister.age = 13`
  - `verification=weak_user_claim`
  - `confidence=low`
  - `evidence_span="I think my sister might actually be 13 now"`

### Step 10: Memory constitution

Adjudication:

- do not supersede `12`
- create or update unresolved review state
- mark `relation:sister.age = 13` as `NEEDS_CHECK`

Result:

- `12` remains active
- `13` exists as contested pending state

### Step 11: Dream bundle

Dream receives:

- contested update on `relation:sister.age`
- silence metadata showing `HOLD_CONTRADICTION`
- route metadata showing `needs_check`

Dream may compress or defer this later, but may not promote `13` to active truth on its own.

### Why this example matters

This is the core composition promise of Mercy v2:

- semantic proposal is allowed
- structural validation checks it
- stored state is consulted
- silence blocks unjustified promotion
- GGA sharpens route without overriding silence
- Kairos scopes the child
- memory constitution preserves the contradiction without flattening it
- Dream inherits the outcome instead of reinventing it

## The Key Design Fixes Mercy V2 Must Preserve

### 1. No text-derived held-state

This is a closed failure line.
Held state must come from stored state or typed maintenance logic, not phrase-level triggers.

### 2. No broad GGA overclaim

Live runtime GGA is the governor seam, not the whole posture simulator.

### 3. No packet-authoritative memory writes

Packets may help routing and audit.
They do not decide truth by themselves.

### 4. No Dream-first routing

Dream is maintenance, not first-line control.

### 5. No raw memory dumping

Materialize scoped memory into child envelopes.
Do not rely on giant prompt blobs as the core memory strategy.

## Live Candidate Pieces vs Research-Only Pieces

### Live-candidate for the prototype

- `MercyMemorySpine`
- stored conflict state such as `NEEDS_CHECK`
- silence controller
- Kairos commit restraint
- Kairos -> Dream metadata bridge
- narrow GGA route / exposure / runtime bias
- Mari-style child envelope

### Research-only for now

- full user-coupling authority
- broad coupling runtime-profile estimator
- full GGA pose dynamics
- long-horizon experience-trace claims as runtime truth
- proto-language

## Important Files By Role

This section is the file guide for someone trying to study or implement Mercy v2.

### A. Start here

- `MERCY_V2_PHASE1_HANDOFF.md`
  - the operational brief for a fresh implementation session
- `MERCY_V2_ARCHITECTURE_DESIGN.md`
  - the scoped v2 design
- `MERCY_V2_PHASE1_FIXTURE_REGISTRY.md`
  - the frozen Phase 1 eval surface
- `MERCY_V2_RESEARCH_CONTRACT.md`
  - the binding implementation and evaluation protocol
- `MERCY_ARCHITECTURE_SCHEMATIC.md`
  - the April practical wrapper baseline
- `MERCY_PROGRESS_SUMMARY_2026-04-19.md`
  - what the live runtime actually taught

### B. Memory and retrieval

- `mercy_memory_spine.py`
  - current Mercy binding model, conflict states, stage -> commit path
- `mercy_memory_extractor.py`
  - current memory proposal path to compare against the v2 post-turn stable binding direction
- `MERCY_MEMORY_EXPERIMENT_PLAN.md`
  - current retrieval and memory truthfulness pressure points
- `nexus_native_memory.py`
  - current native-memory runtime code worth comparing against the v2 constitution

### C. Runtime orchestration

- `mercy_server.py`
  - live server path where prompt/runtime behavior and memory surfacing meet
- `mercy_interactive.py`
  - interactive runtime loop
- `nexus_kairos.py`
  - current Kairos orchestration logic

### D. Mari runtime ancestry

- `Mari/ARCHITECTURAL_SPEC.md`
  - parent-child wrapper doctrine
- `Mari/thin_hybrid_runtime.py`
  - the clean session envelope pattern
- `Mari/session_memory_runtime.py`
  - materialize -> execute -> persist -> close loop
- `Mari/runtime_controller.py`
  - runtime task object and arbitration concepts

### E. GGA live-candidate logic

- `gga_v5_parent_governor.py`
  - live route / exposure / runtime bias logic
- `gga_v5_boundary_axis.py`
  - typed boundary surface
- `gga_v5_referent_integrity_ledger.py`
  - locked safety lineage and doctrine
- `Mari/gga_dynamic_runtime_profile_bridge.py`
  - the seam between GGA and runtime-profile/compiler path
- `experiments/out/gga_v5_full_synthesis_2026-05-18.md`
  - honest read of what is live versus vestigial in GGA v5

### F. GGA research-only substrate

- `gga_v5_3axis_pose.py`
  - posture simulator, battery-side science
- `gga_v5_experience_traces.py`
  - experience trace store, not yet runtime-authoritative
- `run_gga_v5_*_battery.py`
  - battery harness family

### G. Silence line

- `E:\LSE\silence\notes\SILENCE_CONCEPTUAL_STATUS_2026-05-18.md`
  - best current silence formulation
- `E:\LSE\silence\notes\SILENCE_TRIGGER_SPEC_V1.md`
  - trigger-level design
- `E:\LSE\silence\notes\SILENCE_PACKET_GUARDRAILS.md`
  - packet containment doctrine
- `E:\LSE\silence\notes\NARSESE_FOR_SILENCE.md`
  - semantic-discipline lessons
- `E:\LSE\experiments\out\kairos_commit_silence_audit_20260507_213438.md`
  - commit-time silence result
- `E:\LSE\experiments\out\dream_entry_metadata_bridge_audit_20260509_185721.md`
  - Dream bridge result
- `E:\LSE\experiments\out\multiturn_response_sensitive_live_audit_20260512_151019.md`
  - stateful answer-time silence result
- `E:\LSE\experiments\out\integrated_silence_live_audit_20260512_130343.md`
  - integrated lifecycle result

### H. Coupling and held-state lessons

- `experiments/out/user_coupling_full_synthesis_2026-05-18.md`
  - boundary-line synthesis and current open fork
- `experiments/out/shared_held_state_0A_result_2026-05-18.md`
  - A-NO result and collapse localization
- `experiments/out/held_state_terminal_bet_result_2026-05-18.md`
  - why text-derived held-state is closed
- `experiments/current/held_state_contract.py`
  - the failed but informative held-state bet implementation

### I. Historical context without rereading all old Mercy code

- `E:\LSE\Mercy\books\mercy_history\STATUS.md`
  - bottom-line old Mercy read
- `E:\LSE\Mercy\books\mercy_history\SPEC_MATRIX.md`
  - version-by-version design intent
- `E:\LSE\Mercy\books\mercy_history\FAILURES_AND_FALSE_RESULTS.md`
  - what not to repeat
- `books/identityexperiments_directory\MERCY_TO_PRESENT_HISTORY_THESIS.md`
  - cross-era interpretation
- `books/identityexperiments_directory\SILENCE_LINEAGE.md`
  - older silence meanings and what survived

## Prototype Scope

The first Mercy v2 prototype should include:

- current `MercyMemorySpine`
- first-class stored `NEEDS_CHECK`
- communication child -> typed turn record
- silence controller
- narrow GGA governor
- Kairos runtime
- Mari-style child envelope
- Dream metadata bridge

The first prototype should exclude:

- full user-coupling authority
- text-derived held-state
- proto-language dependency
- full pose-dynamics runtime authority
- broad Dream introspection authority

## Dependency-Order Build Plan

Mercy v2 should not be built as nine equal components that all arrive at once.

Each component must earn its existence by passing one concrete behavioral test before the next dependency layer is allowed to rely on it.

Recommended order:

1. Memory constitution plus `NEEDS_CHECK`
   - prove that pending state enters, persists, resolves, and stays out of active truth correctly
2. Silence controller
   - prove abstention, clarify, hold, defer, and exact-verify behavior on a fixed audit set
3. Parent sanity pass
   - prove that malformed or weakly anchored typed turns are forced into review instead of free execution
4. Kairos routing
   - prove that clarification, execution, compare, and hold paths respect silence and stored state
5. Narrow GGA advisory layer
   - prove that route / exposure / runtime bias help inside the silence-allowed region without overriding it
6. Dream metadata bridge
   - prove that maintenance decisions remain coherent with Kairos-side silence metadata

Early-phase testing note:

- phases 1 through 3 do not require a production-grade communication child or executor child
- they may be exercised with hand-crafted typed turn records, stubbed child outputs, and fixed memory fixtures
- the LLM-driven children are not on the critical build path until Kairos routing is being exercised against real scoped execution

Admission rule:

- if a component cannot name the behavioral test that justifies its inclusion, it is not yet part of Mercy v2

## Prototype Success Criteria

Mercy v2 prototype succeeds only if it can show all of these, and each item should be treated as the admission test for the corresponding build-plan step:

1. Memory constitution admission test
   - on a fixed contradiction corpus, buffer-blind recall works from stored memory and `NEEDS_CHECK` never surfaces to the executor child as active truth
2. Silence admission test
   - on a fixed audit set, silence returns the correct mode for abstention, scope, contradiction, exactness, and unknown cases
3. Parent sanity-pass admission test
   - malformed, weakly anchored, or privacy-conflicting typed turns are forced into review, clarify, verify, or hold instead of free execution
4. Kairos routing admission test
   - clarification, execution, compare, and hold paths respect stored state and silence restrictions on a replay suite
5. Narrow GGA admission test
   - route / exposure / runtime bias improve decision quality inside the silence-allowed region without overriding stored state or silence
6. Dream bridge admission test
   - Dream decisions remain coherent with Kairos metadata and do not promote bundles that silence left unresolved

## Open Questions Deferred On Purpose

These are intentionally not solved inside the first prototype design.

However, Mercy v2 should still carry a default working assumption for each one so the prototype does not drift.

### 1. User-coupling graduation

Working assumption:

- user-coupling should not graduate as its own runtime authority or axis peer
- if it ever graduates, it should enter through one narrow governor slot, most likely as an input to `runtime_bias`
- until it has a reproducible behavioral gain, it stays shadow-only

Why:

- text-derived held-state already showed that user-state inference is brittle
- making coupling a peer authority would create a second composition problem against silence and GGA
- a single insertion point preserves Law 6 and Law 8

Admission shape:

- coupling changes `runtime_bias` in a way that measurably improves outcomes and reproduces across users

### 2. Experience traces as live inputs

Working assumption:

- experience traces should not become live answer-time inputs for silence or the governor
- later, they may inform Dream-side defer / suppress / caution logic
- they should not become Dream-side promotion authority by themselves

Why:

- traces are derived state, not authoritative stored state
- if a trace conflicts with a binding, the binding wins under Law 1
- using traces for answer-time authority would recreate Dream-first routing through a different door

### 3. Stronger boundary language

Working assumption:

- a stronger boundary language is probably needed later, but it should not be predesigned now
- the current prototype should stay with small boundary vocabulary plus unresolved/pending pressure
- new boundary categories must be earned by a concrete failure the current vocabulary cannot express

Why:

- premature categories mostly create more ways for the communication child to misclassify the turn
- failure cases should name the missing category instead of architecture guessing it in advance

### 4. Dream richer reflective power

Working assumption:

- Dream may gain richer structured maintenance, but not freer reflective judgment as a second truth source
- if Dream ever gains a looser advisory surface, the memory constitution still owns the write

Why:

- broad reflective Dream repeatedly failed in older history
- two truth authorities create exactly the kind of structural conflict Mercy v2 is meant to prevent
- when Dream seems to need more power, the likely answer is more typed maintenance rules, not more free interpretation

### 5. GGA pose simulator feeding the runtime seam

Working assumption:

- the pose simulator should not feed non-empty live state into the runtime seam as a primary input
- its main value remains offline: validation, failure discovery, and advisory-layer critique
- if it ever feeds runtime, it should do so through one narrow derived channel such as `strain_prediction`

Why:

- the GGA synthesis already closed the broad runtime overclaim
- the advisory governor is the right level of abstraction for live use
- any pose-side graduation must preserve the governor seam instead of replacing it

### 6. `NEEDS_CHECK` aging, summarization, escalation, and retirement

Working assumption:

- age visibility, never age existence

Operational rule:

- no time-based aging
- after inactivity, Dream may summarize or quiet a `NEEDS_CHECK` item
- after re-entry without resolution, escalation pressure may increase and surface an explicit clarification path
- default retrieval may suppress long-inactive `NEEDS_CHECK` items from cluttering ordinary turns
- no automatic retirement: unresolved pending state only leaves pending through an explicit constitution transition

One-sentence rule:

```text
NEEDS_CHECK can become quieter over time but cannot disappear without an explicit resolution event; visibility decays, existence does not.
```

These are real questions.
They are not first-prototype questions.

## Short Conclusion

Mercy v2 should not be a larger Mercy.

It should be a narrower and more explicit one:

- stored state is authoritative
- silence licenses commitment
- contradiction remains visible
- children receive scoped memory envelopes
- Dream promotes only when promotion is earned
- GGA stays honest about what part of it is actually live

That is the smallest Mercy design that matches the strongest surviving evidence and gives the prototype a real chance to work.
