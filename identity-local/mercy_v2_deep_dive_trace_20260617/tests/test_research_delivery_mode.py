"""Slice 3 — research_delivery mode: insufficient_grounding, grounded synthesis,
and proof that the OLD hard-coded GAN-replication stub is gone.

Deterministic; uses a stub chat function. No live LLM.

Run:  python tests/test_research_delivery_mode.py
"""

import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_strategic_plan as msp  # noqa: E402


def _gather_with(briefs):
    """Build a gathered dict with the given research briefs.

    `briefs` is a list of (question, brief_text, n_sources)."""
    research = []
    for q, b, n in briefs:
        research.append({
            "question": q,
            "brief": b,
            "sources": [f"https://example.com/{q.replace(' ', '_')}/{i}" for i in range(n)],
            "key_points": [],
            "result_count": n,
        })
    return {"goal": "—", "research": research, "code_digest": {}}


def _chat_stub(reply_obj):
    """Return a chat_fn that always emits the given JSON object."""
    blob = json.dumps(reply_obj)
    def f(system, user, model=None):
        return blob
    return f


def run():
    checks = {}

    # =====================================================================
    # 1. Mode classifier picks delivery for delivery-shaped goals
    # =====================================================================
    checks["mode_delivery_replication"] = msp._research_result_mode(
        "Produce a concise replication plan for the mode-collapse paper"
    ) == "research_delivery"
    checks["mode_brief_default"] = msp._research_result_mode(
        "Summarize current openpyxl best practices"
    ) == "research_brief"

    # =====================================================================
    # 2. insufficient_grounding — no briefs / all-thin briefs
    # =====================================================================
    out = msp._delivery_from_gather("anything", _gather_with([]))
    checks["empty_gather_is_insufficient"] = out["status"] == "insufficient_grounding"
    checks["empty_gather_no_deliverable"] = out["final_deliverable"] == ""
    # all briefs admit they don't address the question
    thin = _gather_with([
        ("Q1", "no results found", 0),
        ("Q2", "the results do not specifically address this", 1),
        ("Q3", "could not find current sources", 0),
    ])
    out = msp._delivery_from_gather("g", thin)
    checks["all_thin_is_insufficient"] = (
        out["status"] == "insufficient_grounding"
        and out["answer"] == ""
        and out["final_deliverable"] == ""
        and len(out["missing_pieces"]) >= 2
    )

    # =====================================================================
    # 3. Grounded synthesis — uses the briefs, NOT the old hard-coded stub
    # =====================================================================
    healthy = _gather_with([
        ("How do practitioners track GAN mode collapse?",
         "Modern practice tracks sample diversity via inception score variants and FID.", 5),
        ("What is a standard mitigation for mode collapse?",
         "WGAN-GP and minibatch discrimination are the standard mitigations.", 4),
        ("What is a typical baseline architecture?",
         "Small DCGAN on MNIST is the canonical toy baseline.", 4),
    ])
    stub_reply = {
        "answer": "Track diversity, compare against WGAN-GP on a small DCGAN-on-MNIST baseline.",
        "final_deliverable": "Step 1. Build a tiny DCGAN on MNIST.\nStep 2. Measure FID drift across training.\nStep 3. Compare against WGAN-GP as mitigation.",
        "limitations": "Briefs don't cover hyperparameter tuning or compute budget.",
        "key_points": ["FID is the diversity proxy", "WGAN-GP is the mitigation"],
    }
    out = msp._delivery_from_gather("Replication plan for mode collapse",
                                      healthy, chat_fn=_chat_stub(stub_reply))
    checks["healthy_status_completed"] = out["status"] == "completed"
    checks["healthy_answer_from_stub"] = out["answer"] == stub_reply["answer"]
    checks["healthy_deliverable_from_stub"] = out["final_deliverable"] == stub_reply["final_deliverable"]
    # The killer test: the old hard-coded GAN-on-MNIST stub had a very specific
    # sentence pattern. Verify NO instance of the literal old canned line.
    checks["no_hardcoded_stub_leak"] = (
        "Treat repeated low-diversity samples plus degraded diversity metrics as the replication success signal."
        not in out["final_deliverable"]
    )

    # =====================================================================
    # 4. Synthesis is grounded — feeds the briefs to the synthesizer
    # =====================================================================
    captured = {}
    def capturing_stub(system, user, model=None):
        captured["user"] = user
        return json.dumps(stub_reply)
    out = msp._delivery_from_gather("Replication plan for mode collapse",
                                      healthy, chat_fn=capturing_stub)
    checks["synthesizer_received_briefs"] = (
        "Modern practice tracks sample diversity" in captured.get("user", "")
        and "WGAN-GP" in captured.get("user", "")
    )

    # =====================================================================
    # 4b. Grounded synthesis is not GAN-only — second domain proves the delivery
    #     path works generically and does not leak the old replication stub.
    # =====================================================================
    calibration = _gather_with([
        ("How do practitioners measure calibration?",
         "Expected calibration error and reliability diagrams are standard calibration diagnostics.", 4),
        ("What is a common mitigation for miscalibration?",
         "Temperature scaling is a standard post-hoc calibration method.", 4),
        ("What makes a concise calibration replication useful?",
         "A good replication plan fixes a dataset, baseline model, metric, and post-hoc comparison.", 3),
    ])
    calibration_reply = {
        "answer": "Measure calibration with ECE and reliability diagrams, then compare the baseline against temperature scaling.",
        "final_deliverable": (
            "Step 1. Train a baseline classifier on a fixed dataset.\n"
            "Step 2. Measure ECE and plot reliability diagrams.\n"
            "Step 3. Apply temperature scaling and compare calibration before and after."
        ),
        "limitations": "The briefs do not pin down the exact dataset choice or model family, so those remain controlled experiment decisions.",
        "key_points": ["ECE is the metric", "temperature scaling is the mitigation"],
        "strongest_evidence": [{"url": "https://example.com/How_do_practitioners_measure_calibration?/0"}],
    }
    out = msp._delivery_from_gather(
        "Produce a concise replication plan for calibration in classification models",
        calibration,
        chat_fn=_chat_stub(calibration_reply),
    )
    checks["non_gan_status_completed"] = out["status"] == "completed"
    checks["non_gan_deliverable_mentions_calibration"] = "calibration" in out["final_deliverable"].lower()
    checks["non_gan_no_stub_leak"] = all(
        token not in out["final_deliverable"]
        for token in ["DCGAN", "MNIST", "WGAN-GP", "mode collapse"]
    )

    # =====================================================================
    # 5. verifier integration — fail when answer empty even on healthy briefs
    # =====================================================================
    empty_answer_stub = _chat_stub({
        "answer": "",  # blank → verifier should fail research_answer_present
        "final_deliverable": "—",
        "limitations": "—",
        "key_points": [],
    })
    out = msp._delivery_from_gather("g", healthy, chat_fn=empty_answer_stub)
    checks["empty_answer_fails_verifier"] = out["status"] == "verifier_failed"
    failed_ids = {c["id"] for c in out["verifier"]["checks"] if c.get("status") != "pass"}
    checks["empty_answer_specific_fail"] = "research_answer_present" in failed_ids

    return checks


def main():
    checks = run()
    print("research_delivery mode (slice 3)\n")
    ok = True
    for name, passed in checks.items():
        ok &= passed
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    print("\nRESULT:", "delivery synthesizer is grounded; insufficient_grounding gate works; no canned stub leak"
          if ok else "FAILURE")
    return 0 if ok else 1


def test_research_delivery_mode():
    checks = run()
    failed = [n for n, ok in checks.items() if not ok]
    assert not failed, f"research_delivery mode broken: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
