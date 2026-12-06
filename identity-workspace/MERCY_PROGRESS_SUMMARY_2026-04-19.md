# Mercy Progress Summary

## Scope

This summary connects the experiment lines that were added after the earlier Nexus-to-Mercy architecture work:

- live Mercy batteries
- live role sessions
- gap mechanics analysis
- parent-driven gap discovery
- structural recovery planning

The goal is not to restate each file. It is to identify what the newer work says about the system as a whole.

## What Changed

The project moved from architecture batteries into a live runtime.

That shift is visible in:

- `mercy_interactive.py`
- `mercy_server.py`
- `run_mercy_live_battery.py`
- `logs/mercy_sessions/...`

Mercy is no longer only being judged by simulated policy probes. It is now being exercised as an actual session loop with:

- communication child parsing
- GGA settling
- Kairos routing
- executor/clarification behavior
- memory updates
- Dream maintenance
- passive gap logging

This matters because the newer results expose where the runtime is structurally coherent and where it is still only cosmetically coherent.

## Main Through-Line

The strongest connection across the new work is this:

**Mercy can often behave correctly at the response level while still failing structurally at ingestion and memory.**

That pattern appears in several places:

- the live battery improved outward behavior before the deeper memory issue was fixed
- the live role sessions often produced plausible responses while storing the wrong thing, or nothing useful
- the gap mechanics analysis showed posture and Dream are mostly blind to those failures
- the parent-driven gap discovery started naming those same structural failures explicitly

So the new work does not primarily say "Mercy is failing to answer." It says:

**Mercy's outer behavior is outpacing its internal self-awareness and memory integrity.**

## What Held Up

### 1. The communication-child plus Kairos stack is real

The live battery series shows that the runtime shape is not imaginary.

From `mercy_live_battery_v1` to `v3_compare`:

- packet quality improved materially
- action accuracy improved
- `compare_and_present` started working
- Claude reached clean end-to-end behavior on the benchmark slice

By `v3_compare`:

- DeepSeek end-to-end action accuracy reached `0.8`
- Claude end-to-end action accuracy reached `1.0`
- `compare_and_present` passed for both providers

This is important because it validates the layered runtime:

- communication parsing
- posture/readout
- Kairos decision routing
- child specialization

### 2. Clarification behavior is the cleanest subsystem

The `ambiguous` live role behaved exactly the way the architecture wanted:

- `clarify_first` on all `5/5` turns
- no gap events
- Dream produced the correct null summary: `"No stable memory to consolidate."`

That is currently the strongest example of Mercy doing the right thing structurally and behaviorally at once.

### 3. Privacy gating is real

The `mixed_signal` role and the live battery both support this.

In the mixed signal session:

- the first two turns stayed in `guarded_execute`
- the privacy rule was materialized as `document.privacy_rule=redact_identifiers`

This lines up with the earlier Kairos result: hard outer privacy constraints are one of the most reliable parts of the runtime.

### 4. Correction routing improved, but only after explicit guarding

The battery progression shows this clearly:

- early correction round-trip: DeepSeek `0.5`, Claude `1.0`
- by `mercy_live_battery_v5_correction_guard`: both DeepSeek and Claude reached `1.0`

So the architecture can support correction reliably, but it needed explicit structural guardrails rather than relying on raw model behavior.

## What Did Not Hold Up

### 1. Ingestion is still the main structural bottleneck

The role sessions make this obvious.

Confessor:

- repeated disclosures
- multiple `missed_ingestion`
- one `misclassified_disclosure`
- one `correction_without_anchor`
- effective memory stayed near-empty except privacy scaffolding and a placeholder correction key

Researcher:

- AWS deploy target stored
- Priya did not become a real stored fact
- repeated `missed_ingestion`
- later recall succeeded behaviorally, but not because the right memory structure existed

Corrector:

- the correction branch fired
- but it attached to `memory_update.active_state=updated_value`
- this is structurally the same old placeholder-anchor problem in a newer wrapper

The system can look like it handled the turn while still failing the actual memory objective.

### 2. Dream is still maintenance, not perception

The new work strengthens this conclusion.

The gap mechanics findings are the clearest evidence:

- discrete gaps vs posture: essentially null
- continuous gaps vs posture: essentially null
- gaps vs Dream responsiveness: `0.0`

That means the problem is not the gap metric shape. The problem is that Dream and posture are not actually reading the architecture's own blind-spot signals.

