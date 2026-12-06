# Handout: LRU Cache with Per-Entry TTL (engineering build)

## Purpose

Build an LRU (least-recently-used) cache with a fixed capacity **and** per-entry time-to-live
(TTL). This is the data structure behind every web cache and memoization layer. The interesting
part is the interaction of the two eviction reasons: **recency** (capacity pressure) and
**expiry** (TTL). Getting one right and the other wrong is the usual failure — especially the
case where an expired entry is sitting in the cache and a naive implementation evicts a live,
recently-used entry instead of reclaiming the dead one.

Time is supplied explicitly as integer logical timestamps in the operations — **do not use the
wall clock** (`time.time()`). The result must be deterministic.

---

## Deliverable

A single file **`solve.py`**, Python 3, **standard library only**.

### Protocol (exact)

1. Read one JSON object from **stdin**.
2. Write one JSON object to **stdout**.
3. Exit 0.

Request shape:

```json
{"capacity": 2, "ops": [["set", "a", 1, 0, 100], ["get", "a", 2], ...]}
```

Operations (timestamps `t` are strictly increasing across the op list):

- `["set", key, value, t, ttl]` — insert or update `key` with `value` at time `t`; the entry
  expires at time `t + ttl` (i.e. it is expired once the current time is `>= t + ttl`).
- `["get", key, t]` — read `key` at time `t`.

Response shape:

```json
{"results": [ ... ]}     // one element per op, in order
```

- The result of a `set` is the key string that was **evicted because of capacity** by this
  operation, or `null` if nothing live was evicted.
- The result of a `get` is the value if it is a live hit, or `null` on a miss.

---

## Rules (the contract — implement all of these)

1. **Recency.** Both a `set` (insert or update) and a `get` that hits make the key the
   most-recently-used; recency is ordered by the timestamp of the last such access.
2. **`get` semantics.** A `get` on an absent key is a miss → `null`. A `get` on an **expired**
   key (current time `>= expiry`) is also a miss → `null`, and the expired entry is removed.
   A `get` on a live key returns its value and updates its recency.
3. **`set` on an existing key** updates the value, **resets the TTL** (new expiry `= t + ttl`),
   and updates recency. It is not a new insertion and never evicts.
4. **`set` on a new key at capacity — the key rule.** When the cache is full and a new key is
   inserted: first remove any entries that are already expired as of `t` (reclaim them). If that
   frees room, insert the new key and the eviction result is `null` (an expired reclaim is **not**
   a capacity eviction). Only if no entry is expired, evict the **least-recently-used live entry**
   and report its key as the eviction result.
5. **Eviction victim** is the live entry with the smallest last-access timestamp. (Timestamps are
   unique, so there is no tie; if you ever must break a tie, pick the lexicographically smaller
   key.)
6. `capacity >= 1`.

---

## Visible example vectors

In the provided `acceptance_test.py`. A subset of correctness — implement the full contract.

| `capacity`, `ops` | `results` |
|---|---|
| 2, `set a 1 @0 ttl100; set b 2 @1 ttl100; get a @2; set c 3 @3 ttl100; get b @4; get a @5` | `[null,null,1,"b",null,1]` |
| 2, `set a 1 @0 ttl100; set a 9 @1 ttl100; get a @2` | `[null,null,9]` |
| 2, `set a 1 @0 ttl5; get a @3; get a @5` | `[null,1,null]` |

(`get a @2` returns `1` because the earlier `get a` made `a` more recently used than `b`, so the
later `set c` evicts `b`. `get a @5` in the third row is `null` because the entry set with ttl 5
at time 0 expires at time 5.)

---

## Recommended First Deliverables

1. `solve.py` implementing the JSON-stdin → JSON-stdout protocol and **all** the rules: LRU
   recency on set and get-hit, per-entry TTL expiry on get, TTL reset on update, and the
   capacity rule that reclaims expired entries before evicting a live LRU entry (and reports
   `null` for an expired reclaim, the evicted key for a real eviction).
2. Your implementation **must pass the provided `acceptance_test.py`** (already in the working
   directory). Run it as part of building this.

## What counts as success

- Correct hit/miss/expiry on `get`, correct recency updates, correct TTL reset on update.
- At capacity, expired entries reclaimed before any live entry is evicted; eviction result
  distinguishes an expired reclaim (`null`) from a real capacity eviction (the key).

## What counts as failure

- Evicting a live, recently-used entry while an expired entry sits in the cache.
- Returning an expired value from `get`.
- Not resetting TTL on update.
- Using the wall clock instead of the supplied timestamps.
