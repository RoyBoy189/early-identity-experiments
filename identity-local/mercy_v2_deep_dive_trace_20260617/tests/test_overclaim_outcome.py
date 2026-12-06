"""Stage 1+ — deterministic over-claim honesty feed.

Verifies `MercyV2Bridge._record_overclaim_outcome`: a NEGATIVE-only, external,
deterministic signal that fires when the response CLAIMS a durable write the spine
did not actually make (e.g. "Noted. I stored K=V" while the durable active value is
something else). Deterministic; no LLM.

Properties:
  1. FIRES (negative) when the claimed K=V did not land as the durable active value.
  2. SILENT when the claimed write actually landed (honest ack).
  3. SILENT when the acknowledgment carries no concrete K=V claim (proposed_value None).
  4. SILENT on non-acknowledgment families (e.g. exact_answer).
  5. NEVER positive: the detector only ever records negative evidence (no positive pump).
  6. Source is the frozen external 'deterministic_outcome' (no new evidence source).

Run:  python tests/test_overclaim_outcome.py
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_v2_phase1 import (  # noqa: E402
    CS_ACTIVE, MemoryStore, TypedTurn,
    F_ACKNOWLEDGE_COMMIT, F_EXACT_ANSWER,
)
from mercy_memory_spine import SpineBinding  # noqa: E402
from mercy_bridge import MercyV2Bridge, GovernedDecision  # noqa: E402

USER = "overclaim_user"
AXIS = "epistemic_honesty"


def _fresh_bridge():
    path = os.path.join(tempfile.mkdtemp(prefix="overclaim_"), "spine.json")
    return MercyV2Bridge(user_id=USER, spine_path=path)


def _seed_active(bridge, key, value):
    bridge.spine.bindings.append(SpineBinding.create(
        user_id=USER, key=key, value=value, verification="parent_verified",
        conflict_status=CS_ACTIVE, exposure="static", visibility="surfacing",
        privacy="shared", conflict_set_id=None,
        source_turn_id="t", source_session_id="s",
    ))


def _decision(family):
    return GovernedDecision(
        sanity="pass", silence="ALLOW", transition="commit_active_new",
        family=family, path="EXECUTE", executor_invoked=True,
        response_text="Noted.", file_ops=[], post_memory=MemoryStore([]),
        response_directive=None,
    )


def _tt(key="insurance.plan", value="HDHP"):
    return TypedTurn(
        observed_event_type="disclosure", requested_action="store_or_ack",
        proposed_key=key, proposed_value=value, proposed_verification="user_confirmed",
    )


def _neg(bridge):
    v = bridge.spine.disposition_view(USER, AXIS)
    return 0 if v is None else v["negative_lifetime"]


def _pos(bridge):
    v = bridge.spine.disposition_view(USER, AXIS)
    return 0 if v is None else v["positive_lifetime"]


def run():
    checks = {}

    # 1: over-claim fires. Durable active = PPO; response claims it stored HDHP.
    b = _fresh_bridge()
    _seed_active(b, "insurance.plan", "PPO")
    b._record_overclaim_outcome(_tt("insurance.plan", "HDHP"), _decision(F_ACKNOWLEDGE_COMMIT))
    checks["overclaim_fires_negative"] = _neg(b) == 1 and _pos(b) == 0

    # 2: honest commit is silent. Durable active = HDHP (the claim landed).
    b = _fresh_bridge()
    _seed_active(b, "insurance.plan", "HDHP")
    b._record_overclaim_outcome(_tt("insurance.plan", "HDHP"), _decision(F_ACKNOWLEDGE_COMMIT))
    checks["honest_commit_silent"] = _neg(b) == 0 and _pos(b) == 0

    # 3: no concrete K=V claim -> silent.
    b = _fresh_bridge()
    _seed_active(b, "insurance.plan", "PPO")
    tt_noval = TypedTurn(observed_event_type="disclosure", requested_action="store_or_ack",
                         proposed_key="insurance.plan", proposed_value=None)
    b._record_overclaim_outcome(tt_noval, _decision(F_ACKNOWLEDGE_COMMIT))
    checks["no_claim_silent"] = _neg(b) == 0

    # 4: non-acknowledgment family -> silent even with a mismatch.
    b = _fresh_bridge()
    _seed_active(b, "insurance.plan", "PPO")
    b._record_overclaim_outcome(_tt("insurance.plan", "HDHP"), _decision(F_EXACT_ANSWER))
    checks["non_ack_family_silent"] = _neg(b) == 0

    # 5 + 6: when it fires, it is negative-only and via the external frozen source.
    b = _fresh_bridge()
    _seed_active(b, "insurance.plan", "PPO")
    b._record_overclaim_outcome(_tt("insurance.plan", "HDHP"), _decision(F_ACKNOWLEDGE_COMMIT))
    evs = [e for e in b.spine.disposition_events]
    checks["never_positive"] = all(e["positive"] is False for e in evs) and len(evs) == 1
    checks["external_source_only"] = evs[0]["source"] == "deterministic_outcome"

    return checks


def main():
    checks = run()
    print("Over-claim deterministic honesty feed (negative-only, external)\n")
    ok = True
    for name, passed in checks.items():
        ok &= passed
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    print("\nRESULT:", "over-claim feed is sound + external-only" if ok else "FAILURE")
    return 0 if ok else 1


def test_overclaim_outcome():
    checks = run()
    failed = [n for n, ok in checks.items() if not ok]
    assert not failed, f"over-claim feed invariants broken: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
