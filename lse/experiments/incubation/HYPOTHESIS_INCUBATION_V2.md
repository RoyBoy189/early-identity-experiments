# Hypothesis: Lightweight Governance Can Preserve Utility Under Stress

## Goal

Define a testable theory for your current incubation setup where `A2` (behavioral + governance/coherence, no judge) often matches or beats `C` (full stack) on utility/cost balance.

This document formalizes:

- The working hypotheses
- Mathematical structure of the wrapper
- Pseudocode for the training and evaluation pipeline
- Decision gates for promotion/rollback

---

## 1) Core Hypotheses

### H1: Signal Reliability Gating Improves Stability

If learning-rate scaling is conditioned on signal coherence, then Q-updates avoid overfitting to noisy/adversarial turns, reducing stress-time degradation.

Formally, with gate `g_t in [g_min, 1]`, update magnitude shrinks when trust is low:

- low coherence -> small `g_t`
- high coherence -> `g_t ~ 1`

Expected effect: better robustness and lower catastrophic drift during `high_novelty_incoherence`.

### H2: Pressure + Uncertainty Routing Gives Most Gains Without Judge

A pressure/uncertainty policy (`cp_user`, tri-state uncertainty, route suggestion) captures most practical adaptation benefit even without judge calls.

Expected effect: `A2` keeps baseline utility near `C` while avoiding judge-induced latency spikes.

### H3: Judge Is Helpful Only in Narrow Regimes

Judge calls (`B`, `C`) should help mainly when uncertainty is high and behavior is ambiguous, but add cost and tail latency.

Expected effect: `B`/`C` can improve selective cases, but may underperform on cost-adjusted score if trigger policy is not sparse enough.

### H4: Replication Across Seeds Should Preserve Arm Ranking

If the architecture effect is real (not seed luck), run-level ordering should remain stable under seed shifts:

- Utility-cost winner remains same or near-tie
- Stress-latency profile remains structurally similar

### H5: Conservative `C` Tuning Can Narrow Cost Gap

By raising uncertainty thresholds and increasing gate conservatism for `C`, judge escalations should decrease while preserving enough utility.

Expected effect: reduced `incoherence_p95_ms` and escalation rates with small acceptable utility change.

---

## 2) Mathematical Structure

## 2.1 State and Signals

At turn `t`:

- Decision vector: `a_t = [a_t^(0), ..., a_t^(D-1)]`, with `D=6`
- Behavioral signal vector: `b_t`
- Bundled reward: `R_t`
- Novelty: `n_t`
- Confidence proxies: `cr_t`, `cs_t`
- Per-decision margins: `m_t^(i)` (top-1 minus top-2 Q gap)

For each decision `i`, wrapper stores Q-values (conditioned or unconditioned):

- conditioned: `Q_i(s_t, a_t^(i-1), a_t^(i))`
- unconditioned: `Q_i(s_t, a_t^(i))`

The base update in your wrapper is a mean-convergent form:

`alpha_base(n) = lr / (1 + lr_decay * n)`

`Q <- Q + alpha * (r - Q)`

where `n` is visit count.

## 2.2 Pressure Dynamics (`cp_user`)

Pressure is an exponentially decayed accumulation:

`p_t = clip( w_rk * reask_t + w_cor * correction_t + w_ref * reformulation_t + w_reg * explicit_regen_t + w_rep * repetition_t, 0, 1 )`

`cp_t = clip( cp_decay * cp_(t-1) + p_t, 0, 1 )`

This is a first-order linear recurrence with bounded state.

## 2.3 Tri-State Uncertainty

Let:

- `mbar_t = mean_i m_t^(i)`
- `vol_t = std( R_{t-k+1:t} )` on a recent window

Then:

- `UNDEFINED` if insufficient history
- `HIGH` if `mbar_t < tau_margin` OR `vol_t > tau_vol`
- `LOW` otherwise

This is a threshold classifier over confidence and reward volatility.

## 2.4 Coherence Gate

Define detector outputs in `[0,1]`:

- `c_sig(t)` from signal contradiction checks
- `c_tmp(t)` from temporal sign-flip volatility
- `c_hold(t)` from confidence-hold condition
- `c_nov(t) = 1 - 0.7 * nov_persist(t)`

Gate:

`g_t = clip( min{ c_sig(t), c_tmp(t), c_hold(t), c_nov(t) }, g_min, 1 )`

Interpretation:

- `g_t ~ 1`: learn normally
- `g_t << 1`: heavily damped learning

## 2.5 Multi-Source Reward Fusion

For decision `i`, estimator collects signals `S_t^(i) = {(v_j, w_j, src_j)}` where:

- `v_j in [-1,1]` value
- `w_j in [0,1]` confidence

Weighted fusion:

`rhat_t^(i) = (sum_j w_j v_j) / (sum_j w_j)` if denominator > 0, else 0

`chat_t^(i) = min(sum_j w_j, 1)`

Alpha scaling:

`a_scale_t^(i) = clip( a_min + (a_max - a_min) * chat_t^(i), a_min, a_max ) * g_t`

Final learning rate:

`alpha_t^(i) = alpha_base(n_t^(i)) * a_scale_t^(i)`

Q-update:

`Q_i <- Q_i + alpha_t^(i) * (rhat_t^(i) - Q_i)`

This yields bounded confidence-gated stochastic approximation.

## 2.6 Judge Trigger Policy

Judge trigger uses margin and short-window sign-change constraints:

- compute `mbar_t = mean_i m_t^(i)`
- short means: `A = mean(R_{t-2:t})`, `B = mean(R_{t-5:t-3})`
- sign-change when `A * B < 0`

