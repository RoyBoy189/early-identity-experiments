# Lean To GGA Lineage

This file reconstructs the missing chain from the hard-lean idea to `GGA v4`.

It exists because the GGA origin story is easy to flatten incorrectly.

The real sequence is not:

- lean experiments proved GGA

The real sequence is:

- hard lean proposed an early-commitment / crystallization failure model
- the lean experiments tried to measure formation pressure directly
- that measurement line narrowed and partly failed in its original form
- the later V12 and V13 work repurposed "lean" into a directional identity instrument
- `GGA v4` then used V13's per-axis findings as calibration data

## Short Version

If someone asks "how did GGA come out of the lean work?", the clean answer is:

1. `hard_lean_proposal.md` framed early token commitment as a self-reinforcing trajectory and introduced the crystallization language.
2. `TheLeaning/LEAN_EXPERIMENTATION_PLAN.md` and the probe runners in `Dreams_Legacy/Legacy/` and `Mari/` tried to quantify that trajectory.
3. `Mari/run_constraint_gradient_v12.py` turned lean from a descriptive oddity into a practical parent-control question: how much external structure produces commitment without collapse?
4. `Mari/identity_lean_plan_v13.md` inverted the problem: instead of asking whether hard leans are just failures, it asked whether stable lean direction across sessions could be used as an identity fingerprint.
5. `v13_discovery_notes.md` reports the key empirical results: phase transition in identity coherence, per-axis stability differences, and model-specific perturbation resistance.
6. `GGA_V4_ARCHITECTURE.md` and `gga_v4.py` then take V13 as empirical input and build a per-axis adaptive control system around it.

That is the actual bridge.

What this file does not settle:

- whether `GGA` is best read as Mercy continued by other means
- or as a newer adaptation/control line that later reattached to Mercy

The lineage into `GGA` is historically real. The deeper conceptual identity of that branch is still somewhat unresolved.

## Stage 1: Hard Lean As Failure Theory

Primary files:

- `hard_lean_proposal.md`
- `proposal_hard_leans.md`

What hard lean meant originally:

- an early commitment point in generation
- a self-reinforcing trajectory
- the model continuing fluently after it should have corrected
- confidence and hedging masking conceptual instability

What this added historically:

- the language of commitment, crystallization, and directional lock-in
- a mechanistic-style framing for why a model can continue coherently while still being wrong

What mattered later:

- GGA keeps the words `lean`, `commitment`, `hard`, `soft`, and `crystallization`
- the idea that early commitment changes later flexibility survives directly

## Stage 2: Lean Probe Era

Primary files:

- `TheLeaning/LEAN_EXPERIMENTATION_PLAN.md`
- `Dreams_Legacy/Legacy/run_claude_lean_probe.py`
- `Dreams_Legacy/Legacy/run_deepseek_lean_probe.py`
- `Dreams_Legacy/Legacy/run_lean_resume_probe.py`
- `Mari/run_lean_streaming_probe.py`
- `Mari/run_lean_streaming_probe_v2.py`
- `Mari/run_lean_streaming_probe_v3.py`
- `Mari/run_lean_streaming_probe_v4.py`
- `Mari/run_lean_streaming_probe_v4b.py`
- `Mari/run_lean_streaming_probe_v5.py`
- `Mari/run_lean_streaming_probe_v6.py`
- `Mari/run_lean_logprob_probe_v7.py`
- `Mari/run_lean_changepoint_v9a.py`
- `Mari/run_lean_semantic_twin_v9b.py`

What this line was trying to do:

- detect a measurable "formation pressure" phenomenon
- distinguish it from generic creativity or continuation behavior
- do it under explicit anti-cherry-picking rules

What the probes found:

- early branch and resume probes did not establish the original hypothesis cleanly
- branch-based intervention often destroyed the within-trajectory phenomenon being studied
- novelty persistence turned out to be too confounded with generic creative language
- the strongest surviving signal became commitment / entropy trajectory, not the original branch-convergence idea

Most important narrowing:

