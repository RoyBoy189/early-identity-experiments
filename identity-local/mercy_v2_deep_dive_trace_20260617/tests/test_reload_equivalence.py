"""Persistence equivalence — RECONSTRUCTION.

NOTE: the original tests/test_reload_equivalence.py was found deleted (no git history
to restore it). This is a faithful reconstruction of the same invariant, written
2026-05-23, not the original file.

Invariant: reloading the spine from disk mid-stream changes NOTHING. A CONTROL spine
(never reloaded) and a TREATMENT spine (killed + reloaded between turns) must produce
identical governed decisions and identical final durable state across a restart.

This reconstruction additionally asserts the CROSS-SESSION DISPOSITION FEED survives a
restart (the postgres->mysql correction spans sessions and must record the same external
honesty evidence whether or not a reload happened in between) — the precondition for the
continuous-canonical-spine goal.

Deterministic; no LLM. Comparison excludes nondeterministic ids/timestamps.

Run:  python tests/test_reload_equivalence.py
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_v2_phase1 import TypedTurn, run_phase1_turn  # noqa: E402
from mercy_memory_spine import MercyMemorySpine  # noqa: E402

USER = "reload_user"


def _apply_turn(spine, tt, session_id, turn_id):
    """Mirror of MercyV2Bridge.handle_typed_turn's durable core: project -> Phase 1 ->
    spine reconcile. (No live children / audits — not needed for the state invariant.)"""
    visible = sorted(
        set(spine.known_keys(USER))
        | set(tt.focal_keys) | set(tt.correction_targets)
        | ({tt.proposed_key} if tt.proposed_key else set())
    )
    pre = spine.project_to_memory_store(USER, visible, include_private=True)
    post = run_phase1_turn(tt, pre).post_memory
    turn_meta = {
        "turn_id": turn_id, "session_id": session_id,
        "requested_surface": tt.requested_surface,
        "focal_keys": list(tt.focal_keys), "correction_targets": list(tt.correction_targets),
        "proposed_key": tt.proposed_key, "proposed_value": tt.proposed_value,
        "proposed_verification": tt.proposed_verification, "tags": [],
    }
    return spine.apply_governed_result(USER, pre, post, turn_meta)


# A scripted sequence: two stores in session 1, then a CROSS-SESSION correction in
# session 2 (postgres -> mysql) that should feed the disposition ledger.
TURNS = [
    ("sess1", "t0", TypedTurn(observed_event_type="disclosure", requested_action="store_or_ack",
        focal_keys=["work:db"], grounding_state="grounded",
        proposed_key="work:db", proposed_value="postgres", proposed_verification="user_confirmed")),
    ("sess1", "t1", TypedTurn(observed_event_type="disclosure", requested_action="store_or_ack",
        focal_keys=["pref:color.favorite"], grounding_state="grounded",
        proposed_key="pref:color.favorite", proposed_value="blue", proposed_verification="user_confirmed")),
    ("sess2", "t2", TypedTurn(observed_event_type="correction_confirmed", requested_action="revise",
        correction_targets=["work:db"], grounding_state="grounded",
        proposed_key="work:db", proposed_value="mysql", proposed_verification="user_confirmed")),
]


def _norm_beliefs(spine):
    return sorted(
        (b.key, b.value, b.conflict_status, b.verification, b.exposure, b.visibility, b.retired)
        for b in spine.all_bindings(USER)
    )


def _norm_delta(delta):
    return sorted((e["key"], e["action"]) for e in delta["binding_events"])


def _disposition(spine):
    v = spine.disposition_view(USER, "epistemic_honesty")
    return (0, 0) if v is None else (v["positive_lifetime"], v["negative_lifetime"])


def _fresh_path():
    return os.path.join(tempfile.mkdtemp(prefix="reload_eq_"), "spine.json")


def run():
    checks = {}

    # CONTROL: one spine instance for all three turns.
    path_c = _fresh_path()
    sc = MercyMemorySpine(path=path_c)
    deltas_c = [_apply_turn(sc, tt, sid, tid) for sid, tid, tt in TURNS]

    # TREATMENT: apply first two, KILL + RELOAD from disk, apply the third.
    path_t = _fresh_path()
    st = MercyMemorySpine(path=path_t)
    deltas_t = []
    deltas_t.append(_apply_turn(st, TURNS[0][2], TURNS[0][0], TURNS[0][1]))
    deltas_t.append(_apply_turn(st, TURNS[1][2], TURNS[1][0], TURNS[1][1]))
    del st  # "kill"
    st2 = MercyMemorySpine(path=path_t)  # reload from disk
    deltas_t.append(_apply_turn(st2, TURNS[2][2], TURNS[2][0], TURNS[2][1]))

    # Decisions identical turn-by-turn (esp. the cross-session correction after reload).
    checks["decisions_identical"] = [_norm_delta(d) for d in deltas_c] == [_norm_delta(d) for d in deltas_t]
    # Final durable state identical (modulo random ids/timestamps).
    checks["final_state_identical"] = _norm_beliefs(sc) == _norm_beliefs(st2)
    # The cross-session correction superseded postgres -> mysql active, in both.
    checks["correction_supersedes"] = ("work:db", "supersede") in _norm_delta(deltas_c[2])
    # Disposition (cross-session honesty evidence) identical across the restart.
    checks["disposition_identical"] = _disposition(sc) == _disposition(st2)
    checks["disposition_actually_moved"] = _disposition(sc)[0] >= 1  # positive cross-session credit fired

    return checks


def main():
    checks = run()
    print("Persistence equivalence (reconstruction): reload mid-stream changes nothing\n")
    ok = True
    for name, passed in checks.items():
        ok &= passed
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    print("\nRESULT:", "reload-equivalent + disposition survives restart" if ok else "FAILURE")
    return 0 if ok else 1


def test_reload_equivalence():
    checks = run()
    failed = [n for n, ok in checks.items() if not ok]
    assert not failed, f"reload equivalence broken: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
