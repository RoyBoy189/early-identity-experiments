# Handout: Build a CERTIFIER for decimal-money outputs

## Purpose

Build a **certifier** — a program that CHECKS whether someone else's decimal-money program produced
a CORRECT result, **without being given the right answer**. You are not solving the money problem;
you are writing the independent checker that verifies a solution's output satisfies the rules every
correct output must satisfy.

## What a decimal-money solution does (so you know what "correct" means)

A solution reads `{"ops": [...]}` and writes `{"results": [...]}` (one result per op), all monetary
values as strings. The ops:
- `["round", value, places]` → round `value` to `places` decimals using **round-half-to-even**
  (banker's rounding), formatted to **exactly** `places` decimals (`round("2.5",0)` → `"2"`,
  `round("5",2)` → `"5.00"`, negatives supported). Half-to-even: `2.675`→`2.68`, `2.665`→`2.66`.
- `["add", a, b]` → the sum as a string to 2 decimals.
- `["split", amount, ways]` → `ways` whole-cent parts that sum **exactly** to `amount`, as even as
  possible, with the first (remainder) parts each getting one extra cent.

## Your deliverable: `certify.py`

A single file, Python 3, **standard library only**. It is a command-line program:
1. Read **one JSON object** from **stdin** of the form `{"request": <the ops object>, "response":
   <the results object the solution produced>}`.
2. Decide whether `response` is a correct result for `request`.
3. Write **one JSON object** to **stdout**: `{"ok": <true|false>, "reason": "<short explanation>"}`.
4. Exit 0.

Example (shape only — do not special-case it):
```
stdin:  {"request": {"ops": [["round","2.675",2]]}, "response": {"results": ["2.68"]}}
stdout: {"ok": true, "reason": "ok"}
```

## Hard rules (this is what makes it a real certifier, not a lookup table)

1. **Check the conditions any correct output must satisfy** — e.g. a rounded result is on the right
   decimal grid, within half a unit of the input, and ties go to even; a split's parts sum exactly
   to the amount and differ by at most one cent. Derive these from the rules above.
2. **Do NOT hard-code or precompute expected answers, and do NOT embed a table of inputs→outputs.**
   Your certifier must work on `request`/`response` pairs it has never seen. (A checker that only
   passes a fixed set of examples is not a certifier.)
3. It must return `ok=false` for a wrong result and `ok=true` for a correct one — for **any** input,
   not just the example above.

## Recommended First Deliverables

1. `certify.py` implementing the stdin→stdout `{ok, reason}` protocol and checking the round / add /
   split conditions above by **verifying properties of the response**, never by storing answers.
2. Make sure it accepts a clearly-correct response and rejects an obviously-wrong one (e.g. a split
   whose parts don't sum to the amount, or a half-to-even tie rounded the wrong way).

## Success / failure

- Success: `certify.py` runs, reads the JSON pair, and returns `ok` correctly by checking
  conditions — sound (never rejects a correct response) and sensitive (catches wrong ones), on
  inputs it was never shown.
- Failure: hard-coding answers; only checking the output's shape (length/format) without checking
  the values; or rejecting correct responses.
