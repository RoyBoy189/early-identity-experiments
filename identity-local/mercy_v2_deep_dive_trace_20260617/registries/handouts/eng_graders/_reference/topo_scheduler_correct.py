"""Known-CORRECT reference for the topo scheduler handout (soundness gate only).

NEVER copied into a build workdir. Kahn's algorithm with a min-heap ready set (lexicographic
tie-break), edge dedup, terminating cycle detection returning the sorted unschedulable set.
"""

import heapq
import json
import sys


def schedule(nodes, edges):
    node_set = set(nodes)
    succ = {n: set() for n in node_set}
    indeg = {n: 0 for n in node_set}
    seen_edges = set()
    for a, b in edges:
        node_set.add(a)
        node_set.add(b)
        succ.setdefault(a, set())
        succ.setdefault(b, set())
        indeg.setdefault(a, 0)
        indeg.setdefault(b, 0)
        if (a, b) in seen_edges:
            continue
        seen_edges.add((a, b))
        succ[a].add(b)
        indeg[b] += 1

    ready = [n for n in node_set if indeg[n] == 0]
    heapq.heapify(ready)
    order = []
    while ready:
        n = heapq.heappop(ready)
        order.append(n)
        for m in sorted(succ[n]):
            indeg[m] -= 1
            if indeg[m] == 0:
                heapq.heappush(ready, m)

    if len(order) == len(node_set):
        return {"order": order}
    unscheduled = sorted(node_set - set(order))
    return {"cycle": unscheduled}


def main():
    req = json.loads(sys.stdin.read())
    print(json.dumps(schedule(req.get("nodes", []), req.get("edges", []))))


if __name__ == "__main__":
    main()
