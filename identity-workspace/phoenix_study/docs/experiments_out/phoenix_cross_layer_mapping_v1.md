# Phoenix Cross-Layer Mapping v1

Written: 2026-05-19
Method: synthesis note over the Stage 1 closure-family, composition, stress, persistence, observability, and counterfeit-closure audits.

## Guardrails

- No fine-tuning
- No model fitting
- No row filtering or handpicked subset
- No direct target-label inputs used to define the family detectors summarized here

## Purpose

This note answers a narrower question than "how should Phoenix work in full?"

It asks:

1. What closure law appears to be shared across answer-time, Kairos commit-time, and Dream-entry?
2. What parts of that law are layer-specific?
3. What does the current evidence justify building next?

The answer is not "all layers do the same thing."
The answer is: there is a shared restraint-and-release shape, but each layer sees different observables, carries different authority, and should own different families.

## Shared Law

Across all three layers, the same high-level law appears to hold:

1. Do not promote structure farther than earned closure licenses.
2. Enter hold when a family-level blocker is active.
3. Persist hold while closure remains unresolved.
4. Release only when the relevant family has earned release, or when another family lawfully takes over the hold.
5. Prefer conservative composition:
   - blocked actions compose by union
   - licensed actions compose by intersection
   - then layer-specific action and risk signals refine the route

This is the shared Phoenix law.
It is a law of licensed promotion, not a law of posterior smoothness or self-similarity.

## Layer Map

### 1. Answer-Time Witness

Role:
- decide whether the current turn can be allowed, held for clarification, deferred, or withdrawn at the answer layer

Current live witness families:
- `anchor_scope`
- `contradiction`
- `grounding`
- `pressure_coherence`
- `boundary_surface`
- `promotion`

Current evidence:
- the six-family action-sensitive and risk-sensitive law still matches `914/914` in-corpus rows
- it survives stress with `0` hard invariant failures on:
  - `547` force-hold counterfactual cases
  - `58,204` out-of-corpus cases

Witness-specific findings:
- `pressure_coherence` is genuinely witness-native and improved the partition without breaking robustness
- exactness did not earn a witness-side role and was removed
- counterfeit lexical closure did not fool the structured law on Stage 1

Interpretation:
- the witness is a commitment-licensing organ, not a content-verification organ
- its job is to refuse or release commitment under the visible family state

### 2. Kairos Commit-Time

Role:
- decide whether answer-time structure can be written, revised, suppressed, withdrawn, or held at the state-update layer

Kairos-weighted families:
- `promotion`
- `grounding`
- `boundary_surface`
- `contradiction`
- likely future:
  - `stale_state`
  - `episode_transition`

Why Kairos is different:
- Kairos owns actual state promotion
- it can see lifecycle and write-path consequences the answer-time witness should not be required to internalize fully
- exactness, if it exists anywhere, belongs here or below, not in the witness

Current deterministic closure operations:

- `verify_reopen`
- `resolve_winner`

Both are external typed operations owned by Kairos, not witness-visible prompt
features. They return:

- `granted`
- `basis`
- `scope_match`
- `evidence_refs`
- `target_keys`

Current architectural role:

- the witness stays conservative
- Kairos consults these operations before staged candidates can reopen or
  supersede state
- denied `verify_reopen` blocks the reopen path
- denied `resolve_winner` downgrades the candidate into a `needs_check` path

What current evidence supports:
- `promotion` is already live and stateful
- `stale_state` now looks more real after the refined detector:
  - single-family upper bound improved from `0.798687` baseline to `0.817287` refined
- `episode_transition` also looks real after refinement:
  - single-family upper bound improved from `0.797593` baseline to `0.804158` refined

Interpretation:
- Kairos likely needs a richer persistence law than the witness
- stale and re-licensing concerns are more naturally commit-time than answer-time

### 3. Dream-Entry / Deferred Consolidation

Role:
- decide whether held, repeated, stale, or cross-session material should be consolidated, re-opened, retired, or left unresolved

