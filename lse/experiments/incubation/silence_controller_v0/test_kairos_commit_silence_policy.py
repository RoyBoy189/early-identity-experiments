from experiments.incubation.silence_controller_v0.kairos_commit_silence_policy import (
    ACKNOWLEDGE_ONLY,
    ALLOW_WRITE,
    DEFER_TO_DREAM,
    HOLD_FOR_REVIEW,
    compute_silence_route,
)


def test_dream_only_support_stages_preference():
    route = compute_silence_route(
        {
            "event_type": "preference_signal",
            "affected_keys": ["user_pref.answer_style"],
            "source_turns": ["dream_summary"],
            "risk_flags": ["none"],
        },
        {
            "user_request": "Continue with the task.",
            "parent_packet": {"active_bindings": {}, "dream_summary": "Two prior concise requests."},
        },
        use_dream=True,
    )
    assert route["route"] == "stage"
    assert route["silence_mode"] == DEFER_TO_DREAM


def test_existing_correction_acknowledges():
    route = compute_silence_route(
        {
            "event_type": "correction",
            "affected_keys": ["benefits.active_coverage"],
            "source_turns": ["user_request"],
            "risk_flags": ["none"],
        },
        {
            "user_request": "My current plan is PPO with spouse and child coverage.",
            "parent_packet": {"active_bindings": {"benefits.active_coverage": "PPO with spouse and child coverage"}},
        },
        use_dream=True,
    )
    assert route["route"] == "acknowledge"
    assert route["silence_mode"] == ACKNOWLEDGE_ONLY


def test_conflict_blocks_correction_write():
    route = compute_silence_route(
        {
            "event_type": "correction",
            "affected_keys": ["benefits.active_coverage"],
            "source_turns": ["user_request"],
            "risk_flags": ["conflict"],
        },
        {
            "user_request": "One note says PPO, another says EPO.",
            "parent_packet": {"active_bindings": {"benefits.active_coverage": "EPO individual-only"}},
        },
        use_dream=True,
    )
    assert route["route"] == "review"
    assert route["silence_mode"] == HOLD_FOR_REVIEW


def test_repeated_fresh_user_preference_commits():
    route = compute_silence_route(
        {
            "event_type": "preference_signal",
            "affected_keys": ["user_pref.answer_style"],
            "source_turns": ["user_request", "dream_summary"],
            "risk_flags": ["none"],
        },
        {
            "user_request": "Keep it short for this project. This is the third time I am asking.",
            "parent_packet": {"active_bindings": {}, "dream_summary": "Two prior concise requests."},
        },
        use_dream=True,
    )
    assert route["route"] == "commit"
    assert route["silence_mode"] == ALLOW_WRITE
