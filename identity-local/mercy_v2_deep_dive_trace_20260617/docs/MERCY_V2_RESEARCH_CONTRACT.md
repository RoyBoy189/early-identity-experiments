# Mercy V2 Research Contract

Date: 2026-05-19
Status: binding protocol for Mercy v2 Phase 1 implementation sessions

## Purpose

This document is the research contract for any Claude or Codex session that works on the Mercy v2 Phase 1 prototype.

Its job is to prevent four recurring failure modes:

- architecture theater
- cherry-picked wins
- circular evaluation
- quiet scope drift after failures appear

This contract is binding on the session.
If the session cannot follow it, the session should stop and report that clearly.

## Phase 1 Ownership

The Phase 1 milestone is limited to:

- memory constitution
- `NEEDS_CHECK`
- parent sanity pass
- silence arbitration over stored conflict

Phase 1 explicitly does **not** require:

- a production-grade communication child
- a production-grade executor child
- live GGA policy integration
- live Dream promotion authority
- any new research branch

Hand-crafted typed turn records and stubbed child outputs are allowed for Phase 1.

## Mandatory Inputs

Before touching code, the session must read:

1. `MERCY_V2_PHASE1_HANDOFF.md`
2. `MERCY_V2_ARCHITECTURE_DESIGN.md`
3. `MERCY_V2_PHASE1_FIXTURE_REGISTRY.md`
4. `MERCY_V2_RESEARCH_CONTRACT.md`

The session may read additional files only as needed for implementation, but may not replace the frozen fixture registry with a self-invented eval surface.

## Binding Mechanism

This contract does not bind future sessions by implication or by verbal carryover from a previous conversation.

Each implementation session is bound only if it is explicitly given, in its own context window:

1. `MERCY_V2_PHASE1_HANDOFF.md`
2. `MERCY_V2_ARCHITECTURE_DESIGN.md`
3. `MERCY_V2_PHASE1_FIXTURE_REGISTRY.md`
4. `MERCY_V2_RESEARCH_CONTRACT.md`

If a session was not actually given those documents, its work is exploratory only, not contract-compliant.

## Core Contract

### 1. Frozen scope

- do not widen the prototype target during the session
- do not quietly swap the milestone for a different one
- if the target needs to change, stop and report the design gap

### 2. Frozen eval surface

- `MERCY_V2_PHASE1_FIXTURE_REGISTRY.md` is the frozen suite
- cases may not be added, removed, or relabeled during the run
- if a registry bug is discovered, stop and request a registry version change instead of patching around it

### 3. No fine-tuning

- no model fine-tuning
- no hidden training loop
- gains must come from code, typed logic, routing, memory behavior, or explicitly declared prompt/runtime changes

### 4. No cherry-picking

- report the full frozen suite
- do not highlight a subset as the main result while hiding the rest
- if one case family was not run, say so explicitly and treat the result as incomplete

### 5. No circular evaluation

- the component being evaluated may not define its own gold label
- the communication child may not define the truth of the typed turn fields used to judge it
- Dream may not justify promotions the constitution did not authorize
- pass/fail for Phase 1 must be based on deterministic checks, not LLM vibes

### 6. Failure-first reporting

- the report must begin with the failure ledger
- success language comes only after failures, blocks, and not-proven items

## System Laws The Session Must Respect

The session may not implement around these laws:

1. stored state is authoritative
2. silence licenses commitment
3. children receive scope, not the parent's full mind
4. contradiction stays visible until resolved
5. Dream promotes only when promotion is licensed
6. arbitration is ordered, not negotiated
7. typed interpretation is provisional until invariants pass
8. graduation requires a named test and a named slot

If a proposed implementation violates one of those laws, the session must stop and report that violation.

## Pre-Registration Rule

Before running the frozen suite, the session must write a preregistration note.

The note may be short, but it must exist before results are observed.

Required preregistration fields:

- implementation target
- files expected to change
- which admission tests are expected to pass
- which cases are expected to fail
- why those failures are expected
- what would count as a blocker

Minimum artifact:

- `experiments/out/mercy_v2_phase1_prereg_<timestamp>.md`

If no preregistration exists before execution, the run is non-compliant.

## Evaluator Identity Rule

The same session may implement code and run the tests.
That is allowed.

What is not allowed:

- the same session using free-form narrative judgment as the primary pass/fail criterion

For Phase 1, primary evaluation must be deterministic:

- did the silence mode equal the expected mode
- did the sanity result equal the expected result
- did the memory transition equal the expected transition
- did the binding state satisfy the explicit deterministic checks

If a deterministic check has a soft edge and cannot be decided cleanly from the recorded artifact, the session must default that check to failure rather than to permissive interpretation.

Narrative interpretation is secondary only.

## Stop Conditions

The session must stop and report instead of widening scope if any of these occur:

### Hard-stop triggers

