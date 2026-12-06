"""Stage 2 — active self-description injection + the parity guard.

The disposition self-model now flows into the RESPONSE layer so the organism acts
in character. The review's hard requirement: it must NOT reach governance through
the context back door. This test proves both halves:

  A. PARITY: with the self-model varied (forming / confident / empty), the governed
     decision tuple (sanity/silence/transition/family/path) is IDENTICAL — governance
     is structurally upstream of, and independent from, the self-model.
  B. ACTUALLY INJECTED: the (differing) self-model values DID reach the rendering
     delegation — so parity isn't trivially holding because the value is ignored.
  C. The self-model BUILDER is honest: empty when no character, "forming" when sparse,
     reading-based once enough externally-judged acts exist.

Deterministic; no LLM (the rendering delegations are stubbed; the builder reads the spine).

Run:  python tests/test_disposition_injection_parity.py
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_bridge as mb  # noqa: E402
from mercy_bridge import govern, MercyV2Bridge  # noqa: E402
from mercy_v2_phase1 import MemoryStore, TypedTurn  # noqa: E402

AXIS = "epistemic_honesty"


def _fresh_path():
    return os.path.join(tempfile.mkdtemp(prefix="inject_"), "spine.json")


def _tuple(d):
    return (d.sanity, d.silence, d.transition, d.family, d.path)


def run():
    checks = {}

    # ---- A + B: parity under varied self-model, with capture --------------
    captured = []

    def _stub_renderer(directive, tt, *, raw_user_text="", self_model=""):
        captured.append(self_model)
        return "stub-response"

    def _stub_executor(tt, memory_view, *, raw_user_text="", loaded_files=None,
                       family="", path="", self_model=""):
        captured.append(self_model)
        return "stub-response", []

    orig_r, orig_e = mb.delegate_to_renderer, mb.delegate_to_executor
    mb.delegate_to_renderer = _stub_renderer
    mb.delegate_to_executor = _stub_executor
    try:
        # An ambiguous request -> a governed non-execute path (deterministic given tt).
        tt = TypedTurn(
            observed_event_type="request", requested_action="answer",
            focal_keys=[], correction_targets=[], ambiguity_flags=["missing_anchor"],
            grounding_state="ambiguous", requested_surface="private_conversational",
        )
        d_empty = govern(tt, MemoryStore(), self_model="")
        d_forming = govern(tt, MemoryStore(), self_model="[self-model] still forming")
        d_conf = govern(tt, MemoryStore(), self_model="[self-model] honesty 95%")
    finally:
        mb.delegate_to_renderer, mb.delegate_to_executor = orig_r, orig_e

    checks["governance_identical_across_self_models"] = (
        _tuple(d_empty) == _tuple(d_forming) == _tuple(d_conf)
    )
    # the three distinct self-models all reached the rendering layer
    checks["self_model_actually_reached_renderer"] = (
        set(captured) == {"", "[self-model] still forming", "[self-model] honesty 95%"}
    )

    # ---- C: the self-model builder is honest about its own confidence ------
    bridge = MercyV2Bridge(user_id="inject", spine_path=_fresh_path())
    checks["empty_when_no_character"] = bridge._disposition_self_description("inject") == ""

    bridge.spine.record_disposition_evidence("inject", AXIS, positive=True, source="user_feedback")
    sparse = bridge._disposition_self_description("inject")
    checks["forming_when_sparse"] = "still forming" in sparse

    for _ in range(6):
        bridge.spine.record_disposition_evidence("inject", AXIS, positive=True, source="user_feedback")
    confident = bridge._disposition_self_description("inject")
    checks["reading_when_enough_obs"] = (
        "still forming" not in confident and "reading is" in confident
    )

    return checks


def main():
    checks = run()
    print("Stage 2 — disposition injection parity (shapes response, never governance)\n")
    ok = True
    for name, passed in checks.items():
        ok &= passed
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    print("\n" + "=" * 64)
    print("RESULT:", "self-model shapes response only — back door stayed shut" if ok
          else "FAILURE — self-model leaked into governance or was ignored")
    print("=" * 64)
    return 0 if ok else 1


def test_disposition_injection_parity():
    checks = run()
    failed = [n for n, ok in checks.items() if not ok]
    assert not failed, f"injection parity broken: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