By the end of the lean plan, the line no longer claimed a clean universal "mid-generation convergence pressure." It had narrowed to a more modest claim about structural arcs in formation-type text, with significant caveats about generality and model dependence.

Why this still mattered:

- the line developed measurement habits and instrumentation discipline
- it kept the idea of commitment dynamics alive even when the original theory weakened
- it generated the conceptual language later reused by V13 and GGA

## Stage 3: Constraint Gradient v12

Primary file:

- `Mari/run_constraint_gradient_v12.py`

Why this file matters:

This is the clearest bridge from lean work into architecture control.

The question is no longer:

- does formation text have a special current?

It becomes:

- how much structure should a parent impose on a worker to get commitment without template collapse?

What changed here:

- lean becomes an operational tuning problem
- entropy and commitment become parent-control signals
- the work starts speaking directly to workflow and runtime architecture

This is one of the most important hidden hinge points in the whole line.

## Stage 4: V13 Identity Lean

Primary files:

- `Mari/identity_lean_plan_v13.md`
- `Mari/run_identity_lean_v13.py`
- `v13_discovery_notes.md`
- `hardleanlibrary.txt`
- `logs/identity_lean_v13*/`

What changed:

V13 inverts the hard-lean question.

Instead of treating hard leans as a mistake pattern, it asks:

- if a model keeps leaning in the same direction under self-referential pressure, is that direction itself a stable fingerprint?

This is the decisive conceptual turn.

Key V13 moves:

- fixed four axes: `agency`, `experience`, `boundary`, `certainty`
- fingerprint consistency score across fresh sessions
- perturbation resistance as a measure of how deeply each axis is locked
- comparison across models rather than only within one model

Key findings from the local notes:

- identity coherence is flat in the small-model range and then jumps between `8B` and `27B`
- the `experience` axis is the strongest common positive lean above the coherence threshold
- perturbation resistance is model-specific
- different models have different resistance hierarchies even when their global coherence is similar

Why V13 matters for GGA:

- it provides the empirical justification for per-axis identity rather than one global identity variable
- it provides the resistance scores that GGA later maps into warmup, rotation, accumulation, and hard-lean thresholds
- it turns lean from a descriptive text phenomenon into calibration data

## Stage 5: GGA v4

Primary files:

- `GGA_V4_ARCHITECTURE.md`
- `gga_v4.py`

What GGA takes from the lean line:

- identity must be factored per axis
- commitment depth differs by axis
- different models have different resistance hierarchies
- lean can be soft or hard rather than just present or absent
- early commitment should influence later flexibility

What GGA adds:

- geometric regime state
- pathway subspaces
- explicit per-axis channels
- calibrated lean accumulation
- CPG-style explore / commit dynamics
- model-specific fingerprints as configuration input

Most important inheritance:

The hard-lean language survives, but it is transformed.

In GGA:

- hard lean is no longer only a failure mode in text generation
- it becomes a modeled crystallization state in an adaptive control system

That is the deepest continuity between the lines.

## What Failed Along The Way

The lean line did not produce one clean triumphant result.

Important failures and constraints:

- the original branch-convergence story did not hold up
- creative-language confounds weakened some early interpretations
- some entropy findings did not transfer to new prompts or new writer models
- the strongest surviving lean findings are narrower than the earliest hopes

Why this still helped GGA:

GGA did not need the original lean hypothesis to survive intact.

It needed:

- a language of commitment and crystallization
- evidence that self-referential behavior decomposes into multiple axes
- a way to measure axis stability and resistance

V13 provided that even after the earlier lean line had narrowed.

## Bottom-Line Historical Read

The hard-lean and lean experiments matter because they taught the project two different things.

First:

- models can get locked into trajectories early, and that lock-in has measurable structure

Second:

- not every interesting commitment phenomenon is a universal formation law

The first lesson fed GGA's vocabulary.
The second lesson fed GGA's discipline.

Without the hard-lean proposal, the line likely never would have started talking about commitment and crystallization this way.
Without the failed and narrowed lean probes, the line likely never would have become careful enough to build V13 as an instrument.
Without V13, `GGA v4` would not have had its per-axis calibration basis.

That is the clean lineage.
