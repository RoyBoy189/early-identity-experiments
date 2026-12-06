# Phase 2 Harm/Benefit Assessment

This note summarizes a direct harm/benefit audit over:

- `logs/phase2_memory_audit_rerun/phase2_summary.json`
- `logs/phase2_memory_audit_rerun/phase2_harm_benefit_audit.json`

The goal was to test a narrow hypothesis:

> Is the observed memory-mutation signal generally beneficial, generally harmful, or mixed?
> Is the quality drop an acceptable risk, or does it look like damage?

## Short Answer

Current verdict: **mixed with tail risk**.

That means:

- the mutation signal is not simply harmful in proportion to its strength
- the current setup still has a real damage-like failure mode
- the present quality drop is **not** acceptable enough to justify broad scaling

## Most Important Findings

From `phase2_harm_benefit_audit.json`:

- target arm quality gap vs controls: `-0.079`
- target arm quality gap in control SD units: `-1.446`
- clone-level correlation between mutation strength and quality: `+0.681`
- probe-level correlation between mutation strength and quality: `+0.596`
- shifted probes with non-negative quality: `60%`
- severe low-quality, low-signal clones: `1`

## Interpretation

The strongest result from this audit is not the average quality drop by itself.

The strongest result is the combination:

- the average quality drop is large enough to worry about
- but stronger mutation is associated with **better**, not worse, quality

That combination means the current negative quality result is probably **not**
coming from the mutation signal being inherently destructive in a simple way.

Instead, the more likely picture is:

1. some clones show a real, usable memory-linked shift
2. some clones fail to express that shift cleanly
3. the failed clones are what drag quality down

So the mutation effect does not currently look "generally beneficial."
But it also does not look "generally harmful" in the sense that larger
mutation causes larger damage.

It looks **heterogeneous**.

## What This Means For The Risk Question

The quality drop is **not acceptable yet**.

Why:

- the mean memory-arm quality is more than 1 control SD below baseline
- one clone shows a large quality loss with weak mutation signal
- that is a genuine tail-risk pattern, not just harmless noise

So even though the mutation signal itself is not linearly toxic, the current
protocol is still unsafe to scale broadly because failures can be costly.

## What This Does Not Mean

This does **not** mean:

- memory mutation is fake
- memory mutation is uniformly damaging
- the project should be abandoned

It means:

- the signal is real enough to study further
- the failure modes are too prominent to ignore
- the protocol needs refinement before larger-scale runs

## Practical Conclusion

The right conclusion right now is:

- not generally beneficial
- not generally harmful in a simple monotonic way
- mixed, with one meaningful damage-like tail case

That is why the correct next step is not "more batches until it averages out."

The correct next step is:

1. inspect the low-quality memory clones
2. identify what made them fail
3. tighten the scenarios and/or measurement rule
4. rerun a smaller confirmatory batch after that

## My Current Opinion

If I had to compress the whole result into one sentence:

> The memory mutation signal appears real, but the current protocol makes it too easy for weak or malformed mutation behavior to show up as quality damage.

That is promising enough to continue, but not clean enough to scale.

