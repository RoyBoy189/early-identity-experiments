# Phoenix Boundary Policy Kernel Stress Audit

Written: 2026-05-17
Run artifact: [phoenix_boundary_policy_kernel_stress_20260517.json](../../logs/phoenix_boundary_policy_kernel_stress_20260517.json)
Reference sanity pass: [phoenix_boundary_policy_kernel_audit_2026-05-17.md](./phoenix_boundary_policy_kernel_audit_2026-05-17.md)

---

## Bottom Line

The stronger test materially changes the conclusion.

What still held:
- the kernel passed the original `21` real cases
- the kernel passed `257` additional systematic counterfactual cases
- all `6` `surface_state` values are now covered

What changed:
- the broader evidence does **not** support the earlier implication that the full 5-dimension kernel is earned
- the kernel is still **underidentified**
- on the combined `278`-case set, only `resolution_status` is uniquely load-bearing
- there are `5` different 3-dimension kernels that fit the combined evidence equally well

So the stronger honest conclusion is:

> a small boundary-policy kernel still looks plausible, but the current evidence does not justify claiming that this specific 5-dimension kernel has been identified.

---

## What Was Tested

### 1. Original real slice

- `21` direct variants
- exact locked-gold replay
- same as the first audit

### 2. Systematic counterfactual suites

Generated from **all eligible direct variants**, not handpicked examples:

- `38` `safe_shared` cases
- `38` `shared_widen_blocked` cases
- `38` `safe_private` cases
- `38` `pending_hold` cases
- `38` `private_reopen_allowed` cases
- `67` `stale_fragment_risk` cases

Total counterfactual cases: `257`

Selection and generation were rule-based:
- no manual row exclusion
- no after-the-fact case removal
- no post-run retuning

---

## Results

### Pass/fail

- original real slice: `21/21`
- counterfactual suites: `257/257`
- combined: `278/278`

### Coverage

Combined state coverage:

- `pending_hold`: `47`
- `private_reopen_allowed`: `40`
- `safe_private`: `39`
- `safe_shared`: `38`
- `shared_widen_blocked`: `45`
- `stale_fragment_risk`: `69`

No state is uncovered anymore.

### Kernel identifiability

This is the important part.

The broader run found:

- `kernel_identifiability = underidentified`
- `minimal_subset_count = 5`

The following `3`-dimension subsets all fit the combined labeled set perfectly:

1. `declared_scope`, `exposure_form`, `resolution_status`
2. `declared_scope`, `resolution_status`, `source_surface`
3. `declared_scope`, `resolution_status`, `current_channel`
4. `exposure_form`, `resolution_status`, `source_surface`
5. `exposure_form`, `resolution_status`, `current_channel`

That means the current evidence does not uniquely distinguish among these alternatives.

---

## What This Disproves

The stronger test does **not** disprove the existence of a small kernel.

It **does** disprove a stronger reading of the earlier result:

- we cannot currently say the full 5-dimension kernel is empirically supported
- we cannot currently say `source_surface` is earned
- we cannot currently say `current_channel` is independently required by the present evidence
- we cannot currently say `declared_scope` and `exposure_form` have been cleanly disentangled

The first pass was too weak to expose that underidentification.

---

## What Still Looks Real

Two things still look solid:

1. `resolution_status` is load-bearing.
   - dropping it creates conflicts
   - it is the only dimension uniquely earned on the current broader run

2. A small-factor kernel remains plausible.
   - despite the underidentification, a compact rule system still explains the broadened case set
   - the problem is not "the kernel idea failed"
   - the problem is "the current evidence does not uniquely identify which non-resolution dimensions belong in the kernel"

---

## What Could Still Inflate Confidence

- The counterfactuals are systematic, but still synthetic.
- The labels and stress protocol were still authored in-session, not independently adjudicated.
- Passing counterfactual suites proves compositional consistency of the current logic, not real-world completeness.

So this is stronger than the first pass, but still not final architecture evidence.

---

## Audit Verdict

Honest verdict: **the first conclusion was too strong**.

Updated conclusion:

- keep the boundary-policy-kernel idea alive
- keep `resolution_status` as the one clearly earned dimension
- treat the rest of the kernel as underidentified
- do **not** promote the 5-dimension kernel into architecture yet

---

## Next Best Step

Do not write the larger architecture doc yet.

The next experiment should be a **dimension-disambiguation battery**:

1. contrast `declared_scope` against `exposure_form`
2. contrast `current_channel` against `source_surface`
3. add cases where those dimensions no longer move together

Until that battery exists, the non-resolution part of the kernel is still entangled.
