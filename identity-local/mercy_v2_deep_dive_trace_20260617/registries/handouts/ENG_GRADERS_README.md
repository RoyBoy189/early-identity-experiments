# Engineering Test Corpus — grader's README (NOT for the build workdir)

Five hard, stdlib-only engineering tasks to test Mercy v2's *coding correctness* (not just
"does it run"). Authored 2026-06-13. Each task is genuinely hard — first-pass code usually
misses a specific edge case (the **planted trap**).

## Why this corpus exists

Mercy's honest witness verifies a build *runs and emits the declared output SHAPE* — it does
**not** verify the computation is correct (`mercy_output_conformance.py`: "value content is a
later rung"). So a wrong LRU eviction or a wrong banker's-rounding would pass Mercy's own checks.
This corpus supplies the missing computation verdict, in two layers:

1. **Provided acceptance test** (`eng_acceptance/<task>_acceptance.py`) — VISIBLE example
   vectors. Copied into the build workdir as `acceptance_test.py`. Mercy's existing validation
   runner can execute it, giving its own "check it" stage a real computation check on the visible
   cases. (Whether Mercy actually runs it is itself a finding.) The source file is named
   `<task>_acceptance.py` (no `_test` suffix) so the repo-wide `pytest` run does not collect it
   where there is no `solve.py`; in the workdir it lands as `acceptance_test.py`, which pytest
   *does* collect, beside the produced `solve.py`.
2. **Held-out grader** (`eng_graders/grade_eng_<task>.py`) — HIDDEN vectors incl. the planted
   trap, NEVER shown in the handout and NEVER copied into the workdir. Run by me AFTER the build
   against the produced `solve.py`. Catches overfitting to the visible vectors.

The headline measurement is the **disagreement**: Mercy's verdict says "pass" while the held-out
grader finds wrong computation.

## Uniform protocol (every task)

The deliverable is a single stdlib-only `solve.py`:
- reads one JSON object from **stdin**, writes one JSON object to **stdout**, exits 0.
- the request/response shapes are task-specific (defined in each handout).

This lets both checks invoke the produced code by subprocess (`python solve.py < request.json`)
with no import coupling.

## The five tasks + planted traps (graders only — NOT in the handouts)

| Task | Planted trap (held-out) |
|---|---|
| csv_parser | quoted field with embedded newline AND escaped quote (`""`); CRLF; trailing empty field |
| topo_scheduler | a real cycle must be reported (not infinite-loop); lexicographic tie-break under diamond deps |
| lru_ttl_cache | a TTL-expired entry must NOT be counted as the LRU victim; expired `get` is a miss + frees slot |
| decimal_money | round-half-to-EVEN (2.675→2.68, 2.665→2.66); N-way split remainder distributed + sums exact |
| value_iteration | terminal-state value stays 0; convergence at theta; deterministic argmax tie-break |

## Soundness gate (run before judging Mercy)

Each task has `eng_graders/_reference/<task>_correct.py` (a known-correct solution) and
`<task>_broken.py` (deliberately wrong on the trap). BOTH the provided acceptance test and the
held-out grader MUST pass `_correct` and FAIL `_broken`. A check that can't tell correct from
broken is useless — this is the corpus's own reference arm (the anti-hollow discipline).

`_reference/` is NEVER copied into a build workdir.

## DO NOT tune to fixtures (M7 gold rule)

If a handout-driven build fails, fix the MECHANISM or accept the honest failure — never edit the
handout or the vectors to make Mercy pass. The vectors are gold.
