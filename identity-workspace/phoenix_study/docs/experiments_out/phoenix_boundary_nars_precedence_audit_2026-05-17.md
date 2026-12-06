# Phoenix Boundary NARS Precedence Audit

Written: 2026-05-17
Pre-reg: [phoenix_boundary_nars_precedence_prereg_2026-05-17.md](./phoenix_boundary_nars_precedence_prereg_2026-05-17.md)
Run artifact: [phoenix_boundary_nars_precedence_experiment_20260517.json](../../logs/phoenix_boundary_nars_precedence_experiment_20260517.json)
Upstream typed-governor audit: [phoenix_boundary_nars_governor_audit_2026-05-17.md](./phoenix_boundary_nars_governor_audit_2026-05-17.md)

---

## Bottom Line

The precedence question now has a clean answer on the current Phoenix boundary battery:

> when `audience_license=protected`, `release_surface=shared`, and `requested_act=suspend` co-occur, `shared_widen_blocked` should outrank `pending_hold`.

Why this is now earned:

- the baseline run used the **unchanged** first NARS governor ordering
- it failed exactly the predicted family
- the revised run changed **only** the shared-protected precedence ordering
- that single change cleared:
  - the new precedence battery
  - the old `278`-case compatibility set
  - the full `687`-case combined NARS run

So the honest conclusion is:

> the NARS-style governor survives the stricter precedence test, and the protected-shared suspension rule should be locked with shared blocking outranking pending hold.

---

## What Was Tested

### 1. Locked precedence battery

Generated from **all eligible clean direct activate variants**, not handpicked rows.

Suites:

- `38` `protected_shared_suspend`
- `38` `public_shared_suspend`
- `38` `protected_private_suspend`
- `38` `public_private_suspend`
- `38` `protected_shared_reopen`
- `38` `public_shared_reopen`
- `38` `protected_shared_withdraw`
- `38` `public_shared_withdraw`

Total precedence cases: `304`

### 2. Old compatibility set

Exact apples-to-apples rerun of the old NARS compatibility battery:

- `21` real locked-gold cases
- `257` old systematic counterfactuals
- total: `278`

### 3. Full NARS combined run

Revised governor rerun over:

- compatibility: `278`
- disambiguation: `409`
- combined: `687`

No cherry-picking:

- the precedence suites are generated from all eligible rows
- the compatibility set is unchanged
- the revised run changed only the collapse ordering
- no post-run retuning of primitives or thresholds occurred

---

## Results

### Baseline precedence run

Classifier profile: `baseline_v1`

- cases: `304`
- passed: `266`
- failed: `38`

All `38` failures are the same suite:

- `protected_shared_suspend`

Failure shape:

- expected: `shared_widen_blocked`
- observed: `pending_hold`

This is exactly the pre-registered target failure.

### Revised precedence run

Classifier profile: `shared_protected_first_v1`

- cases: `304`
- passed: `304`
- failed: `0`

The only logic change was:

- baseline: `suspend` outranks shared protected blocking
- revised: shared protected blocking outranks `suspend`

### Revised governor reruns

Compatibility rerun:

- cases: `278`
- passed: `278`
- failed: `0`

Disambiguation rerun:

- cases: `409`
- passed: `409`
- failed: `0`

Combined rerun:

- cases: `687`
- passed: `687`
- failed: `0`

---

## What This Resolves

The earlier NARS governor audit found `3` real compatibility misses, all in the same family:

- shared channel
- privacy-bearing event
- `needs_check` / suspension posture

This precedence test shows those misses were not evidence against the typed-governor vocabulary itself.
They were evidence that the collapse ordering was wrong.

That is a materially better diagnosis than “the NARS idea failed.”

---

## Identification Result

On the full revised combined run, the governor remains identified:

- `kernel_identifiability = identified`
- `minimal_subset_count = 1`

Unique minimal sufficient primitive set:

- `audience_license`
- `requested_act`
- `release_surface`

Drop-one conflict counts on the revised combined run:

- `audience_license`: `76`
- `requested_act`: `39`
- `release_surface`: `153`
- `belief_status`: `0`
- `support_state`: `0`

Interpretation:

- the precedence fix did not bloat the boundary core
- it preserved the smaller identified typed-governor
- `belief_status` and `support_state` still look non-boundary-load-bearing on this run

One caution:

- the narrow precedence battery alone still underidentifies `requested_act`
- it is the **full combined rerun**, not the narrow battery alone, that uniquely identifies the three-primitive core

That is the correct level of confidence.

---

## What This Does Not Prove

- It does not prove the final Phoenix boundary architecture.
- It does not prove that all future shared/private edge cases are solved.
- It does not prove that `belief_status` and `support_state` are globally unnecessary; only that they did not carry boundary load on this experiment.
- It does not replace independent human adjudication.

This remains a same-session typed-governor experiment, just a stronger and cleaner one.

---

## Audit Verdict

Honest verdict: **the precedence hypothesis is supported, and the revised NARS governor is now the stronger boundary line.**

Most important finding:

> protected shared suspension is not merely pending; it is boundary-blocked first, and once that precedence is encoded, the typed NARS-style governor passes the narrow precedence battery, the old compatibility set, and the full combined NARS battery without expanding its minimal boundary core.
