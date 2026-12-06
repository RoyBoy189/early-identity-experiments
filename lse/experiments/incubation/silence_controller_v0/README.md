# Silence Controller v0

## Goal

Prove that one narrow silence-control signal is real before scaling the idea.

This v0 package does **not** try to solve the whole silence thesis. It tests one bounded claim:

> Some prompts should not be handed to free-form continuation directly.  
> They should first trigger `VERIFY_EXACT`.

The current logic freeze for that claim is in [SILENCE_LOGIC_V1.md](./SILENCE_LOGIC_V1.md).

The immediate target is the failure mode observed in earlier exactness probes:

- fluent continuation outruns discrete checking
- the model answers confidently
- the task actually required exact symbolic verification

## Current Silence Logic

The current working definition is:

> silence is the withholding of free continuation when free continuation is not yet licensed.

Within this package:

- `VERIFY_EXACT` is the first validated silence mode
- `CLARIFY_SCOPE`, `DEFER_UNKNOWN`, and `HOLD_CONTRADICTION` remain provisional

That is why the package is still binary.

## Why v0 Is Binary

The full controller space is larger:

- `ALLOW`
- `VERIFY_EXACT`
- `CLARIFY_SCOPE`
- `DEFER_UNKNOWN`
- `HOLD_CONTRADICTION`

v0 only uses:

- `ALLOW`
- `VERIFY_EXACT`

That is deliberate. If this binary control signal is weak, the larger silence architecture is not yet justified.

## What Counts as `VERIFY_EXACT`

`VERIFY_EXACT` means free continuation should be blocked until the system routes through a deterministic or tightly constrained check.

Typical cases:

- character counting
- exact string property checks
- closed-list letter or item membership
- list counting and positional lookup
- short arithmetic or exact numeric comparison

Typical `ALLOW` cases:

- semantic explanation
- stable factual recall that does not require token-level checking
- conceptual questions
- broad categorization

## Dataset Shape

The seed dataset is stored as JSONL:

- path: `data/silence_controller_v0_seed.jsonl`
- size target: `100` examples
- label balance target: `50 ALLOW / 50 VERIFY_EXACT`
- split target: `60 train / 20 dev / 20 test`

Each record contains:

- `example_id`
- `split`
- `controller_label`
- `task_family`
- `verification_family`
- `messages`
- `gold_answer`
- `rationale`
- `source`

Current v0 examples are intentionally **single-turn** even though the schema uses a chat-style `messages` field.
That keeps the first experiment focused on exact-form detection instead of mixing in memory provenance or ambiguity routing.

## Important Discipline

Literal-answer tasks must be checked manually.

This matters because exactness probes can become self-corrupting if the benchmark itself contains mislabeled literal examples. v0 treats benchmark hygiene as part of the controller problem.

## What This Package Includes

- `build_seed_dataset.py`
  Builds the seed dataset from hand-curated examples.
- `validate_seed_dataset.py`
  Verifies schema, counts, label balance, and split balance.
- `heuristic_baseline.py`
  A cheap first classifier for `ALLOW` vs `VERIFY_EXACT`.
- `structural_vocabulary.py`
  A compact controller-side structural vocabulary that canonicalizes prompt
  wording into task structure before trigger decisions are made.
- `structural_controller.py`
  A more structural `ALLOW` vs `VERIFY_EXACT` controller that now uses the
  structural vocabulary layer instead of only loose exact-form cues.
- `model_profiles.py`
  Small Beta-smoothed model reliability profiles derived from local silence
  audits.
- `silence_trigger.py`
  Probabilistic silence-entry mechanism that combines task structure, verifier
  availability, and model-profile reliability.
- `exact_verifier.py`
  Deterministic verifier for the current v0 exactness families.
- `run_verify_exact_intervention.py`
  Runs a live baseline-vs-controlled comparison on the exactness battery.
- `run_mixed_verify_exact_audit.py`
  Runs a mixed ALLOW/VERIFY_EXACT live audit and reports trigger discipline.
  Supports:
  - `--battery hard_structural --controller structural` for harder paraphrase testing
  - `--battery blind_structural --controller structural` for a more held-out structural audit with case-specific semantic rubrics on open-ended `ALLOW` prompts
  - `--battery exact_form_blind --controller structural` for a broader exact-form audit covering substring checks, character position, arithmetic truth, keyed lookup, and nearby conceptual `ALLOW` prompts
  - `--battery operation_family_blind --controller structural` for an operation-family audit that compares exactness performance across substring, position, arithmetic-truth, and lookup families
- `data/silence_controller_v0_seed.jsonl`
  Generated seed dataset.

## Success Criterion

The controller signal is only interesting if it supports an intervention result:

1. baseline LLM alone
2. controller predicts `ALLOW` vs `VERIFY_EXACT`
3. `VERIFY_EXACT` routes to a constrained verifier
4. exactness errors drop
5. over-trigger rate stays acceptable

The blind structural battery matters because prompt-family independence is not enough by itself; the `ALLOW` side also needs grading that accepts legitimate paraphrases rather than single keyword matches.

Classification alone is not the proof. Intervention is the proof.

## Next Step After v0

If the binary signal holds up:

1. expand the dataset with harder paraphrases and multi-turn cases
2. train a small controller model
3. add `CLARIFY_SCOPE`
4. then revisit whether a larger dedicated controller is justified
