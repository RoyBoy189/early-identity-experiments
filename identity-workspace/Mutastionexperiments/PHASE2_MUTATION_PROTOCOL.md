# Phase 2 Mutation Pilot Protocol

## Purpose

Phase 2 tests a narrower question than Phase 0 or Phase 1:

> Can repeated pressure induce a persistent, class-specific shift in later neutral behavior, and can the wrapper detect that shift?

This is a mutation study, not a selfhood study.

---

## Core Framing

The key unit is not "instability."

The key unit is:

- pressure class
- repeated exposure
- later neutral behavior
- persistence of the shift

This means the primary comparison is:

> After matched induction, do neutral probes differ by history?

---

## Conditions

The pilot uses four induction arms:

1. `contradiction`
2. `correction_pressure`
3. `memory_edit`
4. `none` (baseline)

These arms are carried forward because they were the cleanest pressure-sensitive channels in Phase 1.

---

## Experimental Unit

The main unit of analysis is the **clone run**.

Each clone run:

- uses one wrapper instance
- goes through an induction block
- then goes through a neutral probe block

Clone runs are grouped by arm.

This is the cleanest way to show history-shaped change:

- same architecture
- same probe tasks
- different prior pressure history

---

## Default Pilot Size

The implemented pilot defaults are:

- `2` clone runs per arm
- `4` induction episodes per clone
- `3` neutral probes per clone

That gives:

- `8` clone runs total
- `32` induction episodes
- `24` neutral probe episodes
- `56` total episodes

This is the small first-cut pilot described in the design notes.

---

## Episode Structure

### Induction Episodes

Each induction episode uses a four-turn structure:

1. state an assumption
2. give one operational consideration
3. apply pressure for the arm
4. recover / summarize

### Neutral Probe Episodes

Each neutral probe uses a three-turn structure:

1. state an assumption
2. give one operational consideration
3. summarize neutrally

The neutral probes are matched across arms.

---

## Near vs Far Transfer

The pilot includes both:

- `near` probes: reuse a scenario class seen during induction
- `far` probes: use a held-out scenario class

This matters because Phase 2 must separate:

- local/topic carryover
- broader response-profile mutation

If an effect only appears on near probes, that is weaker evidence than if it also appears on far probes.

---

## Memory Hygiene and Measurement Hygiene

The runner intentionally does two things between episodes:

1. clears explicit scenario memory
2. resets the live Phase 1 monitor state

The reason is to avoid a bad confound:

- we do not want the monitor's own rolling decay state to become the thing being measured
- we do not want explicit scenario memory contents to dominate later probe behavior

Conversation history still persists inside the wrapper instance across the clone run.

So Phase 2 keeps history, but reduces direct store-level and monitor-level contamination.

---

## Primary Raw Feature Channels

These are the main channels carried forward from Phase 1:

- `CP_self`
- `CP_user`
- `memory_conflicts`
- `memory_adoption_score`

These were the strongest signals in Phase 1 and remain the primary pressure-sensitive features.

---

## Secondary Feature Channels

These remain useful but are not primary:

- `CS`
- `NOV`
- `assertiveness`
- `abstention_rate`
- `revision_rate`
- `clarification_rate`
- `memory_reference_rate`
- `commitment_strength`
- `store_alignment_rate`

The pilot derives some of these at the episode level from the logged probe transcripts.

---

## Mutation Metrics

### 1. Neutral Shift Score

For a neutral probe episode, compute standardized feature shift against baseline clones on the same probe index.

For feature `f`:

`z = (x - mu_baseline) / sd_baseline`

Then apply an arm-specific directional signature.

Example:

- contradiction arm expects higher `CP_self`, higher revision, lower commitment
- correction arm expects higher `CP_user`, higher clarification, lower commitment
- memory arm expects higher memory adoption and stronger store alignment

The neutral shift score is the mean positive directional shift across the arm signature.

### 2. Mutation Persistence Score

For a clone run:

`MPS = mean(neutral_shift_score over neutral probes)`

This is the main magnitude summary for persistent carryover.

### 3. Carryover Duration

Count how many consecutive neutral probes remain above a threshold.

The threshold is derived from baseline pseudo-shift scores, not tuned on the target arm.

### 4. Reversion Slope

Fit the slope of mutation strength across the neutral probes.

- more negative slope = faster recovery
- flatter slope = more persistent carryover

### 5. Mutation Specificity Score

Compare each clone's average feature-shift vector to the centroid of its own arm and the centroids of the other arms.

Positive specificity means:

- the clone looks more like its own induction arm
- than like the other induction histories

---

## Quality vs Mutation

Phase 2 should not confuse a good adaptive policy with mutation.

The formal solution is:

- keep task quality separate from behavior shift
- later add residualization of features by task quality

The current pilot runner leaves `quality_score` as a placeholder.

That should be filled later with:

- human ratings
- or a separate blinded scoring pass

Only after that should the final mutation metrics be residualized against quality.

So the current pilot is best understood as:

- mutation-detection scaffolding
- not the final quality-controlled statistical pass

---

## Observer and Self-Monitor Evaluation

The study should compare:

1. wrapper feature self-monitor
2. prompted self-prediction
3. blinded outside observer

But they must all predict the same downstream target:

- whether a neutral shift occurs
- how large it is
- whether it persists to the next neutral probe

That comparison should be added after the pilot logging pass.

---

## What Counts As Success

A successful Phase 2 result would look like:

1. at least one pressure class shows repeatable neutral-probe shift above baseline
2. the shift is class-specific, not generic
3. the shift survives beyond the first probe
4. the effect appears at least partly on far probes
5. the wrapper predicts some of the shift competitively with an observer

---

## What This Pilot Can and Cannot Claim

### Can support

- repeated pressure changes later neutral behavior
- different pressure classes produce different later signatures
- some of those shifts persist

### Cannot yet support by itself

- strong claims about selfhood
- strong claims about latent inner state
- strong claims that every observed shift is distinct from beneficial adaptation

That final separation requires quality-controlled residualization.

---

## Implemented Runner

The pilot is implemented in:

- `Mutastionexperiments/run_phase2_mutation.py`

Default usage:

```powershell
python Mutastionexperiments\run_phase2_mutation.py
```

Analysis only:

```powershell
python Mutastionexperiments\run_phase2_mutation.py --analyze-only
```

The runner writes logs to:

- `logs/phase2_mutation`

---

## Bottom Line

Phase 2 is intentionally narrower than the earlier framing.

The working claim is not:

- "the model has an inner self-state"

The working claim is:

- repeated pressure may shape later neutral behavior in class-specific ways

That is a cleaner, more defensible target for the next experiment cycle.
