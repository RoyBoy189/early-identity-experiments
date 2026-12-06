# Legacy Supervisor Architecture Specification v1

## Purpose

This document defines the forward-path architecture for `Legacy`.

`Legacy` is the codename for a proactive supervisor layered on top of `Mari`.
It is not "legacy code" in the usual software sense.

The design goal is:

- keep `Mari` as the validated cognition and memory kernel
- add bounded proactive behavior above it
- avoid collapsing back into a monolithic speculative system

## Why This Exists

The current `Mari` mainline is strong at:

- parent-owned durable memory
- disposable child sessions
- narrow memory exposure
- post-generation checks
- targeted repair

But it is intentionally thin. It does not yet provide:

- proactive action selection
- scheduled maintenance behavior
- event-driven background work
- a durable control loop for "assistant-like" operation

`Legacy` exists to add those capabilities without replacing the validated `Mari`
core.

## Architectural Position

`Mari` and `Legacy` have different roles.

### `Mari Core`

`Mari` remains the kernel:

- `ParentMemorySpine` is the durable memory source of truth
- disposable child sessions remain the default worker model
- postgen validation and targeted repair remain the primary quality mechanism

### `Legacy Supervisor`

`Legacy` is a parent-side orchestration layer above `Mari`:

- ingests events
- evaluates triggers
- proposes actions
- decides whether action is allowed
- opens bounded child executions through `Mari`
- commits approved results back into parent memory

### `Dream`

`Dream` is not the whole architecture.

It is one maintenance service inside `Legacy` responsible for:

- consolidating evidence into durable memory
- retiring stale or superseded items
- pruning or compressing memory views
- producing parent-side reflection artifacts

## Core Claim

The right abstraction for a Kairos-like system is not:

- one giant always-on introspection engine

It is:

- a layered supervisor with explicit data contracts and bounded services

The supervisor should be able to answer, for every action:

- what event triggered this
- what memory was consulted
- what policy allowed it
- what child session executed it
- what was committed afterward

## Design Principles

- `Parent authority`: durable memory, policy, and commit logic remain parent-owned.
- `Disposable workers`: children do work and then disappear.
- `Cheap-first gating`: evaluate low-cost gates before model calls.
- `Bounded proactive behavior`: every background action has scope, time budget, and commit rules.
- `Factored feedback`: action quality, memory quality, and policy quality are measured separately.
- `Auditability`: every proactive action should leave a usable trace.
- `Optional structure`: strict wrappers are tools, not the universal architecture.

## Non-Goals For v1

Do not make `Legacy` depend on:

- full swarm or teammate orchestration
- remote bridge infrastructure
- continuous uncontrolled loops
- unrestricted self-modification
- broad autonomous internet behavior
- giant inference graphs

Those may become later modules, but they are not required for the initial
supervisor.

## System Layers

## 1. `Mari Core`

This layer already exists in rough form.

Responsibilities:

- own `ParentMemorySpine`
- open and close child sessions
- materialize narrow memory slices
- run task generation
- run postgen checks
- run targeted repair
- persist approved bindings and session summaries

Primary modules:

- `ParentMemorySpine`
- `ThinHybridRuntime`
- checker and repair runtime

## 2. `Legacy Event Layer`

This layer gathers the things the supervisor can react to.

Examples:

- user messages
- task completions
- repair failures
- memory conflicts
- stale-memory candidates
- scheduled maintenance ticks
- explicit external signals from tools or hooks

The event layer does not decide what to do. It only normalizes inputs into typed
events.

## 3. `Legacy Policy Layer`

This layer decides whether a triggered action is allowed.

Responsibilities:

- privacy checks
- tool-scope checks
- budget checks
- cooldown checks
- user-consent requirements
- repo or task sensitivity classification

This layer should be deterministic wherever possible.

## 4. `Legacy Planner`

This layer turns eligible events into bounded action proposals.

Responsibilities:

- propose what to do next
- define priority
- choose execution mode
- choose memory scope
- attach time and retry budgets

The planner does not directly mutate durable memory.

## 5. `Legacy Execution Broker`

This layer converts an approved proposal into a concrete child run through
`Mari`.

Responsibilities:

- open a child session
- expose only required memory
- attach tool restrictions
- track execution metadata
- collect outputs for review

## 6. `Legacy Review And Commit Layer`

