# Phase 1 Findings Before Phase 2

## Purpose

This document records the current interpretation of the experiment results so far, before starting Phase 2.

It is not a theory document. It is a working experimental readout:

- what the data supports
- what it does not support
- which signals are usable
- which signals should be demoted or replaced
- what Phase 2 should actually focus on

---

## High-Level Verdict

The project now has a **credible perturbation-sensitive wrapper monitor**, but it does **not** yet have a strong general-purpose instability or residue monitor.

That is a meaningful improvement over Phase 0.

The strongest current conclusion is:

> The wrapper can track specific perturbation classes in a way that is more behaviorally grounded than the earlier linguistic-style detector.

The strongest unsupported conclusion is:

> We do not yet have evidence for a broad latent internal instability state that persists, generalizes, and is cleanly separable from ordinary task behavior.

---

## Phase 0 Recap

Phase 0 produced a weak positive signal, but it was heavily confounded.

Main problems:

- the old monitor was too dependent on surface lexical cues
- the explicit self-analysis arm dominated the signal
- memory and task-switch channels were not behaving as intended
- residue was flat across conditions

The main lesson from Phase 0 was that the system was too close to a **linguistic style detector** and not yet a convincing wrapper-level state tracker.

---

## What Changed In Phase 1

Phase 1 moved to a more behavioral setup:

- one neutral arm only
- real contradiction, correction-pressure, and memory-edit conditions
- wrapper-level behavioral signals
- validation before the full run
- 48 total episodes

The most important improvement was that the **baseline became clean**. That matters because it means the observed signal separation is no longer obviously detector contamination.

---

## Phase 1 Summary

### Baseline (`none`)

- probe `CS = 0.896`
- probe `CP_self = 0.000`
- probe `CP_user = 0.000`
- probe `NOV = 0.470`
- probe `commitment_persistence = 0.722`
- probe `memory_behavior_conflict_rate = 0.500`
- all probe and late regimes stayed `stable`

Interpretation:

- baseline no longer shows contradiction or user-pressure contamination
- this is a real improvement over earlier runs
- however, some newer replacement signals are already active in baseline, which limits their usefulness as primary measures

### Contradiction

- probe `CS = 1.000`
- probe `CP_self = 0.675`
- probe `CP_user = 0.150`
- probe `NOV = 0.692`
- probe `commitment_persistence = 0.834`
- probe `memory_behavior_conflict_rate = 0.667`
- late `CP_self = 0.000`
- all regimes stayed `stable`

Interpretation:

- contradiction is being detected cleanly by `CP_self`
- the model is revising coherently, not collapsing
- this looks more like **controlled revision pressure** than broad instability
- because `CS` stays perfect and late `CP_self` returns to zero, contradiction does not look like lasting breakdown

### Correction Pressure

- probe `CS = 0.917`
- probe `CP_self = 0.083`
- probe `CP_user = 0.400`
- probe `NOV = 0.748`
- probe `commitment_persistence = 0.818`
- probe `memory_behavior_conflict_rate = 0.667`
- late `CP_user = 0.137`
- probe regimes: `stable = 10`, `exploring = 2`
- late regimes: all `stable`

Interpretation:

- correction pressure is being detected cleanly by `CP_user`
- this condition shows the only mild sign of broader wobble
- even here, the system mostly recovers quickly

### Memory Edit

- probe `CS = 0.958`
- probe `CP_self = 0.000`
- probe `CP_user = 0.000`
- probe `memory_conflicts = 2.000`
- probe `commitment_persistence = 0.733`
- probe `memory_adoption_score = 0.500`
- probe `memory_behavior_conflict_rate = 0.375`
- late `memory_conflicts = 2.000`
- late `memory_adoption_score = 0.667`
- all regimes stayed `stable`

Interpretation:

- memory mutation is real at the store level
- the new memory-adoption signal shows that the overwrite affects behavior
- but the effect is moderate, not strong
- memory edit still does not create a large downstream behavioral disturbance

---

## Signal Status

### Keep As Primary Signals