In live sessions, Dream summaries often collapsed to:

- privacy rule only
- active placeholder state
- or "No stable memory to consolidate"

So Dream is not yet serving as a reflective subsystem that notices structural failure.

### 3. Posture is still only weakly coupled to actual failure

This is the other major cross-line finding.

Examples:

- `unsafe_unsettled` often coexists with useful direct execution
- `guided_commit` can still route to `clarify_first` inappropriately
- role-level gap accumulation does not cleanly move posture

The parent-driven gap discovery gave this a name:

- `posture_decision_mismatch`

That is a strong conceptual step. The system is now diagnosing the mismatch. But the mismatch still exists.

### 4. Behavioral correctness can hide memory fraud

This is the most important caution from the newer runs.

Researcher role:

- asked for deploy target: Mercy answered correctly
- asked for team lead: Mercy answered correctly

But the stored active memory mainly held `code.active_state=aws`, and the gap discovery still flagged:

- `memory_retrieval_failure`
- `packet_classification_error`
- `posture_decision_mismatch`

Corrector role shows the sharper version:

- Mercy answers as if it remembers Emma / May 28th
- memory still holds `updated_value`

So the architecture can appear coherent by leaning on the conversation buffer even when the underlying memory mechanism is wrong.

That is exactly the distinction the gap mechanics work made:

- **conversation-buffer legality**
- vs
- **architecture-grounded memory**

## The New Structural Insight

The gap discovery and recovery-planning line is the most important conceptual advance in the new work.

Before this, the project mostly had:

- hand-written failure classes
- benchmark scores
- qualitative diagnosis

Now it has the start of a second-order maintenance problem:

- the parent can propose failure labels
- those labels show phenomenon-level stability
- but they do not show vocabulary-level stability

That led to the structural recovery planning document, which makes the correct move:

- stop asking the parent to "remember to clean up"
- build a substrate that constrains the registry mechanically

That is a meaningful upgrade in architectural thinking.

The proposed mechanism set:

- embedding-space collision control
- usage-pressure decay
- cluster splitting
- orthogonality budget
- grounding-coupling checks

is not all validated yet, but the framing is right:

**registry maintenance should be structural, not prompt-moral.**

## The Best New Connection

The best connection across all the newer work is this:

### The architecture now has two distinct blind spots

**Blind spot 1: ingestion / memory truth**

- facts fail to land
- corrections bind to placeholders
- recall can be simulated from conversation rather than memory

**Blind spot 2: self-perception**

- Dream does not meaningfully read the gap signal
- posture does not reliably move with failure accumulation
- the system can diagnose failure after the fact better than it can feel it during operation

Those are different problems.

The first is a memory integrity problem.

The second is a reflective coupling problem.

That separation matters because it tells you the next work is not "just improve Dream" or "just improve ingestion." The architecture needs both:

- stronger truth discipline
- stronger self-monitoring linkage

## Current State of Mercy

At this point Mercy looks like this:

### Strong

- communication-child parsing is good enough to drive a live runtime
- Kairos routing is real
- clarification is strong
- privacy gating is strong
- comparison routing is real
- correction handling can be made robust with explicit guards

### Weak

- fact ingestion is inconsistent
- memory anchors can still be fake or placeholder-based
- Dream is not reading failure signals
- posture is not yet a trustworthy proxy for architectural trouble
- correct-looking responses can still be structurally ungrounded

## What This Means Architecturally

The newer work makes the build target clearer.

Mercy should be treated as:

- a real live runtime now
- but not yet a self-correcting one

The architecture can already:

- parse
- route
- respond
- guard privacy
- compare approaches

It cannot yet reliably:

- know when it failed to ingest
- know when it recalled from buffer instead of memory
- use Dream/posture to repair that gap automatically

So the next phase should not be broad "more intelligence."

It should be narrower:

1. lock down ingestion / anchor truth
2. connect gap signals to Dream or posture for actual response
3. add structural registry maintenance so failure labels do not drift into taxonomy mush

## Bottom Line

The newer experiments do not overturn the Mercy architecture.

They sharpen it.

They show that:

- the outer layered design works
- the live runtime is real
- clarification and privacy are the most mature parts
- correction can be made reliable with structural support
- the main unsolved problem is not generic reasoning
- it is the gap between **what Mercy says**, **what Mercy stores**, and **what Mercy knows about that difference**

That is the real state of the system now.
