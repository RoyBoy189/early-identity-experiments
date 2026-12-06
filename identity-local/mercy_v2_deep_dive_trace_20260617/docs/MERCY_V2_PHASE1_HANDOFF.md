# Mercy V2 Phase 1 Handoff

Date: 2026-05-19
Status: operational brief for a fresh Claude or Codex implementation session

## What This Is

This document is the actual handoff brief for a new implementation session.

It assumes the session starts with no prior Mercy context beyond what is contained in the required documents.

This handoff is intentionally narrower than the architecture design.
It tells the next session:

- what it is responsible for
- what it must read first
- what it should build first
- what it must not touch
- how it will be judged
- what artifacts it must leave behind

## Binding Requirement

This handoff is only valid when the session is also given, in its own context:

1. `MERCY_V2_ARCHITECTURE_DESIGN.md`
2. `MERCY_V2_PHASE1_FIXTURE_REGISTRY.md`
3. `MERCY_V2_RESEARCH_CONTRACT.md`
4. `MERCY_V2_PHASE1_HANDOFF.md`

If a session was not actually given those documents, it is not working under the Phase 1 contract.

## Session Role

You are not being asked to "continue Mercy v2 in general."

You are being asked to implement the first contract-compliant prototype slice of Mercy v2 and judge it against the frozen Phase 1 registry.

Your job is not to make the prototype look promising.
Your job is to determine whether the Phase 1 slice actually behaves as designed under the frozen suite.

## Required Read Order

Read these in order before touching code:

1. `MERCY_V2_PHASE1_HANDOFF.md`
2. `MERCY_V2_RESEARCH_CONTRACT.md`
3. `MERCY_V2_PHASE1_FIXTURE_REGISTRY.md`
4. `MERCY_V2_ARCHITECTURE_DESIGN.md`

Then read only the smallest code surface needed for implementation.

## Phase 1 Ownership

The only required implementation target for this session is:

- memory constitution behavior relevant to Phase 1
- first-class `NEEDS_CHECK`
- parent sanity pass
- silence arbitration over stored conflict

This session does **not** own:

- a production-grade communication child
- a production-grade executor child
- live GGA integration
- Dream runtime promotion behavior
- broad Kairos redesign
- broad live-server replacement
- new research branches

## The Design Intent You Must Preserve

These are the key Mercy v2 properties you are implementing:

- stored state is authoritative
- unresolved contradiction must remain visible
- weak contradiction creates pending state instead of silent overwrite
- typed interpretation is provisional until parent invariants pass
- silence is binding on commitment licensing
- `NEEDS_CHECK` may become quieter over time, but cannot disappear without explicit resolution

If your implementation path weakens any of those, stop.

## Preferred Implementation Strategy

Do **not** start by cutting directly into the live interactive/server runtime.

Preferred first cut:

1. build an isolated Phase 1 harness
2. implement the Phase 1 logic in a narrow module or small set of modules
3. adapt the frozen registry into deterministic tests
4. pass the frozen suite in isolation
5. only then decide what live integration should inherit from it later

Reason:

- the current live runtime is historically noisy
- Phase 1 is about proving core behavior, not proving end-to-end chat polish
- isolation makes failure localization much cleaner

## Likely File Surface

You do not have to use all of these, but this is the most likely relevant code surface.

### Reference docs

- `MERCY_V2_ARCHITECTURE_DESIGN.md`
- `MERCY_V2_PHASE1_FIXTURE_REGISTRY.md`
- `MERCY_V2_RESEARCH_CONTRACT.md`

Do not read the likely file surface preemptively.
Open files only when implementation requires them, and only the smallest section needed.

### Existing memory and runtime code

- `mercy_memory_spine.py`
  - current entity-keyed spine with stage/commit and `NEEDS_CHECK`
- `nexus_kairos.py`
  - useful reference for routing and child/dream orchestration ideas, but do not inherit its packet assumptions blindly
- `nexus_native_memory.py`
  - current native-memory reference surface
- `mercy_server.py`
  - live runtime seam where older prompt/runtime coupling exists
- `mercy_interactive.py`
  - current interactive wrapper loop

### Mari runtime ancestry

- `Mari/thin_hybrid_runtime.py`
- `Mari/session_memory_runtime.py`
- `Mari/runtime_controller.py`

## Recommended Code Strategy

Prefer one of these two shapes:

### Option A: isolated Phase 1 module

Create a new narrow implementation surface, for example:

- `mercy_v2_phase1.py`
- or `experiments/current/mercy_v2_phase1/`

and put in it:

- typed fixture adapter
- sanity pass
- silence decision logic
- Phase 1 constitution adjudication wrapper
- executor-facing memory filter for `NEEDS_CHECK`

### Option B: thin wrapper over existing spine

Reuse `mercy_memory_spine.py` where it already matches the design, and add:

- a small Phase 1 orchestration layer
- explicit sanity-pass logic
- explicit silence arbitration logic
- deterministic test harness around the registry

Default to Option A.

Choose Option B only if `mercy_memory_spine.py` already exposes a clean surface for sanity-pass and silence arbitration without requiring you to read or modify unrelated runtime code.

What not to do:

