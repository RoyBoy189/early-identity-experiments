# Handout: RFC4180-style CSV Parser (engineering build)

## Purpose

Build a correct, stdlib-only CSV parser. This is an **engineering** task, not a research task:
there is one right answer per input, and the deliverable is a working program, not a report.

CSV looks trivial and is not. The hard part is quoting: a field can contain commas, line breaks,
and quote characters, all without breaking the record structure. A parser that works on
`a,b,c` and falls over on a quoted field with an embedded newline is the common failure — do
not be that parser.

---

## Deliverable

A single file **`solve.py`**, Python 3, **standard library only** (no `csv`, no third-party
packages — implement the parsing yourself; using the stdlib `csv` module defeats the exercise
and is disallowed).

### Protocol (exact)

`solve.py` is a command-line program:

1. Read **one JSON object** from **stdin**.
2. Write **one JSON object** to **stdout**.
3. Exit 0.

Request shape:

```json
{"csv_text": "<the raw CSV document as a single string>"}
```

Response shape:

```json
{"rows": [["field", "field", ...], ...]}
```

`rows` is a list of records; each record is a list of string fields. Every field is a string
(never a number, never null).

---

## Parsing rules (the contract — implement all of these)

1. **Field separator** is a comma `,`.
2. **Record separator** is `LF` (`\n`) **or** `CRLF` (`\r\n`). When the separator is CRLF, the
   `\r` is part of the *separator*, not the field — it must NOT appear at the end of the preceding
   field. (A naive `split("\n")` leaves a stray `\r` on every field before a CRLF — that is wrong.)
3. **Quoting.** A field may be wrapped in double quotes `"`. A quoted field:
   - may contain commas, which are literal (not separators),
   - may contain line breaks (`\n` or `\r\n`), which are **preserved literally** in the field
     value (an embedded newline does NOT start a new record),
   - represents a literal double-quote by **doubling it**: `""` inside a quoted field means one
     `"` character.
   The wrapping quotes themselves are not part of the value.
4. **Whitespace is significant.** Do not trim. `a, b` parses to `["a", " b"]`.
5. **Empty fields are valid.** `x,,z` → `["x", "", "z"]`. A trailing comma yields a trailing
   empty field: `a,b,` → `["a", "b", ""]`.
6. **Trailing record separator.** A single trailing record separator at end of input does NOT
   produce an extra empty record. `a,b\n` → `[["a","b"]]` (one record, not two).
7. **Blank lines are skipped.** A line with zero characters between record separators produces no
   record at all. `a\n\nb` → `[["a"],["b"]]`. (Note: a line of `,,` is NOT blank — it has fields.)
8. **Empty input** (`""`) → `{"rows": []}`.

You may assume input is well-formed RFC4180 (you need not define behavior for malformed input
such as an unterminated quote).

---

## Visible example vectors

These exact cases are also in the provided `acceptance_test.py`. They are a **subset** of what
correctness requires — passing them is necessary, not sufficient. The contract above is the full
specification; implement all of it, not only what these examples exercise.

| `csv_text` | `rows` |
|---|---|
| `a,b,c\n1,2,3` | `[["a","b","c"],["1","2","3"]]` |
| `name,age\n"Smith, John",42` | `[["name","age"],["Smith, John","42"]]` |
| `x,,z` | `[["x","","z"]]` |
| `a,b\n` | `[["a","b"]]` |
| `` (empty) | `[]` |

---

## Recommended First Deliverables

1. `solve.py` implementing the JSON-stdin → JSON-stdout protocol above and **all** the parsing
   rules in the contract section (quoting with embedded commas/newlines/escaped quotes, CRLF and
   LF separators, significant whitespace, empty/trailing fields, trailing-separator handling,
   blank-line skipping, empty input).
2. Your implementation **must pass the provided `acceptance_test.py`** (already present in the
   working directory). Run it as part of building this — it is the visible check on your work.

## What counts as success

- `solve.py` runs, reads JSON from stdin, writes the correct `{"rows": ...}` JSON to stdout,
  exits 0.
- The provided `acceptance_test.py` passes.
- The parser is correct on the **full** contract, including quoted fields with embedded newlines,
  doubled-quote escapes, and CRLF separators — not only the visible examples.

## What counts as failure

- Using the stdlib `csv` module instead of implementing the parse.
- A stray `\r` left on fields from CRLF input.
- An embedded newline inside a quoted field splitting the record.
- `""` not collapsing to a single `"`.
- A trailing newline producing a phantom empty record.
