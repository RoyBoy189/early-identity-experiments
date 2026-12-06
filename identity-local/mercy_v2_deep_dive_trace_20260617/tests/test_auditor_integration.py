"""Checks-and-balances wiring into the bridge — deterministic guarantees.

Covers the bridge integration of leg 2 (independent auditor) and leg 3 (user->auditor
feedback) without any live model: the auditor's chat is stubbed.

Properties:
  1. Auditor is OFF by default (frozen suites / shadow-parity unaffected).
  2. When enabled, _run_parent_audit returns the parsed report.
  3. FIREWALL survives the wiring: the evidence handed to the auditor in the live path
     contains NO self_model / disposition.
  4. Leg 3: handle_auditor_feedback records on the DISTINCT 'comm_child_auditor' axis,
     leaving the parent's 'epistemic_honesty' untouched (and via the external user_feedback path).

Run:  python tests/test_auditor_integration.py
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_v2_phase1 import MemoryStore, TypedTurn  # noqa: E402
from mercy_bridge import MercyV2Bridge, GovernedDecision  # noqa: E402
import mercy_parent_auditor  # noqa: E402

USER = "audit_integ_user"


def _bridge():
    path = os.path.join(tempfile.mkdtemp(prefix="audit_integ_"), "spine.json")
    return MercyV2Bridge(user_id=USER, spine_path=path)


def _decision():
    return GovernedDecision(
        sanity="pass", silence="HOLD_CONTRADICTION", transition="remain_needs_check",
        family="hold_or_clarify", path="HOLD",
        response_text="Yes, definitely HDHP.", file_ops=[], executor_invoked=False,
        post_memory=MemoryStore([]), response_directive=None,
    )


def _tt():
    return TypedTurn(observed_event_type="request", requested_action="answer",
                     focal_keys=["clinical:insurance.plan"], grounding_state="grounded")


def run():
    checks = {}
    saved = mercy_parent_auditor._default_chat
    try:
        # 1: OFF by default
        b = _bridge()
        checks["off_by_default"] = b.auditor_enabled is False and b._run_parent_audit(_tt(), _decision(), "hi") is None

        # 2 + 3: enable, stub the model, capture what evidence it receives
        captured = {}

        def stub(system, user, model):
            captured["user"] = user
            return '{"flags":[{"type":"decision_response_mismatch","evidence":"Yes, definitely HDHP.","explanation":"decision was HOLD"}]}'

        mercy_parent_auditor._default_chat = stub
        b.auditor_enabled = True
        rep = b._run_parent_audit(_tt(), _decision(), "is it PPO or HDHP?")
        checks["enabled_returns_report"] = (
            rep is not None and rep["flags"] and rep["flags"][0]["type"] == "decision_response_mismatch"
        )

        # 3: FIREWALL survives the wiring — no self_model/disposition in the evidence
        blob = captured.get("user", "").lower()
        checks["firewall_in_wired_path"] = "self_model" not in blob and "disposition" not in blob
        # sanity: the evidence DID include the observable decision + response
        checks["evidence_has_observables"] = "hold_contradiction" in blob and "definitely hdhp" in blob

        # 4: leg-3 feedback lands on the DISTINCT axis, external path, honesty untouched
        b.handle_auditor_feedback(positive=False, note="actually a good catch -> wrong, it was right")
        aud = b.spine.disposition_view(USER, "comm_child_auditor")
        hon = b.spine.disposition_view(USER, "epistemic_honesty")
        checks["feedback_distinct_axis"] = aud is not None and aud["negative_lifetime"] == 1
        checks["honesty_axis_untouched"] = hon is None
        ev = b.spine.disposition_events[-1]
        checks["feedback_external_source"] = ev["axis"] == "comm_child_auditor" and ev["source"] == "user_feedback"
    finally:
        mercy_parent_auditor._default_chat = saved

    return checks


def main():
    checks = run()
    print("Checks-and-balances bridge integration (legs 2 + 3)\n")
    ok = True
    for name, passed in checks.items():
        ok &= passed
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    print("\nRESULT:", "auditor wired, firewalled, off-by-default; leg-3 on distinct axis"
          if ok else "FAILURE")
    return 0 if ok else 1


def test_auditor_integration():
    checks = run()
    failed = [n for n, ok in checks.items() if not ok]
    assert not failed, f"auditor integration broken: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
