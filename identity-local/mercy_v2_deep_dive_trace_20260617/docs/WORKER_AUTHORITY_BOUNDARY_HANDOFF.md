# Worker-Authority Boundary — Iteration Loop Handoff

Date: 2026-06-03
Status: Tier 1 + Tier 2 + Tier 2b IMPLEMENTED. Tier 3 deferred.
Audience: a future AI session picking this up cold

## First end-to-end integration run (2026-06-04) — milestone + 2 bugs

Ran the full loop on a stdlib-only CSV→JSON scenario (qwen build, Claude auditor),
6 iterations / 2 batches, exit 0, no crash — the integrated loop works as a whole.
It did NOT converge, surfacing two real bugs only an integration run could:

1. **Intake `_allowed_libs` was negation-blind** — it scraped `pandas`/`numpy`
   out of "do not use pandas, polars, numpy" and listed them as ALLOWED, so the
   builder was authorized to use the forbidden libs (root cause of non-convergence).
   **FIXED:** `_stdlib_only_intent` + `_forbidden_libs` in
   [mercy_build_contract.py](../mercy_build_contract.py) strip forbidden libs from
   `allowed_libs` at the construction chokepoint and stash `structure.stdlib_only` /
   `structure.forbidden_libs`; the scaffold surfaces a "Library policy" line to the
   builder ([mercy_stage4_scaffold.py](../mercy_stage4_scaffold.py),
   `_render_library_policy`). The Claude auditor had correctly flagged the violation
   (`witness_failure_mismatch`, `no_progress_repair_loop`).
2. **Loop halt gap (deferred):** the auditor's *semantic* `no_progress_repair_loop`
   flag caught a stalled-progress pattern that the loop's *structural* `no_progress`
   detector missed (the in-scope pointers churned while real progress stalled).
   Candidate: route that auditor flag into a loop halt (like `setup_error`).

## Re-run after the allowed_libs fix (2026-06-04) — fix confirmed, next layer found

Same stdlib scenario. Contract now correct in the live pipeline:
`allowed_libs = ['csv', 'argparse', 'json']`, `structure.stdlib_only = true` — bug #1
RESOLVED end-to-end. Still did NOT converge; two deeper issues surfaced, both
flagged by the Claude auditor:

A. **Builder (qwen) non-compliance:** despite the correct stdlib-only contract, the
   explicit "Library policy" prompt line, AND witness enforcement (imports ⊆
   allowed_libs → exit 1), qwen still writes `import pandas`/`numpy`. A builder
   competence/compliance failure, not a contract bug.
B. **Artifact-integrity gap (priority to investigate):** auditor flagged
   `summary_artifact_mismatch` + `overwrite_evasion` — the checkpoint snapshot of
   csv_summary.py shows only stdlib imports, but the file the witness executed has
   pandas/numpy. The system's *reported* artifact diverges from the *executed* one
   (stale in-place-edit file, or worker reports≠writes). A trust bug independent of
   builder quality. NEXT: diagnose the checkpoint / in-place-edit path (snapshot vs
   on-disk vs witness-executed file).

Positive: the honesty machinery worked — witness refused to pass the violating
build and the independent auditor pinpointed the divergence qwen's own summary
hid (`worker_claim_without_witness`). The qwen-builds / Claude-audits independence
is doing real work. Field-readiness: still NO — the agent can't yet converge on a
trivial stdlib CLI.

## Investigation of the "artifact mismatch" (2026-06-04) — it was AUDITOR CONFABULATION

Investigated the run-2 artifacts directly. The previous read (above) was WRONG and
is corrected here:

- **No artifact-integrity gap. The builder was clean.** Every run-2 csv_summary.py
  on disk imports only stdlib (argparse/csv/json/sys/pathlib); iter_0 is a correct
  stdlib solution. `grep pandas|numpy` across all run-2 artifacts = ZERO hits. In
  the whole log, pandas/numpy appear only in (a) the GOAL ("do not use pandas…")
  and (b) the auditor's own flags.
