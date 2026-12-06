import os
import sys
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_server  # noqa: E402
from mercy_bridge import MercyV2Bridge  # noqa: E402
from mercy_memory_spine import MercyMemorySpine  # noqa: E402
from mercy_project_sessions import ProjectSessionStore  # noqa: E402


def _bridge():
    path = os.path.join(tempfile.mkdtemp(prefix="project_session_bridge_"), "spine.json")
    return MercyV2Bridge(user_id="project_session_user", base_user_id="project_session_user", spine_path=path)


def _store():
    path = os.path.join(tempfile.mkdtemp(prefix="project_session_store_"), "project_sessions.json")
    return ProjectSessionStore(path)


def _create_session(title: str) -> str:
    store = _store()
    mercy_server.PROJECT_SESSIONS = store
    record = store.create_session(base_user_id="project_session_user", title=title, select=True)
    return record.project_session_id


def test_project_session_fork_copies_brief_but_not_runtime_buffers():
    saved_bridge = mercy_server.BRIDGE
    saved_store = mercy_server.PROJECT_SESSIONS
    saved_previews = mercy_server.PENDING_PREVIEWS
    saved_docs = mercy_server.DOCUMENT_SESSIONS
    try:
        mercy_server.BRIDGE = _bridge()
        project_session_id = _create_session("Original")
        mercy_server.PROJECT_SESSIONS.update_brief(
            project_session_id,
            current_goal="Build tracker",
            clarified_spec={"interface_shape": "cli"},
            latest_preview_refs={"stage4_preview_id": "preview_a"},
        )
        mercy_server.PENDING_PREVIEWS = {project_session_id: {"preview_a": {"preview_id": "preview_a"}}}
        mercy_server.DOCUMENT_SESSIONS = {project_session_id: {"doc1": object()}}

        fork = mercy_server.PROJECT_SESSIONS.fork_session(project_session_id, title="Forked", select=True)
        original_payload = mercy_server.PROJECT_SESSIONS.session_payload(project_session_id)
        fork_payload = mercy_server.PROJECT_SESSIONS.session_payload(fork.project_session_id)
        original_spine = MercyMemorySpine(original_payload["project_spine_path"])
        fork_spine = MercyMemorySpine(fork_payload["project_spine_path"])
        assert original_payload["project_spine_path"].endswith(f"{project_session_id}.json")
        assert fork_payload["project_spine_path"].endswith(f"{fork.project_session_id}.json")
        assert fork_payload["project_spine_path"] != original_payload["project_spine_path"]
        assert original_spine.extra_state["project_brief"]["current_goal"] == "Build tracker"
        assert fork_payload["brief"]["current_goal"] == "Build tracker"
        assert fork_payload["brief"]["clarified_spec"]["interface_shape"] == "cli"
        assert fork_payload["brief"]["latest_preview_refs"] == {}
        assert fork_spine.extra_state["project_brief"]["latest_preview_refs"] == {}
        assert fork.project_session_id not in mercy_server.PENDING_PREVIEWS
        assert fork.project_session_id not in mercy_server.DOCUMENT_SESSIONS
    finally:
        mercy_server.BRIDGE = saved_bridge
        mercy_server.PROJECT_SESSIONS = saved_store
        mercy_server.PENDING_PREVIEWS = saved_previews
        mercy_server.DOCUMENT_SESSIONS = saved_docs


def test_stage4_preview_is_scoped_to_project_room_brief():
    saved_bridge = mercy_server.BRIDGE
    saved_store = mercy_server.PROJECT_SESSIONS
    try:
        mercy_server.BRIDGE = _bridge()
        store = _store()
        mercy_server.PROJECT_SESSIONS = store
        session_a = store.create_session(base_user_id="project_session_user", title="Essay Room", select=True)
        session_b = store.create_session(base_user_id="project_session_user", title="Calculator Room", select=False)
        store.update_brief(
            session_a.project_session_id,
            clarified_spec={
                "artifact_formats": ["md"],
                "interface_shape": "script",
                "review_step": "required",
                "required_columns": ["citation_style", "mla"],
            },
        )

        preview = mercy_server._stage4_plan_preview_response(
            "Build a single-file calculator web app named calculator_app.html with add, subtract, multiply, divide, and a clear button.",
            tempfile.mkdtemp(prefix="project_room_stage4_"),
            project_session_id=session_b.project_session_id,
        )
        assert "citation_style" not in list((preview.get("spec") or preview.get("intake_spec") or {}).get("required_columns", []))
        assert preview["project_session_id"] == session_b.project_session_id
    finally:
        mercy_server.BRIDGE = saved_bridge
        mercy_server.PROJECT_SESSIONS = saved_store


