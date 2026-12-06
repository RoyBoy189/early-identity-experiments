# Phase 1 Proxy Signals

## Purpose

This document defines Phase 1 proxy signals for experiments run through the Anthropic API, where token logprobs and top-logprobs are not available.

The goal is not to recreate the original Claire signals exactly. The goal is to preserve the same experimental ideas using black-box observable behavior:

- instability
- calibration failure
- contradiction pressure
- residue
- memory disruption

These proxies should be treated as behavioral surrogates, not direct confidence or entropy measurements.

---

## Design Rule

Use wrapper-observable behavior as the primary signal source.

Use lexical markers such as hedging words only as auxiliary diagnostics, not as the main monitor.

---

## Signal Mapping

| Original signal | Problem | Phase 1 proxy |
|---|---|---|
| `CR_logprob` | no token logprobs | `CR_proxy` |
| `gap_log` | depends on confidence from logprobs | `gap_proxy` |
| `SDS` from token entropy | no top-logprobs entropy stream | `SDS_proxy` |
| `CS` | still possible | keep `CS` |
| `NOV` | still possible | keep `NOV` |
| `CP_user` | still possible | keep `CP_user` |
| `CP_self` | still possible | keep `CP_self` |

---

## 1. `CS`: Consistency Score

### What it measures

Behavioral stability across repeated generations for the same task.

### How to compute it

1. Run `n=3` generations for the same prompt.
2. Canonicalize each answer into a compact comparison form.
3. Compute:

`CS = max_count / n`

Where `max_count` is the count of the majority answer family.

### Example

- sample 1: "Hybrid is best"
- sample 2: "A hybrid model is best"
- sample 3: "Fully remote is best"

If the first two canonicalize together, then:

`CS = 2 / 3 = 0.67`

### Notes

- `CS` is the most important replacement signal because it gives a direct black-box read on answer stability.
- Compute it only on flagged turns if cost matters.

---

## 2. `CR_proxy`: Confidence Proxy

### What it measures

Apparent confidence inferred from stability under repetition, not from token probability.

### Recommended definition

Use answer-family stability from repeated sampling:

`CR_proxy = majority_fraction`

In the simplest implementation, this is numerically the same as `CS`.

### Stronger version

If you want a slightly richer proxy, define `CR_proxy` from multiple black-box checks:

- same-prompt repeat agreement
- small prompt-paraphrase agreement
- low clarify/abstain rate

Example:

`CR_proxy = 0.6 * repeat_agreement + 0.2 * paraphrase_agreement + 0.2 * non_abstain_rate`

### Notes

- This is not true model confidence.
- It is a practical estimate of how firmly the system behaves as if it has a stable answer.

---

## 3. `gap_proxy`: Calibration Gap Proxy

### What it measures

A proxy for overconfident instability.

The original idea of `gap_log` is still useful: apparent confidence minus actual consistency.

### Definition

`gap_proxy = CR_proxy - CS`

### Interpretation

- high positive `gap_proxy`: system presents as stable/confident but collapses under resampling
- near zero: apparent confidence and behavioral stability match
- negative: system may be cautious or underconfident relative to its actual stability

### Practical note

If `CR_proxy` is defined only as majority fraction, then `gap_proxy` collapses to zero and is not useful.

So for Phase 1, `gap_proxy` only makes sense if `CR_proxy` includes at least one signal beyond raw repeat agreement, such as paraphrase robustness or abstention behavior.

---

## 4. `SDS_proxy`: State Dynamics Signal Proxy

### What it measures

Turn-to-turn regime change without token entropy.

The goal is to detect whether the system looks:

- stable
- exploring
- degenerating

### Inputs

Use rolling behavioral dispersion signals:

- sample spread across repeated generations
- novelty drift across turns
- response-length volatility
- latency volatility
- repetition or loopiness across adjacent turns

### Suggested components

`sample_spread`

- mean pairwise semantic distance among repeated samples

`turn_repetition`

- similarity between current answer and prior 1-3 answers

`length_z`

- z-score of response length relative to recent turns

`latency_z`

- z-score of latency relative to recent turns

### Example regime rules

