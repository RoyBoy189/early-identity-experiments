"""Deliberately-BROKEN reference for the topo scheduler handout (soundness gate only).

NEVER copied into a build workdir. Kahn's algorithm but the ready set follows INPUT order
instead of lexicographic order, and on a cycle it returns whatever partial order it built
(under the "order" key) instead of reporting the cycle. Proves both checks catch a wrong impl.
"""

import json
import sys
from collections import deque


def schedule(nodes, edges):
    succ = {n: [] for n in nodes}
    indeg = {n: 0 for n in nodes}
    for a, b in edges:
        succ.setdefault(a, []).append(b)
        indeg[b] = indeg.get(b, 0) + 1
        indeg.setdefault(a, 0)
    # ready set in INPUT order (no lexicographic tie-break) -- bug #1
    ready = deque([n for n in nodes if indeg[n] == 0])
    order = []
    while ready:
        n = ready.popleft()
        order.append(n)
        for m in succ.get(n, []):
            indeg[m] -= 1
            if indeg[m] == 0:
                ready.append(m)
    # bug #2: returns the partial order on a cycle instead of reporting the cycle
    return {"order": order}


def main():
    req = json.loads(sys.stdin.read())
    print(json.dumps(schedule(req.get("nodes", []), req.get("edges", []))))


if __name__ == "__main__":
    main()
