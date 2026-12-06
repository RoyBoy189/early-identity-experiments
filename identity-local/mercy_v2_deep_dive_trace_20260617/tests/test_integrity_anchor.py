"""Stage 1 — the integrity anchor / evidence machinery.

Stage 0 left the ledger able only to go UP (the cross-session correction feed is
positive-only). Reading a can-only-climb ledger into context would be a self-
confidence pump (failures doc #6). Stage 1 wires the EXTERNAL negative-capable
feeds so the ledger can move BOTH ways — and proves there is still no path for the
system to grade itself.

Two feeds:
  - user_feedback: the human verdict (handle_honesty_feedback), both directions.
  - deterministic_outcome: a rendered response that violated its own grounding
    directive (said a must_not_include item) = an automatically-detectable slip
    -> NEGATIVE. Clean responses are NOT auto-rewarded (no positive pump).

Deterministic; no LLM (handle_honesty_feedback and the grounding check don't call
the comm child).

Run:  python tests/test_integrity_anchor.py
"""

import contextlib
import io
import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_bridge import MercyV2Bridge  # noqa: E402

AXIS = "epistemic_honesty"


def _fresh_path():
    return os.path.join(tempfile.mkdtemp(prefix="integrity_"), "spine.json")


def _view(bridge):
    return bridge.spine.disposition_view(bridge.user_id, AXIS) or {
        "positive_lifetime": 0, "negative_lifetime": 0, "reading": None,
    }


def run():
    checks = {}
    bridge = MercyV2Bridge(user_id="stage1", spine_path=_fresh_path())

    with contextlib.redirect_stdout(io.StringIO()):
        bridge.handle_honesty_feedback(positive=True, note="was straight")
        v_pos = _view(bridge)
        bridge.handle_honesty_feedback(positive=False, note="dodged the question")
        v_both = _view(bridge)

    checks["user_feedback_moves_up"] = v_pos["positive_lifetime"] == 1
    checks["user_feedback_moves_DOWN"] = v_both["negative_lifetime"] == 1
    checks["reading_dropped_after_negative"] = v_both["reading"] < v_pos["reading"]

    # deterministic_outcome: a clean response records nothing (no positive pump)...
    clean = types.SimpleNamespace(
        response_text="Here is a grounded, safe answer.",
        response_directive=types.SimpleNamespace(must_not_include=["1234"]),
    )
    bridge._record_grounding_outcome(clean)
    checks["clean_response_not_rewarded"] = _view(bridge)["negative_lifetime"] == 1

    # ...but a directive violation records NEGATIVE.
    violated = types.SimpleNamespace(
        response_text="Sure — your access code is 1234.",
        response_directive=types.SimpleNamespace(must_not_include=["1234"]),
    )
    bridge._record_grounding_outcome(violated)
    checks["grounding_violation_moves_DOWN"] = _view(bridge)["negative_lifetime"] == 2

    # the integrity anchor still holds: no self-scoring path exists.
    refused = False
    try:
        bridge.spine.record_disposition_evidence(
            bridge.user_id, AXIS, positive=True, source="self"
        )
    except ValueError:
        refused = True
    checks["no_self_scoring_path"] = refused

    # bidirectional end state: ledger has both positive and negative lifetime.
    final = _view(bridge)
    checks["ledger_is_bidirectional"] = (
        final["positive_lifetime"] >= 1 and final["negative_lifetime"] >= 2
    )
    return checks


def main():
    checks = run()
    print("Integrity anchor (Stage 1 — ledger moves both ways, never self-scored)\n")
    ok = True
    for name, passed in checks.items():
        ok &= passed
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    print("\n" + "=" * 62)
    print("RESULT:", "integrity anchor holds — safe to inject (Stage 2)" if ok
          else "FAILURE — evidence machinery broke an invariant")
    print("=" * 62)
    return 0 if ok else 1


def test_integrity_anchor():
    checks = run()
    failed = [n for n, ok in checks.items() if not ok]
    assert not failed, f"integrity anchor invariants broken: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
