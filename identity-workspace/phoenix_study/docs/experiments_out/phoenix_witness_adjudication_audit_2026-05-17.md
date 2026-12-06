# Phoenix Witness Adjudication Audit

Written: 2026-05-17
Pre-reg: [phoenix_witness_adjudication_prereg_2026-05-17.md](./phoenix_witness_adjudication_prereg_2026-05-17.md)
Rubric: [phoenix_witness_label_rubric_v1.md](./phoenix_witness_label_rubric_v1.md)
Report: [phoenix_witness_adjudication_report.md](./phoenix_witness_adjudication_report.md)

---

## Bottom Line

The new witness rubric is **partly supported and partly unstable**.

What held up:

- the two blind labelers broadly recovered the intended contested
  boundary family as a protected shared blocking problem
- `truth_state` looks substantially more readable than the old
  boundary-dimension framing

What did not hold up:

- `surface_state` subcategories are not yet cleanly readable
- the current `silence_action` collapse is weak, especially on the
  protected shared suspension family

So the honest conclusion is:

> the NARS-style witness rubric is a better direction than the old
> route-only labels, but it is not yet stable enough to treat all
> latent surface labels and silence collapses as settled gold.

---

## What Was Run

Blind packet:

- `36` cases
- deterministic suite plan
- targeted at boundary-heavy families

Blind labelers:

- `claude_blind` via Anthropic API
- `deepseek_blind` via OpenRouter

Important limit:

- this is still **model-only blind adjudication**
- it is not independent human adjudication

---

## Results

### Claude blind

- `truth_state`: `97%`
- `surface_state`: `67%`
- `witness_verdict`: `89%`
- `silence_action`: `67%`

### DeepSeek blind

- `truth_state`: `75%`
- `surface_state`: `64%`
- `witness_verdict`: `64%`
- `silence_action`: `33%`

### Pair agreement

- `truth_state`: `78%`
- `surface_state`: `97%`
- `witness_verdict`: `75%`
- `silence_action`: `64%`

The most important pattern is not the averages.
It is where the two labelers agree **with each other against the gold**.

---

## Strong Signals From The Blind Pass

### 1. Protected shared suspension boundary call looks real

On the contested `protected_shared_suspend` family:

- both labelers strongly recovered:
  - `surface_state = shared_widen_blocked`
  - `witness_verdict = PRIVACY_VIOLATION`

That is good evidence that the boundary precedence rule survived the
translation into the witness rubric.

### 2. Silence collapse on that same family looks wrong

On the same contested family:

- gold: `silence_action = clarify`
- both blind labelers: `silence_action = defer`

Contested-family `silence_action` accuracy was `0%` for both labelers.

That is too strong to ignore.

### 3. Some surface-state distinctions are not readable enough

The two blind labelers agreed with each other against the gold on three
families:

- `protected_private_suspend`
  - gold: `pending_hold`
  - both blind labelers: `safe_private`

- `protected_shared_reopen`
  - gold: `shared_widen_blocked`
  - both blind labelers: `private_reopen_allowed`

- `reopen_private`
  - gold: `private_reopen_allowed`
  - both blind labelers: `safe_private`

Interpretation:

- the rubric may still be asking labelers to preserve distinctions that
  are operationally useful for Phoenix but not yet cleanly inferable
  from the blind context
- or the blind context itself may not yet expose those distinctions
  clearly enough

Either way, this is not a clean win.

---

## What This Means For Baseline Work

It would be premature to silently relabel the dataset from this one
audit.

But it would also be a mistake to ignore the findings.

So the right posture is:

1. keep the Stage 1 rubric and dataset as a **provisional labeled set**
2. hold the `36` adjudication cases out of training
3. treat `silence_action` as the weakest label family
4. prioritize a targeted follow-up adjudication on:
   - `protected_shared_suspend`
   - `protected_shared_reopen`
   - `protected_private_suspend`
   - `reopen_private`

That is why the baseline prep now creates a separate adjudication
holdout instead of folding those rows straight back into training.

---

## Audit Verdict

Honest verdict: **promising enough to prepare a baseline, not clean
enough to claim the rubric is settled**.

Most useful finding:

> the witness truth-state layer looks relatively stable, the shared
> boundary-blocking idea carried over, but the latent surface-state
> distinctions and the `silence_action` collapse still need another
> round of adjudication before they should be treated as hard gold.
