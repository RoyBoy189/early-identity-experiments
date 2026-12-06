# Silence Packet Guardrails

## Purpose

Typed contradiction packets are only worth keeping if they remain compatible with
the original learning structure.

The risk is not just "packets might be ugly." The real risk is that packets turn
into a second hidden controller that quietly violates the early theorem line.

This note fixes the intended role of packets before more propagation experiments.

## Theorem Boundary

The core Organism theorem summary says the architecture is grounded in:

- six independent Q-tables
- aligned per-table feedback signals
- mean-convergent Q-updates
- session stability constraints

That means typed packets are acceptable only if they stay **outside** the core
update law.

They must not:

- create new reward or penalty channels
- replace aligned feedback
- directly write Q-values
- smear one correction across multiple tables without enough evidence

## Mari / Packet Correction

The later packet record does **not** support the claim "`packets` failed in
general."

The surviving lesson was narrower:

- weak natural-language control packets were not enough by themselves
- runtime-enforced structure worked better than more prose
- scoped packets plus structural wrappers survived

So the current typed packet layer is only defensible if it is:

- structural, not rhetorical
- controller-facing, not prompt-sermon based
- low-authority, not self-justifying

## Allowed Role

Typed packets are allowed to be:

- derived annotations over already-observed signals
- a compact semantic map of contradiction pressure
- a local-vs-global propagation license input
- an audit surface for why escalation happened

Typed packets are **not** allowed to be:

- a new belief engine
- a direct memory writer
- a reward shaper
- a hidden action override path
- a freeform symbolic language that outranks explicit correction

## Packet Guardrails

### 1. Derived-Only Observation

Packets may only be created from signals the system already observed.

Good:

- `reask -> framing/refine packet`
- `correction -> postprocess/replace packet`

Bad:

- inventing a packet from speculation
- emitting a packet because a pattern "probably means" something

### 2. No Reward Creation

Packets cannot add reward, penalty, or loss by themselves.

They may influence whether propagation is licensed, but they may not become a
second reward channel.

### 3. No Direct Memory or Belief Writes

A packet does not get to write long-term memory, belief state, or a durable user
profile on its own.

If packets eventually influence those systems, that has to happen through a
separate audited mechanism.

### 4. No Direct Table Override

Packets cannot directly set actions or Q-values for any decision slice.

At most, they can constrain whether a broader propagation mode is permitted.

### 5. Cross-Table Spread Must Be Earned

Global propagation is only defensible when contradiction evidence is distinct
enough to justify spread.

The minimum acceptable shape is:

- distinct implicated predicate classes
- distinct independence groups
- grounded, high-authority evidence

Simple temporal proximity is not enough.

### 6. Undefined Must Stay Real

If contradiction pressure is weak, entangled, or under-grounded, the controller
must be allowed to stay local or stay undefined.

Packets should not force a fake crisp interpretation.

### 7. Structure Over Prose

Packets should stay typed and inspectable.

They should not regress into natural-language control messages that try to
persuade the model.

### 8. Patterns Are Low-Authority

Repeated packet clusters can be treated as candidates for promotion.

They cannot count as truth by themselves.

Pattern recurrence is evidence about controller pressure, not proof of a broad
regime shift.

### 9. Auditability

Each packet should expose enough structure to inspect why it exists:

- `predicate_class`
- `belief_action`
- `source`
- `groundedness`
- `independence_group`
- `authority_level`

If a packet cannot be inspected, it should not influence propagation.

### 10. Experimental Containment

Until the propagation boundary is stronger, packet semantics should remain an
experiment-side controller aid, not a default runtime authority.

## Unsafe Packet Forms

The following should be treated as theorem-risky or historically regressive:

- packet-driven reward shaping
- packet-driven memory writes
- packet-driven global rewrites from one local signal
- freeform natural-language control packets
- rolling-window packet unions treated as broad evidence
- pattern recurrence promoted directly into belief

## Current Audit Of `silence_semantics.py`

### Pass

- Packets are derived from existing observed signals only:
  `reask` and `correction`
- Packet fields are controller-facing and typed
- The module does not create reward, penalties, or memory writes
- The distinct-pair test requires both distinct predicate classes and distinct
  independence groups
- Benchmark wiring uses packets to decide propagation conditions, not to replace
  core feedback

### Partial

- `undefined` is named in the broader semantic design, but the current module
  does not yet emit an explicit `undefined` packet form
- The guardrails are not yet enforced by a dedicated invariant test suite

### Current Read

The current typed packet layer looks **theorem-compatible** as a low-authority
observation and propagation-licensing layer.

It would become risky if we let it:

- inject new reward
- directly alter memory
- directly override per-table action selection
- promote packet patterns into broad truth claims

## What This Means For Next Experiments

Future propagation experiments should keep these limits fixed:

- packets stay derived-only
- packets stay low-authority
- packets only help decide whether spread is local or global
- broader spread still needs stronger evidence than timing coincidence alone

So the right next step after this note is not "give packets more power."

It is:

- keep the current packet layer bounded
- improve the propagation boundary on top of it
- reject any variant that only works by silently turning packets into a second
  controller