This layer decides what becomes durable.

Responsibilities:

- validate child output
- decide whether repair is needed
- decide whether action succeeded
- promote candidate memories into durable bindings
- update session summaries
- record failures and suppressed actions

## 7. `Legacy Dream Service`

This layer performs slower maintenance work over accumulated evidence.

Responsibilities:

- cluster or group related candidate memories
- merge redundant facts
- mark stale or superseded items
- produce parent-readable summaries
- optionally propose items that need user confirmation

## Core Data Contracts

The supervisor should be typed around small explicit records.

### `LegacyEvent`

Fields:

- `event_id`
- `event_type`
- `timestamp`
- `source`
- `session_id`
- `payload`
- `privacy_scope`

### `ObservationRecord`

Parent-side normalized signal extracted from events.

Fields:

- `observation_id`
- `event_id`
- `kind`
- `summary`
- `confidence`
- `tags`
- `derived_from`

### `CandidateMemory`

A not-yet-committed memory candidate.

Fields:

- `candidate_id`
- `user_id`
- `kind`
- `key`
- `value`
- `evidence`
- `verification_status`
- `conflict_status`
- `privacy`
- `confidence`

### `LegacyGoal`

Represents a supervisor objective that may justify action.

Examples:

- resolve user-followup need
- refresh stale memory
- consolidate recent sessions
- run scheduled maintenance
- escalate unresolved conflict

### `ActionProposal`

The planner's unit of work.

Fields:

- `proposal_id`
- `goal`
- `trigger_event_ids`
- `reason`
- `priority`
- `execution_mode`
- `required_memory_keys`
- `tool_scope`
- `max_runtime_sec`
- `retry_budget`
- `requires_user_approval`

### `ExecutionEnvelope`

The broker's concrete runtime request.

Fields:

- `proposal_id`
- `child_session_id`
- `visible_keys`
- `pre_turn_memory_ops`
- `tool_scope`
- `time_budget_sec`
- `metadata`

### `ExecutionRecord`

Captured after the child run.

Fields:

- `proposal_id`
- `child_session_id`
- `status`
- `latency_ms`
- `initial_output`
- `repaired_output`
- `checker_report`
- `committed_items`
- `suppressed_commits`

## Control Loop

`Legacy` operates as a bounded supervisor loop.

### Step 1: Ingest

Receive events from:

- user turns
- post-turn hooks
- scheduled maintenance ticks
- memory subsystem notifications
- explicit tool callbacks

### Step 2: Normalize

Convert raw inputs into:

- `LegacyEvent`
- `ObservationRecord`
- optional `CandidateMemory`

### Step 3: Trigger Evaluation

Evaluate whether any supervisor goals should activate.

Trigger classes:

- `reactive`: immediate response to a fresh event
- `maintenance`: cleanup or consolidation
- `scheduled`: time-based tasks like dream passes
- `escalation`: repeated failure or conflict conditions

### Step 4: Policy Gates

Apply cheap deterministic gates first.

Recommended gate order:

1. feature enabled
2. privacy scope allowed
3. cooldown passed
4. budget available
5. duplicate or already-satisfied check
6. required evidence present
7. user approval requirement
8. child execution

### Step 5: Proposal Generation

If gates pass, produce an `ActionProposal`.

The proposal should be explicit about:

- why action is needed
- what memory is required
- what tools are allowed
- how long it may run
- what commit rules apply

### Step 6: Execution

The broker opens a bounded child session through `Mari`:

- materialize a narrow memory slice
- run with scoped tools
- collect output
- run postgen checks
- attempt targeted repair if policy allows

### Step 7: Review

Review decides:

- accept action
- repair once
- suppress commit
- escalate for confirmation
- record failure only

### Step 8: Commit

Only approved results enter durable parent memory.

Commit surfaces:

- durable bindings
- session summaries
- conflict updates
- stale or retired markers
- audit artifacts

## Trigger Families

`Legacy` should have a small number of high-quality trigger families.

### 1. User-Facing Reactive Triggers

Examples:

- unresolved followup from previous turn
- explicit user preference detected
- recurring task pattern worth saving

### 2. Memory Hygiene Triggers

Examples:

- conflict detected across recent sessions
- stale fact likely superseded
- private memory exposed too broadly

### 3. Dream Triggers

Examples:

- enough new candidate memories accumulated
- enough time since last consolidation
- enough session churn to justify pruning