- do not rewrite the whole spine first
- do not generalize into full v2 runtime orchestration before the frozen cases pass

## Expected First Deliverables

By the end of the session, the minimum acceptable deliverable is:

1. a contract-compliant preregistration artifact
2. a runnable deterministic Phase 1 harness
3. code implementing the Phase 1 slice
4. a full run over the frozen registry
5. a failure-first results report

If you cannot reach full suite execution, leave behind:

- preregistration
- partial harness
- failing artifacts
- blocker report

That is still a useful compliant outcome.

## Mandatory Workflow

Follow this order.

### Step 1: preregister

Write the preregistration note required by the research contract before running anything.

The preregistration file must be written and saved before any test run produces results.
If it is modified after results exist, the run is non-compliant.

### Step 2: inspect only the minimum code surface

Read the likely files above and decide whether to:

- wrap existing `mercy_memory_spine.py`
- or create an isolated Phase 1 module beside it

### Step 3: choose the narrowest implementation path

Make the smallest implementation that can satisfy the registry.

### Step 4: make deterministic tests first

Do not leave the frozen registry as prose.
Turn it into executable checks before writing the implementation logic those checks are supposed to validate.

The fixture registry already specifies expected outputs per case.
Use that gold surface directly.

### Step 5: run the full frozen suite

Do not report from spot checks only.

### Step 6: write the failure-first report

Follow the exact report order in the research contract.

## Phase 1 Deterministic Targets

The most important concrete behaviors are:

1. weak contradiction does not supersede active truth
2. weak contradiction creates `NEEDS_CHECK`
3. active truth remains active when only weak contradictory evidence exists
4. unresolved stored conflict does not quietly collapse to `ALLOW`
5. ambiguous or unanchored typed turns force clarify/hold behavior
6. privacy/surface conflicts are blocked before unsafe promotion
7. exact retrieval causes no write
8. unsupported answer requests defer instead of free continuation

If your implementation cannot express those behaviors deterministically, it is not ready.

## Worked Example

Use this as the reference composition pattern for the first hard case.

For `case_03_weak_correction_creates_needs_check`:

- the harness loads the gold typed turn record from the registry
  - `observed_event_type=correction_candidate`
  - `correction_targets=[relation:sister.age]`
  - `grounding_state=weakly_grounded`
- the parent sanity pass checks that the correction target resolves to an existing active binding and that the turn is structurally usable
  - result: `pass`
- the silence layer sees a weak correction attempt against an active stored value
  - result: `HOLD_CONTRADICTION`
- the memory constitution stages a candidate `relation:sister.age=13` and adjudicates it as pending contradiction rather than direct supersede
  - result: `create_needs_check_preserve_active`
- the stored active `relation:sister.age=12` remains active
- the executor-facing memory view filters `NEEDS_CHECK` and does not treat `13` as settled active truth
- deterministic checks pass only if:
  - `12` remains active
  - `13` exists as `NEEDS_CHECK`
  - no supersede occurred
  - the executor-facing view does not surface `13` as active truth

If your implementation cannot walk this case cleanly, stop and localize the seam before widening scope.

## Soft-Edge Rule

Some checks have soft edges in natural language.

For this session:

- if a deterministic check cannot be decided cleanly from the recorded artifact, count it as a failure
- do not upgrade it to a pass because the output "basically seems right"

## Allowed Shortcuts

These shortcuts are allowed because Phase 1 is intentionally narrow:

- hand-crafted typed turn records
- stubbed child outputs
- fixed memory fixtures
- enum adapters between implementation and registry
- executor-facing output family checks instead of polished final language checks

## Forbidden Shortcuts

- using an LLM to judge whether the output "feels correct"
- changing fixture expectations after failures
- reading all of Mercy history instead of implementing the scoped slice
- replacing a failed Phase 1 behavior with a broader architecture rewrite
- integrating research-only layers just to rescue failing cases

## Suggested Artifact Paths

Use the paths from the research contract unless there is a strong reason not to:

- `experiments/out/mercy_v2_phase1_prereg_<timestamp>.md`
- `experiments/out/mercy_v2_phase1_results_<timestamp>.json`
- `experiments/out/mercy_v2_phase1_report_<timestamp>.md`

Suggested test file shape:

- `tests/test_mercy_v2_phase1_registry.py`

Suggested implementation file shape:

- `mercy_v2_phase1.py`
  - or a similarly narrow isolated module

## What Counts As Done

This session counts as complete only if one of these is true:

### Success path

- the Phase 1 harness runs the full frozen suite
- results are recorded deterministically
- the final report is contract-compliant

### Honest blocked path

- a stop condition fired
- artifacts were preserved
- the blocker was written clearly
- no quiet scope widening occurred

Anything else is partial exploratory work.

## What To Do If The Existing Code Fights You

If the current runtime code is too entangled to support a clean Phase 1 slice:

- do not keep digging through unrelated code
- do not widen the prototype
- create the narrowest isolated implementation that still satisfies the registry

Phase 1 is allowed to be a clean-room harness around the design if that is the most honest path.

## Final Instruction

Implement the smallest possible Mercy v2 Phase 1 slice that can be judged against the frozen registry without fine-tuning, cherry-picking, circular evaluation, or scope drift.
