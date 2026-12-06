# Spec — The Honest Witness (output-schema conformance)

Date: 2026-06-07
Status: spec only. No code in this doc. Executable next session without re-deriving.

## Context (grounded in the trace, not assertion)

The live chat→build produced a `csv_summary.py` whose output uses field
`row_count` while the goal explicitly required `count`. Mercy reported
**"status: success, validation passed,"** yet the independent deterministic
harness found **0/5**. We traced *why the system's own checks missed it*:

1. **The auditor (Dave) never sees the artifact.** `build_validation_record`
   ([mercy_stage4_builder_auditor.py:868](../mercy_stage4_builder_auditor.py#L868))
   builds the audit packet from: the `goal` string, `approved_validation`, worker
   `summaries` + file **names**, `witness {status,checks,summary}`, `acceptance`,
   `checkpoint_history`. The **content** of the produced `summary.json` (the part
   that says `row_count`) is **not in the packet**. Dave audits the *witness's
   verdict*, not the artifact. So a hollow witness blinds Dave — no parameter
   count fixes missing evidence.
2. **The witness is hollow.** It "passed" without running the artifact and
   checking its output against the contract. "Validation passed" therefore means
   nothing, and everything downstream inherits the lie.
3. **The intent isn't captured structurally.** Intake
   ([mercy_stage4_intake.py](../mercy_stage4_intake.py)) extracts `output_format`
   (→ "json") and free-text `behaves_as → required_features`, but **no structured
   output field schema**. The live run's captured contract decisions had
   `work:output_format = json` and **no** `count`/`average_score`. So the thing a
   real witness would check against does not exist in checkable form.

**Root cause:** the verdict the chain trusts (the witness) doesn't run the
artifact against a captured output schema. Fix that and the chain heals; leave it
and a bigger Dave just lies more smoothly.

## Principle

Make the witness **real**: run the produced artifact and deterministically verify
its output has the contract's declared fields/types. The verdict stays
deterministic (fearless); the LLMs stay capability-only. This is the **general**
version of `csv_summary_acceptance.py` — one check for any structured-IO goal,
not N hand-authored harnesses.

## The three steps

### Step 1 — Intake captures the output schema (the prerequisite)
- **Where:** [mercy_stage4_intake.py](../mercy_stage4_intake.py). Spec assembly
  currently produces `required_features` (from `behaves_as`), `artifact_formats`
  (from `output_format`), and `structure.input_format`/`structure.required_columns`
  (Tier 2).
- **Add:** `structure.output_schema` — a list of `{name, type?}` for the declared
  output fields. From "write summary.json with fields count and average_score" →
  `[{name: "count", type: "int"}, {name: "average_score", type: "float"}]`.
- **Pattern to mirror:** the Tier 2 `_required_columns` extractor — cue-required
  regex (`"fields X and Y"`, `"with fields ..."`, `"json with ... count ..."`),
  the `_COLUMN_*` regexes and stopword guard. Build the analogous `_output_fields`.
- **Honesty guard:** capture field **names** reliably (the `count`/`row_count`
  case only needs names). Types are **best-effort** (`count→int`, `average→float`);
  when unsure, omit the type rather than guess — never invent a constraint that
  would unfairly fail a correct build.
- **Carrier:** thread `output_schema` into the contract
  ([mercy_build_contract.py](../mercy_build_contract.py) `ExecutionObligations.structure`)
  the same way `required_columns` is threaded, so it reaches the witness and the
  builder.

### Step 2 — Deterministic structural-conformance witness
- **Where:** the witness/validation path
  ([mercy_stage4_witness.py](../mercy_stage4_witness.py) /
  [mercy_stage4_validation.py](../mercy_stage4_validation.py)). Add a
  `output_schema_conformance` check.
- **What it does (mirror `csv_summary_acceptance._run_one`):**
  1. Synthesize a **minimal valid input** from `structure.input_format` +
     `required_columns` (e.g. csv header `name,score` + one row). This is what
     makes it general — the input contract tells us how to drive the artifact.
  2. Run the artifact in a tempdir on that input.
  3. Read the declared output file (`structure` output file, e.g. `summary.json`).
  4. **Deterministically check** every `output_schema` field is present (and, if a
     type was captured, type-matches). Missing field → **FAIL** with the exact
     field name.
- **Result wiring:** this check's pass/fail flows into `validation`/`witness` so
  `build_validation_record` carries a witness that reflects **real** conformance.
- **Honest fallback:** if there is no structured input schema to synthesize a
  runnable input, the check **abstains** (records "could not verify output schema")
  — it must **never** emit a false pass. Abstain ≠ pass.

### Step 3 — The chain heals (mostly consequence, little new code)
- With a real witness, `build_validation_record`'s `witness`/`acceptance` now mean
  "the output actually has the required fields." Dave's packet becomes trustworthy;
  the `count`-vs-`row_count` class is caught **at the witness**, before Dave reasons.
- **Optional:** surface the conformance result in the chat report (generalizes the
  one-scenario `_deterministic_acceptance_verdict` we wired into
  `_dispatch_build_from_chat`, and lets us retire that hardcoded hack).

## Scope (honest)
- **Covers** the **structured-IO class**: any goal with a declarable input schema
  (to synthesize a runnable input) *and* output schema (to check). Data tools, file
  converters, summarizers, APIs with field contracts.
- **Does not cover** open-goal / unstructured outputs ("make a fun game"). Those
  still have no clean verdict; the witness honestly **abstains** there.
- Moves honesty coverage from "one hardcoded scenario (~0%)" to "any structured-IO
  goal," with **one** deterministic check. Not the open-goal solution; a large,
  real slice of it.

## Integrity invariants (carried from the audit)
1. The conformance verdict is **deterministic** (pure Python run+check). No LLM judge.
2. **Abstain, never false-pass**, when the artifact can't be driven.
3. Captured schema must be **fair**: reliable field names, best-effort types,
   omit-when-unsure. Don't fail correct builds on invented constraints.
4. LLMs remain capability (extraction is a heuristic *proposer*; the witness is the
   verdict). If intake mis-extracts a field, that's a capability miss to measure,
   not a verdict to trust.

## Verification plan
- **Unit (free, deterministic):**
  - Intake: goal → `output_schema` extracts `count`, `average_score` (and a few
    phrasings/negatives, mirroring the Tier 2 column tests).
  - Conformance witness: reuse the two artifacts we already have — the `row_count`
    build (`runtime_state/chat_builds/20260607_064004/csv_summary.py`) → **FAIL**
    (missing `count`); the converged build
    (`runtime_state/iteration_loop_validation_runs/20260607_055302_iter_1/csv_summary.py`)
    → **PASS**.
- **End-to-end (one ollama run):** re-run the live chat→build (csv_summary). The
  **witness** should now catch `row_count`≠`count` → the build honestly reports a
  failed witness instead of "success." (Stretch: the loop then iterates to fix it.)

## Out of scope / deferred
- Value-correctness (does the average equal the right number) — names/types first.
- Open-goal / unstructured outputs.
- Retiring the hardcoded `_deterministic_acceptance_verdict` registry (do after the
  general witness proves out).
- Wiring the converging loop into the live path (separate slice; the loop already
  reaches 5/5 in `run_csv_acceptance_loop.py`).

## First action next session
Step 1: build `_output_fields` in `mercy_stage4_intake.py` mirroring `_required_columns`,
thread `output_schema` through `ExecutionObligations.structure`, unit-test the
extraction. Everything else hangs off that.
