"""Certificate check for the topological scheduler — deterministic, model-free, NO stored answer.

Given a {"nodes","edges"} request and a produced response, verify the conditions any correct
answer must satisfy WITHOUT holding the answer:
  - order branch: a permutation of all nodes + every edge a->b has a before b + each step picks the
    lexicographically smallest node whose prerequisites are already placed (the greedy-lex
    certificate — certifies the tie-break without precomputing the order);
  - cycle branch: the returned set equals the unschedulable set (this branch does a small Kahn's
    re-solve — it is differential, not a pure certificate; noted honestly).

    certify(request, response) -> (ok: bool, reason: str)
"""

from __future__ import annotations

import heapq
from typing import Any, Dict, Tuple


def _graph(request: Dict[str, Any]):
    nodes = set(request.get("nodes", []))
    succ: Dict[Any, set] = {n: set() for n in nodes}
    preds: Dict[Any, set] = {n: set() for n in nodes}
    for edge in request.get("edges", []):
        a, b = edge
        for x in (a, b):
            nodes.add(x)
            succ.setdefault(x, set())
            preds.setdefault(x, set())
        succ[a].add(b)
        preds[b].add(a)
    return nodes, succ, preds


def certify(request: Dict[str, Any], response: Any) -> Tuple[bool, str]:
    if not isinstance(response, dict):
        return False, "no/invalid output"
    nodes, succ, preds = _graph(request)
    has_order = "order" in response
    has_cycle = "cycle" in response
    if has_order == has_cycle:
        return False, "response must have exactly one of order/cycle"

    if has_order:
        order = response["order"]
        if not isinstance(order, list) or len(order) != len(nodes) or set(order) != nodes:
            return False, "order is not a permutation of nodes"
        pos = {n: i for i, n in enumerate(order)}
        for a in succ:
            for b in succ[a]:
                if a == b:
                    return False, "self-loop present but an order was returned"
                if pos[a] >= pos[b]:
                    return False, f"edge {a}->{b} violated by order"
        placed: set = set()
        for n in order:
            ready = sorted(x for x in nodes if x not in placed and preds[x] <= placed)
            if not ready or n != ready[0]:
                return False, f"not lex-greedy at {n} (ready head was {ready[:1]})"
            placed.add(n)
        return True, "ok"

    # cycle branch — small deterministic re-solve of the unschedulable set
    indeg = {n: len(preds[n]) for n in nodes}
    ready = [n for n in nodes if indeg[n] == 0]
    heapq.heapify(ready)
    placed = set()
    while ready:
        n = heapq.heappop(ready)
        placed.add(n)
        for m in sorted(succ[n]):
            indeg[m] -= 1
            if indeg[m] == 0:
                heapq.heappush(ready, m)
    unsched = sorted(nodes - placed)
    if not unsched:
        return False, "cycle returned but graph is acyclic"
    if response["cycle"] != unsched:
        return False, "cycle set mismatch"
    return True, "ok"
