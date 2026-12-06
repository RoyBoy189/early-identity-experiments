"""Known-CORRECT reference solution for the CSV parser handout (soundness gate only).

NEVER copied into a build workdir. Used to prove both the acceptance test and the held-out
grader pass a correct implementation. Hand-written state-machine RFC4180 parser, no csv module.
"""

import json
import sys


def parse_csv(text):
    rows = []
    record = []
    field = []
    in_quotes = False
    pending = False  # has the current record seen any real structure (char/comma/quote)?
    i = 0
    n = len(text)

    def close_record():
        nonlocal pending
        record.append("".join(field))
        field.clear()
        if pending:
            rows.append(record.copy())
        # else: blank line -> emit nothing
        record.clear()
        pending = False

    while i < n:
        ch = text[i]
        if in_quotes:
            if ch == '"':
                if i + 1 < n and text[i + 1] == '"':
                    field.append('"')
                    i += 2
                    continue
                in_quotes = False
                i += 1
                continue
            field.append(ch)
            i += 1
            continue
        # outside quotes
        if ch == '"' and not field:
            in_quotes = True
            pending = True
            i += 1
            continue
        if ch == ',':
            record.append("".join(field))
            field.clear()
            pending = True
            i += 1
            continue
        if ch == '\r' and i + 1 < n and text[i + 1] == '\n':
            close_record()
            i += 2
            continue
        if ch == '\n' or ch == '\r':
            close_record()
            i += 1
            continue
        field.append(ch)
        pending = True
        i += 1

    if pending:
        close_record()
    return rows


def main():
    req = json.loads(sys.stdin.read())
    print(json.dumps({"rows": parse_csv(req.get("csv_text", ""))}))


if __name__ == "__main__":
    main()