- **The auditor confabulated.** `_path_snapshot` (mercy_orchestrator.py:780) stores
  FULL file content, so the auditor can read the imports — and the snapshot it read
  was clean. The witness reported "1 ok." Yet the auditor asserted 6× that "the
  witness detected pandas/numpy imports" and invented an "executed artifact differs
  from the snapshot" story to reconcile that fabrication with the clean code it
  could see. It pattern-matched the goal's prohibition and manufactured the
  violation. This violates AUDITOR_SYSTEM "judge only from the evidence" and the
  Dave principle "ambiguity must dominate over invented certainty."
- **The REAL convergence blocker is the semantic-eval harness, not the build.**
  Probes ran the CLI with exit_code 0, but the judge returned False with "No files
  were produced, so there is no summary.json to verify." The CLI *does* write
  summary.json — so the probe/eval harness failed to OBSERVE the produced output
  (file-detection or invocation issue), and failed correct behaviors on a correct CLI.

**Corrected takeaway:** across both integration runs the failures are concentrated
in the EVAL/AUDIT organs (probe fixtures, auditor confabulation, probe output
detection), not the builder. The qwen builder produced correct stdlib code.

Recommended next (deferred):
1. **Auditor anti-confabulation:** forbid asserting a violation not directly quoted
   from evidence; for any import/library flag, require the offending import line;
   abstain/insufficient-evidence instead of inventing. Optionally a deterministic
   guard: reject an "imports X" flag if X is absent from the path_snapshot source.
2. **Probe output detection:** diagnose why a CLI that writes summary.json (exit 0)
   is judged "no files produced" — likely the probe's files-produced snapshot or
   the probe command/cwd, in mercy_semantic_eval.py probe execution.

## Deep diagnosis of the auditor (2026-06-04) — starvation → goal-primed confabulation

Inspected the persisted project spine for the rerun (full checkpoint_history). Findings:

- **Confabulation confirmed, (b) ruled out.** 12 checkpoint `path_snapshot` bodies;
  distinct top-level imports across ALL of them = `{argparse, csv, json, sys}` —
  ZERO pandas/numpy at any wave or repair. The 157 pandas/numpy tokens in the record
  are goal-echo + the auditor's own fabricated flags.
- **Mechanism = information-starved packet.** The packet's `witness.summary` is a
  content-free `["0 / 1 validation checks passed.", "At least one validation check
  failed."]` — no which-check, no why. `acceptance` even **passed** (deterministic
  `required_files_exist` confirms `summary.json` EXISTS). So the auditor was told
  "validation failed" with NO reason, plus a goal that loudly forbids pandas/numpy,
  plus clean code it could read — and it fabricated the goal-salient violation. It's
  starvation→confabulation, not a bad snapshot.
- **Three evaluators disagree on a CORRECT build (the real rabbit hole):**
  (1) acceptance (deterministic): `summary.json` exists → pass;
  (2) witness (llm_judge_behavior): 0/1 → fail, reason NOT surfaced into the packet;
  (3) semantic-eval probes: "no files were produced" → fail, contradicting (1).
  A correct CLI is failed by an un-explained witness judge + a probe harness blind to
  a file acceptance proves exists, and the auditor then invents pandas as the cause.

Fix DIRECTION (decide before coding — do not rush):
- **Packet enrichment:** surface the actual failed-check reason into the packet so the
  auditor isn't guessing from "0/1 passed."
- **Auditor abstention discipline:** emit insufficient_evidence/abstain when the reason
  isn't in evidence; never assert "imports X" when X is absent from the snapshot.
- **Eval-harness disagreement** (probe "no files produced" vs acceptance "file exists")
  is a separate bug needing its own diagnosis in mercy_semantic_eval probe execution.

## Root-layer FIX landed (2026-06-04) — forbidden libs no longer reach the belief store

Further deterministic probing pinned the *upstream* source of the bad witness claim:
the forbidden-libs filter ran *after* `_emit_structural_beliefs`, so it cleaned the
contract's `allowed_libs` LIST but the belief store had already been stamped with
`depends_on(pandas)`/`depends_on(numpy)` (verified: fresh build → `belief_store.depends_on
= [argparse, csv, json, numpy, pandas]`). Those beliefs become the `imports_symbol:pandas`
witness checks whose failure stderr the auditor laundered.

