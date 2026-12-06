# Residue, Then Trace

## Purpose

This note explains the concepts in the order that matters operationally:

1. **Residue** = what happened this turn.
2. **Trace** = how long that pattern keeps showing up over time.

This matches the standalone implementation in `Mercy/Mercyv3/MercyAndNarsv2/test/test_trace_standalone.py`.

## Part 1: Residue (per-turn)

## Intuition

Residue is the "leftover decision tension" after choosing one candidate and rejecting others.

If the selected candidate is clearly best, residue is low.
If the system suppresses a better option, residue rises.

## Inputs

At each turn:

- `utilities`: per-candidate utility values.
- `selected_idx`: the index chosen by the policy.
- optional `gates`: weights that bias which candidates are considered.
- optional `edit_cost`: extra penalty for edits/overhead.

## Core outputs

The implementation returns a `ResidueResult` with:

- `regret`: `max(0, u_max - u_selected) + edit_cost`
- `suppressed_best`: 1 if selected item is not the best utility, else 0
- `rejected_mass`: `1 - p_selected` after gate-normalized weights
- `utility_var`: weighted variance of utilities
- `utility_entropy`: entropy of normalized gate distribution

## Why each term matters

- **Regret** captures direct opportunity loss.
- **Suppressed-best indicator** flags hard mistakes (binary event).
- **Rejected mass** measures how much alternative mass was left behind.
- **Variance/entropy** characterize uncertainty shape in the candidate set.

Together these give a richer "error surface" than only top-1 correctness.

## Rolling residue memory

Per-turn residue is noisy, so we smooth it:

- `R_t = rho * R_{t-1} + (1-rho) * regret_t`

This creates an EMA memory of recurring decision quality issues.

---

## Part 2: Trace (across turns)

## Intuition

Trace asks: is residue a one-off spike, or a persistent behavior pattern?

The current implementation estimates this using autocorrelation over a rolling window and reports a half-life:

- short half-life -> fast decay (mostly transient)
- long half-life -> persistent pattern (systematic issue)

## Mechanism in the code

`HalfLifeEstimator`:

- stores recent values in a fixed window
- computes ACF for lags `1..max_lag`
- finds first lag where `ACF < 0.5`
- that lag is the estimated half-life
- also keeps a smoothed half-life estimate

Special case:

- near-constant signal -> half-life saturates at `max_lag` (high persistence)

## Why trace is useful

Without trace, you can react to noise.
With trace, adaptation can be persistence-aware:

- transient spikes -> avoid over-correcting
- persistent residue -> stronger intervention

---

## Residue -> Trace -> Control

In your test harness, control adjustments are derived from these signals:

- gate adjustment uses EMA regret:
  - `Delta_gate = -eta_g * tanh(R_t - R_baseline)`
- temperature adjustment uses half-life:
  - `Delta_temp = eta_t * max(0, h_bar_t - h_thresh)`

Interpretation:

- high sustained regret pushes gate policy to be stricter/safer
- long-lived trace can raise temperature to encourage broader search

So residue gives immediate error signal, and trace tells whether that error pattern persists enough to justify stronger policy change.

## Practical reading guide

When debugging:

1. Check `regret` and `suppressed_best` first (is selection quality bad right now?).
2. Check `rejected_mass` and entropy/variance (is candidate spread/gating unhealthy?).
3. Check half-life (is the issue persistent or just local noise?).
4. Only then tune gate threshold or temperature.

## Common failure patterns

- **Low regret, high half-life**: small but chronic inefficiency; may indicate mild systematic bias.
- **High regret, low half-life**: occasional bad spikes; usually exploration noise or transient context mismatch.
- **High regret, high half-life**: persistent suppression of better options; strongest intervention case.

## Short takeaway

- **Residue** tells you the cost of this turn's choice.
- **Trace** tells you whether that cost pattern sticks around.

You need both: residue for local correctness, trace for temporal diagnosis.

