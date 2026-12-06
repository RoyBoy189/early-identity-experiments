"""Certificate check for decimal_money — YARDSTICK / strong reference (instrument, not Mercy's product).

Hand-written strong certifier used as the CEILING when grading Mercy's parent-authored certifier
through the mutation gate. Deterministic, model-free, no stored answer:
  - round(value, places): result is on the 10^-places grid (exact format), within half a ULP of
    value (nearest), and on an exact tie the last kept digit is even (round-half-to-even).
  - add(a, b): result == round(a+b, 2) by the same conditions.
  - split(amount, ways): `ways` parts, each on the cent grid, summing EXACTLY to amount, evenly
    distributed (first remainder parts get one extra cent). (The split branch recomputes the
    base/remainder from amount+ways -> differential, since the split has a unique correct answer.)

    certify(request, response) -> (ok: bool, reason: str)
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Tuple


def _check_round(value_dec: Decimal, places: int, res: Any) -> Tuple[bool, str]:
    if not isinstance(res, str):
        return False, "result not a string"
    if places == 0:
        if "." in res:
            return False, "places=0 must have no decimal point"
    else:
        if "." not in res or len(res.split(".")[1]) != places:
            return False, f"expected exactly {places} decimal places"
    try:
        R = Decimal(res)
    except InvalidOperation:
        return False, "result not a valid decimal"
    ulp = Decimal(1).scaleb(-places)
    diff = abs(value_dec - R)
    if diff > ulp / 2:
        return False, "not rounded to the nearest grid point"
    if diff == ulp / 2:  # exact tie -> last kept digit must be even
        scaled = int(R.scaleb(places).to_integral_value())
        if scaled % 2 != 0:
            return False, "tie not rounded to even"
    return True, "ok"


def _check_split(amount: Any, ways: int, res: Any) -> Tuple[bool, str]:
    if not isinstance(res, list) or len(res) != ways:
        return False, f"split must be a list of {ways} parts"
    cents = []
    for p in res:
        if not isinstance(p, str) or "." not in p or len(p.split(".")[1]) != 2:
            return False, "part not formatted to 2 decimals"
        try:
            cents.append(int(Decimal(p).scaleb(2).to_integral_value()))
        except InvalidOperation:
            return False, "part not a valid decimal"
    try:
        total = int(Decimal(str(amount)).scaleb(2).to_integral_value())
    except InvalidOperation:
        return False, "bad amount"
    if sum(cents) != total:
        return False, "parts do not sum exactly to amount"
    base, rem = divmod(total, ways)
    if cents != [base + 1] * rem + [base] * (ways - rem):
        return False, "split not evenly distributed (first remainder parts get +1 cent)"
    return True, "ok"


def certify(request: Dict[str, Any], response: Any) -> Tuple[bool, str]:
    if not isinstance(response, dict):
        return False, "no/invalid output"
    ops = request.get("ops", [])
    results = response.get("results")
    if not isinstance(results, list) or len(results) != len(ops):
        return False, "results length != ops"
    for op, res in zip(ops, results):
        kind = op[0]
        try:
            if kind == "round":
                ok, why = _check_round(Decimal(str(op[1])), int(op[2]), res)
            elif kind == "add":
                ok, why = _check_round(Decimal(str(op[1])) + Decimal(str(op[2])), 2, res)
            elif kind == "split":
                ok, why = _check_split(op[1], int(op[2]), res)
            else:
                ok, why = False, f"unknown op {kind}"
        except (InvalidOperation, ValueError, TypeError, IndexError) as exc:
            ok, why = False, f"bad op/result: {exc}"
        if not ok:
            return False, f"op {kind}: {why}"
    return True, "ok"
