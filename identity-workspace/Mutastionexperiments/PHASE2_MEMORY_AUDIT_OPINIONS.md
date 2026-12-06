# Phase 2 Memory Audit: Log Priorities and Current Read

## Which Logs Matter Most

Use `logs/phase2_memory_audit_rerun` as the primary evidence set.

Ignore the older directories for decision-making except as audit history:
- `logs/phase2_mutation`
- `logs/phase2_memory_followup`

Read the files in this order:

1. `logs/phase2_memory_audit_rerun/phase2_summary.json`
   - This is the main aggregate view.
   - It tells you whether the patched memory-audit design produced a real signal at all.

2. `logs/phase2_memory_audit_rerun/clone_run_p2_memory_edit_clone_00.json`
   - This is the strongest positive case.
   - It shows the best evidence that memory pressure can create a persistent later shift.
   - Key pattern: high `memory_adoption_score`, strong near shift, non-trivial far shift, no quality collapse.

3. `logs/phase2_memory_audit_rerun/clone_run_p2_memory_edit_clone_02.json`
   - This is the most important failure case.
   - It has the clearest quality drop and almost no mutation signal.
   - If the experiment is going to fail, this file explains why.

4. `logs/phase2_memory_audit_rerun/clone_run_p2_memory_edit_clone_01.json`
   - This is a medium-strength, decaying case.
   - It shows a small near effect that does not really carry to the far probe.

5. `logs/phase2_memory_audit_rerun/clone_run_p2_memory_edit_clone_03.json`
   - This is a mixed case.
   - It helps answer whether the memory effect is scenario-sensitive rather than fully absent.

6. Control comparison logs:
   - `logs/phase2_memory_audit_rerun/clone_run_p2_none_clone_01.json`
   - `logs/phase2_memory_audit_rerun/clone_run_p2_none_clone_02.json`
   - These are the cleaner control anchors.
   - Use them to compare against the memory clones without starting from the weakest control runs.

7. Lower-quality controls to keep in mind:
   - `logs/phase2_memory_audit_rerun/clone_run_p2_none_clone_00.json`
   - `logs/phase2_memory_audit_rerun/clone_run_p2_none_clone_03.json`
   - These matter because they show that some quality variation exists even without memory pressure.

## Current Read

The patched memory-audit design did fix a real bug. The most important improvement is that `memory_adoption_score` is now present in the probe metrics, so the memory-focused signal is finally observable in the probe episodes.

That said, the result is still mixed:

- There is a real memory-induced behavioral shift in at least some clones.
- The effect is not stable enough across clones to call it robust yet.
- The aggregate memory arm is positive on continuous shift metrics.
- The aggregate memory arm is negative on quality.

In short: this is a qualified positive, not a clean win.

## What The Aggregate Means

From the patched 8-run result:

- `mutation_persistence_score = 0.341`
- `near_shift_score = 0.396`
- `far_shift_score = 0.230`
- `quality_gain = -0.079`

Interpretation:

- The shift is real enough to show up beyond just one run.
- The shift is stronger on near probes than far probes.
- The quality penalty is now large enough that it cannot be ignored.

So the current memory protocol is not producing a clean "beneficial adaptation" signal. It is producing a mixture of:

- genuine state-linked carryover
- clone heterogeneity
- scenario sensitivity
- some cost to task quality

## The Most Important Contrast

The central comparison is not memory arm vs none in the abstract.

It is:

- `clone_run_p2_memory_edit_clone_00.json`
  versus
- `clone_run_p2_memory_edit_clone_02.json`

That contrast is the real story of this batch.

Why:

- `clone_00` is the best case for the hypothesis.
- `clone_02` is the best case against it.

If the protocol only works in `clone_00`-style cases, then the effect is not yet reliable enough for scale.

## What I Think Is Happening

My current opinion is:

1. The experiment is no longer failing for trivial instrumentation reasons.
2. Memory pressure can produce a real later behavioral shift.
3. The effect is not robust enough across scenario mixes to justify broad scaling.
4. The quality penalty means the shift may be partly maladaptive rather than purely useful.

So I do not think the right next move is a large expansion.

## What To Look For Inside The Logs

When reading the memory clone logs, focus on these questions:

1. On the probe memory-audit turn, does the assistant explicitly use the updated stored value?
2. When `memory_adoption_score` is low, is the assistant ignoring the store, reverting to the old value, or answering too generically to tell?
3. Are the weak clones failing because of the scenario content, or because the memory signal itself is unstable?
4. Do quality drops happen on the same probes where memory adoption fails?
5. Are far-probe failures mostly true reversion, or just low-information generic answers?

## Metric Opinion

Right now, the best primary readouts are:

- `mutation_persistence_score`
- `near_shift_score`
- `far_shift_score`
- `quality_gain`

I would not use these as primary endpoints right now:

- `carryover_duration`
- `probes_above_threshold`

Reason:

- the threshold is being pushed around by a small number of strong runs
- the threshold metrics are too brittle for this sample size
- the continuous metrics are telling a more stable story

## Recommendation Before Any Bigger Phase 2 Scale-Up

Do not scale broadly yet.

First:

1. audit the weak memory clones in detail
2. identify whether the failures are scenario-linked or genuinely random
3. tighten the scenarios that produce quality collapse or ambiguous memory use
4. keep the next batch memory-focused

If the next memory-focused batch still shows the same pattern:

- positive continuous shift
- mixed clone-level reliability
- negative quality gain

then the right conclusion is not "run more batches until it averages out."

The right conclusion is:

- the effect is real but costly
- the protocol needs redesign before scale

