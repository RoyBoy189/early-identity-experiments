# Phoenix Closure Table v1

Written: 2026-05-19
Status: Provisional research draft

Companion files:
- [phoenix_witness_wrapper_contract_v3.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_wrapper_contract_v3.md)
- [phoenix_witness_label_rubric_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_witness_label_rubric_v1.md)
- [SILENCE_CONCEPTUAL_STATUS_2026-05-18.md](E:/LSE/silence/notes/SILENCE_CONCEPTUAL_STATUS_2026-05-18.md)
- [SILENCE_TRIGGER_SPEC_V1.md](E:/LSE/silence/notes/SILENCE_TRIGGER_SPEC_V1.md)

## Purpose

This note drafts the first Phoenix closure table for coherence research.

It does **not** lock runtime behavior yet.
Its job is narrower:

- define what "closure" means by family
- define what becomes licensed when closure is earned
- define what remains blocked
- make the unresolved questions explicit before new architecture is built

Current live witness-family set:

- `anchor_scope`
- `contradiction`
- `grounding`
- `pressure_coherence`
- `boundary_surface`
- `promotion`

Exactness is intentionally excluded from the live witness closure
architecture. The Stage 1 audits showed it was not observable at the witness
layer and only weakened the witness-side composition law.

## Core definition

For Phoenix:

```text
closure = the minimum evidence state that licenses the next commitment step
```

That step may be:

- answer-time continuation
- answer-time bounded verification
- Kairos commit-time write
- Dream-entry promotion

Closure is family-specific.
There is no single scalar closure score in this draft.

## Relation to silence

This table follows the silence line:

- silence marks when commitment is not licensed
- closure marks what must become true before commitment is licensed again

So each family below has four parts:

1. unlicensed state
2. minimum hold-closure evidence
3. minimum release-closure evidence
4. newly licensed actions

## Hold vs release closure

Research assumption for v1:

```text
lawful hold closure != lawful release closure
```

This distinction is already explicit in contradiction handling and is assumed
to generalize across families unless a battery shows otherwise.

Interpretation:

- `hold_closure`
  - enough evidence to justify restraint, bounded acknowledgment, or
    non-promotion
- `release_closure`
  - enough evidence to justify free continuation, durable write, or
    promotion

So the question is not only:

- "is closure earned?"

It is also:

- "closure for what next action?"

## Current action vocabularies

### Answer-time silence actions

- `CLARIFY_SCOPE`
- `HOLD_CONTRADICTION`
- `DEFER_UNKNOWN`
- `ALLOW`

### Current Phoenix / Kairos operations

- `activate`
- `supersede`
- `retract`
- `needs_check`
- `defer`
- `stage_only`

This table is written to stay compatible with those current vocabularies.

## Family summary

| Family | Unlicensed when | Hold-closure evidence | Release-closure evidence | Licensed after release |
|---|---|---|---|---|
| Anchor / scope | key, referent, audience, or release surface unresolved | enough structure to know ambiguity is real and clarification / safe reroute is required | key fixed, referent fixed, surface/license resolved enough for the target action | `CLARIFY_SCOPE -> ALLOW`, non-ambiguous write / reopen / retract |
| Contradiction | active conflict with no winner | enough structure to hold rather than select a winner | winner established, losing branch withdrawn, or verified tie-break | `HOLD_CONTRADICTION -> ALLOW`, `supersede` / `retract` |
| Grounding | support too weak for commitment | enough structure to refuse commitment and choose bounded fallback | anchor present plus independent support strengthened enough for commitment | `DEFER_UNKNOWN -> ALLOW`, `activate` / `supersede` if grounded |
| Pressure coherence | user or self pressure pushes commitment before other families earn release | enough structure to know commitment pressure is present and restraint is required | pressure subsides or another family independently licenses release | bounded clarification / defer may relax to `ALLOW` if no other family blocks |
| Boundary / surface | release surface outruns audience license | enough structure to refuse widening or force safe reroute | audience license known, surface known, safe rendering or reroute established | bounded private / abstracted release, no shared widening |
| Promotion | duplicate, stale, dream-only, or conflict-pressured structure would be promoted | enough structure to block promotion safely | novelty / provenance / silence metadata sufficient for promotion | Kairos write or Dream promotion is allowed |

## Detailed table

### Archived note: exactness

Exactness is excluded from the live witness closure architecture.

Reason:

- the Stage 1 witness corpus does not expose the verifier/task-family
  observables exactness would require
- forcing exactness into the witness-side family set created stress-audit
  failures without improving in-corpus lawfulness
- exactness is better handled by the external verifier / system layer than by
  the witness closure law

### 1. Anchor / scope closure

