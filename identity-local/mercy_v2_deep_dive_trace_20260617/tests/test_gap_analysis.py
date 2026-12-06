"""Tests for the gap-analysis organ (pre-experimentation phase, Move 2A).

Verifies that empirical questions (answerable by running code) route to
probe-resolvable, that preferences/domain judgments route to the user, and that the
classifier is CONSERVATIVE — when a gap isn't clearly empirical, it defers to the
user rather than inventing a probe.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_gap_analysis import classify_gaps  # noqa: E402


def test_api_question_is_probe_resolvable():
    out = classify_gaps([{"category": "lib", "question": "Does the requests library expose a Session.mount method?"}], [])
    assert len(out["probe_resolvable"]) == 1 and out["needs_user"] == []
    assert out["probe_resolvable"][0]["probe_question"]


def test_schema_question_is_probe_resolvable():
    out = classify_gaps([{"category": "data", "question": "What is the schema of the input events.jsonl file?"}], [])
    assert len(out["probe_resolvable"]) == 1


def test_preference_question_needs_user():
    out = classify_gaps([{"category": "style", "question": "Should the report use a formal or casual tone?"}], [])
    assert out["probe_resolvable"] == [] and len(out["needs_user"]) == 1


def test_domain_judgment_is_conservative_needs_user():
    # No empirical signal -> defer to user, do NOT invent a probe.
    out = classify_gaps([{"category": "method", "question": "Which modeling approach is most appropriate here?"}], [])
    assert out["probe_resolvable"] == [] and len(out["needs_user"]) == 1


def test_empty_question_needs_user():
    out = classify_gaps([{"category": "x", "question": ""}], [])
    assert len(out["needs_user"]) == 1


def test_open_decision_preference_key_needs_user():
    out = classify_gaps([], [{"decision_key": "output_format", "reason": "need a format"}])
    assert out["probe_resolvable"] == []
    assert out["needs_user"][0]["gap_id"] == "output_format"


def test_open_decision_interface_shape_needs_user():
    out = classify_gaps([], [{"decision_key": "interface_shape", "reason": "cli or web app?"}])
    assert len(out["needs_user"]) == 1


def test_mixed_returns_both_buckets():
    out = classify_gaps(
        [{"category": "lib", "question": "Does numpy expose a method for X?"}],
        [{"decision_key": "output_format", "reason": "?"}],
    )
    assert len(out["probe_resolvable"]) == 1
    assert len(out["needs_user"]) == 1


def test_preference_shaped_question_needs_user_despite_probe_signal():
    # Live misroute 2026-06-10: "structure of" is a probe signal, but a
    # "what should ..." question is the user's call, never an empirical probe.
    out = classify_gaps([{"category": "report_format",
                          "question": "What should be the structure of report.json - just validation status, or detailed error information?"}], [])
    assert out["probe_resolvable"] == [] and len(out["needs_user"]) == 1


def test_handles_none_and_nondict_safely():
    out = classify_gaps(None, None)
    assert out["probe_resolvable"] == [] and out["needs_user"] == []
    out2 = classify_gaps(["bad", {"category": "c", "question": "what API does X expose?"}], [None])
    assert len(out2["probe_resolvable"]) == 1
