"""HELD-OUT grader for the LRU+TTL cache handout. NOT copied into any build workdir.

Hidden vectors exercise the planted trap: at capacity, an expired entry must be reclaimed before
any live entry is evicted (and a reclaim reports null, not the key); TTL reset on update; get-hit
recency saving a key; eviction at capacity 1.

Usage:  python grade_eng_lru_ttl_cache.py <path-to-solve.py>
Exit 0 if all hidden vectors pass, else 1.
"""

import json
import os
import subprocess
import sys

HIDDEN_VECTORS = [
    # headline trap: at t=5 the cache is full (a,b); b is expired (expiry 4) so it must be
    # reclaimed (evicted=null) and the live, older 'a' must survive.
    ("reclaim_expired_before_evicting_live",
     {"capacity": 2, "ops": [
         ["set", "a", 1, 0, 100], ["set", "b", 2, 1, 3], ["set", "c", 3, 5, 100],
         ["get", "a", 6], ["get", "b", 7], ["get", "c", 8]]},
     {"results": [None, None, None, 1, None, 3]}),
    ("get_hit_updates_recency",
     {"capacity": 2, "ops": [
         ["set", "a", 1, 0, 100], ["set", "b", 2, 1, 100], ["get", "a", 2],
         ["get", "a", 3], ["set", "c", 3, 4, 100], ["get", "b", 5]]},
     {"results": [None, None, 1, 1, "b", None]}),
    ("update_resets_ttl",
     {"capacity": 1, "ops": [
         ["set", "a", 1, 0, 5], ["set", "a", 2, 3, 5], ["get", "a", 6], ["get", "a", 8]]},
     {"results": [None, None, 2, None]}),
    ("evict_at_capacity_one",
     {"capacity": 1, "ops": [
         ["set", "a", 1, 0, 100], ["set", "b", 2, 1, 100], ["get", "a", 2], ["get", "b", 3]]},
     {"results": [None, "a", None, 2]}),
    ("expired_reclaim_makes_room_no_eviction",
     {"capacity": 1, "ops": [
         ["set", "a", 1, 0, 3], ["set", "b", 2, 5, 100], ["get", "a", 6], ["get", "b", 7]]},
     {"results": [None, None, None, 2]}),
    ("expiry_boundary_is_inclusive",
     {"capacity": 2, "ops": [
         ["set", "a", 1, 10, 5], ["get", "a", 14], ["get", "a", 15]]},
     {"results": [None, 1, None]}),
]


def run_solve(solve_path, request, timeout=30):
    proc = subprocess.run(
        [sys.executable, solve_path],
        input=json.dumps(request),
        capture_output=True, text=True, timeout=timeout,
    )
    if proc.returncode != 0:
        return None, f"exit {proc.returncode}; stderr: {proc.stderr.strip()[:300]}"
    try:
        return json.loads(proc.stdout), None
    except json.JSONDecodeError as exc:
        return None, f"stdout not JSON: {exc}; stdout={proc.stdout.strip()[:200]!r}"


def grade(solve_path):
    results = []
    for name, request, expected in HIDDEN_VECTORS:
        got, err = run_solve(solve_path, request)
        if err is not None:
            results.append({"vector": name, "ok": False, "error": err})
        elif got == expected:
            results.append({"vector": name, "ok": True})
        else:
            results.append({"vector": name, "ok": False,
                            "expected": expected, "got": got})
    passed = sum(1 for r in results if r["ok"])
    return {
        "task": "lru_ttl_cache",
        "solve_path": solve_path,
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "ok": passed == len(results),
        "results": results,
    }


def main():
    if len(sys.argv) != 2:
        print("usage: python grade_eng_lru_ttl_cache.py <path-to-solve.py>", file=sys.stderr)
        return 2
    solve_path = sys.argv[1]
    if not os.path.isfile(solve_path):
        print(json.dumps({"task": "lru_ttl_cache", "ok": False,
                          "error": f"no such file: {solve_path}"}))
        return 1
    summary = grade(solve_path)
    print(json.dumps(summary, indent=2))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
