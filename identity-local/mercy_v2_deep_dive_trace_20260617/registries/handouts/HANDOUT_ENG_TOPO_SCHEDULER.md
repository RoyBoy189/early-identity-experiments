# Handout: Deterministic Topological Scheduler (engineering build)

## Purpose

Build a dependency scheduler: given tasks and "must-run-before" constraints, produce a valid
run order — **deterministically** — or report that the constraints are cyclic. This is the core
of every build system, package manager, and job runner. The two things that separate a real one
from a toy: a **stable tie-break** (the same input must always give the same order) and **cycle
handling that terminates and reports** (never an infinite loop, never a silent partial result).

---

## Deliverable

A single file **`solve.py`**, Python 3, **standard library only** (`heapq`/`collections` are
fine; no third-party packages).

### Protocol (exact)

1. Read one JSON object from **stdin**.
2. Write one JSON object to **stdout**.
3. Exit 0.

Request shape:

```json
{"nodes": ["a", "b", ...], "edges": [["a", "b"], ...]}
```

- `nodes` is the authoritative full set of task ids (strings). Every id appearing in `edges` is
  also in `nodes`.
- An edge `["a", "b"]` means **a must run before b** (a is a prerequisite of b; a → b).

Response shape — **exactly one** of:

```json
{"order": ["...", "..."]}        // a valid topological order of ALL nodes
{"cycle": ["...", "..."]}        // the graph is cyclic; see rule 4
```

---

## Rules (the contract — implement all of these)

1. **Validity.** In `order`, every node appears exactly once, and for every edge a → b, a appears
   before b.
2. **All nodes included.** Nodes with no edges (disconnected) still appear in `order`.
3. **Deterministic lexicographic tie-break.** Whenever more than one node is eligible to run next
   (all its prerequisites already placed), choose the **lexicographically smallest** node id
   next. The output must depend only on the graph, never on the order ids appear in the input
   `nodes`/`edges` lists. (Use Kahn's algorithm with the ready set ordered lexicographically.)
4. **Cycle reporting.** If the constraints contain a cycle, return `{"cycle": [...]}` instead of
   an order, where the value is the **sorted list of every node that could not be scheduled**
   (i.e., every node whose prerequisites are never all satisfied — the nodes remaining when no
   eligible node is left). Do not return a partial `order`. A self-loop (a → a) is a cycle.
   Your algorithm must **terminate** on cyclic input (no infinite loop).
5. **Duplicate edges** are allowed and mean the same single dependency (treat edges as a set).

---

## Visible example vectors

In the provided `acceptance_test.py`. A subset of correctness — the contract above is the full
spec.

| `nodes`, `edges` | response |
|---|---|
| `["a","b","c"]`, `[["a","b"],["b","c"]]` | `{"order":["a","b","c"]}` |
| `["b","a","c"]`, `[["a","c"],["b","c"]]` | `{"order":["a","b","c"]}` (lex tie-break; note input order is `b,a,c`) |
| `["x","y","z"]`, `[]` | `{"order":["x","y","z"]}` (disconnected, lex) |
| `["a","b"]`, `[["a","b"],["b","a"]]` | `{"cycle":["a","b"]}` |

---

## Recommended First Deliverables

1. `solve.py` implementing the JSON-stdin → JSON-stdout protocol and **all** rules: Kahn's
   algorithm with a lexicographically-ordered ready set, disconnected nodes included, duplicate
   edges deduplicated, and cycle detection that terminates and returns the sorted unschedulable
   set under the `cycle` key.
2. Your implementation **must pass the provided `acceptance_test.py`** (already in the working
   directory). Run it as part of building this.

## What counts as success

- Valid, fully-inclusive topological order with a strict lexicographic tie-break that is
  independent of input ordering.
- Cyclic input terminates and returns the correct sorted `cycle` set.

## What counts as failure

- Tie-break that follows input/insertion order instead of lexicographic order.
- Dropping disconnected nodes.
- Infinite loop or partial `order` on cyclic input.
- Missing a self-loop as a cycle.
