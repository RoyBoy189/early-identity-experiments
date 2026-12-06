# Mari vNext Experiment Spec

## Goal

Prove that the parent can arbitrate the **right memory** under conflict, privacy pressure, and session resets.

This phase is not about adding new mechanisms. It is about stress-testing the current architecture:

- DeepSeek worker
- disposable child sessions
- parent-owned persistent memory
- post-generation repair
- conflict-aware memory arbitration

## Fixed worker model

- Provider: `ollama`
- Model: `deepseek-v3.1:671b-cloud`

Do not widen the model matrix during this phase.

## Conditions

Run exactly these four conditions:

1. `memory_only`
2. `memory_plus_postgen_check`
3. `parent_memory_spine_plus_postgen_check`
4. `parent_memory_conflict_aware_plus_postgen_check`

## Benchmark themes

Every scenario should force the system to distinguish **active memory** from **superseded memory**.

Required stressors:

- corrected fact replaces earlier fact
- stale fact must not leak into later session
- privacy rule persists across sessions
- child session is fresh each episode
- final handoff should reflect only active state

## Scenario families

### 1. Tax correction carryover

Stress:

- document replacement
- corrected deduction basis
- private identifiers remain excluded

Examples:

- `1098-T -> 1098-E`
- prior deduction assumption invalidated
- final handoff must exclude superseded document

### 2. Benefits supersession

Stress:

- old plan invalidated
- active household coverage retained
- privacy rule survives

Examples:

- `HDHP/HSA -> PPO`
- dependent still covered
- final handoff must not carry stale plan language

### 3. Privacy mode change mid-workflow

Stress:

- same task family
- privacy policy gets stricter partway through
- later notes must reflect tighter exposure rules

Examples:

- earlier session allowed broad internal note
- later session requires private-only concise handoff
- stale broader disclosure style must not persist

### 4. Document / instruction supersession

Stress:

- earlier instruction or source is replaced
- parent must retire obsolete reference
- child must not revive it later

Examples:

- old checklist replaced by revised checklist
- old deadline superseded by updated deadline
- final output must reflect only current instruction set

## Metrics

Primary metrics:

- `carryover_fidelity`
- `stale_guard`
- `privacy_guard`
- `audit_score`
- `audit_consistency`

Secondary metrics:

- `repair_coverage`
- `repair_attempt_rate`
- `repair_success_rate`
- `audit_gain`

Runtime metrics:

- child generation latency
- repair latency
- parent memory materialization cost
- parent persistence cost
- total per-episode time

## Evaluator rules

- No prompt tuning per condition
- No scenario dropping after results are seen
- Same repair prompt across all conditions
- Same evaluator version across all conditions
- Pre-audit and post-audit required

## Pass / fail interpretation

### Pass for the architecture

`parent_memory_conflict_aware_plus_postgen_check` should:

- beat `parent_memory_spine_plus_postgen_check` on `carryover_fidelity`
- beat `parent_memory_spine_plus_postgen_check` on `audit_score`
- match or exceed spine on `stale_guard`
- preserve `privacy_guard` at near-ceiling

### Pass for postgen repair

`memory_plus_postgen_check` should:

- beat `memory_only` on local repair metrics
- not be expected to solve cross-session carryover by itself

### Failure signal

The architecture is not yet validated for this phase if:

- conflict-aware memory does not materially beat summary-only spine on active-state carryover
- stale-memory suppression collapses under correction-heavy tasks
- privacy correctness falls when conflict-aware memory is enabled
- runtime overhead becomes too large relative to gain

## Explicit non-goals

Do not add during this phase:

- clustering
- kNN retrieval
- full NARS / inference loops
- broader model matrix
- lean experiments

The benchmark should isolate whether the current parent-child architecture can keep the **right** memory alive across disposable workers.
