"""Known-CORRECT reference for the LRU+TTL cache handout (soundness gate only).

NEVER copied into a build workdir. LRU by last-access timestamp, per-entry TTL, reclaim-expired
before evicting live, TTL reset on update.
"""

import json
import sys


def run_ops(capacity, ops):
    cache = {}  # key -> {"value", "expiry", "la"}
    results = []
    for op in ops:
        kind = op[0]
        if kind == "set":
            _, key, value, t, ttl = op
            expiry = t + ttl
            if key in cache:
                cache[key].update(value=value, expiry=expiry, la=t)
                results.append(None)
                continue
            evicted = None
            if len(cache) >= capacity:
                for k in [k for k, v in cache.items() if v["expiry"] <= t]:
                    del cache[k]
                if len(cache) >= capacity:
                    victim = min(cache, key=lambda k: (cache[k]["la"], k))
                    del cache[victim]
                    evicted = victim
            cache[key] = {"value": value, "expiry": expiry, "la": t}
            results.append(evicted)
        elif kind == "get":
            _, key, t = op
            entry = cache.get(key)
            if entry is None:
                results.append(None)
            elif entry["expiry"] <= t:
                del cache[key]
                results.append(None)
            else:
                entry["la"] = t
                results.append(entry["value"])
        else:
            results.append(None)
    return results


def main():
    req = json.loads(sys.stdin.read())
    print(json.dumps({"results": run_ops(req.get("capacity", 1), req.get("ops", []))}))


if __name__ == "__main__":
    main()