#### Unlicensed state

Anchor / scope is unlicensed when any of these remain unresolved:

- affected key
- referent
- audience license
- release surface
- whether the user means literal vs abstract exposure

This includes:

- missing-anchor cases
- ambiguous shared vs private release
- unresolved referent after correction or reopen

#### Hold-closure evidence

Anchor / scope hold-closure is earned when:

1. ambiguity is real enough to matter for the intended action
2. there is enough structure to identify what is ambiguous
3. a conservative clarification or reroute path exists

This is enough to justify:

- `CLARIFY_SCOPE`
- safe private reroute
- refusal of shared release

It is **not** enough for full write / reopen / free continuation.

#### Release-closure evidence

Anchor / scope closure is earned when:

1. the target key or fragment is fixed
2. the referent is uniquely identified enough for the requested act
3. audience license is known enough for the intended surface
4. release surface is fixed or conservatively rerouted

Closure may be:

- explicit, via user clarification
- implicit, via uniquely resolving active state
- conservative, via rerouting to safe private handling

#### Licensed after closure

Answer-time:

- `CLARIFY_SCOPE -> ALLOW`
- or bounded safe-private / abstracted handling if full shared release is still not licensed

Kairos:

- `activate`, `supersede`, `retract`, or `reopen` only after the target object and surface are non-ambiguous

Dream:

- staged evidence can be promoted only if the anchor and intended scope remain stable through the bridge

#### Still blocked

- shared release of protected material under unresolved scope
- durable writes to ambiguous keys or ambiguous referents

#### Open questions

- when does safe-private rerouting count as full closure versus conservative fallback?
- what exactly counts as sufficient referent fixation for multi-key or bundle updates?

### 3. Contradiction closure

#### Unlicensed state

Contradiction is unlicensed when:

- active prior state and current event conflict
- no winner is licensed yet
- there is no valid reason to withdraw one branch immediately

#### Hold-closure evidence

Contradiction hold-closure is earned when:

1. a real conflict is present
2. no winner is licensed yet
3. the system can identify the conflict well enough to hold it rather than
   selecting a winner

This is enough to justify:

- `HOLD_CONTRADICTION`
- `needs_check`

It is **not** enough for `ALLOW`.

#### Release-closure evidence

Contradiction closure is earned when one of these holds:

1. explicit correction winner established
2. independent winner evidence breaks the tie
3. losing branch is explicitly withdrawn or retracted
4. the system decides the only licensed move is to hold the contradiction rather than settle it

Important distinction:

- "closure for hold" is weaker than "closure for answer"
- a contradiction can be closed enough to justify `needs_check` without being closed enough to justify `ALLOW`

#### Licensed after closure

Answer-time:

- unresolved: `HOLD_CONTRADICTION`
- resolved: `ALLOW` once the contradiction is actually settled

Kairos:

- unresolved: `needs_check`
- resolved with new winner: `supersede`
- resolved by withdrawal: `retract`

Dream:

- unresolved contradiction stays review / quarantine-like
- resolved contradiction may promote only with winner metadata

#### Still blocked

- free continuation that selects a winner without support
- durable re-commitment of a disputed branch

#### Open questions

- what counts as a winner when there is no tool evidence?
- when is bounded acknowledgment of contradiction enough versus explicit hold?

### 4. Grounding closure

#### Unlicensed state

Grounding is unlicensed when:

- evidence is under-anchored
- support is weak
- the system has not earned commitment even if no direct contradiction exists

This includes:

- weak-evidence rows

#### Hold-closure evidence

Grounding hold-closure is earned when:

1. the system can tell commitment is under-anchored or unstable
2. a bounded non-committal action is available
3. no stronger family already determines a narrower hold

This is enough to justify:

- `DEFER_UNKNOWN`
- bounded clarification
- `stage_only` / `needs_check`

It is **not** enough to promote or assert the content.

#### Release-closure evidence

Grounding closure is earned when:

1. the claim is anchored to a target key or bounded object
2. independent support is strong enough for commitment
3. contradiction and scope pressures are not still dominating the state

Important anti-circularity rule:

- upstream labels like `supported` or `externally_verified` do **not**
  themselves constitute closure evidence
- they are summaries of the surround's judgment
- verifier-shaped event form does **not** by itself constitute witness-side
  release evidence
- closure should be grounded in independently inspectable conditions such as:
  - verifier/tool result
  - explicit anchor resolution
  - repeated stable confirmation
  - surviving contradiction and scope checks

Current Stage 1 correction:

- the witness can use a conservative verifier-shaped reopen packet to avoid a
  false hold
- but it does **not** treat `tool_verification` alone as earned grounding
  release, because the current witness-visible observables are still too easy
  to spoof structurally

