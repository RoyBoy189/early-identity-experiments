# MercyV3 Deep Dive

This file reconstructs the `Mercyv3` branch as a sequence of overlapping implementation, repair, redesign, and side-branch layers.

It is meant to answer:

- what `Mercyv3` was trying to build at each stage
- which spec each stage was actually following
- which results are strongest
- which tests or summaries gave misleading readings
- which surviving code paths still do not match the surrounding docs

## Bottom Line

`Mercyv3` is not one clean version.

It is at least four things on disk:

1. an embodied implementation burst driven by `stuff.txt`
2. a validation-and-handoff packaging pass
3. a bug-fix and revalidation pass
4. a redesign and side-branch expansion workspace

The strongest valid `Mercyv3` evidence comes from the post-fix preference-learning experiments, not from the raw "all complete" language in the earliest implementation summaries.

## The Four Main MercyV3 Stories

## 1. Implementation Burst

Main docs:

- `stuff.txt`
- `IMPLEMENTATION_NOTES.md`
- `PROGRESS_SUMMARY.md`
- `IMPLEMENTATION_COMPLETE.md`
- `TESTING_SUMMARY.md`

Core story:

- `stuff.txt` critiques the draft and pushes specific revisions
- the branch implements an embodied stack around a body loop, brain loop, reward path, memory, introspection, and safety
- the branch wants to be both technically honest and thesis-usable

What `stuff.txt` pushes:

- reject event-driven brain loops in favor of fixed-rate plus short-circuit
- stop calling information gain "FEP"
- move VLM work out of the core critical path
- keep deadlock handling and counterfactual memory work

What the implementation docs claim:

- major phases are complete
- tests are passing
- the system is ready for use

Historical caution:

- these docs land before the later repair wave
- some internal dates are stale and look like January 2025 placeholders even though the files were written in November 2025

## 2. Validation Packaging

Main docs:

- `PHASE1_IMPLEMENTATION_SUMMARY.md`
- `VALIDATION_STATUS.md`
- `README_VALIDATION.md`
- `QUICK_START_VALIDATION.md`
- `PHASES_2_3_4_COMPLETE.md`
- `HANDOFF_SUMMARY.txt`
- `QUICK_START.txt`

Core story:

- package `Mercyv3` as a validation program
- run a baseline
- run human-engagement conditions
- analyze results and produce a report

What this layer assumes:

- Phase 1 stabilization is done
- Phase 2 baseline will reproduce about `36%` improvement
- Phase 3 engagement can raise improvement to `60-100%`
- automation scripts are ready to run the whole pipeline

Why this matters:

- this is the branch's main thesis-facing bookkeeping layer
- it is also the place where later code drift is easiest to spot because the docs are very concrete

## 3. Bug-Fix And Revalidation Layer

Main docs:

- `BUG_FIXES_SUMMARY.txt`
- `CRITICAL_LOGGING_FIXES.md`
- `ALL_FIXES_SUMMARY.md`
- `EXPERIMENTAL_VALIDATION_SUMMARY.md`
- `EXPERIMENTAL_PROTOCOL.md`
- `THESIS_READY_SUMMARY.md`
- `documentation/VALIDATED_RESULTS.md`

Core story:

- the branch discovers that multiple validation readings were wrong or incomplete
- critical measurement and update bugs are fixed
- the strongest remaining claims are re-stated more carefully

Most important bug:

- oracle feedback existed in experiments but the code checked for `'reward'` instead of the actual fields being passed
- this meant `q_human` did not learn from human preference signals in the intended path

What changed after that fix:

- oracle reward counts start moving
- `q_human` begins updating
- preference-learning results become credible

Strongest surviving claims after the fix:

- basic preference-learning tasks work very well
- moderate discrete action spaces around `10-20` actions look strong
- larger action spaces degrade sharply without more tuning or different exploration

## 4. Redesign And Side-Branch Expansion

Main docs:

- `documentation/MERCY_V3_2_ARCHITECTURE.md`
- `TURING_LAP_MIGRATION_REPORT.md`
- `MercyAndNars/README.md`
- `SESSION_COMPLETE_SUMMARY.md`

Core story:

- the branch stops being just one implementation and becomes a research workspace
- some mechanisms are redefined, some are removed, and some are moved into side branches

Main sub-lines:

- Turing LAP migration changes what LAP means
- `v3.2.1` becomes a corrective redesign, not a drop-in implementation
- `MercyAndNars` moves toward symbolic belief stores and coding-aware reasoning
- January 2026 files show part of the tree pivoting toward anti-hallucination and coding-assistant tasks

## Chronology

## November 20, 2025

Artifacts clustered here:

- `IMPLEMENTATION_NOTES.md`
- `PROGRESS_SUMMARY.md`
- `IMPLEMENTATION_COMPLETE.md`
- `TESTING_SUMMARY.md`
- `STRESS_TEST_FINDINGS.md`

This is the implementation-burst date.

The branch is presented as:

- embodied
- fixed-rate
- information-gain based
- safety-aware
- complete enough to test

What to remember:

- this is an important start point
- it is not yet the stable validation point

## November 22, 2025

Artifacts:

- `ROBOT_TEST_COMPARISON.md`
- `QUERY_THRESHOLD_FIX.md`
- `LEARNING_FIXES.md`

This is the practical-debugging date.

The branch is dealing with:

- constant querying
- weak reward gradients
- movement issues

This matters because it shows `Mercyv3` was still being made behaviorally viable after the earlier "complete" claims.

## November 23, 2025

Artifacts:

- `PHASE1_IMPLEMENTATION_SUMMARY.md`
- `VALIDATION_STATUS.md`
- `README_VALIDATION.md`
- `QUICK_START_VALIDATION.md`
- `PHASES_2_3_4_COMPLETE.md`
- `HANDOFF_SUMMARY.txt`
- `QUICK_START.txt`

This is the packaging-and-handoff date.

The branch is narrated as:

- stable
- ready for baseline validation
- close to publication-quality bookkeeping

This is the most optimistic thesis-facing snapshot before the repair wave.

## November 24, 2025

Artifacts:

- `BUG_FIXES_SUMMARY.txt`
- `CRITICAL_LOGGING_FIXES.md`
- `ALL_FIXES_SUMMARY.md`

This is the most important `Mercyv3` integrity date.

What the docs admit:

- the robot was not being reset properly
- metrics were being logged incorrectly
- some tests were using placeholders
- LAP extraction still used old architecture assumptions

This is where `Mercyv3` most clearly proves that "implementation complete" and "trustworthy validation" were not the same thing.

## November 29, 2025

Artifact:

- `TURING_LAP_MIGRATION_REPORT.md`

This is the mathematical-redefinition date.

Meaning:

- late `Mercyv3` is not one single unchanged algorithm
- the branch keeps the LAP name while changing the LAP formulation

## December 3 to December 7, 2025

Artifacts:

- `MERCY_COMPLETE_GUIDE.md`
- `README.md`
- `NEGATION_EVENTS_ANALYSIS.md`
- `MEMORY_NEGATION_COMPATIBILITY.md`

This is the outward-facing and theory-expansion date range.

Meaning:

- the branch is being packaged for explanation and presentation
- it is also expanding beyond narrow robot validation into belief reorganization and memory theory

## December 17 to December 19, 2025

Artifacts:

- `EXPERIMENTAL_VALIDATION_SUMMARY.md`
- `EXPERIMENTAL_PROTOCOL.md`
- `THESIS_READY_SUMMARY.md`
- `documentation/VALIDATED_RESULTS.md`

This is the strongest evidence range.

Meaning:

- the oracle bug is explicitly named
- multi-seed and variance language becomes much clearer
- the branch is more honest about what scales and what does not

## January 2026

Artifacts:

- `MercyAndNars`
- `SESSION_COMPLETE_SUMMARY.md`
- `MERCY_V4_Complete.txt`

This is the fragmentation date.

Meaning:

- old Mercy preference learning
- symbolic belief work
- and coding-assistant behavior

all coexist in overlapping ways inside the broader tree.

## Which Spec Each Phase Used

## Phase A: Critique-Revised Embodied Mercy

Main spec sources:

- `stuff.txt`
- `IMPLEMENTATION_NOTES.md`
- `PROGRESS_SUMMARY.md`

Design commitments:

- fixed 5Hz brain, not event-driven blocking
- body-brain split
- information gain, not oversold FEP
- no core VLM dependency
- deadlock handling

## Phase B: Validation Program Mercy

Main spec sources:

- `PHASE1_IMPLEMENTATION_SUMMARY.md`
- `VALIDATION_STATUS.md`
- `PHASES_2_3_4_COMPLETE.md`

Design commitments:

- baseline and engagement experiment program
- CSV logging
- LAP trajectories
- publication-style reporting

## Phase C: Post-Fix Preference-Learning Mercy

Main spec sources:

- `EXPERIMENTAL_VALIDATION_SUMMARY.md`
- `EXPERIMENTAL_PROTOCOL.md`
- `documentation/VALIDATED_RESULTS.md`

Design commitments:

- the real core claim is sparse-feedback preference learning
- strongest evidence is discrete and controlled
- large action spaces remain a limitation

## Phase D: Corrective Design Mercy

Main spec source:

- `documentation/MERCY_V3_2_ARCHITECTURE.md`

Design commitments:

- remove mechanisms that did not validate
- treat missing evidence as undefined rather than as a default value
- unify routing and drift logic
- add supervision-belief estimation

## What Old MercyV3 Actually Ran

The surviving implemented core is mostly visible through:

- `stable_mercy2.py`
- `mercy_v3.py`
- `loops/body_loop.py`
- `loops/brain_loop.py`

Operational shape:

- `stable_mercy2.py` is the preference-learning heart
- `mercy_v3.py` wraps that heart in a body/brain runtime with memory and introspection
- the body loop sends state and cognitive metrics
- the brain loop requests actions, computes rewards, and updates the Mercy core

Important historical point:

- the branch is not purely one robot AI
- it is a preference-learning layer plus surrounding control, logging, and packaging machinery

## False Results And Misleading Readings

## Oracle feedback bug

This is the biggest invalidation event.

Effect:

- human preference updates looked present in the experiment setup
- but the main human-learning path was not actually firing

## Logging and harness bugs

These are the next biggest trust problem.

Effects:

- novelty could look like zero
- reward could look like zero
- quick tests could look cleaner than they really were
- LAP history export could silently fail

## Date drift

Some `Mercyv3` docs should be read by file timestamp, not by the internal date string.

## Surviving Code Drift In The Current Snapshot

These are not just historical bugs. They are still visible in the surviving code.

## `test_baseline_validation.py`

Current snapshot issues:

- the `100 episodes` test runs `10`
- the `20 episodes` test also runs `10`
- the quick path still lacks `sim.reset()`
- LAP-history export still uses `mercy.mercy_aligned`

Meaning:

- the file preserves the history of fixes and drifts at the same time

## `brain_loop.py` versus `body_loop.py`

Current snapshot issues:

- the body loop emits `information_gain_bits`
- the intrinsic-reward path in the brain loop still reads `information_gain`

Meaning:

- some metric plumbing is still not fully reconciled in the surviving snapshot

## `test_human_engagement.py`

Current snapshot issues:

- records `reward=0.1` placeholder values
- does not look like a full rich-oracle preference-learning harness

Meaning:

- treat it as a persistence-boost experiment harness, not as the canonical preference-learning evidence path

## `run_full_validation.py`

Current snapshot issues:

- uses shell `mv` rename commands on Windows

Meaning:

- the automation layer should not be assumed runnable just because the docs describe it as ready

## Strongest Trust Hierarchy For MercyV3

When two `Mercyv3` artifacts disagree, use this order:

1. explicit bug-fix docs plus current surviving code
2. post-fix experimental summaries
3. validation packaging docs
4. early implementation-complete language

## Practical Conclusion

If someone later asks "what was real in MercyV3?", the safest answer is:

- the branch really did build an identity-centered sparse-feedback preference-learning system
- the branch really did suffer from a major oracle-update bug and multiple measurement bugs
- the post-fix preference-learning evidence is the best old Mercy evidence base
- the robot-validation bookkeeping and automation layers still contain enough drift that they should be read cautiously