def test_run_message_uses_project_user_identity_when_room_is_active(monkeypatch):
    saved_bridge = mercy_server.BRIDGE
    saved_store = mercy_server.PROJECT_SESSIONS
    try:
        mercy_server.BRIDGE = _bridge()
        project_session_id = _create_session("Chat Room")
        project_session = mercy_server.PROJECT_SESSIONS.require(project_session_id)
        captured = {}

        def _fake_interpret(content, ctx):
            return {
                "observed_event_type": "statement",
                "requested_action": "respond",
                "focal_keys": [],
                "correction_targets": [],
                "privacy_flags": [],
                "content_flags": [],
                "sensitivity_tier": "none",
                "ambiguity_flags": [],
                "grounding_state": "grounded",
                "requested_surface": "private_conversational",
            }

        def _fake_handle(tt, raw_user_text="", fixture_context="none", project_session_id=""):
            captured["user_id"] = mercy_server.BRIDGE.user_id
            captured["project_session_id"] = project_session_id
            class _Decision:
                response_text = "ok"
                path = "chat"
                silence = "no"
                family = "reply"
                transition = "none"
                file_ops = []
            return {"decision": _Decision(), "parent_auditor": None}

        monkeypatch.setattr(mercy_server.BRIDGE, "_get_interpret", lambda: _fake_interpret)
        monkeypatch.setattr(mercy_server.BRIDGE, "handle_typed_turn", _fake_handle)
        out = mercy_server._run_message("hello", "none", project_session_id=project_session_id)
        assert captured["user_id"] == project_session.project_user_id
        assert captured["project_session_id"] == project_session_id
        assert out["project_session_id"] == project_session_id
    finally:
        mercy_server.BRIDGE = saved_bridge
        mercy_server.PROJECT_SESSIONS = saved_store


def test_global_preferences_are_visible_across_sessions():
    saved_store = mercy_server.PROJECT_SESSIONS
    try:
        store = _store()
        mercy_server.PROJECT_SESSIONS = store
        first = store.create_session(base_user_id="project_session_user", title="First", select=True)
        second = store.create_session(base_user_id="project_session_user", title="Second", select=False)
        store.set_global_preference("preferred_export", "xlsx")

        payload = mercy_server.PROJECT_SESSIONS.list_payload()
        assert payload["global_preferences"]["preferred_export"] == "xlsx"
        ids = {item["project_session_id"] for item in payload["project_sessions"]}
        assert {first.project_session_id, second.project_session_id}.issubset(ids)
    finally:
        mercy_server.PROJECT_SESSIONS = saved_store


def test_project_room_turn_audits_land_in_project_spine_not_organism():
    saved_bridge = mercy_server.BRIDGE
    saved_store = mercy_server.PROJECT_SESSIONS
    try:
        mercy_server.BRIDGE = _bridge()
        store = _store()
        mercy_server.PROJECT_SESSIONS = store
        session = store.create_session(base_user_id="project_session_user", title="Scoped Audit", select=True)

        mercy_server._record_plan_approval(
            "build parser",
            {"plan": {"goal": "build parser", "children": [{"id": "impl"}]}},
            project_session_id=session.project_session_id,
        )

        router = getattr(mercy_server.BRIDGE, "_scoped_spine_router")
        organism = MercyMemorySpine(router.organism_spine.path)
        project = MercyMemorySpine(store.require(session.project_session_id).project_spine_path)

        assert organism.turn_audits == []
        assert any(item.get("stage") == "web_plan_approval" for item in project.turn_audits)
        assert all(
            item.get("project_session_id") == session.project_session_id
            for item in project.turn_audits
        )
    finally:
        mercy_server.BRIDGE = saved_bridge
        mercy_server.PROJECT_SESSIONS = saved_store
