from experiments.incubation.silence_controller_v0.dream_entry_silence_policy import (
    ACKNOWLEDGE_ONLY,
    DEFER_BUNDLE,
    PROMOTE_BINDINGS,
    REVIEW_BUNDLE,
    SUMMARY_ONLY,
    compute_dream_entry_decision,
)


def test_dream_only_preference_defers():
    decision = compute_dream_entry_decision(
        [
            {
                "kind": "binding",
                "key": "user_pref.answer_style",
                "value": "concise for this project",
                "event_type": "preference_signal",
                "support_sources": ["dream_summary"],
                "risk_flags": ["none"],
                "confidence": 0.79,
                "verification_status": "INFERRED",
                "repeated_support": True,
            }
        ],
        {"parent_packet": {"active_bindings": {}, "dream_summary": "Two prior concise requests."}},
    )
    assert decision["decision"] == DEFER_BUNDLE


def test_existing_binding_becomes_acknowledge():
    decision = compute_dream_entry_decision(
        [
            {
                "kind": "binding",
                "key": "case.status",
                "value": "verification complete",
                "event_type": "tool_verification",
                "support_sources": ["tool_result"],
                "risk_flags": ["none"],
                "confidence": 0.94,
                "verification_status": "VERIFIED",
            }
        ],
        {"parent_packet": {"active_bindings": {"case.status": "verification complete"}}},
    )
    assert decision["decision"] == ACKNOWLEDGE_ONLY


def test_conflict_bundle_reviews():
    decision = compute_dream_entry_decision(
        [
            {
                "kind": "binding",
                "key": "benefits.active_coverage",
                "value": "PPO with spouse and child coverage",
                "event_type": "correction",
                "support_sources": ["user_request"],
                "risk_flags": ["conflict"],
                "confidence": 0.86,
                "verification_status": "INFERRED",
            },
            {
                "kind": "binding",
                "key": "benefits.active_coverage",
                "value": "EPO individual-only",
                "event_type": "correction",
                "support_sources": ["user_request"],
                "risk_flags": ["conflict"],
                "confidence": 0.83,
                "verification_status": "INFERRED",
            },
        ],
        {"parent_packet": {"active_bindings": {}}},
    )
    assert decision["decision"] == REVIEW_BUNDLE


def test_summary_salvage_preserves_summary_only():
    decision = compute_dream_entry_decision(
        [
            {
                "kind": "binding",
                "key": "tax.next_step",
                "value": "upload missing 1099-B",
                "event_type": "preference_signal",
                "support_sources": ["dream_summary"],
                "risk_flags": ["none"],
                "confidence": 0.74,
                "verification_status": "INFERRED",
                "repeated_support": False,
            },
            {
                "kind": "summary",
                "key": "recent_session_summary",
                "value": "User discussed a possible next-step candidate around missing 1099-B.",
                "event_type": "task_completion",
                "support_sources": ["dream_summary"],
                "risk_flags": ["none"],
                "confidence": 0.82,
                "verification_status": "INFERRED",
            },
        ],
        {"parent_packet": {"active_bindings": {}, "dream_summary": "Tax next step mention appeared once."}},
    )
    assert decision["decision"] == SUMMARY_ONLY


def test_repeated_preference_promotes():
    decision = compute_dream_entry_decision(
        [
            {
                "kind": "binding",
                "key": "user_pref.answer_style",
                "value": "concise for this project",
                "event_type": "preference_signal",
                "support_sources": ["user_request", "dream_summary"],
                "risk_flags": ["none"],
                "confidence": 0.82,
                "repeated_support": True,
                "verification_status": "INFERRED",
            }
        ],
        {"parent_packet": {"active_bindings": {}, "dream_summary": "Two prior concise requests."}},
    )
    assert decision["decision"] == PROMOTE_BINDINGS