### 4. Escalation Triggers

Examples:

- repeated failed repairs
- repeated suppressed actions
- repeated unresolved conflict on the same key

## Dream Service

`Dream` is a bounded maintenance service, not an unrestricted introspection mode.

Inputs:

- candidate memories
- recent session summaries
- conflict markers
- stale-memory candidates

Outputs:

- merged or upgraded durable bindings
- retired or superseded markers
- parent-side maintenance summary
- optional items requiring user confirmation

Rules:

- no uncontrolled tool use
- no direct user-facing behavior unless explicitly routed
- no silent overwrite of high-confidence memories
- no broad full-memory rewrite without checkpointing

## Memory Pipeline

The memory pipeline should be explicitly multi-stage.

### Stage 1: Capture

Capture observations and candidate memories from turns and events.

### Stage 2: Validate

Run conflict checks, privacy checks, and evidence sufficiency checks.

### Stage 3: Commit

Promote approved candidates into `ParentMemorySpine`.

### Stage 4: Consolidate

Use `Dream` to merge, compress, retire, and organize durable memory.

This is the main architectural idea worth borrowing from the Hoemwork pattern:

- rolling evidence
- durable memory extraction
- slower consolidation pass

instead of one undifferentiated memory write path.

## Execution Modes

`Legacy` should support a small set of explicit execution modes.

### `reactive_child_run`

Use for immediate bounded work tied to a fresh event.

### `maintenance_child_run`

Use for non-urgent cleanup or memory hygiene.

### `dream_run`

Use for slower consolidation work over accumulated evidence.

### `approval_required`

Use when action is justified but may not run without the user.

### `log_only`

Use when the system should record the need but not act yet.

## Safety Model

`Legacy` should be proactive, but it must stay parent-governed.

Safety requirements:

- durable memory writes are parent-approved
- proactive actions have explicit time budgets
- tool scope is narrow and proposal-specific
- privacy scope is tracked per event and per memory item
- repeated failure suppresses more action, not less
- every background action is auditable

## Observability

The supervisor should emit first-class runtime artifacts.

Minimum artifacts:

- event log
- proposal log
- execution log
- commit log
- dream log
- suppression log

Useful metrics:

- proposal rate
- action success rate
- repair attempt rate
- repair success rate
- commit acceptance rate
- stale retirement rate
- conflict recurrence rate
- average time-to-action
- average time-to-confirmation

## Relationship To Existing Mari Specs

This document changes the center of gravity.

The old structural-wrapper direction treated the main architectural question as:

- how much structure should the parent impose on the child prompt

The `Legacy` question is different:

- how should a parent-owned proactive supervisor decide, schedule, constrain,
  and audit actions across time

Implications:

- `WrapperSpec` becomes optional infrastructure, not the universal core
- `ParentMemorySpine` remains central
- postgen checks remain central
- bounded background services become first-class

## Implementation Path

### Phase 1: `Legacy` Control Skeleton

Build:

- typed events
- typed action proposals
- cheap-first policy gates
- execution broker over current `ThinHybridRuntime`

Do not build:

- full watcher mesh
- continuous loops without budgets

### Phase 2: Memory Pipeline

Build:

- candidate memory staging area
- evidence tracking
- stale and conflict tagging
- commit rules for promotion into durable memory

### Phase 3: Dream Service

Build:

- scheduled consolidation trigger
- lock and cooldown rules
- bounded dream run with audit output

### Phase 4: Supervisor Evaluation

Measure:

- whether proactive actions help
- whether dream consolidation improves carryover fidelity
- whether stale retirement reduces memory pollution
- whether bounded proactive behavior is trustworthy enough to keep enabled

## Open Research Questions

- What evidence threshold should promote a candidate memory into durable parent memory?
- When should `Legacy` act automatically versus request user approval?
- How aggressive should stale-memory retirement be?
- Which trigger families actually improve user outcomes rather than merely increasing activity?
- When is a strict structural wrapper worth using inside a `Legacy` action?

## Summary

The forward architecture is:

- `Mari` is the cognition and memory kernel
- `Legacy` is the proactive supervisor above it
- `Dream` is a bounded consolidation service inside `Legacy`

This preserves the strongest validated parts of `Mari` while making room for a
Kairos-like system without importing the full product complexity of Hoemwork.
