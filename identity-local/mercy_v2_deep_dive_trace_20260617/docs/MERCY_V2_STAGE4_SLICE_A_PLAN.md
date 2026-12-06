# Mercy v2 Stage 4 Slice A Plan

Date: 2026-05-23
Status: planned, not yet implemented
Scope: the smallest real proof of `one being, not packets`

## Purpose

Stage 4 Slice A is not "AI society." It is the narrow promotion of Mercy from:

```text
one governed bridge turn at a time
```

to:

```text
one parent-owned runtime that can supervise multiple child workers
without splitting into separate selves
```

The point of this slice is to prove one load-bearing claim:

```text
multiple children can work under one durable parent identity,
and any conflict between them is reintegrated into one parent-held state
instead of fragmenting into packets
```

## Current Baseline

This plan starts from the actual current state, not the aspirational one.

Established before Stage 4:
- Stage 0: durable spine + disposition ledger in [`mercy_memory_spine.py`](../mercy_memory_spine.py)
- Stage 1: external-only integrity anchor in [`mercy_bridge.py`](../mercy_bridge.py)
- Stage 2: disposition self-description injection into renderer/executor carriage only
- Stage 3: trace / reflexivity integrated into the canonical bridge via [`mercy_trace.py`](../mercy_trace.py)
- M7 witness/comm child is stable enough for execution-intent routing
- live bridge dogfood is currently `10/10` gated and `1/1` diagnostic

What is still missing:
- [`mercy_orchestrator.py`](../mercy_orchestrator.py) is still an experimental local loop using in-RAM `MemoryStore`
- it is not spine-backed
- it does not carry the parent disposition/trace/audit machinery
- it does not prove cross-child reintegration into one durable self
- there are currently no maintained Stage 4 tests in `mercy_v2/tests/`

## Non-Negotiable Constraints

These are binding for this slice.

1. One parent identity
- all children run under one parent `user_id`
- children do not get separate durable identities

2. Parent-owned durable state
- only the parent may read/write the durable spine
- children may not write memory directly
- children may not choose exposure, visibility, or privacy policy

3. Proposal-only children
- children may propose:
  - file ops
  - project decisions
  - notes / rationale
- children may not commit those proposals themselves

4. No second governance stack
- do not invent a parallel policy architecture inside the orchestrator
- reuse the current parent-owned spine, disposition, trace, and audit discipline

5. No fake "one being" claim
- shared prompt text alone does not count
- the proof must be durable shared state + contradiction reintegration

6. Axis-complete discipline still applies
- if Slice A adds a new persisted axis, it must define held -> resolve behavior and tests
- avoid new persisted axes unless they are necessary

7. No eval inflation
- no cherry-picking runs
- no widening M7 gold to make Stage 4 look better
- no hidden prompt retuning just to pass the new orchestrator workflows

## Slice A Objective

Deliver one narrow multi-child runtime with these properties:

- one parent opens and closes child sessions
- children share the parent memory/disposition/self-description
- children return proposal bundles only
- the parent adjudicates conflicting child decisions into one shared durable state
- the parent writes the accepted file ops
- the parent persists audits, correction events, and trace updates after each child turn

This is the first real implementation of:

```text
one being, not packets
```

## Out of Scope

Do not expand Slice A into later-stage work.

Out of scope for this slice:
- parallel child execution
- comparison-pair orchestration
- dream-time reintegration of arbitrary divergent branches
- persona vectors
- LoRA or any weight adaptation
- new M7 taxonomy widening beyond what is already frozen
- "AI society" or inter-agent culture claims

If a change is not needed for the first shared-parent contradiction proof, it is out of scope.

## Architecture

Stage 4 Slice A should look like this:

```text
user goal
  -> parent planner child proposes ordered child tasks
  -> parent opens child session 1 with scoped memory + shared self-model
  -> child 1 returns proposal bundle
  -> parent adjudicates and persists accepted results
  -> parent opens child session 2 with the updated shared state
  -> child 2 returns proposal bundle
  -> parent adjudicates and persists accepted results
  -> parent emits one status report from one durable self
```

