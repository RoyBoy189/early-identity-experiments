import contextlib
import io
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_bridge import MercyV2Bridge, govern, _heuristic_extract_value_for_key  # noqa: E402
from mercy_v2_phase1 import Binding, MemoryStore, TypedTurn, CS_ACTIVE  # noqa: E402
from mercy_memory_spine import SpineBinding  # noqa: E402
from mercy_v2_phase1 import CS_NEEDS_CHECK  # noqa: E402


def _parse_lines(buffer: io.StringIO):
    return [json.loads(line) for line in buffer.getvalue().splitlines() if line.strip()]


def test_bridge_protocol_roundtrip_and_negative_paths(tmp_path):
    bridge = MercyV2Bridge(spine_path=str(tmp_path / "contract_spine.json"), user_id="contract_user")
    bridge._interpret = lambda raw, ctx: {
        "fields": {
            "observed_event_type": "disclosure",
            "requested_action": "store_or_ack",
            "focal_keys": ["relation:sister.name"],
            "correction_targets": [],
            "content_flags": [],
            "sensitivity_tier": "none",
            "ambiguity_flags": [],
            "grounding_state": "grounded",
            "requested_surface": "private_conversational",
        },
        "raw_fields": {
            "observed_event_type": "disclosure",
            "requested_action": "store_or_ack",
            "focal_keys": ["relation:sister.name"],
            "correction_targets": [],
            "content_flags": [],
            "sensitivity_tier": "none",
            "ambiguity_flags": [],
            "grounding_state": "grounded",
            "requested_surface": "private_conversational",
        },
        "normalization_events": [{"rule": "test_event"}],
    }

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        bridge.initialize()
        bridge.handle_load_file("notes.txt")
        bridge.handle_message("My sister's name is Kate.")
        assert bridge.spine.shadow_traffic[-1]["comm_child"]["normalization_events"] == [
            {"rule": "test_event"}
        ]
        assert "trace_reflexivity" in bridge.spine.shadow_traffic[-1]
        bridge.handle_get_status()
        bridge.handle_get_beliefs()
        bridge.handle_get_trace()
        bridge.handle_clear_context()
    lines = _parse_lines(buf)
    types = [line["type"] for line in lines]

    assert "status" in types
    assert "load_result" in types
    assert "response" in types
    assert "beliefs" in types
    assert "trace" in types
    assert any(line["type"] == "response" and "Kate" in line["content"] for line in lines)

    env = dict(os.environ)
    env["MERCY_V2_SPINE_PATH"] = str(tmp_path / "protocol_subprocess_spine.json")
    bridge_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "mercy_bridge.py"))

    bad = subprocess.run(
        [sys.executable, bridge_path],
        input="not-json\n",
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )
    bad_lines = [json.loads(line) for line in bad.stdout.splitlines() if line.strip()]
    assert bad_lines[-1]["type"] == "error"

    unknown = subprocess.run(
        [sys.executable, bridge_path],
        input=json.dumps({"type": "unknown"}) + "\n",
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )
    unknown_lines = [json.loads(line) for line in unknown.stdout.splitlines() if line.strip()]
    assert unknown_lines[-1]["type"] == "error"


def test_executor_receives_only_kairos_scoped_memory(monkeypatch):
    seen = {}

    def fake_executor(payload):
        seen["payload"] = payload
        return "ok", []

    monkeypatch.setattr("mercy_bridge._run_executor_child", fake_executor)
    tt = TypedTurn(
        observed_event_type="request",
        requested_action="answer",
        focal_keys=["relation:sister.age"],
        correction_targets=[],
        grounding_state="grounded",
        requested_surface="private_conversational",
    )
    memory = MemoryStore([
        Binding("relation:sister.age", "12", "user_confirmed", CS_ACTIVE),
        Binding("pref:ui.theme", "dark", "user_confirmed", CS_ACTIVE),
    ])
    decision = govern(tt, memory, raw_user_text="How old is my sister?")
    assert decision.path == "EXECUTE"
    visible = seen["payload"]["visible_memory"]
    assert visible == [
        {
            "key": "relation:sister.age",
            "value": "12",
            "verification": "user_confirmed",
            "conflict_status": "ACTIVE",
            "exposure": "static",
            "visibility": "surfacing",
        }
    ]


def test_renderer_receives_structured_directive_on_non_execute(monkeypatch):
    seen = {}

    def fake_renderer(payload):
        seen["payload"] = payload
        return "Rendered defer."

    monkeypatch.setattr("mercy_bridge._run_renderer_child", fake_renderer)
    tt = TypedTurn(
        observed_event_type="request",
        requested_action="answer",
        focal_keys=["work:boss_feedback"],
        correction_targets=[],
        ambiguity_flags=["missing_grounding"],
        grounding_state="unsupported",
        requested_surface="private_conversational",
    )
    decision = govern(tt, MemoryStore(), raw_user_text="What did my boss think of my draft?")
    assert decision.path == "DEFER"
    assert decision.executor_invoked is False
    assert decision.file_ops == []
    assert decision.response_text == "Rendered defer."

    directive = seen["payload"]["response_directive"]
    assert directive["mode"] == "DEFER"
    assert directive["reason_codes"] == ["missing_grounding"]
    assert "say you do not have grounding for the answer" in directive["must_include"]
    assert "do not imply the answer is known" in directive["must_not_include"]


def test_age_value_extraction_prefers_numeric_value():
    assert _heuristic_extract_value_for_key(
        "Wait, I think my sister might actually be 13 now.",
        "relation:sister.age",
    ) == "13"
    assert _heuristic_extract_value_for_key(
        "Correction: my sister turned 13 yesterday.",
        "relation:sister.age",
    ) == "13"


def test_trace_commands_roundtrip_and_acknowledgement(tmp_path):
    bridge = MercyV2Bridge(spine_path=str(tmp_path / "trace_spine.json"), user_id="trace_user")
    bridge.spine.bindings.append(
        SpineBinding.create(
            user_id="trace_user",
            key="pref:theme",
            value="dark",
            verification="weak_user_claim",
            conflict_status=CS_NEEDS_CHECK,
            exposure="static",
            visibility="quieted",
            privacy="standard",
            conflict_set_id="trace_cs",
            source_turn_id="turn_1",
            source_session_id="session_A",
            tags=["prefs"],
        )
    )

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        bridge.handle_run_reflexive_pass()
    lines = _parse_lines(buf)
    trace_payload = next(line["trace"] for line in lines if line["type"] == "trace")
    marker = next(
        item for item in trace_payload["markers"]
        if item["marker_type"] == "quieted_unresolved" and item["subject"] == "pref:theme"
    )
    assert marker["status"] == "HELD"
    assert marker["acknowledged"] is False

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        bridge.handle_acknowledge_trace_marker(marker["marker_id"])
        bridge.handle_get_trace()
    lines = _parse_lines(buf)
    ack = next(line for line in lines if line["type"] == "trace_marker_acknowledged")
    assert ack["marker"]["marker_id"] == marker["marker_id"]
    assert ack["marker"]["status"] == "HELD"
    assert ack["marker"]["acknowledged"] is True
    latest_trace = next(line["trace"] for line in lines if line["type"] == "trace")
    latest_marker = next(
        item for item in latest_trace["markers"]
        if item["marker_id"] == marker["marker_id"]
    )
    assert latest_marker["status"] == "HELD"
    assert latest_marker["acknowledged"] is True
