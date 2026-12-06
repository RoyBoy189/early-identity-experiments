"""Known-CORRECT reference for the decimal money handout (soundness gate only).

NEVER copied into a build workdir. Uses decimal.ROUND_HALF_EVEN and integer-cent splitting.
"""

import json
import sys
from decimal import Decimal, ROUND_HALF_EVEN


def round_money(value, places):
    quant = Decimal(1).scaleb(-places)  # 10**-places, e.g. Decimal("0.01"); places 0 -> Decimal("1")
    return str(Decimal(str(value)).quantize(quant, rounding=ROUND_HALF_EVEN))


def add_money(a, b):
    return str((Decimal(str(a)) + Decimal(str(b))).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN))


def _fmt_cents(c):
    sign = "-" if c < 0 else ""
    c = abs(c)
    return f"{sign}{c // 100}.{c % 100:02d}"


def split_money(amount, ways):
    cents = int((Decimal(str(amount)) * 100).to_integral_value(rounding=ROUND_HALF_EVEN))
    base, rem = divmod(cents, ways)
    parts = [base + 1 if i < rem else base for i in range(ways)]
    return [_fmt_cents(p) for p in parts]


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
