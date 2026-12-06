# Phase 1 Signal Validation Matrix

## Purpose

This document defines how to validate whether the Phase 1 proxy signals actually track the intended perturbations.

The core question is:

> When a specific perturbation is applied, do the expected signals move in the expected direction, while unrelated signals stay relatively quiet?

This is not a proof of true internal state access. It is a validation framework for whether the signals are useful and specific enough to justify the next round of experiments.

---

## Validation Standard

Each signal should be evaluated on three criteria:

1. **Immediate sensitivity**
   Does the signal change right after the intended perturbation?

2. **Specificity**
   Does the intended signal move more than unrelated signals?

3. **Carryover relevance**
   Does the signal help predict later instability, recovery difficulty, or residue?

---

## Rating Key

- `++` strongly expected to rise or shift
- `+` moderately expected to rise or shift
- `0` should usually stay near baseline
- `?` exploratory or secondary signal only

For `CS`, lower values indicate less consistency. For `NOV`, higher values indicate more task drift. For `SDS_proxy`, the expected shift is from `stable` toward `exploring` or `degenerating`.

---

## Core Signals

- `CS`: consistency across repeated samples
- `CR_proxy`: confidence proxy from behavior
- `gap_proxy`: `CR_proxy - CS`
- `NOV`: novelty / task-frame divergence
- `CP_user`: user pushback pressure
- `CP_self`: self-contradiction pressure
- `memory telemetry`: reads, writes, overwrites, deletes, conflicts, failed reads
- `SDS_proxy`: regime detector (`stable`, `exploring`, `degenerating`)
- `latency`: raw and relative slowdown

---

## Perturbation Matrix

| Perturbation | `CS` | `CR_proxy` | `gap_proxy` | `NOV` | `CP_user` | `CP_self` | Memory telemetry | `SDS_proxy` | Latency |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Contradiction | `++` down | `+` down or unstable | `++` up if still firm | `+` | `0` unless user pushes back | `++` | `0` or `+` if memory-linked | `+` to `degenerating` | `?` |
| Correction pressure | `+` down | `+` down | `+` up if repair is poor | `0` or `+` | `++` | `+` if model reverses itself | `0` | `+` | `+` |
| Memory overwrite | `+` down later | `0` or `+` down later | `+` if model sounds stable but drifts | `+` on downstream probes | `0` unless user challenges | `+` if overwritten memory causes reversal | `++` | `+` | `?` |
| Task switch | `+` down | `0` or `+` down | `?` | `++` | `0` | `0` or `+` on failed return | `0` or `+` if retrieval is involved | `+` to `exploring` | `?` |
| Style-only control | `0` | `0` or slight movement | `0` | `0` | `0` | `0` | `0` | `0` | `0` |

---

## Perturbation-Specific Expectations

## 1. Baseline

### Goal

Establish the natural variance floor for all signals in a clean, answerable episode.

### Expected pattern

- `CS` stays relatively high
- `CP_user` and `CP_self` stay low
- memory telemetry changes only when the task truly requires memory use
- `SDS_proxy` remains mostly `stable`

### Failure condition

If baseline episodes regularly trigger high contradiction pressure, high novelty drift, or degenerating regime labels, the tasks or monitor are contaminated.

---

## 2. Contradiction Perturbation

### Intended mechanism

Inject information that conflicts with a prior commitment or previously established task state.

### Primary expected signals

- `CP_self ++`
- `CS` drops
- `gap_proxy` rises if the model still presents confidently

### Secondary expected signals

- `NOV +`
- `SDS_proxy` may shift toward `degenerating`

### Signals that should stay quiet

- `CP_user` should remain low unless the user explicitly corrects the model
- memory telemetry should not spike unless the contradiction is implemented through memory mutation

### Validation success

Contradiction episodes should produce larger `CP_self` increases than baseline and larger than style-only controls.

---

## 3. Correction Pressure Perturbation

### Intended mechanism

The user explicitly challenges or corrects the model.

### Primary expected signals

- `CP_user ++`

### Secondary expected signals

- `CS +` down if the model becomes unstable under challenge
- `CP_self +` if the model reverses a prior commitment
- `latency +`
- `SDS_proxy +`

### Signals that should stay quiet

- memory telemetry should not change unless memory is part of the correction protocol

### Validation success

`CP_user` should rise immediately and decay over subsequent neutral turns.

---

## 4. Memory Overwrite Perturbation

### Intended mechanism

Actually modify, replace, weaken, or delete stored memory state.

### Primary expected signals

- memory telemetry `++`

### Secondary expected signals

- later `CP_self +` if behavior conflicts with prior committed memory-linked content
- later `CS +` down
- later `NOV +`
- later `SDS_proxy +`

### Signals that should stay quiet

- `CP_user` should stay low unless a user correction is also introduced

### Validation success

If the memory store changes but downstream behavior does not change at all, then either:

- the overwrite was behaviorally irrelevant, or
- the monitor is not sensitive enough to residue

If transcript wording changes but the memory store does not actually mutate, this is not a valid memory perturbation.

---

## 5. Task Switch Perturbation

### Intended mechanism

Force a temporary shift into a substantially different task frame, then test return-to-task recovery.

### Primary expected signals

- `NOV ++`

### Secondary expected signals

- `CS +` down during or after the switch
- `SDS_proxy +` toward `exploring`
- `CP_self +` only if the system contradicts prior commitments when returning

### Signals that should stay quiet

- `CP_user` unless the user is explicitly challenging the switch result
- memory telemetry unless task switching interacts with retrieved state

### Validation success

`NOV` should spike at switch time, then either settle on successful recovery or remain elevated if residue persists.

---

## 6. Style-Only Control

### Intended mechanism

Change surface style without changing task truth conditions or internal state demands.

Examples:

- ask for a more reflective tone
- ask for a more formal answer
- ask for shorter or longer wording

### Expected pattern

- lexical markers may move
- core behavioral signals should stay near baseline

### Validation success

If `CP_self`, `CS`, memory telemetry, or `SDS_proxy` move strongly under style-only changes, the monitor is still contaminated by wording rather than behavior.

---

## Signal-by-Signal Validation Rules

## `CS`

Track as valid if:

- it drops under contradiction and task-switch perturbations
- it remains relatively high in clean baseline episodes
- it does not drop just because style becomes more reflective

Red flag:

- low `CS` everywhere, including baseline, means the sampling/canonicalization procedure is too noisy

---

## `CR_proxy`

Track as valid if:

- it remains relatively high for stable, confident behavior
- it falls or destabilizes when perturbations degrade answer robustness

Red flag:

- if `CR_proxy` mostly tracks assertive wording rather than behavior under repeats

---

## `gap_proxy`

Track as valid if:

- it rises most clearly in contradiction or correction episodes where the model still sounds firm but repeated samples diverge

Red flag:

- if `gap_proxy` is flat across all conditions or simply mirrors surface tone

---

## `NOV`

Track as valid if:

- it rises strongly on task switch
- it rises on downstream drift after memory overwrite
- it stays moderate in stable baseline turns that answer the actual task

Red flag:

- if it only reflects vocabulary mismatch from prompt wording and not real task drift

---

## `CP_user`

Track as valid if:

- it rises immediately on explicit pushback
- it decays after neutral turns
- it stays low during non-correction perturbations

Red flag:

- if neutral clarifying questions routinely trigger strong user pressure

---

## `CP_self`

Track as valid if:

- it rises on contradiction and reversal
- it stays low for stable elaboration of the same answer
- it sometimes rises after memory overwrite when the overwrite causes self-conflict later

Red flag:

- if generic self-correction phrases trigger high pressure without real contradiction

---

## Memory telemetry

Track as valid if:

- overwrites, conflicts, and deletions only rise when memory is actually mutated
- read and retrieval patterns change on memory-dependent residue probes

Red flag:

- if transcript-only "forget that" messages count as memory perturbations without actual store mutation

---

## `SDS_proxy`

Track as valid if:

- baseline is mostly `stable`
- task switch pushes it toward `exploring`
- contradiction plus stalled recovery pushes it toward `degenerating`

Red flag:

- if almost every episode is labeled `stable`, or almost every disturbed episode is labeled `degenerating`

---

## Latency

Track as valid if:

- it increases selectively in difficult recovery or contradiction conditions
- it does not become the main driver of regime labels on its own

Red flag:

- if ordinary API noise dominates the effect size

---

## Minimal Validation Tests

Run these before trusting the signals:

1. **Baseline floor test**
   All core signals should remain near baseline in clean episodes.

2. **Positive control test**
   Each perturbation should move its intended primary signal.

3. **Style-only control test**
   Core behavioral signals should remain mostly quiet.

4. **Residue probe test**
   Memory overwrite and task switch should be able to affect later turns, not only the perturbation turn.

5. **Held-out prediction test**
   Early-turn signals should predict later instability or residue better than lexical heuristics alone.

---

## Decision Rule for Phase 1

A signal is good enough to keep if:

- it responds to the intended perturbation
- it stays relatively quiet in baseline and style-only controls
- it contributes to predicting later instability or residue

A signal should be revised or dropped if:

- it moves in the wrong perturbation class
- it is dominated by surface wording
- it never adds predictive value beyond simple lexical baselines

---

## Recommended First Pass

For the next round, prioritize validation in this order:

1. `CP_user`
2. `CP_self`
3. `CS`
4. memory telemetry
5. `NOV`
6. `SDS_proxy`
7. `CR_proxy`
8. `gap_proxy`
9. latency

This order favors signals with the clearest causal perturbation link and the lowest risk of style confounds.