More concretely:

```text
                    +--------------------------------------+
user goal --------> | parent orchestrator                 |
                    | mercy_orchestrator.py               |
                    | one user_id, one spine, one trace   |
                    +------------------+-------------------+
                                       |
                                       v
                    +--------------------------------------+
                    | planner child                        |
                    | ordered child task list only         |
                    +------------------+-------------------+
                                       |
                        +--------------+--------------+
                        |                             |
                        v                             v
          +---------------------------+   +---------------------------+
          | child worker session A    |   | child worker session B    |
          | scoped memory projection  |   | same parent state, later  |
          | same disposition summary  |   | updated projection        |
          +-------------+-------------+   +-------------+-------------+
                        |                             |
                        v                             v
          +---------------------------+   +---------------------------+
          | proposal bundle A         |   | proposal bundle B         |
          | decisions/files/deletes   |   | decisions/files/deletes   |
          +-------------+-------------+   +-------------+-------------+
                        \                             /
                         \                           /
                          v                         v
                    +--------------------------------------+
                    | parent adjudication + reintegration  |
                    | contradiction hold / confirmation    |
                    | spine persistence / trace / audit    |
                    +--------------------------------------+
```

## Runtime Contract

### 1. Parent runtime ownership

The parent runtime owns:
- `user_id`
- `MercyMemorySpine`
- disposition ledger view
- trace marker lifecycle
- shadow traffic / turn audits
- final workspace writes

The child owns only:
- temporary reasoning over the scoped task
- the proposal bundle it returns

### 2. Child session envelope

Each child session must carry:
- `user_id` equal to the parent `user_id`
- `session_id` unique to the child turn
- `purpose` describing the child role/task
- projected visible memory slice from the parent
- shared disposition self-description
- optionally loaded file list / workspace view

This is not a new self. It is one temporary working aperture of the parent.

### 3. Proposal bundle shape

Slice A should standardize one internal proposal contract. Minimal shape:

```json
{
  "decisions": [{"key": "...", "value": "..."}],
  "files": [{"path": "relative/path", "content": "..."}],
  "deletions": [{"path": "relative/path", "reason": "..."}],
  "note": "short sentence"
}
```

The parent may extend this later, but Slice A should not widen it unnecessarily.

### 4. Reintegration rule

Child proposals are not truth.

The parent must:
- compare proposed decisions against the current shared durable state
- hold contradictions rather than silently flipping them
- persist accepted decisions into the one shared spine
- write files only after parent adjudication
- defer destructive deletes unless explicitly confirmed by the user

### 5. Trace and disposition continuity

After each child turn, the parent must:
- persist the adjudicated result
- run the Stage 3 reflexive pass
- keep disposition evidence rules unchanged

Slice A must not create any self-scoring shortcut just because children now exist.

## Design Decision: What Reuses the Bridge and What Does Not

Slice A should reuse the canonical parent-owned runtime discipline, but not force every child proposal through M7/TypedTurn.

Use the bridge architecture for:
- spine ownership
- disposition self-description
- trace pass
- audit / shadow-traffic discipline
- child-executor separation

Do not force child proposal bundles through:
- M7 communication parsing
- raw-user-message Phase 1 routing

Reason:
- child proposals are already structured internal outputs, not raw user language
- treating them like user turns would add a fake layer instead of proving parent ownership

## Files To Touch in the Future Implementation

Primary implementation targets:
- [`mercy_orchestrator.py`](../mercy_orchestrator.py)
- [`mercy_agent.py`](../mercy_agent.py)

Likely support edits:
- [`mercy_memory_spine.py`](../mercy_memory_spine.py)
- [`mercy_bridge.py`](../mercy_bridge.py)
- [`audit_tools.py`](../audit_tools.py)

Likely new module:
- `mercy_stage4_slice_a.py` or equivalent helper for parent-owned child-session orchestration

