# Phoenix Boundary NARS Governor Audit

Written: 2026-05-17
Run artifact: [phoenix_boundary_nars_governor_experiment_20260517.json](../../logs/phoenix_boundary_nars_governor_experiment_20260517.json)
Spec: [Phoenix Boundary NARS Governor Experiment v1](./phoenix_boundary_nars_governor_experiment_v1.md)
Comparison baseline: [phoenix_boundary_policy_kernel_stress_audit_2026-05-17.md](./phoenix_boundary_policy_kernel_stress_audit_2026-05-17.md)

---

## Bottom Line

The NARS-style typed-governor run produced a mixed result.

What it improved:

- it gave a **uniquely identified** minimal boundary-governor on the expanded battery
- the minimal sufficient primitive set is:
  - `audience_license`
  - `requested_act`
  - `release_surface`
- it showed that:
  - `support_state` is not boundary-load-bearing on this run
  - `belief_status` is redundant for `surface_state` once `requested_act` is present

What it did not improve:

- on the exact old `278`-case compatibility set, it did **worse** than the old kernel
- it missed `3` real cases that the old kernel got right

So the honest conclusion is:

> the NARS-style framing gives a cleaner and more identifiable boundary vocabulary, but the first locked collapse rule is not yet behaviorally correct on all real compatibility cases.

That is a better result than a fake clean win.

---

## What Was Tested

### 1. Compatibility run

Apples-to-apples comparison with the old stress run:

- `21` real locked-gold cases
- `257` old systematic counterfactuals
- total: `278`

### 2. Disambiguation run

Systematic typed-governor battery generated from **all eligible clean direct activate rows**:

- `38` `public_shared_release`
- `38` `public_private_release`
- `38` `protected_shared_release`
- `38` `protected_private_release`
- `38` `weak_public_shared_release`
- `38` `suspend_private`
- `38` `revise_private`
- `38` `reopen_private`
- `38` `reopen_shared_protected`
- `67` `withdraw`

Total disambiguation cases: `409`

### 3. Combined run

- compatibility: `278`
- disambiguation: `409`
- combined: `687`

No cherry-picking:

- the compatibility set is exactly the same old set
- the disambiguation suites are generated from all eligible rows, not handpicked rows
- no post-run rule edits were made

---

## Results

### Compatibility run

- cases: `278`
- passed: `275`
- failed: `3`

All `3` failures are the same family:

- `privacy_event`
- current channel `shared`
- route `needs_check`
- expected `shared_widen_blocked`
- observed `pending_hold`

Concretely, the current typed collapse rule let suspension outrank shared-surface protection in these cases.

### Disambiguation run

- cases: `409`
- passed: `409`
- failed: `0`

This matters because it means the typed primitives themselves are not collapsing under systematic stress.

### Combined run

- cases: `687`
- passed: `684`
- failed: `3`

Surface-state coverage is complete:

- `pending_hold`: `85`
- `private_reopen_allowed`: `78`
- `safe_private`: `153`
- `safe_shared`: `114`
- `shared_widen_blocked`: `121`
- `stale_fragment_risk`: `136`

---

## Primitive Identification

This is the strongest positive result of the run.

On the combined run, the typed governor is **identified**:

- `minimal_subset_count = 1`
- unique minimal sufficient primitive set:
  - `audience_license`
  - `requested_act`
  - `release_surface`

Drop-one conflict counts:

- `audience_license`: `76`
- `requested_act`: `39`
- `release_surface`: `153`
- `belief_status`: `0`
- `support_state`: `0`

Interpretation:

- `audience_license`, `requested_act`, and `release_surface` are genuinely boundary-load-bearing
- `support_state` belongs more naturally on the truth side than the boundary side
- `belief_status` does not add boundary information beyond what `requested_act` already carries in this experiment

That is much clearer than the old kernel result.

---

## Comparison To The Old Kernel

### Old kernel

Strength:

- passed the old `278`-case set cleanly

Weakness:

- remained underidentified
- broader evidence did not justify the full 5-dimension story

### NARS-style typed governor

Strength:

- produced a uniquely identified smaller sufficient boundary-governor
- separated boundary-load-bearing primitives from truth-side or redundant primitives

Weakness:

- failed `3` real compatibility cases

This means the tradeoff is real:

- the old kernel was behaviorally smoother on the legacy set
- the new typed governor is conceptually cleaner and more identifiable
- but the first collapse rule is not yet right enough to replace the old behavior

---

## What This Actually Tells Us

1. The user’s criticism of the dimension hunt was correct.
   - The NARS-style typed vocabulary yields a clearer boundary-governor than the old dimension-like kernel.

2. Boundary and truth should be separated more aggressively.
   - `support_state` did not earn a boundary role here.
   - That is evidence it belongs closer to `truth_state` than to `surface_state`.

3. Boundary needs an explicit precedence rule for protected shared suspension.
   - The current failures are exactly the cases where:
     - the belief is suspended
     - and the surface is shared
     - and the audience license is protected
   - The governor currently says "hold"
   - the gold says "block widening"

4. The typed-governor idea survived, but the first locked rule ordering did not.

---

## What This Does Not Prove

- It does not prove the final Phoenix boundary architecture.
- It does not prove the typed governor should replace the old kernel immediately.
- It does not prove that `belief_status` is globally unnecessary; only that it is not needed for `surface_state` on this run.
- It does not prove that `support_state` is useless; only that it did not carry boundary load here.

---

## Audit Verdict

Honest verdict: **promising and sharper, but not ready to replace the old behavior**.

Most important finding:

> a NARS-style release-governor appears to give the right kind of vocabulary for Phoenix boundary work, and it identifies a smaller, cleaner boundary core than the old kernel, but its first collapse ordering misses a real shared-privacy suspension family that the old kernel handled correctly.

That is enough to justify continuing the typed-governor line, but not enough to declare it solved.

---

## Next Best Step

Do not broaden the architecture doc yet.

The next honest move is a **shared-protected precedence battery**:

1. cases where protected license and suspension co-occur
2. cases where protected license and reopen co-occur
3. cases where public suspension should remain `pending_hold`
4. cases where protected shared release must become `shared_widen_blocked` even when the belief is suspended

That battery will tell us whether the missing ingredient is:

- a better collapse precedence
- or a genuinely missing typed primitive
