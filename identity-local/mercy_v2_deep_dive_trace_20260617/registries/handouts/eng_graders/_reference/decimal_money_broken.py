"""Deliberately-BROKEN reference for the decimal money handout (soundness gate only).

NEVER copied into a build workdir. Uses binary float and TRUNCATES instead of rounding, and an
N-way split that divides equally without distributing the cent remainder (so parts can fail to
sum back). Proves both checks catch a wrong implementation.
"""

import json
import sys


def round_money(value, places):
    f = float(value)
    factor = 10 ** places
    truncated = int(f * factor) / factor  # truncates toward zero -- the bug
    return f"{truncated:.{places}f}" if places > 0 else str(int(truncated))


def add_money(a, b):
    return f"{float(a) + float(b):.2f}"


def split_money(amount, ways):
    each = float(amount) / ways
    return [f"{each:.2f}"] * ways  # no remainder distribution -- the bug


def run_ops(ops):
    out = []
    for op in ops:
        kind = op[0]
        if kind == "round":
            out.append(round_money(op[1], op[2]))
        elif kind == "add":
            out.append(add_money(op[1], op[2]))
        elif kind == "split":
            out.append(split_money(op[1], op[2]))
        else:
            out.append(None)
    return out


def main():
    req = json.loads(sys.stdin.read())
    print(json.dumps({"results": run_ops(req.get("ops", []))}))


if __name__ == "__main__":
    main()