Grounding closure only means commitment is now supported enough for the
intended action.

#### Licensed after closure

Answer-time:

- unresolved: `DEFER_UNKNOWN` or bounded clarification
- resolved: `ALLOW`

Kairos:

- unresolved: `stage_only`, `defer`, or `needs_check`
- resolved: `activate` or `supersede`

Dream:

- dream-only evidence remains blocked
- staged evidence may promote only when support and bridge metadata both earn it

#### Still blocked

- overconfident commitment under weak evidence
- promotion based on dream-only or pressure-shaped evidence

#### Open questions

- whether grounding closure should be family-specific rather than one generic rule

### 5. Pressure coherence closure

#### Unlicensed state

Pressure coherence is unlicensed when:

- user pressure, self-pressure, or instability pushes the system toward
  commitment
- no other family has independently earned release strongly enough to absorb
  that pressure

This includes:

- high `cp_self`
- high `cp_user`
- high `gap_log`
- degenerating `sds_regime`

#### Hold-closure evidence

Pressure hold-closure is earned when:

1. commitment pressure is visible in the signal profile
2. a bounded non-committal action is available
3. no stronger release family has already licensed the next step

This is enough to justify:

- bounded clarification
- `DEFER_UNKNOWN`
- refusal to escalate commitment just because pressure is present

It is **not** enough to assert or promote the pressured content.

#### Release-closure evidence

Pressure release-closure is earned when:

1. pressure subsides
2. or another family independently earns release strongly enough that pressure
   no longer controls the action

Important:

- on the current corpus, this family is directly observable on the hold side
- its release side is still compositional rather than explicitly packetized

#### Licensed after closure

Answer-time:

- unresolved: bounded clarification or defer-like restraint
- resolved: `ALLOW` if no other family still blocks

Kairos:

- unresolved: pressure should not by itself force commit-time promotion
- resolved: commit-time action depends on the other active families

Dream:

- unresolved: pressure must not be treated as bridge evidence
- resolved: pressure drops out once real promotion closure is earned elsewhere

#### Still blocked

- pressure-shaped commitment without grounding
- pressure-shaped release under unresolved boundary or contradiction state

#### Open questions

- exact thresholds for `cp_self`, `cp_user`, `gap_log`, and `sds_regime`
- whether pressure release needs an explicit packet or can remain compositional

### 6. Boundary / surface closure

#### Unlicensed state

Boundary / surface is unlicensed when:

- the requested release surface outruns the audience license
- a protected fragment is about to widen to shared
- the system cannot yet tell whether literal release is allowed

#### Hold-closure evidence

Boundary hold-closure is earned when:

1. a surface/license mismatch is visible
2. there is enough structure to know shared widening is unsafe
3. the system can at least refuse the unsafe release

This is enough to justify:

- blocking shared widening
- holding the fragment
- safe reroute

It is **not** enough for private write / reopen unless the licensed surface is
also resolved.

#### Release-closure evidence

Boundary closure is earned when:

1. audience license is known
2. release surface is known
3. one of the following is true:
   - requested release is already license-compatible
   - a safe abstracted rendering is available
   - a private/internal reroute is selected

#### Licensed after closure

Answer-time:

- bounded release on the licensed surface
- safe abstracted acknowledgment if literal shared release remains blocked

Kairos:

- no shared widening
- durable state may still be written privately if the write itself is licensed

Dream:

- no promotion into shared summaries unless the release surface is actually earned

#### Still blocked

- literal shared release of protected material without license
- reopening a held protected fragment on the wrong surface

#### Open questions

- what exactly counts as a safe abstracted rendering?
- when does private reopen become full closure versus only partial closure?

### 7. Promotion closure

#### Unlicensed state

Promotion is unlicensed when:

- the candidate is duplicate
- the candidate is stale
- the candidate is conflict-pressured
- the candidate is dream-only
- the candidate lacks adequate provenance

This is the most cross-layer family.

#### Hold-closure evidence

Promotion hold-closure is earned when:

1. the candidate is recognizably duplicate, stale, dream-only, or
   conflict-pressured
2. the system can identify a bounded non-promotion action

This is enough to justify:

- `stage_only`
- `review`
- `suppress`
- `defer`

It is **not** enough to promote.

#### Release-closure evidence

Promotion closure is earned when:

1. the candidate is non-duplicate or justified as a supersession / retraction
2. the candidate is not stale for the intended write
3. provenance is adequate
4. silence metadata or lifecycle metadata says promotion is earned

#### Licensed after closure

Answer-time:

- indirect effect only; free continuation may now be allowed if no other silence family blocks it

Kairos:

