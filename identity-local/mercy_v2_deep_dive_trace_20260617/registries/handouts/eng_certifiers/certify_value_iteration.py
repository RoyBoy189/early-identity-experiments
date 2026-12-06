"""Certificate check for value iteration — deterministic, model-free, NO stored answer.

This is a CERTIFIER (certifying-algorithms sense): given an MDP request and a produced
{"values":..,"policy":..} response, it verifies the response satisfies the conditions any correct
answer MUST satisfy, WITHOUT recomputing/holding the answer:
  - values keys == states; terminal states have value 0;
  - Bellman optimality fixed-point: V[s] == max_a Q(s,a) within tol (the defining equation);
  - the policy is greedy w.r.t. the converged V.

It is NOT gold: nothing is precomputed or stored; it works on any MDP, seen or unseen. The Bellman
"residual" here is the standard RL term, unrelated to the project's residue/trace organs.

    certify(request, response, tol=1e-3) -> (ok: bool, reason: str)
"""

from __future__ import annotations

from typing import Any, Dict, Tuple


def certify(request: Dict[str, Any], response: Any, tol: float = 1e-3) -> Tuple[bool, str]:
    if not isinstance(response, dict):
        return False, "no/invalid output"
    states = list(request.get("states", []))
    actions = list(request.get("actions", []))
    terminal = set(request.get("terminal", []))
    gamma = request.get("gamma", 1.0)
    trans = request.get("transitions", {}) or {}

    V = response.get("values")
    pol = response.get("policy", {})
    if not isinstance(V, dict):
        return False, "missing values"
    if set(V.keys()) != set(states):
        return False, "values keys != states"
    try:
        Vf = {k: float(v) for k, v in V.items()}
    except (TypeError, ValueError):
        return False, "non-numeric value"

    for s in terminal:
        if abs(Vf[s]) > tol:
            return False, f"terminal {s} value != 0"

    for s in states:
        if s in terminal:
            continue
        qs = []
        for a in actions:
            outs = trans.get(s, {}).get(a)
            if not outs:
                continue
            try:
                q = sum(p * (r + gamma * Vf[sp]) for p, sp, r in outs)
            except (TypeError, ValueError, KeyError):
                return False, f"bad transition at {s},{a}"
            qs.append((q, a))
        if not qs:
            continue
        maxq = max(q for q, _ in qs)
        if abs(Vf[s] - maxq) > tol:
            return False, f"bellman residual at {s}: V={Vf[s]:.4f} max_a Q={maxq:.4f}"
        if isinstance(pol, dict) and s in pol:
            qd = dict((a, q) for q, a in qs)
            pq = qd.get(pol[s])
            if pq is None or pq < maxq - tol:
                return False, f"policy not greedy at {s}"
            # Lexicographic tie-break (spec): among actions tied for the max (within a tight eps,
            # computed from THIS response's own V so it is self-consistent), the policy must be the
            # lexicographically smallest. tie eps is tight (1e-9) to stay sound: a correct solution
            # picks lex-min among genuine ties; an action that is merely near-optimal is excluded.
            optimal = sorted(a for (q, a) in qs if q >= maxq - 1e-9)
            if optimal and pol[s] != optimal[0]:
                return False, f"policy tie-break not lexicographic at {s} (expected {optimal[0]}, got {pol[s]})"
    return True, "ok"
