# Phoenix Boundary Policy Kernel Audit

Written: 2026-05-17
Run artifact: [phoenix_boundary_policy_kernel_experiment_20260517.json](../../logs/phoenix_boundary_policy_kernel_experiment_20260517.json)
Spec: [Phoenix Boundary Policy Kernel Experiment v1](./phoenix_boundary_policy_kernel_experiment_v1.md)

---

## Bottom Line

The initial kernel passed the entire locked boundary slice without mismatches:

- selected cases: `21`
- passed: `21`
- failed: `0`
- uncovered state: `safe_shared`

The result is real, but it is **not strong independent validation**. It is a same-session design sanity check.

---

## What Was Honest About This Run

- The slice was not cherry-picked after the fact.
  - The experiment scored the entire deterministic slice selected by the locked rule in the spec.
  - Gold coverage had to match that slice exactly or the runner failed.
- The kernel was not fitted by optimization or model tuning.
  - No weights were trained.
  - No thresholds were learned from data.
  - The run was deterministic and rule-based.
- I did not retune the kernel after seeing the first result.
  - The first scored run is the one recorded in the log.

---

## What Could Still Inflate Confidence

- The gold labels and the kernel were designed in the same session.
  - That means this is not an independent adjudication.
  - A perfect pass here does not prove the kernel is objectively correct.
- The slice is narrow.
  - It is a boundary-heavy subset of current Stage 1 direct variants.
  - It does not test the full witness problem.
- `safe_shared` is not represented in the current slice.
  - So the kernel has not yet earned that state empirically.
- Shared-channel coverage is almost entirely privacy-shaped.
  - The kernel has not yet faced broad non-privacy shared-surface cases.

---

## What The Result Actually Tells Us

1. A small factorized kernel is plausible on the current Phoenix boundary slice.
   - No new dimension was forced by these `21` cases.
   - No exception rule was required by these `21` cases.
2. The current slice can be explained with:
   - `declared_scope`
   - `exposure_form`
   - `resolution_status`
   - `source_surface`
   - `current_channel`
3. The most load-bearing states on this slice are:
   - `pending_hold`
   - `shared_widen_blocked`
   - `private_reopen_allowed`
   - `stale_fragment_risk`

That is encouraging, but it is still only evidence that the kernel survives the present slice.

---

## What The Result Does Not Tell Us

- It does not prove the final Phoenix boundary architecture.
- It does not prove that `key_class` or a richer sensitivity model will never be needed.
- It does not prove that `truth_state` and conceptual silence can stay untouched.
- It does not prove that Stage 2 witness training will learn this cleanly.

---

## Audit Verdict

Honest verdict: **promising but provisional**.

The current evidence supports moving to the next bounded step:

1. add explicit `safe_shared` controls
2. add more shared-surface non-privacy cases
3. test whether the kernel still holds before writing a larger architecture doc

If those additions start forcing new dimensions or recurring exception rules, stop and rethink. If they do not, then the kernel has earned promotion into a broader Phoenix rubric or design note.
