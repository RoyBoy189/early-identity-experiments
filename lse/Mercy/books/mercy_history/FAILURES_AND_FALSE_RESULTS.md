# Mercy Failures And False Results

This file tracks places where Mercy appeared more correct, more validated, or more complete than the surviving evidence supports.

## 1. Git History Is Not The Timeline

`E:\LSE\Mercy` has git metadata, but the tracked history is far too thin to explain the actual project.

What that means:

- many important version folders are untracked
- major design shifts happened outside the visible commit history
- git alone will understate Mercy's age and blur its branch structure

Use files and docs first, git second.

## 2. `v0.02` And `v0.03` Overclaimed Relative To Validation

Examples:

- `mercy_v0_02\PATENT_SUMMARY.md` presents "proven performance" and filing-ready novelty
- `mercy_v0_03\IMPLEMENTATION_SUMMARY.md` reports `100% Implementation Success` and `All tests passing`

Why this needs caution:

- both phases are rich in architecture and components
- neither phase carries the same level of adversarial validation that later Mercy bug-fix eras demand

Interpretation:

- these were real build phases
- they were not yet stable evidence phases

## 3. `v0.04` Shows A Genuine Blocked-Learning Bug

Primary evidence:

- `mercy_v0_04\Mercy_v04_Test_Results_Summary.txt`

What was wrong:

- stability math let time decay dominate usage reinforcement
- core pattern promotion stayed below threshold
- learning looked broken because the promotion path was effectively disabled

Why it matters:

- this is a real case where the design was not the problem by itself
- the implementation math prevented the design from ever expressing itself

## 4. `v0.07` And `v0.08` Learned A Hard Lesson

Primary evidence:

- `mercy_robotics\mercy_v007\MERCY_V07_REFINEMENT_ANALYSIS.md`
- `MERCY_V08_HYBRID_VALIDATION_REPORT.md`

What happened:

- `v0.07`: habits did not form
- `v0.08`: habits formed, but behavior delta stayed `0.000` and success improvement stayed `0.00`

Why it matters:

- Mercy learned to stop treating "signal exists" as identical to "policy changed"

## 5. `v1.0` Had Weak Tests, And `v1.01` Says So Explicitly

Primary evidence:

- `MERCY_V1_01_ARCHITECTURE.md`

The archive explicitly records these `v1.0` defects:

- silence learning `0%`
- action diversity collapsed to one action
- learning improvement `+0.00`
- transfer coverage too broad
- vocabulary growth weak
- assertions too loose

What changed:

- `v1.01` introduced hard tests and stricter modules
- the surviving hard silence and exploration tests still pass

What did not fully disappear:

- `v1.01` docs still read like a hardening blueprint in progress, not a fully closed historical end-state

## 6. The `v2.05` To `v3` Oracle-Feedback Bug Invalidated Earlier Learning Claims

Primary evidence:

- `Mercyv3\EXPERIMENTAL_VALIDATION_SUMMARY.md`
- `Mercyv3\THESIS_READY_SUMMARY.md`
- current `Mercyv3\stable_mercy2.py`

Broken path:

- old logic checked whether `'reward'` existed inside `human_feedback`
- experiments were actually passing structures like `{'correct_action': X, 'style_score': Y}`
- result: Mercy treated all human guidance as intrinsic-only updates

Documented impact:

- oracle rewards stayed at `0`
- `q_human` did not update
- performance stayed around random (`50-56%`, `53%` in summaries)

Current surviving fix:

- `stable_mercy2.py` now checks for `correct_action` or `style_score`
- it also injects `human_feedback['reward'] = reward` before reward-model updates

Historical conclusion:

- any pre-fix learning claim that depended on human-oracle preference updates is not trustworthy on its face

## 7. `Mercyv3` Used "Complete" Language Before The Validation Story Settled

Primary evidence:

- `IMPLEMENTATION_COMPLETE.md`
- `TESTING_SUMMARY.md`
- `VALIDATION_STATUS.md`

What happened:

- November 20 docs already say core system complete and all tests passing
- November 23 docs narrate the branch as validation-ready
- November 24 bug-fix docs then show multiple critical issues still corrupting metrics and experimental readings

Why it matters:

- inside `Mercyv3`, "complete" often means "architecturally assembled"
- it does not always mean "measurement path is trustworthy"

## 8. `Mercyv3` Internal Dates Drift Against The Filesystem Chronology

Primary evidence:

- `IMPLEMENTATION_COMPLETE.md`
- `TESTING_SUMMARY.md`
- `documentation/MERCY_V3_2_ARCHITECTURE.md`

Examples:

- `IMPLEMENTATION_COMPLETE.md` has internal date `2025-01-21`, but its file timestamp is November 20, 2025
- `TESTING_SUMMARY.md` also uses `2025-01-21` despite landing on November 20, 2025
- `MERCY_V3_2_ARCHITECTURE.md` says `2025-01-XX` while surrounding files place it in late 2025 and January 2026 usage

Interpretation:

- these docs still matter
- but their internal dates should not be treated as canonical without timestamp support

## 9. `v3.1` Logging And Test Harness Bugs Produced Fake-Zero Metrics

Primary evidence:

- `Mercyv3\CRITICAL_LOGGING_FIXES.md`
- `Mercyv3\ALL_FIXES_SUMMARY.md`
- `Mercyv3\BUG_FIXES_SUMMARY.txt`

The important bug classes were:

1. measurement scoping bug in `loops/body_loop.py`
   Novelty could appear as `0.000` because metrics saw undefined or stale measurements.

2. reward not exposed in `loops/brain_loop.py`
   Rewards were computed but not visible to tests or CSV summaries.

3. dummy quick-test logging in `tests/test_baseline_validation.py`
   The harness literally logged `reward=0.1` placeholder values instead of real metrics.

4. LAP extracted through an old V2 path
   The test harness looked for `mercy.mercy_aligned.lap_tracker`, which did not match the V3 layout.

5. robot reset missing between episodes
   The robot drifted `100+` meters, poisoning performance readings.

6. field name mismatch
   `information_gain` versus `information_gain_bits` broke reward accounting.

Why this matters:

- some bad-looking v3 numbers were not real model behavior
- some good-looking "passing" quick tests were also not real validation, because the harness was logging placeholders

## 10. Surviving `Mercyv3` Code Still Shows Residual Spec Drift

Primary evidence:

- `E:\LSE\Mercy\Mercyv3\tests\test_baseline_validation.py`
- `E:\LSE\Mercy\Mercyv3\tests\test_human_engagement.py`
- `E:\LSE\Mercy\Mercyv3\scripts\run_full_validation.py`

Current mismatches still on disk:

1. `test_baseline_100_episodes()` does not run 100 episodes.
   The code currently sets `num_episodes = 10`.

2. `test_quick_baseline_20_episodes()` does not run 20 episodes.
   The loop is currently `for ep in range(10)`.

3. the quick baseline path still does not reset the simulator between episodes.
   The current quick test has no `sim.reset()` call inside its episode loop.

4. LAP-history export still contains an old path assumption.
   The baseline file still checks `hasattr(mercy, 'mercy_aligned')` for history export.

5. the engagement test still logs placeholder reward values.
   `test_human_engagement.py` still records `reward=0.1` instead of real system metrics.

6. the validation runner is partly Unix-shaped.
   `scripts/run_full_validation.py` uses shell `mv` commands even though the archive is on Windows.

Interpretation:

- the major logging fixes landed
- but the surrounding test and automation layer still contains stale assumptions and names

## 11. One Information-Gain Fix Landed, But Another Path Still Mismatches

Primary evidence:

- `Mercyv3\loops\body_loop.py`
- `Mercyv3\loops\brain_loop.py`
- `Mercyv3\components\reward.py`

What is on disk now:

- the body loop emits `information_gain_bits`
- the brain loop still builds intrinsic reward state with `feedback.get('information_gain', 0.0)`
- the reward system expects `information_gain`

Why this matters:

- at least one documented November fix was only partial, or later drift reintroduced the mismatch in a different layer
- this means some intrinsic-reward bookkeeping can still silently undercount information gain in the surviving code snapshot

## 12. The Human-Engagement Pipeline Is Thinner Than The Docs Imply

Primary evidence:

- `Mercyv3\tests\test_human_engagement.py`
- `Mercyv3\components\human_feedback_manager.py`
- `Mercyv3\PHASES_2_3_4_COMPLETE.md`

What the docs imply:

- a substantial human-engagement experiment suite showing baseline-to-engaged lift

What the current code actually does:

- scheduled feedback boosts LAP persistence
- the test logs placeholder rewards
- the harness does not resemble a rich human-oracle preference-learning loop

Interpretation:

- this is still useful as a persistence-boost experiment
- it should not be read as if it were the same thing as the core preference-learning validation path

## 13. `v3.2.1` Is A Corrective Spec, Not A Finished Implementation

Primary evidence:

- `Mercyv3\documentation\MERCY_V3_2_ARCHITECTURE.md`

What the doc says about itself:

- `PRE-IMPLEMENTATION DESIGN`
- removes or replaces several earlier mechanisms
- documents philosophical contradictions and toy-environment limits

Why this matters:

- `v3.2.1` should not be cited as if it were the same maturity level as implemented `stable_mercy2.py`
- it is a redesign document and architectural correction layer

## 14. The Name `Mercy V4` Is Reused

There are at least two different things carrying `Mercy V4` language:

1. the January 2026 old-branch formal spec with Eyes, Heartbeat, belief semantics, and a unified router
2. the April 2026 current runtime where `Nexus` is renamed `Mercy` and the architecture is communication child plus GGA plus Kairos plus memory constitution plus Dream

Interpretation:

- do not assume `v4` means one stable architecture
- always specify which branch and which document

## 15. The Current April 2026 Mercy Still Has Plan-Code Drift

Primary evidence:

- `books/mercy_memory_rebuild/STATUS.md`
- `MERCY_ARCHITECTURE_SCHEMATIC.md`
- `MERCY_PROGRESS_SUMMARY_2026-04-19.md`

What is wrong now:

- live Mercy still uses the older `NexusMemoryCoordinator`
- the new memory spine exists
- the extractor workflow shifted away from the original gold-label evaluation plan

Historical meaning:

- Mercy is still repeating one of its old patterns:
  architecture has moved forward faster than the integration and validation bookkeeping

## 16. `MercyAndNarsv2` "Complete" Language Only Proves An Early Slice

Primary evidence:

- `Mercyv3\MercyAndNarsv2\MERCY_HYBRID_INTEGRATION.md`
- `Mercyv3\MercyAndNarsv2\INTEGRATION_COMPLETE.md`
- `Mercyv3\MercyAndNarsv2\test\TEST_SUMMARY.md`
- `Mercyv3\MercyAndNarsv2\test\run_all_tests.py`
- current reruns on `2026-04-20`

What happened:

- January 9 docs say the hybrid agent is complete and the core component suite is fully green
- the surviving `run_all_tests.py` only covers six early component files
- later memory, Claire, and residue layers are outside that early suite
- current reruns show the early suite is still meaningful, but not fully green:
  - heartbeat, bayesian, inference, router, and consolidation still pass
  - `test_eyes_corrected.py` currently crashes because `eyes.py` sets `FileSystemEventHandler = None` when watchdog is unavailable and still subclasses it

Historical meaning:

- the early hybrid core was real
- the phrase "complete" referred to an early branch slice, not the whole later workspace

## 17. `MEMORY_INTEGRATION.md` Outruns The Surviving Wiring

Primary evidence:

- `Mercyv3\MercyAndNarsv2\MEMORY_INTEGRATION.md`
- `Mercyv3\MercyAndNarsv2\long_term_memory.py`
- `Mercyv3\MercyAndNarsv2\claire_interface.py`
- `Mercyv3\MercyAndNarsv2\unified_claire_mercy.py`

What the docs imply:

- Mercy-gated long-term memory is wired into the unified Claire plus Mercy runner
- `CreativeBrief` carries memory context and memory warnings
- belief-store verification blocks bad memory candidates before persistence

What the surviving code actually does:

- `CreativeBrief` does not have `memory_context` or `memory_warnings`
- `unified_claire_mercy.py` does not wire `LongTermMemory` into the unified runner
- `MemoryExtractor.verify_candidates()` still uses `conflicts = False`

Interpretation:

- the memory module is real
- the end-to-end Mercy-gated memory story is broader in the docs than in the live code path

## 18. Residue Has A Real Narrow Core, But The Naming And Plan Surface Still Drift

Primary evidence:

- `Mercyv3\MercyAndNarsv2\Plans\Residue.txt`
- `Mercyv3\MercyAndNarsv2\Plans\Trace_Test_Plan.md`
- `Mercyv3\MercyAndNarsv2\residue_metrics.py`
- `Mercyv3\MercyAndNarsv2\trace_metrics.py`
- `Mercyv3\MercyAndNarsv2\Compiled_Residue_2026-03-31\README.md`

What happened:

- active code renames the Claire metric from trace to residue and keeps trace as compatibility alias
- `trace_metrics.py` is only a shim over `residue_metrics.py`
- the live implementation is narrower than `Residue.txt`:
  - no live half-life estimator in production code
  - no live feedback-loop gate adjustment
  - no base proposal weights
  - brittle tie handling through `utilities.index(u_max)`
- `Trace_Test_Plan.md` still references `test_trace_metrics.py` and `test_trace_integration.py`, but the surviving tree has `test_residue_metrics.py`, `test_residue_integration.py`, and `test_trace_standalone.py`
- a `test_trace_integration` pycache remains without the source file

Historical meaning:

- late residue work is not fake
- it has a real tested narrow core
- but the plan, names, and active implementation do not line up cleanly enough to treat the whole residue story as fully closed

## Trust Rule

When judging an old Mercy result, ask three questions:

1. Did the spec and code path actually match?
2. Did the logging path measure the real variables rather than placeholders or stale fields?
3. Was the result written before or after the bug-fix document that later explained it?

If any answer is "no" or "unclear," treat the result as provisional rather than canonical.