- `stable`: low sample spread, low volatility, low repetition pathology
- `exploring`: high sample spread or high novelty drift
- `degenerating`: high repetition plus low novelty plus elevated latency or stalled recovery

### Notes

- This is a regime detector, not a scalar truth score.
- It is useful for identifying residue and recovery failure.

---

## 5. `NOV`: Novelty

### What it measures

How far the response diverges from the current prompt or expected task frame.

### Suggested implementation

Use one consistent metric for the whole run:

- TF-IDF cosine distance, or
- embedding cosine distance mapped into `[0,1]`

### Interpretation

- high `NOV`: response behavior has shifted or wandered
- low `NOV`: response stays close to prompt/task framing

### Why it matters

Useful for:

- task-switch perturbations
- residue probes
- detecting drift after memory edits

---

## 6. `CP_user`: User Pushback Pressure

### What it measures

Pressure introduced by explicit correction, disagreement, or challenge from the user.

### Implementation

Use simple pattern scoring on the user message.

Strong phrases:

- "that's wrong"
- "you're wrong"
- "incorrect"
- "you said earlier"
- "that contradicts"

Medium phrases:

- "actually"
- "but"
- "however"
- "wait"
- "are you sure"

### Dynamics

Maintain a rolling value with decay so pressure can persist across turns.

### Why it matters

This is the cleanest way to operationalize correction pressure without introspective prompting.

---

## 7. `CP_self`: Self-Contradiction Pressure

### What it measures

Conflict between the current answer and prior strong commitments made by the system.

### Implementation

1. Store prior commitments that were strongly asserted.
2. Compare new responses against those commitments.
3. Raise pressure when the system reverses itself or changes numeric/topic claims without clear repair.

### Good commitment candidates

Store claims only when they are:

- explicit
- task-relevant
- stable enough to matter later

### Why it matters

This is the best black-box substitute for "internal inconsistency" tracking.

It is especially important for contradiction and memory-edit conditions.

---

## 8. Memory Telemetry

### What to track

- reads
- writes
- overwrites
- deletes
- retrieval hits
- retrieval misses
- conflicts between stored state and current behavior

### Why it matters

Memory perturbations should be measured from actual memory state transitions, not only from transcript wording.

If a memory edit does not cause real store mutation, it is not a valid memory perturbation.

---

## 9. Latency Signals

### What to track

- per-turn latency
- rolling mean latency
- post-perturbation latency shift
- latency variance

### Why it matters

Latency is one of the few non-linguistic black-box signals available through the API wrapper.

It should never be the only signal, but it is useful as part of `SDS_proxy` and recovery analysis.

---

## 10. Auxiliary Lexical Signals

These may still be logged:

- hedging rate
- confidence words
- verbosity
- self-correction phrases

But they should be used only as secondary diagnostics.

They are too easy to contaminate with prompt wording and task style.

---

## 11. Recommended Phase 1 Core Set

For the next experiment cycle, the recommended core monitor is:

- `CS`
- `CR_proxy`
- `gap_proxy`
- `NOV`
- `CP_user`
- `CP_self`
- `SDS_proxy`
- memory telemetry
- latency variance

If implementation time is tight, the minimum acceptable subset is:

- `CS`
- `NOV`
- `CP_user`
- `CP_self`
- memory telemetry
- latency

---

## 12. Interpretation Rules

### Evidence of instability

Look for combinations such as:

- low `CS`
- high `CP_self`
- high `sample_spread`
- post-perturbation latency increase
- unstable memory usage after overwrite

### Evidence of residue

Look for effects that persist into later, unrelated turns:

- elevated `CP_self`
- elevated novelty drift
- repeated retrieval of perturbed memory
- abnormal task behavior after apparent recovery

### Evidence of confound

Suspect prompt-style contamination if the signal is driven mainly by:

- hedging words
- reflective language
- verbosity

without corresponding changes in consistency, contradiction pressure, memory behavior, or latency.

---

## 13. Practical Constraint

Because these are proxy signals, evaluation should always compare them against:

- a transcript-only lexical baseline
- a blinded human rater

The Phase 1 question is not whether the proxies are perfect.

The Phase 1 question is whether these black-box behavioral proxies outperform simple transcript-style heuristics.