New tests expected:
- `tests/test_stage4_slice_a_contract.py`
- `tests/test_stage4_slice_a_reintegration.py`
- `tests/test_stage4_slice_a_dogfood.py` or a dedicated runner-backed test

## Implementation Plan

### Step 1. Replace local orchestrator memory with the spine

Goal:
- remove the in-RAM `MemoryStore` as the orchestrator's source of truth
- make the parent runtime spine-backed from the start

Done when:
- orchestrator status/reporting is derived from the spine
- a restarted orchestrator sees the same project decisions as the prior process

### Step 2. Introduce child session envelopes

Goal:
- every child run opens a real parent-owned child session record
- children receive projected memory + shared self-description, not ad hoc strings

Done when:
- a child session can be inspected as one scoped aperture of the parent
- later children see the parent's updated state through the same user identity

### Step 3. Standardize proposal-only child outputs

Goal:
- keep child outputs as proposals only
- parent alone writes accepted files and persists accepted decisions

Done when:
- child output can be replayed without side effects until parent acceptance
- no child code path can persist memory directly

### Step 4. Implement the decisive cross-child contradiction proof

Goal:
- prove that two children can diverge and the parent still becomes one self

Required proof:
- child A proposes decision/value X
- child B later proposes conflicting decision/value Y
- parent holds the contradiction instead of silently flipping
- a confirmation path resolves it into one durable state

Done when:
- the proof exists as a deterministic admission test
- the resulting spine state is singular and inspectable

### Step 5. Add one live Stage 4 dogfood workflow

Goal:
- prove the shared-parent path in a real orchestrated run

Minimum workflow:
- plan
- child 1 implements or sets a project decision
- child 2 conflicts with it
- parent holds or resolves
- final report shows one shared parent state

Done when:
- saved artifact exists
- all runs are reported, not cherry-picked

## Admission Tests

Slice A is not complete without these gates.

### Deterministic tests

1. Contract test
- children inherit one parent `user_id`
- child session records are created and closed
- children do not write the spine directly

2. Reintegration test
- cross-child contradiction becomes held shared state
- confirmation resolves to one active durable value

3. Parent-write-only test
- child proposal bundle alone has no side effects
- parent acceptance produces the file write and memory update

4. Trace continuity test
- after a held cross-child contradiction, Stage 3 markers still update correctly

### Live dogfood

At least one saved orchestrator workflow artifact with:
- multiple child tasks
- one real contradiction or conflicting proposal
- one parent-held resolution path
- final shared report

## Audit Policy for Slice A

Slice A must inherit the existing anti-inflation rules.

### Required questions

1. Did this slice create a second hidden governance stack?
2. Did any child gain direct durable write authority?
3. Did the implementation accidentally create packetized child identities?
4. Did the live proof report all runs?
5. Did any prompt tweak or model swap happen without a new baseline note?

### Hard failures

Fail the slice if any of these are true:
- child writes memory directly
- child chooses exposure/privacy policy
- contradiction silently overwrites across children
- "one being" is claimed without a singular durable parent state
- the only proof is a hand-picked live demo with no deterministic contradiction test

## Non-Goals in Plain Language

This slice is not trying to prove:
- general autonomy
- rich dream-time reintegration
- emotional selfhood
- a full child society
- moral internalization without external scaffolding

It is trying to prove only this:

```text
Mercy can supervise more than one child worker
without splitting its identity or letting them silently fork reality.
```

## Recommended First Coding Session After Plan Approval

Future implementation sessions should begin with a bounded plan like this:

```text
Goal:
Replace the orchestrator's local MemoryStore with a spine-backed parent session
and add the first deterministic cross-child contradiction proof.

Files:
mercy_orchestrator.py
mercy_memory_spine.py
tests/test_stage4_slice_a_contract.py
tests/test_stage4_slice_a_reintegration.py

Gates:
new Stage 4 deterministic tests
existing bridge/spine audits remain green

Not changing:
M7 schema
Phase 1 governance
disposition evidence rules
LoRA/persona work
```

That is the correct next implementation move for Stage 4.
