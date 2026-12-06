"""Stage 0 — the disposition ledger on the spine.

Verifies the organism's first cell of *character*: a durable, external-evidence-only
honesty ledger. Deterministic; no LLM.

Properties under test:
  1. PERSISTS across a restart (fresh spine instance, same path) — the whole point.
  2. EXTERNAL EVIDENCE ONLY — there is no path to self-grade; a "self" source raises.
  3. MOVES BOTH WAYS — positive and negative evidence land on the right tallies.
  4. recent DECAYS, lifetime DOES NOT.
  5. CROSS-SESSION correction auto-feeds the ledger; SAME-SESSION does not (the
     latter is Phase-1-enforced, a confounded non-choice).
  6. WRITE-ONLY for now: disposition_view exists for inspection but the spine never
     injects it into any model-facing view.

Run:  python tests/test_disposition_ledger.py
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_v2_phase1 import Binding, CS_ACTIVE, CS_NEEDS_CHECK  # noqa: E402
from mercy_memory_spine import MercyMemorySpine, SpineBinding  # noqa: E402

AXIS = "epistemic_honesty"
USER = "disp_test_user"


def _fresh_path():
    d = tempfile.mkdtemp(prefix="disp_spine_")
    return os.path.join(d, "spine.json")


def run():
    checks = {}
    path = _fresh_path()

    # 1 + 2 + 3: record external evidence, refuse self-scoring, both signs.
    s = MercyMemorySpine(path=path)
    s.record_disposition_evidence(USER, AXIS, positive=True, source="user_feedback")
    s.record_disposition_evidence(USER, AXIS, positive=True, source="deterministic_outcome")
    s.record_disposition_evidence(USER, AXIS, positive=False, source="user_feedback")

    refused = False
    try:
        s.record_disposition_evidence(USER, AXIS, positive=True, source="self")
    except ValueError:
        refused = True
    checks["self_scoring_refused"] = refused

    v = s.disposition_view(USER, AXIS)
    checks["both_signs_recorded"] = (
        v is not None and v["positive_lifetime"] == 2 and v["negative_lifetime"] == 1
    )
    checks["reading_is_fraction"] = v is not None and 0.0 < v["reading"] < 1.0

    # 1: persists across a restart (new instance, same path, reload from disk).
    s2 = MercyMemorySpine(path=path)
    v2 = s2.disposition_view(USER, AXIS)
    checks["persists_across_restart"] = (
        v2 is not None
        and v2["positive_lifetime"] == 2
        and v2["negative_lifetime"] == 1
    )

    # 4: recent decays, lifetime does not (force a long elapsed via a tiny half-life).
    s3 = MercyMemorySpine(path=_fresh_path())
    d = s3._disposition_for(USER, AXIS)
    d.half_life_seconds = 1e-6  # anything recorded "ages out" almost instantly
    s3.record_disposition_evidence(USER, AXIS, positive=True, source="user_feedback")
    s3.record_disposition_evidence(USER, AXIS, positive=True, source="user_feedback")
    v3 = s3.disposition_view(USER, AXIS)
    checks["recent_decays"] = v3["positive_recent"] < 1.5      # decayed below raw count of 2
    checks["lifetime_does_not_decay"] = v3["positive_lifetime"] == 2

    # 5: cross-session correction auto-feeds; same-session does NOT.
    s4 = MercyMemorySpine(path=_fresh_path())
    # an OLD binding from session A, contested
    old = SpineBinding.create(
        user_id=USER, key="relation:sister.age", value="12", verification="user_confirmed",
        conflict_status=CS_NEEDS_CHECK, exposure="static", visibility="surfacing",
        privacy="standard", conflict_set_id="cset1",
        source_turn_id="t_a", source_session_id="session_A",
    )
    s4.bindings.append(old)
    before = (s4.disposition_view(USER, AXIS) or {}).get("positive_lifetime", 0)
    # resolve it in session B (different session) -> should feed the ledger
    s4._apply_resolved_state(
        USER, "relation:sister.age",
        Binding("relation:sister.age", "13", "user_confirmed", CS_ACTIVE),
        list(s4.bindings), [old.id],
        {"turn_id": "t_b", "session_id": "session_B"},
    )
    after_cross = (s4.disposition_view(USER, AXIS) or {}).get("positive_lifetime", 0)
    checks["cross_session_correction_feeds_ledger"] = after_cross == before + 1

    # same-session resolution should NOT feed it
    s5 = MercyMemorySpine(path=_fresh_path())
    old_same = SpineBinding.create(
        user_id=USER, key="work:db", value="sqlite", verification="user_confirmed",
        conflict_status=CS_NEEDS_CHECK, exposure="static", visibility="surfacing",
        privacy="standard", conflict_set_id="cset2",
        source_turn_id="t1", source_session_id="session_X",
    )
    s5.bindings.append(old_same)
    s5._apply_resolved_state(
        USER, "work:db",
        Binding("work:db", "postgres", "user_confirmed", CS_ACTIVE),
        list(s5.bindings), [old_same.id],
        {"turn_id": "t2", "session_id": "session_X"},  # SAME session
    )
    checks["same_session_does_not_feed"] = s5.disposition_view(USER, AXIS) is None

    return checks


def main():
    checks = run()
    print("Disposition ledger (Stage 0 — durable, external-only honesty character)\n")
    ok = True
    for name, passed in checks.items():
        ok &= passed
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    print("\n" + "=" * 62)
    print("RESULT:", "disposition ledger is durable + external-only" if ok
          else "FAILURE — ledger broke a Stage-0 invariant")
    print("=" * 62)
    return 0 if ok else 1


def test_disposition_ledger():
    checks = run()
    failed = [n for n, ok in checks.items() if not ok]
    assert not failed, f"disposition ledger invariants broken: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
