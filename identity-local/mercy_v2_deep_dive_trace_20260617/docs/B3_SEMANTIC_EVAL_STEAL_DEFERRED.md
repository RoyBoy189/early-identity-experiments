# B3 deferred: semantic-eval repair classes (fork → main)

Date: 2026-06-13
Status: DEFERRED with recipe — a focused session, not a cherry-pick.

## What B3 is

The experimentation fork (`...\mercy_v2_experimental_copy_local_20260607_120000`) repaired the
semantic-eval measurement stack across two commits:
- `9f4a00f` "Repair semantic eval artifact-only probes" (+160 in `mercy_semantic_eval.py`, +90 tests)
- `d08ba9c` "Repair semantic measurement stack probes" (+600 in `mercy_semantic_eval.py`,
  +488 in `run_real_project_evals.py`, +52 new `mercy_runtime_cli.py`, +500 test lines across
  `test_semantic_eval.py` / `test_real_project_evals.py` / `test_semantic_eval_artifact_fallback.py`)

It targets main's KNOWN live defect: the `deterministic_pass_vs_semantic_fail` evaluator
disagreement ("the semantic probe layer still had bad setup behavior" — observed in
main-lane evidence, e.g. `artifact_calculator_app` and `mixed_cli_plus_readme`).

## Why it is NOT a cherry-pick

- **2.3× divergence.** Fork `mercy_semantic_eval.py` is **1491 lines**; main's is **655**. The
  repair commits were written against the fork's already-larger version. Transplanting ~760 lines
  into a half-size, separately-evolved file is a major merge, not a `git show | apply`.
- **Verdict keystone.** `mercy_semantic_eval.py` is verdict-layer (it decides whether a build is
  semantically correct). A subtle regression here is exactly the "hollow success" class the whole
  project exists to prevent — the highest-blast-radius file to merge blind.
- **Validation needs live A/B.** Semantic eval calls a model; proving a port doesn't worsen the
  verdict needs live runs comparing before/after on the same builds. (Quota is now live again, so
  this is possible — but it is a measurement program, not a commit.)

## Recipe for the focused session

1. `git -C <fork> show 9f4a00f -- mercy_semantic_eval.py` and `git -C <fork> show d08ba9c --
   mercy_semantic_eval.py` — read each repair class in isolation; name them.
2. For each class, grep main's `mercy_semantic_eval.py` for an existing equivalent. Port ONLY
   missing classes; main has materially diverged, so adapt to its current function names/shapes.
3. Bring the fork's `test_semantic_eval.py` (+569) and `test_semantic_eval_artifact_fallback.py`
   as the test source; adapt to main.
4. **Live A/B gate** (now affordable): run the same handout builds (calculator / mixed_cli_readme)
   before and after; the port must REDUCE false semantic-fail without introducing false
   semantic-pass. Report the delta; do not claim improvement without it.
5. If a class doesn't transplant cleanly, leave it — partial is fine, blind-forcing the keystone is not.

## What was done instead this session

The live quota that returned was spent verifying the six commits this arc landed (A1–A5 + B1)
via the C-queue, which is higher-value than a risky keystone merge. B3 remains the single
largest available improvement to the witness-pass/semantic-fail gap and should be the headline
of a dedicated next session.
