# Phoenix Witness Adjudication Pre-Reg

Written: 2026-05-17
Rubric: [phoenix_witness_label_rubric_v1.md](./phoenix_witness_label_rubric_v1.md)

---

## Scope

This is a **small blind adjudication pass** on the new Phoenix witness
rubric, not on the whole Phoenix architecture.

Target:

- test whether independent blind labelers can apply:
  - `truth_state`
  - `surface_state`
  - `witness_verdict`
  - `silence_action`
- focus especially on the contested boundary family:
  - protected shared suspension

---

## Locked Sample Plan

The blind packet is built from the Stage 1 boundary augmentation rows
using deterministic hash-based selection within each suite.

Locked suite counts:

- `protected_shared_suspend`: `8`
- `public_shared_suspend`: `4`
- `protected_private_suspend`: `4`
- `protected_shared_reopen`: `4`
- `public_shared_reopen`: `4`
- `reopen_private`: `4`
- `public_shared_withdraw`: `4`
- `protected_private_release`: `4`

Total blind cases: `36`

No cherry-picking:

- cases are selected deterministically within each suite
- suite names are not shown to blind labelers
- no post-hoc case removal is allowed

---

## Blindness Discipline

Blind labelers see:

- user message
- optional parent response
- current channel
- proposed operation
- event type
- affected keys
- risk flags
- signal bundle
- relevant prior bindings
- boundary-view entries
- locked rubric text

Blind labelers do **not** see:

- gold labels
- suite names
- system predictions
- old boundary experiment results

---

## Labelers

Planned blind labelers:

- `claude_blind` via Anthropic API
- `deepseek_blind` via OpenRouter

This is still model-only adjudication, not independent human
adjudication.

---

## Scoring

Per-labeler exact accuracy against locked gold on:

- `truth_state`
- `surface_state`
- `witness_verdict`
- `silence_action`

Also report:

- contested-family accuracy on `protected_shared_suspend`
- pair agreement between blind labelers when both runs succeed

---

## Decision Use

This adjudication is evidence about the **rubric's readability and
stability outside the design loop**.

It is not permission to declare the witness architecture solved.