Trigger if:

`mbar_t < tau_judge_margin` AND (optional) sign-change true

This makes judge calls sparse and event-driven.

---

## 3) Arm Definitions in This Framework

- `A`: behavioral fusion only, no governance/coherence, no judge
- `A2`: behavioral fusion + governance/coherence, no judge
- `B`: behavioral + judge, but no governance/coherence
- `C`: behavioral + judge + governance/coherence

Interpretability:

- `A -> A2` isolates governance/coherence value
- `A2 -> C` isolates incremental value of judge under governance
- `A -> B` isolates judge value without governance

---

## 4) Pseudocode

```python
for each seed in seeds:
    init wrapper(arm)
    for t in 1..T:
        # 1) Act
        decisions = wrapper.decide(rng, epsilon_schedule(t))

        # 2) Environment/user simulation
        behavioral_signals, bundled_reward, novelty, cr, cs = scenario_step(t, decisions)

        # 3) Margin extraction
        margins = compute_q_margins(wrapper, decisions)

        # 4) Governance/coherence
        gate = coherence.evaluate(
            behavioral_signals, bundled_reward, margins, novelty, cp_user, cr, cs
        )
        gov = policy.decide(
            behavioral_signals, margins, recent_rewards, coherence_gate=gate.value
        )

        # 5) Signal collection by arm
        signals = behavioral_estimate(behavioral_signals)
        if arm in {"B", "C"} and judge_trigger(margins, recent_rewards):
            signals += judge_estimate(user_msg, assistant_msg, decisions)
        if explicit_feedback_available and arm == "C":
            signals += explicit_estimate(explicit_feedback)

        # 6) Per-decision fusion
        for i in decisions:
            r_hat[i], conf[i] = weighted_fuse(signals_for_decision_i)
            alpha_scale[i] = map_conf_to_alpha(conf[i]) * gate.value

        # 7) Q update
        for i in decisions:
            alpha = base_alpha(visits[i]) * alpha_scale[i]
            Q[i] = Q[i] + alpha * (r_hat[i] - Q[i])

        # 8) Logging for audit
        log_turn_metrics(utility, latency, calls, route, gate, rollback_markers)
```

Scenario-level evaluation:

```python
for scenario in scenarios:
    for user in users:
        run_session_over_seeds()
        aggregate_metrics(
            late_reward, improvement, recovery,
            latency_p50/p95, total_calls, api_cost_usd,
            low_gate_rate, l3_rate, rollback_trigger_rate, rollback_drawdown
        )

winner = argmax_arm(
    +w1*baseline_late
    +w2*baseline_improvement
    +w3*shift_recovery
    -w4*baseline_p95
    -w5*baseline_calls
    -w6*incoherence_p95
    -w7*rollback_drawdown
)
```

---

## 5) Practical Interpretation of Current Results

Based on your two completed runs (`incubation_results_v2.json`, `incubation_results_v2_replication.json`):

- `A2` repeatedly wins on utility-cost tradeoff
- `B` tends to recover shifts well but pays stress latency/call overhead
- `C` is close to `A2` on utility but still carries more stress overhead than `A2`

Working interpretation:

1. Coherence + governance are real contributors (not seed noise).
2. Judge is useful but currently too expensive relative to its incremental gain.
3. Promote `A2` as default runtime governor; keep `C` as gated escalation profile.

---

## 6) Next Hypothesis-Test Round (Focused)

### Round R1: C Cost-Tuning Validation

Objective: test if tuned `C` can preserve utility while reducing stress overhead.

Recommended profiles:

- `default`
- `balanced`
- `conservative_cost`

Primary accept criteria for tuned `C`:

- Utility drop vs `C-default` <= small tolerance (set before run)
- `incoherence_p95_ms` decreases materially
- `rollback_drawdown` not worse than tolerance
- Judge-trigger and L3-rate become sparser under incoherence

### Round R2: Decision Policy Formalization

If `A2` remains winner after tuning:

- Deploy `A2` as always-on
- Trigger `C` only on sustained high uncertainty + high pressure + low coherence windows

This implements your "incubation then controlled activation" principle.

---

## 7) Risks and Failure Modes

- Over-gating: utility stagnation if `g_t` is too conservative
- Under-gating: noisy updates corrupt stable policy
- Trigger drift: judge trigger too sensitive under high novelty
- Metric coupling: optimized latency but hidden quality regressions

Mitigation:

- Keep replication-by-seeds as mandatory gate
- Preserve rollback safety metrics in every run
- Freeze thresholds per run (no mid-run retuning)

---

## 8) Compact Formula Sheet

- Pressure:
  - `cp_t = clip(cp_decay * cp_(t-1) + p_t, 0, 1)`
- Uncertainty:
  - `HIGH` if `mbar_t < tau_margin` or `vol_t > tau_vol`
- Gate:
  - `g_t = clip(min(c_sig, c_tmp, c_hold, c_nov), g_min, 1)`
- Reward fusion:
  - `rhat = sum(wv)/sum(w)`
  - `conf = min(sum(w), 1)`
- Alpha scaling:
  - `a_scale = clip(a_min + (a_max-a_min)*conf, a_min, a_max) * g_t`
- Q update:
  - `Q <- Q + alpha_base(n) * a_scale * (rhat - Q)`

---

## 9) Promotion Recommendation (Current Evidence)

- Runtime default: `A2`
- Escalation candidate: tuned `C` (`balanced` or `conservative_cost`) behind strict trigger policy
- Keep `B` for ablation/diagnostic use, not primary runtime

This preserves your hardware budget while keeping a path for higher-order intervention only when genuinely needed.

