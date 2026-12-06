"""Known-CORRECT reference for the value iteration handout (soundness gate only).

NEVER copied into a build workdir. Synchronous value iteration: zero init, terminal states held
at 0 and never backed up, gamma on successor value, iterate until Bellman error < theta, greedy
policy with lexicographic tie-break.
"""

import json
import sys

_TIE_EPS = 1e-9
_MAX_ITERS = 1000000


def _q(state, action, gamma, V, transitions):
    outcomes = transitions.get(state, {}).get(action)
    if not outcomes:
        return None
    return sum(p * (r + gamma * V[sp]) for (p, sp, r) in outcomes)


def value_iteration(states, actions, terminal, gamma, theta, transitions):
    term = set(terminal)
    V = {s: 0.0 for s in states}
    nonterm = [s for s in states if s not in term]
    for _ in range(_MAX_ITERS):
        new_V = dict(V)
        delta = 0.0
        for s in nonterm:
            qs = [q for q in (_q(s, a, gamma, V, transitions) for a in actions) if q is not None]
            if qs:
                new_V[s] = max(qs)
            delta = max(delta, abs(new_V[s] - V[s]))
        V = new_V
        if delta < theta:
            break

    policy = {}
    for s in nonterm:
        best_a, best_q = None, None
        for a in sorted(actions):  # sorted -> lexicographic tie-break via strict-improve rule
            q = _q(s, a, gamma, V, transitions)
            if q is None:
                continue
            if best_q is None or q > best_q + _TIE_EPS:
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