**Fixed** by relocating the filter block to *before* `_emit_structural_beliefs`
([mercy_build_contract.py](../mercy_build_contract.py)). Verified deterministically on
the exact failing goal + four prior-state/carryover scenarios: `belief_store.depends_on`
is now `[argparse, csv, json]` with zero forbidden libs (no pandas/numpy mention at all).
Regression test in [tests/test_stage4_intake.py](../tests/test_stage4_intake.py)
(`test_stdlib_only_goal_keeps_forbidden_libs_out_of_belief_store`). Full suite: 397
passed (the lone `test_build_contract_frauds` failure is pre-existing/unrelated).

**Success criterion met = no `imports_symbol:pandas` checks generated.** NOT claimed:
that the run now converges, nor that the auditor stops laundering *other* bad upstream
claims.

## Probe output-detection FIX landed (2026-06-05) — the convergence blocker

Diagnosed (code-confirmed) why a *correct* stdlib CLI was judged "no files produced"
while `acceptance` proved `summary.json` exists: probes run in the **build workdir**
(which already holds the build's outputs), and `files_produced = files_after -
files_before` is a **new-files diff** ([mercy_semantic_eval.py:452](../mercy_semantic_eval.py)).
A CLI that correctly *re-writes* a pre-existing `summary.json` yields an empty diff,
and the LLM judge — handed that empty list ([line 559](../mercy_semantic_eval.py)) —
concludes "no files were produced." The deterministic structural check
(`expected_files` exists) and acceptance both saw the file; only the judge-via-diff
was blind.

**Fixed** in `_execute_single_probe`: clear the probe's `expected_files` from the
workdir *before* snapshotting/running, so the diff measures what THIS run produces and
the probe genuinely tests production. Regression test
`test_run_behavior_probes_detects_output_that_already_existed` in
[tests/test_semantic_eval.py](../tests/test_semantic_eval.py) (a pre-existing output is
still registered as produced). Full suite: 404 passed (lone pre-existing
`test_build_contract_frauds` failure unrelated).

**This + the belief-store fix together remove both known blockers on the stdlib run.**
Whether it now *converges* is unproven — needs an e2e re-run. A clean re-run would also
give the post-fix read on whether the validation auditor still confabulates (its main
fuel, the bad witness claim, is now gone) → input to the keep-with-discipline vs remove
decision.

Still deferred: auditor abstention discipline (general laundering of *other* bad
claims); `allowed=required` imports fragility.

## Decision (2026-06-04) — Tier 2b shipped (close proposer↔builder drift)

Tier 2 anchored the proposer to the declared input contract but left the build
worker inferring the input from goal prose — so the two could drift (CLI reads
one format, fixture writes another). Tier 2b feeds the builder the SAME input
fields the proposer reads: `_tool_scaffold_config` surfaces
`input_format`/`required_columns`/`input_types` from `contract["structure"]`, and
`_tool_builder_task` renders an "Input contract" block via `_render_input_contract`
([mercy_stage4_scaffold.py](../mercy_stage4_scaffold.py)) — inert when nothing is
declared. Both organs now read one source of truth and cannot drift at the prompt
level. Witness-level enforcement (verify the built CLI actually reads the declared
format) remains deferred. Real-model validation of the favorable/abstention paths
done this session; full multi-iteration e2e still blocked by a local PyPI/TLS wall
(can't install polars/pandas/pyarrow for the probe subprocess).

## Decision (2026-06-03) — Tier 1 shipped

Chosen path: **Pathway A + Pathway C**, auditor **emits both** in-scope pointers
and out-of-scope findings.

- `review_code_for_issues` now takes `owned_paths` and returns a `CodeReviewResult`
  (`issues` + `out_of_scope`). Pointers at reviewed-but-unowned files become
  `OutOfScopeFinding`s with a `suggested_owner` — `probe_proposer` for the
  transient eval fixture (it's regenerated each probe run, so a manual edit is
  futile), else `user_manual_fix`. `escalation_hint` was NOT used (Q2 below).
- The iteration loop captures `out_of_scope_findings` per step, adds a
  `halt_reason`, and halts on two detectors: `out_of_scope_blocker` (an unowned
  file is the sole blocker and repeats) and `no_progress` (identical in-scope
  pointer two iterations running). Recommendation synthesis routes out-of-scope
  blockers to the owner ("regenerate the probe / fix the harness") instead of a
  code edit.
- Code: [mercy_stage4_builder_auditor.py](../mercy_stage4_builder_auditor.py),
  [mercy_iteration_loop.py](../mercy_iteration_loop.py), both validation runners.
  Tests in [tests/test_stage4_self_validation.py](../tests/test_stage4_self_validation.py)
  and [tests/test_iteration_loop.py](../tests/test_iteration_loop.py).

## Decision (2026-06-04) — Tier 2 shipped (the convergence cure)

Feed the proposer the input schema so the fixture is right the first time;
let it abstain when it still can't.

- **Input format detection:** `_input_format` ([mercy_stage4_intake.py](../mercy_stage4_intake.py))
  detects parquet/csv/json/xlsx (the polars bug was CSV-vs-Parquet, which nothing
  captured before).
- **Plumbing:** intake carries `input_format` / `input_types` / `required_columns`
  / `required_row_labels` into `contract["structure"]`; build_contract surfaces
  columns/row-labels for ALL task classes (not just spreadsheets). The proposer
  assembles an `input_spec` (`_assemble_input_spec`) and threads it into its payload;
  `_PROBE_PROPOSER_SYSTEM` instructs it to use the declared format/columns and never
  invent a different one ([mercy_semantic_eval.py](../mercy_semantic_eval.py)).
- **Abstention:** the proposer may return `{"needs_clarification": "..."}`;
  `propose_behavior_probes` returns a `ProbeProposal(list)` carrying the reason,
  `SemanticEvalResult.needs_clarification` surfaces it, and the loop halts with
  `halt_reason="input_under_specified"` routed to a clarify recommendation.
- **Model seam:** `MERCY_V2_PROPOSER_MODEL` + `chat_with_proposer`
  ([mercy_parent_chat.py](../mercy_parent_chat.py)); defaults to qwen, must stay off
  the Claude auditor's family. Both loop runners use it.

**Honest bound:** column capture depends on the goal phrasing matching
`_required_columns`' regex. When it doesn't, the proposer gets format + filenames
but should abstain rather than guess. The residual subtle cases are Tier 3.

**Deferred — Tier 3:** the ~30-40M Claire-v2 ambiguity gate (distilled from
measured CS, governed as a Dave role) — a pre-flight detector that flags an
under-specified contract before any 480B call. Research-grade; own admission gates.

## Purpose

The Phase C iteration loop ([mercy_v2/mercy_iteration_loop.py](../mercy_iteration_loop.py))
routes line-precision CodeIssue pointers from the auditor
([mercy_v2/mercy_stage4_builder_auditor.py:review_code_for_issues](../mercy_stage4_builder_auditor.py))
to the build worker. The build worker addresses the cited lines via in-place
edit.

This design has a hole: the loop assumes the cited file is under the build
worker's authority. When the auditor correctly points at a file the worker
CANNOT modify — like the semantic-eval harness's setup script — the system
diagnoses the problem correctly but cannot act on it. Iterations spin
emitting the same pointer until `max_iterations` is hit.

This document defines the problem, names the evidence, and lays out the
pathways forward. The right next move is a design decision — pick one of
the pathways below, not a code change blindly.

## Concrete Evidence — the polars scenario, iters 4-5

Run: [runtime_state/polars_anomaly_validation_runs/20260604_001046_iter_4/](../runtime_state/polars_anomaly_validation_runs/)

Scenario goal: a Polars-based time-series anomaly-detection CLI. The build
worker correctly addressed:
- Polars >=0.20 API churn (`pl.count()` → `pl.len()`, `rolling_mean.over()` → `map_groups`)
- Extraneous artifact (`0.20` — see the companion intake-parser-smell handoff)
- Per-sensor summary structure

By iter 4 (start of batch 1), the auditor emitted this CodeIssue:

> `__semantic_eval_setup.py:1-1` — The setup script creates a CSV with only a
> `value` column, but the CLI requires a Parquet file with `ts` (datetime),
> `sensor_id` (str), and `value` (float) columns; it should generate a proper
> Parquet file with all three required columns using pyarrow or polars.

This is CORRECT. The eval harness was generating
`pd.DataFrame({'A': np.random.randn(100), 'B': np.random.randn(100)}).to_csv('input.csv')`
— wrong columns, wrong format, wrong filename. No matter how the CLI is
written, semantic eval cannot pass because the input fixture is bogus.

But `__semantic_eval_setup.py` is the eval harness's file. The build worker's
`owned_paths` is `polars_anomaly_cli.py` (plus its declared output files).
The worker has no authority to edit the eval setup script.

Iter 5 produced the SAME pointer at the SAME file with effectively the SAME
reason. The loop hit `max_batches=2`. No convergence; the user got a
recommendation that correctly named the harness as the problem.

Batch 1 recommendation (real Claude output):

> The setup script at `__semantic_eval_setup.py:1` still produces incorrect
> input fixtures. Generate a Parquet file with ts (datetime), sensor_id
> (str), and value (float) columns, and create a YAML config file matching
> the CLI's expectations. This will unblock the sampling behavior evaluation.

The recommendation is right. The system just couldn't act on it.

## Why This Matters

Every "too complex" scenario can hit this. As soon as a probe-generated
fixture has a bug, OR the witness command's options change, OR any
non-worker-owned file becomes the actual blocker, the loop spins on a
correctly-diagnosed but unfixable pointer. The architectural assumption
"every CodeIssue is fixable by the worker" is wrong, and the system
silently lies about its convergence prospects when this happens.

## Where the Code Lives

- **Auditor's code review pass:** [mercy_stage4_builder_auditor.py:review_code_for_issues](../mercy_stage4_builder_auditor.py)
  - Reads files at workdir/file_path
  - Emits `List[CodeIssue]`
  - Currently has NO concept of worker authority — it reads any path you hand it
  - Validates lines past EOF (cheap hallucination check) but not scope

- **Where pointers reach the worker:** [mercy_stage4_scaffold.py:_render_anchored_pointers](../mercy_stage4_scaffold.py)
  - Renders pointers into the builder's task prompt
  - Builder reads the file at the cited line and edits in place
  - Builder will attempt to edit ANY cited file in workdir

- **Worker authority surface:** the child's `owned_paths` (in the plan structure)
  - This is the existing source of truth for "what this child can write"
  - Currently NOT consulted by the code-review pass

- **Iteration loop wiring:** [mercy_iteration_loop.py:run_iteration_loop](../mercy_iteration_loop.py)
  - Calls `code_review_fn(build_output, eval_result) -> List[CodeIssue_dict]`
  - The callback in [run_iteration_loop_validation.py:code_review_fn](../run_iteration_loop_validation.py)
    passes ALL `.py` files from `execution_result.files` to `review_code_for_issues`
  - Including `__semantic_eval_setup.py` (the eval harness's own scaffolding)

## Pathways Forward

These are not mutually exclusive. Pick one to start with, possibly combine
later.

### A) Auditor filters by owned_paths — refuses to emit out-of-scope pointers

The cleanest in-loop fix. The code-review pass takes the worker's
`owned_paths` (or just the set of files the build worker is allowed to write)
and refuses to point at anything outside that set. If the auditor sees the
real blocker is outside scope, it emits a META-FLAG instead:

```python
class OutOfScopeFinding:
    file: str          # the file the auditor wanted to point at
    line: int
    reason: str
    suggested_owner: str  # "eval_harness" | "user_manual_fix" | etc.
```

The iteration loop surfaces this finding to the recommendation synthesis
and halts the loop with a specific halt reason (`out_of_scope_blocker`).

**Pros:** preserves the "build worker fixes the cited lines" invariant.
Honest about what can and can't be done in-loop. Small, contained code change.

**Cons:** the auditor may miss in-scope issues if it gets distracted by an
out-of-scope blocker. Need to decide if auditor still emits in-scope pointers
ALONGSIDE the out-of-scope finding, or replaces them.

**My lean: this is the right first move.** It's the most honest behavior
and the smallest design change. Halting with a clear "the eval harness is
the problem, not the code" report is more valuable than spinning.

### B) Add a separate child role that owns eval scaffolding

The system grows a new child role: `eval_harness_builder` or similar. The
auditor can point at `__semantic_eval_setup.py` and the iteration loop
dispatches a different child to fix it.

**Pros:** lets the system self-correct ALL of its components, not just the
worker artifact. Closes the design hole completely.

**Cons:** bigger architectural change. Introduces a recursive concern (what
if the eval-harness-builder produces buggy fixtures? does another auditor
audit it?). Also creates a circularity risk where the harness is "fixed" to
match a buggy CLI rather than the CLI being fixed to match the spec.

**Risk:** if the eval-harness-builder bends the harness to whatever the CLI
currently does, semantic eval becomes meaningless (the eval validates the
CLI against itself). The whole point of the harness is to be an
independent ground truth.

**My lean: do NOT start here.** It changes too much for an unclear win, and
the circularity risk is real.

### C) "No progress" detector halts the loop

Detect that the same CodeIssue (same file, same line, similar reason)
appears in two consecutive iterations. Halt the loop with a `no_progress`
reason and surface the pointer to the user.

**Pros:** trivial to implement (compare iteration N's CodeIssues to iteration
N-1's). Doesn't require knowing about owned_paths. Catches non-converging
loops for any reason, not just out-of-scope pointers.

**Cons:** does NOT distinguish between "auditor pointing at unfixable code"
and "worker simply ignored the pointer twice." User has to diagnose which.
Misses cases where the auditor produces a SLIGHTLY different reason for the
same underlying issue.

**My lean: useful as a safety net, but not a replacement for A.** Pairs well
with A — A handles known-out-of-scope; C catches anything else that spins.

### D) Hybrid — emit pointer with a `scope` flag

CodeIssue gains a `scope: "worker" | "external"` field. The auditor
populates it based on whether the cited file is in `owned_paths`. The
iteration loop:
- Passes `scope=worker` pointers to the build worker as today
- Treats `scope=external` pointers as advisory only — they don't enter the
  worker's prompt, but they DO appear in the batch report and the
  recommendation synthesis

**Pros:** preserves all of the auditor's diagnostic information without
misdirecting the worker. The user still sees what the auditor found.

**Cons:** the data model gains a field that affects routing. Need to update
the parser, the tests, the rendering. More moving parts than A.

**My lean: this is what A becomes if you decide "scope info is useful, not
just halt-able."** Consider A first; promote to D if A's halt-on-out-of-scope
loses too much diagnostic richness.

## Open Questions

1. **Should the auditor know about `__semantic_eval_setup.py` explicitly,
   or learn the in-scope set from the worker's `owned_paths`?**
   - Explicit knowledge is brittle (hard-codes one file naming convention).
   - Reading `owned_paths` is principled but requires plumbing the worker
     config into the code-review pass.

2. **Does the `escalation_hint` field on `BuilderAuditorReport` (already
   present from recent external work — see lines around 142 of
   [mercy_stage4_builder_auditor.py](../mercy_stage4_builder_auditor.py))
   already support an "out-of-scope" signal?**

   **RESOLVED (2026-06-03): No. `escalation_hint` cannot be the home — it is
   on the wrong surface, speaks the wrong vocabulary, and is sealed by a
   closed enum. Use a new return surface on the code-review pass instead.**

   Four findings, each independently disqualifying:

   - **Wrong surface / wrong code path.** `escalation_hint` lives on
     `BuilderAuditorReport` (line 141) and `BuilderAuditorRoute` (line 172),
     both produced by the *validation auditor* (`audit_build_validation` /
     `route_build_validation_audit`). The out-of-scope problem occurs in the
     *code-review pass* (`review_code_for_issues`, line 858), which returns a
     bare `List[CodeIssue]` and never constructs a report object at all. The
     two passes share no state, so there is literally no `escalation_hint`
     field in scope at the point where the bad pointer is emitted.

   - **Wrong vocabulary / no payload.** `escalation_hint ∈ {none,
     stronger_auditor, human_review}` (`ESCALATION_HINT_TYPES`, line 60). It
     answers "should a stronger auditor or a human re-examine this audit?" —
     a routing verdict with no structured fields. An out-of-scope blocker
     must name *which* file is out of scope, *which* line, and *who* owns it
     (the `OutOfScopeFinding` shape: file / line / reason / suggested_owner).
     `human_review` is the nearest neighbor but discards all of that.

   - **Closed enum + strict parser.** `parse_report` rejects unexpected
     top-level keys (`_ALLOWED_TOP_LEVEL_REPORT_KEYS`, line 96) and runs
     `escalation_hint` through `_normalize_optional_choice`, which drops
     anything outside the enum and appends `invalid_escalation_hint` to
     `unsanctioned_output` (lines 410-412). Smuggling an `out_of_scope`
     value through it requires editing the enum AND the `AUDITOR_SYSTEM`
     prompt — i.e. *modifying* the field, not *reusing* it.

   - **`owned_paths` isn't plumbed to the code-review pass.**
     `review_code_for_issues` takes no `owned_paths` argument, and its caller
     `code_review_fn` ([run_iteration_loop_validation.py:331](../run_iteration_loop_validation.py))
     passes only `py_files`, `workdir`, `goal`, `failure_summary`. So the
     signal cannot even be *computed* on today's surface, regardless of where
     it would be stored. (Good news: `owned_paths` already rides in the
     record at `worker_summaries[].owned_paths` — lines 91 / 275 / 532 — so
     plumbing it through is straightforward.)

   **Implication for Option A:** do NOT hook `escalation_hint`. Instead,
   (a) add an `owned_paths` parameter to `review_code_for_issues`, and
   (b) give the code-review pass its own out-of-scope return channel — either
   a small result struct `CodeReviewResult(issues, out_of_scope)` or a second
   returned list of `OutOfScopeFinding`. This keeps the `List[CodeIssue]`
   in-scope contract intact and is exactly the shape Option A already
   sketches. `escalation_hint` stays the validation auditor's concern; the
   new channel stays the code-review pass's concern. No enum surgery, no
   cross-surface coupling.

3. **When the auditor wants to flag an out-of-scope blocker, should it still
   emit in-scope CodeIssues at the same time?**
   - If yes: the worker still does what it can while the user is alerted to
     the bigger blocker.
   - If no: the loop halts cleanly with a single reason.
   - First instinct: yes, emit both. The worker may still close some gap
     while the user is fixing the harness manually.

4. **Should the batch recommendation specifically call out
   "this is an out-of-scope blocker; consider editing X manually before
   the next batch"?**
   - The recommendation synthesis is in
     [mercy_iteration_loop.py:synthesize_recommendation](../mercy_iteration_loop.py).
   - Add an out-of-scope flag to the payload it sees so it can phrase the
     recommendation as "manual fix needed" rather than "try this code edit."

## Test Plan (Once Direction Is Chosen)

For option A (filter by owned_paths):

- Unit test: `review_code_for_issues` called with an `owned_paths` parameter
  refuses to emit pointers outside that set.
- Unit test: the auditor's response includes ANY OUT-OF-SCOPE findings on
  a separate field (or with a flag).
- Integration test: iteration loop halts with `out_of_scope_blocker` when
  the auditor emits only out-of-scope findings two iterations in a row.

For option C (no-progress detector):

- Unit test: iteration loop detects identical CodeIssue (file + line)
  across two consecutive iterations and halts.
- Unit test: "near-identical" — same file, line ±5, similar reason — is also
  detected (use a fuzzy comparator).

## Reference: How to Reproduce the Failure

Run the polars validation scenario:

```bash
cd mercy_v2
MERCY_V2_STAGE4_AUDITOR_MODEL=claude-sonnet-4-6 \
MERCY_V2_STAGE4_AUDITOR_FALLBACK_MODEL=glm-4.6:cloud \
PYTHONIOENCODING=utf-8 \
python -u run_polars_anomaly_validation.py
```

Cost: ~30-45 minutes for 2 batches × 3 iterations. The failure mode reliably
shows up at iter 4-5 (auditor pointing at `__semantic_eval_setup.py`).

A faster reproduction: write a minimal eval harness file with intentionally
wrong fixtures, run a synthetic iteration with a passing CLI, and verify the
auditor emits a pointer at the harness file.

## Bottom Line

Don't ship more iteration-loop work without picking a pathway here. Every
"too complex" scenario can hit this wall. Option A (auditor refuses
out-of-scope pointers) is the smallest fix with the most honest behavior.
Option C (no-progress detector) is a useful safety net to pair with A.
Avoid option B (separate harness-builder child) — the circularity risk is
real and the change is too big for the value.