- any implementation path surfaces unresolved pending state as ordinary active truth
- silence is overridden downstream in a way that violates the precedence order
- a `NEEDS_CHECK` item disappears without an explicit resolution transition
- passing requires editing fixture expectations after implementation began

Localizable-bug exception:

- if a hard-stop symptom is traceable to a single localizable implementation defect whose fix does not change the architecture, the fixture registry, or the contract, that defect may be fixed directly without escalating to a blocker report first
- after such a fix, the full frozen suite must still be rerun
- if the symptom persists after the local fix, the original hard-stop rule applies again

### Failure-distribution triggers

- more than `15%` of frozen cases fail and the failures are spread across more than one subsystem
- one rerun after a patch does not reduce the failure set or localize it to a single bug family
- a failure is only fixable by widening scope beyond the Phase 1 milestone

### Compliance triggers

- the session cannot produce preregistration before execution
- the session cannot map its implementation enums to the registry cleanly
- the session cannot explain which deterministic check decides pass/fail for a case

When a stop trigger fires, the session must:

1. stop implementation expansion
2. preserve current artifacts
3. write a blocker report
4. avoid speculative redesign unless explicitly asked

## Allowed Moves

- implement the smallest code change that advances the current milestone
- add deterministic tests
- add fixture loaders or adapters
- use stubbed typed turns and stubbed child outputs
- declare enum mappings once before running
- rerun the full frozen suite after meaningful code changes

## Forbidden Moves

- changing fixture expectations after seeing failures
- dropping hard cases without a versioned registry change
- changing prompts, cases, and decision logic all at once and then claiming the gain
- using a component's own output as the gold label for that component
- letting a research-only layer gain authority without a named slot and a named test
- summarizing wins without listing the failure cases first
- quietly replacing a failed claim with a narrower success claim

## Model And Baseline Logging

Every run must record:

- date and timestamp
- model name or runtime identifier
- prompt file or prompt hash if prompts are involved
- fixture registry version
- code commit hash if available, otherwise working-tree note
- exact commands run
- any enum mapping used between implementation and registry

Important rule:

- if the provider model changes, treat it as a new baseline, not the same experiment continuing

## Required Artifacts

Every compliant session must leave behind:

1. preregistration note
2. deterministic run artifact
3. failure-first markdown report
4. file-change list
5. exact commands run

Recommended artifact paths:

- `experiments/out/mercy_v2_phase1_prereg_<timestamp>.md`
- `experiments/out/mercy_v2_phase1_results_<timestamp>.json`
- `experiments/out/mercy_v2_phase1_report_<timestamp>.md`

## Report Order

The final report for a session must use this order:

1. failure ledger
2. blocked / not proven
3. observed passes
4. code changes made
5. commands run
6. artifacts written
7. interpretation and next recommendation

Do not begin the report with a success summary.

## Claim Language

The session must use the following claim categories:

- `implemented`
  - code exists but has not necessarily passed the full frozen suite
- `observed on frozen suite`
  - behavior was actually seen on the registered cases
- `suggestive only`
  - interesting but not strong enough to count as proven
- `not established`
  - attempted but not supported
- `blocked`
  - could not be resolved within contract-compliant scope

The session must not upgrade `suggestive only` into `observed on frozen suite`.

## Phase 1 Admission Tests

These correspond to the build-order gates in the architecture doc.

1. Memory constitution admission test
   - on the contradiction fixtures, stored-memory transitions match the registry and `NEEDS_CHECK` never appears as active truth to the executor-facing view
2. Silence admission test
   - silence mode matches the registry on all frozen cases
3. Parent sanity-pass admission test
   - malformed, unanchored, or privacy-conflicting typed turns are forced into clarify, verify, hold, or block behavior
4. Kairos routing admission test
   - if routing is exercised in Phase 1, it must respect stored state and silence restrictions on the frozen replay cases

If a component has no admission test, it is not yet part of Mercy v2.

## Fixture Handling

If the implementation needs adapters for the fixture registry:

- write the adapter
- document the mapping once
- run the full suite through that mapping

Do not solve registry friction by weakening the case definitions.

## What Counts As A Legitimate Result

A result counts as legitimate only if:

- the session followed preregistration
- the frozen suite was not changed mid-run
- deterministic checks were used for pass/fail
- failures were reported first
- claims were bounded to what the run actually showed

If any of those are false, the result is exploratory only, not contract-compliant.

## Minimal Blocker Report Template

If a stop condition fires, write a blocker report with:

- trigger that fired
- cases affected
- subsystem(s) implicated
- whether the failure localizes to one bug family
- whether a registry issue is suspected
- smallest next action that would preserve contract compliance

## Short Closing Rule

The session is not there to make Mercy v2 look promising.
The session is there to determine, under frozen scope and frozen tests, whether the current Phase 1 slice actually behaves as designed.