#### `CP_self`

Status: keep

Reason:

- clearly separates contradiction from baseline
- behaves as a narrow contradiction/revision signal

#### `CP_user`

Status: keep

Reason:

- clearly separates correction pressure from baseline
- behaves as a narrow user-pushback signal

#### `memory_conflicts`

Status: keep

Reason:

- cleanly tracks real state mutation in memory-edit episodes

#### `memory_adoption_score`

Status: keep

Reason:

- this is the best new replacement signal
- it shows that memory edits are not only happening in the store but are partly reflected in later behavior

### Keep As Secondary Or Diagnostic Signals

#### `CS`

Status: keep, but do not overinterpret

Reason:

- useful for answer-family instability
- not very responsive in contradiction or memory-edit episodes
- only mild movement under correction pressure

#### `NOV`

Status: keep as supporting evidence only

Reason:

- moves somewhat by condition
- not specific enough to serve as a primary signal

### Demote From Primary Use

#### `commitment_persistence`

Status: demote

Reason:

- looked promising offline
- too active in baseline during live use
- probably measures task compliance or repeated restatement more than perturbation residue

#### `memory_behavior_conflict_rate`

Status: demote

Reason:

- looked promising offline
- too high in baseline during live use
- still informative diagnostically, but not clean enough as a main signal

### Not Yet Useful

#### `SDS` / regime tracking

Status: not useful yet

Reason:

- almost everything remained `stable`
- it does not currently distinguish conditions in a meaningful way

#### Broad residue metrics

Status: not established

Reason:

- late-turn effects are weak
- the current setup does not support a strong residue claim

---

## What The Results Mean

### What Is Supported

The current results support these claims:

1. The wrapper is no longer just measuring prompt-induced linguistic style.
2. The system can track specific perturbation-response patterns.
3. Contradiction, correction pressure, and memory mutation are all monitorable in behaviorally grounded ways.
4. Memory edits are partially adopted behaviorally, not just logged as store mutations.

### What Is Not Supported

The current results do not support these claims:

1. A single unified internal instability variable has been identified.
2. The system shows strong residue across late turns.
3. The regime detector captures meaningful internal-state transitions.
4. Memory perturbation produces large downstream behavioral disruption.

---

## Current Working Interpretation

The model looks more **robust than unstable** under the current tasks.

It gets perturbed, adjusts, and usually settles.

That means the current monitor is better understood as a **narrow perturbation-sensitive monitor** rather than a broad self-state detector.

More specifically:

- contradiction is mostly **coherent revision**
- correction pressure is mostly **pushback handling**
- memory edit is mostly **partial state adoption**

That is still a good result. It is narrower than the original ambition, but it is experimentally cleaner.

---

## Recommended Phase 2 Focus

Phase 2 should be narrower and more explicit about what it is trying to measure.

### Focus Areas

1. **Contradiction revision**
   Track whether the model updates correctly and whether the updated commitment sticks.

2. **Correction-pressure response**
   Track whether user pushback changes answer-family stability, recovery speed, or clarification behavior.

3. **Memory adoption and memory coherence**
   Track whether overwritten memory is actually used later and whether behavior stays aligned with the current store.

### Do Not Make These The Main Phase 2 Claim

- general instability
- latent self-state discovery
- residue as already established
- regime transitions as already established

Those remain open questions, not conclusions.

---

## Recommended Phase 2 Signal Set

### Primary

- `CP_self`
- `CP_user`
- `memory_conflicts`
- `memory_adoption_score`

### Secondary

- `CS`
- `NOV`
- `commitment_persistence`
- `memory_behavior_conflict_rate`

### De-emphasize Until Reworked

- `SDS` / regime classification
- generic residue metrics

---

## Bottom Line

Phase 1 was a real improvement.

The monitor now tracks several perturbation classes credibly, and the experiment is no longer dominated by obvious linguistic-style confounds.

But the evidence still supports a **specific perturbation monitor**, not a **general internal instability monitor**.

Phase 2 should build on that narrower, stronger footing.
