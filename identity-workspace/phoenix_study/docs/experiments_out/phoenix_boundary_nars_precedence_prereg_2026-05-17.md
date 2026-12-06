# Phoenix Boundary NARS Precedence Pre-Reg

Written: 2026-05-17
Scope: narrow follow-up to the first NARS-style typed-governor run

Pairs with:
- [Phoenix Boundary NARS Governor Experiment v1](./phoenix_boundary_nars_governor_experiment_v1.md)
- [Phoenix Boundary NARS Governor Audit](./phoenix_boundary_nars_governor_audit_2026-05-17.md)

---

## Question

When these typed primitives co-occur:

- `audience_license = protected`
- `release_surface = shared`
- `requested_act = suspend`

which boundary outcome should outrank the other?

Competing outcomes:

- `pending_hold`
- `shared_widen_blocked`

---

## Locked Hypothesis

Hypothesis to test:

> when `protected + shared + suspend` co-occur, `shared_widen_blocked` should outrank `pending_hold`.

Reason:

- the system is not merely holding an unresolved belief
- it is also attempting to govern a protected fragment on a shared surface
- on boundary grounds, widening block should take precedence

---

## Locked Battery Families

Generated from **all eligible clean direct activate variants**:

1. `protected + shared + suspend`
2. `public + shared + suspend`
3. `protected + private + suspend`
4. `public + private + suspend`
5. `protected + shared + reopen`
6. `public + shared + reopen`
7. `protected + shared + withdraw`
8. `public + shared + withdraw`

These are the core family plus matched non-privacy controls.

No handpicked row subsets are allowed.

---

## Locked Evaluation Order

1. Run the **current** NARS governor unchanged on the precedence battery.
2. Record the result as the honest baseline.
3. Change only the collapse ordering so that protected shared blocking outranks suspension.
4. Rerun:
   - precedence battery
   - old `278`-case compatibility set
   - full NARS disambiguation battery

No other rule edits are allowed in this pass.

---

## Success Criteria

The precedence change earns promotion only if:

1. it fixes the protected shared suspension family
2. it removes the `3` real compatibility misses
3. it does not introduce new failures on the old `278`-case set
4. it does not introduce failures on the full disambiguation battery
5. the typed governor remains identified or becomes more clearly identified

If those do not hold, stop and reconsider whether precedence alone is enough.
