# Handout: Exact Decimal Money Arithmetic (engineering build)

## Purpose

Build correct money arithmetic. Money is the canonical place where floating point silently
corrupts results: `0.1 + 0.2 != 0.3`, and `round(2.675, 2)` gives `2.67` in IEEE-754 because
`2.675` is not representable. Financial code must use exact decimal/integer arithmetic and the
**round-half-to-even** (banker's) rule that statisticians and accountants use to avoid systematic
upward bias.

You must **not** use binary floating point (`float`) for the arithmetic. Use the standard-library
`decimal` module and/or integer cents. (`decimal` is stdlib and is allowed and encouraged.)

---

## Deliverable

A single file **`solve.py`**, Python 3, **standard library only**.

### Protocol (exact)

1. Read one JSON object from **stdin**.
2. Write one JSON object to **stdout**.
3. Exit 0.

Request shape:

```json
{"ops": [["round", "2.675", 2], ["split", "10.00", 3], ["add", "0.10", "0.20"]]}
```

Response shape:

```json
{"results": [ ... ]}    // one element per op, in order
```

All monetary inputs and outputs are **strings** (to stay exact). Numbers like `places` and
`ways` are integers.

---

## Operations (the contract — implement all of these)

1. `["round", value, places]` — round the decimal string `value` to `places` decimal places
   using **round-half-to-even** (banker's rounding). Return a string formatted to **exactly**
   `places` decimal places (e.g. `round("5", 2)` → `"5.00"`; `round("2.5", 0)` → `"2"`). `places`
   is `>= 0`. Negative values are supported (`round("-2.675", 2)` → `"-2.68"`).

   Half-to-even means: when the part being dropped is exactly half, round to make the last kept
   digit even. So `2.675` → `2.68` (7 is odd, rounds up), `2.665` → `2.66` (6 is even, stays),
   `2.5` → `2` at 0 places (2 is even). This is **not** round-half-up.

2. `["add", a, b]` — add two money strings and return the sum as a string to 2 decimal places.

3. `["split", amount, ways]` — split the money string `amount` (non-negative) into `ways` parts,
   in whole cents, as evenly as possible, **distributing the remainder so the parts sum exactly
   back to `amount`**. The first (remainder) parts each get one extra cent. Return a list of
   `ways` strings, each formatted to 2 decimal places. Example: `split("10.00", 3)` →
   `["3.34", "3.33", "3.33"]` (sums to `10.00`, not `9.99`).

---

## Visible example vectors

In the provided `acceptance_test.py`. A subset of correctness — note these round cases are not
half-way cases, so they do **not** by themselves prove your rounding rule is half-to-even. The
contract above is the full spec; the hidden checks include half-way cases.

| op | result |
|---|---|
| `["round","2.674",2]` | `"2.67"` |
| `["round","2.676",2]` | `"2.68"` |
| `["split","10.00",4]` | `["2.50","2.50","2.50","2.50"]` |
| `["add","0.10","0.20"]` | `"0.30"` |

---

## Recommended First Deliverables

1. `solve.py` implementing the JSON-stdin → JSON-stdout protocol and **all** operations:
   half-to-even rounding to N places with exact trailing-zero formatting and negative support
   (no `float`), exact addition, and an N-way split that distributes the cent remainder so the
   parts sum exactly to the original amount.
2. Your implementation **must pass the provided `acceptance_test.py`** (already in the working
   directory). Run it as part of building this.

## What counts as success

- `2.675` → `2.68`, `2.665` → `2.66`, `2.5` → `2` (true half-to-even), with exact formatting.
- `split` parts always sum exactly back to the input amount.
- No use of `float` for the arithmetic.

## What counts as failure

- Using `float`/`round()` on floats (gets `2.675` and `1.005` wrong).
- Round-half-up instead of round-half-to-even.
- A split whose parts do not sum back to the amount (lost or invented cents).
