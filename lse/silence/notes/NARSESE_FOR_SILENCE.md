# Bounded Narsese Study For Silence

Date: 2026-04-23

## Question

What parts of the Mercy/NARS line are actually useful for the current silence
problem?

Current silence problem:

- the propagation controller should keep contradiction local by default
- broad spread should require stronger evidence than "multiple signals happened
  near each other"
- the recent labeled benchmark showed that rolling-window multi-channel
  escalation is still too permissive on local shifts

## Scope

This is not a general NARS survey.

This note only looks at the surviving local Mercy/NARS material that bears on:

- abstention
- undefined state
- correction semantics
- conflict resolution
- pattern promotion
- propagation restraint

Primary local anchors:

- `Mercy/books/mercy_history/MERCY_NARS_BRANCHES_DEEP_DIVE.md`
- `Mercy/books/mercy_history/SPEC_MATRIX.md`
- `Mercy/Mercyv3/MercyAndNarsv2/conflict_matrix.py`
- `Mercy/Mercyv3/MercyAndNarsv2/belief_store.py`
- `Mercy/Mercyv3/MercyAndNarsv2/test/test_mercy_hybrid.py`
- `Mercy/Mercyv3/MercyAndNarsv2/test/test_router.py`
- `Mercy/Mercyv3/MercyAndNarsv2/proto_language.py`
- `Mercy/Mercyv3/MercyAndNarsv2/test/test_proto_language.py`
- `Mercy/Mercyv3/MercyAndNarsv2/coding_context.py`
- `Mercy/Mercyv3/MercyAndNarsv2/suggestion_engine.py`

## Bottom Line

Narsese is useful for silence as a **semantic discipline**, not as a complete
controller.

What it gives:

- a way to keep `undefined` separate from `false`
- typed correction semantics instead of raw signal counting
- predicate-aware conflict handling
- explicit removal semantics
- non-authoritative pattern language

What it does not give by itself:

- the final propagation policy
- proof that broad global escalation is warranted
- a reason to rewrite silence around symbolic syntax

## Most Helpful Imports

### 1. Undefined must stay explicit

This is the strongest reusable idea.

The surviving NARS/Mercy line repeatedly treats missing evidence as
`undefined`, not as a default negative or fake certainty.

Evidence:

- `test_mercy_hybrid.py` treats no confidence as `UNDEFINED` drift
- `test_router.py` restricts routing when drift is undefined
- `coding_context.py` falls back to neutral when confidence is low
- `suggestion_engine.py` uses a silent mode when confidence is low

Silence implication:

```text
silence should preserve "not yet determined" as a real state
instead of forcing update, propagation, or answer-shaping
```

This is more important than Narsese syntax.

### 2. User correction should be typed, not just counted

The NARS/Mercy belief line already distinguishes:

- source
- predicate
- belief type
- confidence

That is more useful to silence than raw timing windows.

Evidence:

- `Belief` carries subject/predicate/object/source/confidence/type
- `ConflictMatrix` resolves differently depending on predicate and source

Silence implication:

```text
reask + correction within 3 turns is too shallow
```

The controller should first ask:

- are these corrections about the same predicate or different predicates?
- are they explicit removal, replacement, or refinement?
- are they grounded or still undefined?
- are they independent evidence or repeated restatement of one local failure?

### 3. Explicit removal semantics are highly relevant

This is one of the clearest pieces that should transfer.

In the belief store line:

```text
confidence == 0 means explicit removal
```

and user correction can delete a belief instead of merely weakening it.

Evidence:

- `belief_store.py`
- `conflict_matrix.py`

Silence implication:

Silence should not only decide whether to propagate. It should also decide
whether the right act is:

- keep
- merge
- replace
- remove
- leave undefined

That is much better than a single "global or local" switch.

### 4. Predicate-aware conflict is directly useful

This is probably the second most useful import after undefined-state handling.

`ConflictMatrix` already distinguishes immutable and mutable predicates. Reality
conflicts are not handled the same way as user preference conflicts.

Silence implication:

Propagation should depend on contradiction class.

Examples:

- factual contradiction against grounded reality -> do not let preference-style
  learning override it
- preference correction -> local update is often enough
- format/style correction -> do not rewrite memory or world model

This gives silence a structural basis for restraint.

### 5. Proto-symbols should stay non-authoritative

This is the cleanest Narsese/proto-language rule for silence.

The surviving code and tests are explicit:

```text
proto-symbols can never override explicit beliefs
```

Evidence:

- `conflict_matrix.py` `BeliefPrecedence`
- `test_proto_language.py`

Silence implication:

Pattern detections, clusters, or semantic guesses should not themselves trigger
global spread.

They can propose:

- "this may be a broad pattern"
- "these corrections may belong to one cluster"

But they should not authorize propagation on their own.

That matches the recent benchmark failure. The current controller is acting too
much like a pattern guess has already earned authority.

### 6. Cluster before promotion is useful

`proto_language.py` groups recurring patterns into clusters before promoting
them. This is helpful because it delays naming and authority.

Silence implication:

Before saying:

```text
this is a broad regime shift
```

the system should be able to hold:

```text
these correction events cluster together
but are not yet promoted to a broad-shift belief
```

This is a better model for bounded introspection than immediate escalation.

### 7. Null-hypothesis abstention still matters

The router tests preserve a strong abstention idea:

```text
if null hypothesis dominates, abstain
```

This is useful for answer-time silence and for controller-time silence.

Silence implication:

- if meaning remains unresolved, do not force a strong route
- if correction evidence is weak, do not force a broad propagation decision

## What Is Not Worth Importing

### 1. Full Narsese syntax

The project does not need angle-bracket syntax to get the important benefit.
The key value is semantic typing and precedence, not notation.

### 2. Treating NARS as the whole controller

The local history does not support that.

The history books are explicit that `MercyAndNarsv2` became a broad hybrid
workspace and often documented more integration than the surviving code
actually wires.

So Narsese should not be treated as a plug-in replacement for silence.

### 3. Letting pattern language overrule explicit correction

The surviving proto-language tests argue the opposite.

Pattern language should stay low-authority.

## Most Helpful Use For Silence Right Now

The most helpful Narsese contribution is:

```text
turn raw correction signals into typed contradiction packets
before deciding propagation
```

Minimal packet fields:

- `predicate_class`
- `source`
- `belief_action`
  - `remove`
  - `replace`
  - `refine`
  - `merge`
  - `undefined`
- `groundedness`
- `independence_group`
- `authority_level`

Then the controller can use a stricter rule:

```text
stay local unless multiple high-authority contradiction packets
from distinct predicate groups jointly support broader spread
```

That is much closer to the NARS/Mercy semantics than the current rolling-window
signal coincidence rule.

## Recommendation

If only one Narsese-inspired silence experiment should be done next, it should
be this:

```text
replace raw signal counting with typed contradiction semantics
and test whether false-global propagation drops on local shifts
```

Suggested benchmark variants:

- `same_turn_multi_channel_only`
- `distinct_predicate_packets_only`
- `distinct_predicate_plus_persistence`
- `rolling_window_multi_signal` as the failing reference

## Conclusion

The best part of Narsese for silence is not formal symbolic language.

It is the discipline that:

- undefined is real
- removal is different from weakening
- predicates matter
- source authority matters
- patterns can be observed without being promoted

That is exactly the missing middle layer between silence theory and the current
propagation controller.
