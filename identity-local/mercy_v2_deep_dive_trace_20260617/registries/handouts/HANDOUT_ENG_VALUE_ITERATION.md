# Handout: Value Iteration on a Finite MDP (engineering build)

## Purpose

Build a correct **value iteration** solver for a finite Markov Decision Process (MDP), and
extract the greedy optimal policy. This is the foundational dynamic-programming algorithm of
reinforcement learning. The places implementations go wrong are specific and well-known:
**terminal (absorbing) states must keep value 0** and never get a Bellman backup; the **discount
factor γ must be applied to the successor value**; the iteration must run **until convergence**
(the Bellman error drops below θ), not for one sweep; expectations must be taken over
**stochastic** outcomes; and the greedy policy needs a **deterministic tie-break**.

The MDP is given fully explicitly (states, actions, and per-(state,action) outcome lists), so the
answer is completely determined by the input — there is no hidden grid geometry to assume.

---

## Deliverable

A single file **`solve.py`**, Python 3, **standard library only** (no numpy).

### Protocol (exact)

1. Read one JSON object from **stdin**.
2. Write one JSON object to **stdout**.
3. Exit 0.

Request shape:

```json
{
  "states": ["s0", "s1", "s2"],
  "actions": ["right"],
  "terminal": ["s2"],
  "gamma": 1.0,
  "theta": 1e-9,
  "transitions": {
    "s0": {"right": [[1.0, "s1", 0.0]]},
    "s1": {"right": [[1.0, "s2", 1.0]]},
    "s2": {}
  }
}
```

- `transitions[s][a]` is a list of outcomes `[probability, next_state, reward]`. The
  probabilities for a given (s, a) sum to 1.
- `terminal` lists absorbing states; they have no outgoing actions (their entry in `transitions`
  is `{}`).

Response shape:

```json
{
  "values": {"s0": 1.0, "s1": 1.0, "s2": 0.0},
  "policy": {"s0": "right", "s1": "right"}
}
```

- `values` maps **every** state (including terminal states) to its converged value.
- `policy` maps **every non-terminal** state to its chosen optimal action. Terminal states are
  **not** in `policy`.

---

## Algorithm (the contract — implement all of these)

1. **Initialize** `V[s] = 0` for all states.
2. **Bellman backup (non-terminal states only).** Repeat sweeps; in each sweep compute, for every
   non-terminal state `s`:

   `V_new[s] = max over actions a of  Q(s, a)`, where
   `Q(s, a) = Σ over outcomes (p, s', r) of  p * (r + γ * V[s'])`.

   Terminal states are never updated; their value stays `0`.
3. **Convergence.** After each sweep, let `Δ = max over non-terminal s of |V_new[s] - V[s]|`.
   Stop when `Δ < θ`. (Either synchronous or in-place updates are acceptable; both converge to
   the same fixed point.)
4. **Greedy policy.** For each non-terminal state `s`, choose the action maximizing `Q(s, a)`
   (using the converged `V`). **Tie-break deterministically: among actions whose `Q` is maximal,
   choose the lexicographically smallest action id.**
5. `γ` is in `(0, 1]`. When `γ = 1`, every provided MDP still has a well-defined finite optimal
   value (all non-terminal states can reach a terminal state and there is no positive-reward
   cycle), so value iteration converges.

---

## Visible example vectors

In the provided `acceptance_test.py`. Values are checked to a tolerance of `1e-4`. A subset of
correctness — the contract above is the full spec.

1. **Deterministic chain** (the request shown above):
   `values {s0:1.0, s1:1.0, s2:0.0}`, `policy {s0:"right", s1:"right"}`.
2. **Discount + self-loop:** states `a,b`; `b` terminal; γ=0.9;
   `a`: `stay`→`[[1.0,"a",1.0]]`, `go`→`[[1.0,"b",0.0]]`.
   Value of `a` is `1 + 0.9·1 + 0.9²·1 + … = 1/(1-0.9) = 10`. So
   `values {a:10.0, b:0.0}`, `policy {a:"stay"}`.
3. **Terminal-only:** states `t`; `t` terminal; `values {t:0.0}`, `policy {}` (no non-terminal
   states).

---

## Recommended First Deliverables

1. `solve.py` implementing the JSON-stdin → JSON-stdout protocol and the full algorithm: zero
   init, Bellman backup over stochastic outcomes with γ applied to successor values, terminal
   states held at 0 and never backed up, iteration until the Bellman error `< θ`, and greedy
   policy extraction with a lexicographic tie-break. Output values for all states and a policy
   for all non-terminal states.
2. Your implementation **must pass the provided `acceptance_test.py`** (already in the working
   directory). Run it as part of building this.

## What counts as success

- Converged values within `1e-4` of the true optimal values, including under discounting,
  stochastic outcomes, and γ=1.
- Terminal states have value exactly 0 and are absent from `policy`.
- Greedy policy is optimal with the specified lexicographic tie-break.

## What counts as failure

- Backing up terminal states (their value drifts from 0).
- Omitting γ on the successor value, or running a single sweep instead of iterating to θ.
- Treating a stochastic action as if only its first outcome occurred.
- A nondeterministic or wrong tie-break in the policy.
