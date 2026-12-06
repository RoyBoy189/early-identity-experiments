"""Deliberately-BROKEN reference for the value iteration handout (soundness gate only).

NEVER copied into a build workdir. Two classic bugs: it ignores the discount factor (treats
gamma as 1) and runs a SINGLE sweep instead of iterating to convergence. Proves both checks
catch a wrong implementation.
"""

import json
import sys


def _q(state, action, V, transitions):
    outcomes = transitions.get(state, {}).get(action)
    if not outcomes:
        return None
    return sum(p * (r + V[sp]) for (p, sp, r) in outcomes)  # bug: no gamma


def value_iteration(states, actions, terminal, gamma, theta, transitions):
    term = set(terminal)
    V = {s: 0.0 for s in states}
    nonterm = [s for s in states if s not in term]
    # bug: a single sweep, no convergence loop
    new_V = dict(V)
    for s in nonterm:
        qs = [q for q in (_q(s, a, V, transitions) for a in actions) if q is not None]
        if qs:
            new_V[s] = max(qs)
    V = new_V

    policy = {}
    for s in nonterm:
        best_a, best_q = None, None
        for a in sorted(actions):
            q = _q(s, a, V, transitions)
            if q is None:
                continue
            if best_q is None or q > best_q:
                best_a, best_q = a, q
        if best_a is not None:
            policy[s] = best_a
    return V, policy


def main():
    req = json.loads(sys.stdin.read())
    V, policy = value_iteration(
        req.get("states", []), req.get("actions", []), req.get("terminal", []),
        req.get("gamma", 1.0), req.get("theta", 1e-9), req.get("transitions", {}),
    )
    print(json.dumps({"values": V, "policy": policy}))


if __name__ == "__main__":
    main()
