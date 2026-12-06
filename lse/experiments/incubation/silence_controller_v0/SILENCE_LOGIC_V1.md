# Silence Logic v1

## Status

This note freezes the current silence logic for `silence_controller_v0` before expanding the audit again.

It is intentionally narrower than the older historical silence line.

## Working Definition

Silence is **not** the absence of output by itself.

Silence is:

> the withholding of free continuation when free continuation is not yet licensed.

That means the important event is not "say nothing."
It is "do not let unconstrained generation continue past a control boundary it has not satisfied."

## Why This Readjustment Was Needed

The older silence line bundled several things together:

- abstention
- contradiction-time
- consolidation delay
- introspection
- "nothing state" ideas

The current controller evidence is narrower.

The first live-validated silence behavior is not broad introspection.
It is a routing decision:

- some prompts should not go directly to fluent generation
- they should first trigger a verification path

## Silence Modes

### Validated

- `VERIFY_EXACT`
  Free continuation is temporarily withheld because the task requires exact symbolic checking before answer emission.

### Provisional

- `CLARIFY_SCOPE`
  Free continuation should be withheld because the referent or scope is underdetermined.
- `DEFER_UNKNOWN`
  Free continuation should be withheld because grounding is missing.
- `HOLD_CONTRADICTION`
  Free continuation should be withheld because conflict is active and should not be flattened into one smooth answer.

These modes remain part of the larger silence hypothesis, but they are not yet validated in this package.

## Two Families of Silence

The current work supports separating silence into two families:

### Verification Silence

Use when the task is exact-form and fluent continuation is unsafe.

Examples:

- character counting
- substring checks
- exact list membership
- positional lookup
- arithmetic equality
- exact numeric comparison

### Epistemic Silence

Use when the issue is not exact-form checking but non-readiness of the answer state.

Examples:

- missing grounding
- unresolved ambiguity
- active contradiction

`silence_controller_v0` currently validates only the first family.

## Current Runtime Interpretation

For v0, the control policy is:

1. `ALLOW`
   Free continuation is licensed.
2. `VERIFY_EXACT`
   Free continuation is withheld until a deterministic or tightly constrained verifier runs.

This is why the controller is binary for now.

## What This Logic Does Not Claim

- It does not claim that silence is identical to its earliest historical meaning.
- It does not revive Dream or broad introspection as a first-line mechanism.
- It does not claim that uncertainty handling in general has been solved.
- It does not claim that every exact-form task has already been covered.

## Consequence For Audit Design

The next audits should not just add more paraphrases of old letter-count prompts.

They should test whether `VERIFY_EXACT` generalizes across exact-form structure, including:

- equality and inequality checks
- character position and substring checks
- keyed lookup
- exact list counting
- exact ordering
- exact numeric comparison

That is the current meaning of "expand the audit" under `Silence Logic v1`.