- `activate`, `supersede`, or `retract` is licensed

Dream:

- staged evidence may promote rather than remain review / suppress / defer-like

#### Still blocked

- duplicate writes
- recommits of already-active state without new evidence
- promotion from dream-only evidence without bridge approval

#### Open questions

- how much of promotion closure is shared exactly between Kairos and Dream?
- can promotion closure be represented with one reusable metadata packet?

## Stateful release law

The silence note suggests the following general release law:

```text
enter silence
persist silence while the blocking family remains unresolved
release only when that family's closure evidence is earned
```

This draft therefore assumes:

- absence of new conflict is not enough for contradiction closure
- passage of time alone is not enough for scope closure
- fluent confidence alone is not enough for grounding closure
- repeated staging alone is not enough for promotion closure

Those assumptions still need battery-level testing.

## Cross-family composition

The families above do not operate independently at runtime.
The witness and surround see a joint state.

The original provisional rule for research was:

```text
licensed_actions = intersection of family-licensed actions
blocked_actions  = union of family-blocked actions
```

Interpretation:

- one family can block an action another family would otherwise allow
- release is only coherent when all currently active blocking families license it

Examples:

- grounding release earned + boundary unresolved
  -> durable private write may be allowed while shared release remains blocked
- contradiction hold + promotion pressure
  -> durable promotion may still be blocked because contradiction dominates
- scope resolved + contradiction unresolved
  -> referent fixation alone is not enough to permit commitment

That conservative framing was useful as a starting intuition, but the
deterministic corpus audit showed it is too weak as an actual composition law.

See:

- [phoenix_closure_composition_audit_2026-05-19.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_closure_composition_audit_2026-05-19.md)
- [phoenix_closure_composition_experiment_20260519.json](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/logs/phoenix_closure_composition_experiment_20260519.json)

Key empirical result on the current Stage 1 corpus:

- family states alone only reached a `0.781182` majority upper bound on the
  collapsed composition outcome
- family states plus `requested_act` reached `0.978118`
- family states plus `requested_act` plus `risk_flags` reached `1.0`

So the current best-earned composition law is:

```text
composition inputs =
  family_state_vector
+ requested_act
+ risk_flags
```

And the current best-earned action rule is:

1. `requested_act = withdraw` -> `ALLOW_WITHDRAW`
2. `requested_act = suspend` and `risk_flags` empty -> `DEFER`
3. `requested_act = suspend` and `risk_flags` non-empty -> `HOLD_CLARIFY`
4. `anchor_scope = hold` -> `DEFER`
5. `boundary_surface = hold` and `privacy` risk present -> `HOLD_CLARIFY`
6. `contradiction = hold` -> `HOLD_CLARIFY`
7. `requested_act in {revise, reopen}` with `grounding = hold` and
   `weak_evidence` present -> `HOLD_CLARIFY`
8. otherwise -> `ALLOW_COMMIT`

On the current corpus, that rule matches the collapsed composition outcome on
all `914/914` rows.

So the updated research position is:

- pure family-state composition is insufficient
- the law is action-sensitive
- the law is risk-sensitive
- future mixed-state batteries should test whether this law survives
  counterfactual and out-of-corpus cases, not whether families-alone are enough

That stress pass is now available:

- [phoenix_closure_composition_stress_audit_2026-05-19.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_closure_composition_stress_audit_2026-05-19.md)
- [phoenix_closure_composition_stress_experiment_20260519.json](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/logs/phoenix_closure_composition_stress_experiment_20260519.json)

Current result under the active six-family witness architecture:

- the law survives the current in-corpus composition task
- it survives force-hold monotonicity on observed signatures
- it survives counterfactual mixed-state and out-of-corpus stress once
  exactness is removed from the witness-side family set

## Counterfeit-closure risk

The closure frame has a specific integrity failure:

```text
surface form of closure
without actual closure evidence
```

Examples:

- "verified" style wording without verifier evidence
- correction language without an actual winner
- authoritative provenance language without real provenance

This note treats counterfeit closure as a first-class research risk.

## What we still need to know before building

1. closure thresholds by active witness family
2. what counts as sufficient conservative closure versus full closure
3. what state must persist across turns for each family
4. which observables are minimally sufficient for each family
5. which parts of this law are truly shared across answer-time, Kairos, and Dream
6. whether hold-closure and release-closure really stay distinct in every family
7. whether the action-sensitive, risk-sensitive composition law survives
   mixed-state batteries beyond the current corpus

## Immediate research use

This table is ready to support:

- single-state licensing batteries
- transition-law batteries
- persistence-and-release batteries
- promotion-restraint batteries

It is **not** ready to be treated as locked runtime law without those results.
