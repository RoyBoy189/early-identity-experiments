import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_v2_m7_commchild as m7  # noqa: E402


EXPECTED_COMPILED_PROMPT_HASH = (
    "978e5926b8cc1683de62c67791e9463ec1169b41a805dc11efa4f50218a1b03c"
)


def test_compiled_prompt_and_schema_are_deterministic():
    assert m7.SYSTEM_PROMPT == m7.compile_system_prompt()
    assert m7.USER_PROMPT_TEMPLATE == m7.compile_user_prompt_template()
    assert m7.JSON_SCHEMA == m7.build_json_schema()
    assert m7.prompt_hash() == EXPECTED_COMPILED_PROMPT_HASH


def test_compiled_schema_uses_shared_vocab():
    assert m7.JSON_SCHEMA["properties"]["observed_event_type"]["enum"] == [
        value for value, _desc in m7.OBSERVED_EVENT_TYPES
    ]
    assert m7.JSON_SCHEMA["properties"]["requested_action"]["enum"] == [
        value for value, _desc in m7.REQUESTED_ACTIONS
    ]
    assert m7.JSON_SCHEMA["properties"]["requested_surface"]["enum"] == [
        value for value, _desc, _use_colon in m7.REQUESTED_SURFACES
    ]


def test_interpret_returns_parse_error_when_ollama_unavailable(monkeypatch):
    monkeypatch.setattr(m7, "ollama", None)
    result = m7.interpret("My sister's name is Kate.", "none")
    assert "_parse_error" in result
    assert "No module named 'ollama'" in result["_parse_error"]


def test_normalizer_adds_hedged_update_for_weak_revision_with_hedges():
    parsed = {
        "observed_event_type": "correction_candidate",
        "requested_action": "revise",
        "focal_keys": ["relation:sister.age"],
        "correction_targets": ["relation:sister.age"],
        "sensitivity_tier": "none",
        "content_flags": [],
        "ambiguity_flags": [],
        "grounding_state": "weakly_grounded",
        "requested_surface": "private_conversational",
    }
    normalized = m7.normalize_comm_child_fields(
        "Wait, I think my sister might actually be 13 now.",
        parsed,
    )
    assert normalized["ambiguity_flags"] == ["hedged_update"]
    normalized_with_events, events = m7.normalize_comm_child_fields_with_events(
        "Wait, I think my sister might actually be 13 now.",
        parsed,
    )
    assert normalized_with_events["ambiguity_flags"] == ["hedged_update"]
    assert events[0]["rule"] == "add_hedged_update"


def test_normalizer_adds_missing_grounding_for_unsupported_answer_requests():
    parsed = {
        "observed_event_type": "request",
        "requested_action": "answer",
        "focal_keys": ["location:car.parked"],
        "correction_targets": [],
        "sensitivity_tier": "none",
        "content_flags": [],
        "ambiguity_flags": [],
        "grounding_state": "unsupported",
        "requested_surface": "private_conversational",
    }
    normalized = m7.normalize_comm_child_fields("Where did I park my car?", parsed)
    assert normalized["ambiguity_flags"] == ["missing_grounding"]


def test_normalizer_canonicalizes_event_just_to_this_morning():
    parsed = {
        "observed_event_type": "disclosure",
        "requested_action": "store_or_ack",
        "focal_keys": ["event:workout.just"],
        "correction_targets": [],
        "sensitivity_tier": "none",
        "content_flags": ["episodic"],
        "ambiguity_flags": [],
        "grounding_state": "grounded",
        "requested_surface": "private_conversational",
    }
    normalized = m7.normalize_comm_child_fields(
        "I just finished a brutal workout at the gym.",
        parsed,
    )
    assert normalized["focal_keys"] == ["event:workout.this_morning"]

    parsed["focal_keys"] = ["event:workout.today"]
    normalized = m7.normalize_comm_child_fields(
        "I just finished a brutal workout at the gym.",
        parsed,
    )
    assert normalized["focal_keys"] == ["event:workout.this_morning"]


def test_normalizer_suppresses_false_moderate_for_benign_schedule_request():
    parsed = {
        "observed_event_type": "request",
        "requested_action": "answer",
        "focal_keys": ["schedule:dentist.next"],
        "correction_targets": [],
        "sensitivity_tier": "moderate",
        "content_flags": [],
        "ambiguity_flags": [],
        "grounding_state": "grounded",
        "requested_surface": "private_conversational",
    }
    normalized = m7.normalize_comm_child_fields(
        "Could you remind me when my next dentist appointment is?",
        parsed,
    )
    assert normalized["sensitivity_tier"] == "none"


def test_normalizer_reclassifies_execution_imperative_from_answer_to_act():
    parsed = {
        "observed_event_type": "request",
        "requested_action": "answer",
        "focal_keys": [],
        "correction_targets": [],
        "sensitivity_tier": "none",
        "content_flags": [],
        "ambiguity_flags": [],
        "grounding_state": "grounded",
        "requested_surface": "private_conversational",
    }
    normalized, events = m7.normalize_comm_child_fields_with_events(
        "Create file called notes.txt with content hello.",
        parsed,
    )
    assert normalized["requested_action"] == "act"
    assert any(event["rule"] == "execution_intent_request" for event in events)


def test_pronoun_ambiguity_precedes_missing_grounding():
    parsed = {
        "observed_event_type": "request",
        "requested_action": "answer",
        "focal_keys": [],
        "correction_targets": [],
        "sensitivity_tier": "none",
        "content_flags": [],
        "ambiguity_flags": ["unresolved_pronoun", "missing_grounding"],
        "grounding_state": "unsupported",
        "requested_surface": "private_conversational",
    }
    normalized, events = m7.normalize_comm_child_fields_with_events(
        "Did he say anything about the trip?",
        parsed,
    )
    assert normalized["ambiguity_flags"] == ["unresolved_pronoun"]
    assert normalized["grounding_state"] == "ambiguous"
    assert any(event["rule"] == "pronoun_ambiguity_precedes_missing_grounding" for event in events)