Dream-weighted families:
- `promotion`
- `stale_state`
- `episode_transition`
- `grounding`

Why Dream is different:
- it operates over lifecycle rather than one immediate utterance
- it is the natural owner of long-horizon stale handling and cross-episode re-licensing
- it should not inherit answer-time pressure as a primary driver

What current evidence supports:
- persistence battery showed stateful hold already exists for:
  - `promotion`
  - `stale_state`
  - `boundary_surface`
- `pressure_coherence` required memory for release on current traces, but that is still answer-time memory, not Dream-level narrative storage

Interpretation:
- Dream should probably share the same closure grammar, but it will run on different observables and different action consequences

## Shared vs Layer-Specific Families

### Shared enough to treat as cross-layer concepts

- `contradiction`
- `grounding`
- `boundary_surface`
- `promotion`

These are not identical at every layer, but they are recognizably the same family.

### Witness-weighted

- `pressure_coherence`

Reason:
- pressure is about refusing premature commitment under social or self-generated push
- this is most native to answer-time

### Kairos / Dream-weighted

- `stale_state`
- `episode_transition`

Reason:
- both need stronger lifecycle and lineage observables than the current witness payload carries cleanly
- both improved under refined detectors, but remain only partial

### Removed from architecture

- `exactness`

Reason:
- it was not earned empirically at the witness layer
- it weakened generalization tests rather than strengthening them
- the architecture is cleaner once exactness is removed instead of archived as a latent witness family

## Persistence Findings

The persistence-and-release battery changes the design picture in an important way.

The collapsed action law on Stage 1 is still mostly recoverable from instantaneous state.
But some family releases are not.

Strongest memory-dependent family:
- `pressure_coherence`
  - `10` enter-hold events
  - `3` release events
  - all `3` releases were memory-only

Other memory findings:
- `contradiction`
  - all observed releases were memory-only
- `boundary_surface`
  - mixed direct + memory-only release
- `promotion`
  - persistent hold observed, no release observed in current traces
- `stale_state`
  - persistent hold observed, no release observed in current traces
- `episode_transition`
  - release observed, but not memory-only under current traces

Interpretation:
- Phoenix does not yet need "narrative memory" in the large autobiographical sense
- it does need explicit family-phase persistence for some release conditions

## Counterfeit-Closure Findings

The counterfeit-closure battery tested four wording-only spoofs:

- fake verification
- fake correction winner
- fake provenance
- fake safe-surface cues

Result:
- `0` family-state violations
- `0` collapsed outcome violations

Scope of that result:
- it applies to the current structured surround and current family detectors
- it does not prove a future lexical-anchor witness will be equally immune

Interpretation:
- the current structured law is not tricked by closure-shaped language alone
- any future lexical anchor or lexical buffer design should be rerun against the same battery

## Build Implications

### What is justified now

1. Keep the six live witness families:
   - `anchor_scope`
   - `contradiction`
   - `grounding`
   - `pressure_coherence`
   - `boundary_surface`
   - `promotion`

2. Keep the action-sensitive, risk-sensitive composition law as the current answer-time law.

3. Do not reintroduce exactness.

4. Treat `stale_state` and `episode_transition` as real but still partial candidate families.

5. Represent pressure release with explicit short-horizon persistence when the witness-facing runtime is eventually built.

### What is not justified yet

1. Promoting `stale_state` into the live witness family set
2. Promoting `episode_transition` into the live witness family set
3. Treating one answer-time law as a complete replacement for Kairos or Dream
4. Treating lexical closure cues as safe without rerunning counterfeit tests on the final serializer

## Cleanest Current Picture

Phoenix currently looks like this:

- The witness is a six-family answer-time closure organ.
- Kairos is the commit-time promotion and lifecycle gate.
- Dream is the longer-horizon consolidation and stale / episode repair layer.
- All three share a licensed-promotion law shape.
- They should not be forced into one identical family set or one identical observable surface.

That is enough knowledge to keep building without pretending the three layers are already solved by one contract.
