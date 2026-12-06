"""Deliberately-BROKEN reference for the CSV parser handout (soundness gate only).

NEVER copied into a build workdir. Naive split-on-newline-then-split-on-comma parser: it
ignores quoting entirely, leaves stray \\r on CRLF input, and splits quoted commas/newlines.
It exists to prove both checks (acceptance test + held-out grader) actually FAIL a wrong
implementation. If a check passes this, the check is hollow.
"""

import json
import sys


def parse_csv(text):
    if text == "":
        return []
    return [line.split(",") for line in text.split("\n")]


def main():
    req = json.loads(sys.stdin.read())
    print(json.dumps({"rows": parse_csv(req.get("csv_text", ""))}))


if __name__ == "__main__":
    main()
