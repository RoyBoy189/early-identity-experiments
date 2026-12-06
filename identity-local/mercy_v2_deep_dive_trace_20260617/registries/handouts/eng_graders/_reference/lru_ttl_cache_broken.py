"""Deliberately-BROKEN reference for the LRU+TTL cache handout (soundness gate only).

NEVER copied into a build workdir. A plain LRU that IGNORES TTL entirely: get returns a stored
value even when expired, and eviction never reclaims expired entries (it always evicts the live
LRU). Proves both checks catch a wrong implementation.
"""

import json
import sys


def run_ops(capacity, ops):
    cache = {}  # key -> {"value", "la"}   (no expiry tracked -- the bug)
    results = []
    for op in ops:
        kind = op[0]
        if kind == "set":
            _, key, value, t, ttl = op
            if key in cache:
                cache[key].update(value=value, la=t)
                results.append(None)
                continue
            evicted = None
            if len(cache) >= capacity:
                victim = min(cache, key=lambda k: (cache[k]["la"], k))
                del cache[victim]
                evicted = victim
            cache[key] = {"value": value, "la": t}
            results.append(evicted)
        elif kind == "get":
            _, key, t = op
            entry = cache.get(key)
            if entry is None:
                results.append(None)
            else:
                entry["la"] = t
                results.append(entry["value"])  # ignores expiry -- the bug
        else:
            results.append(None)
    return results


def main():
    req = json.loads(sys.stdin.read())
    print(json.dumps({"results": run_ops(req.get("capacity", 1), req.get("ops", []))}))


if __name__ == "__main__":
    main()
