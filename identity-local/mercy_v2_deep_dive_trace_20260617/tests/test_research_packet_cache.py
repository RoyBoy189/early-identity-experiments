"""A4 (2026-06-13): research-packet reuse across attempts.

The biggest quota saver the assessment named: a failed build attempt re-pays
the full research wave on retry (the probability goal paid for research FOUR
times). A packet cached by (goal, workdir) — guarded by a workdir fingerprint
so an edited handout invalidates it, a 24h TTL, and a fresh_research escape —
is reused with a visible note instead of re-running research.

Honesty stance: a cache that silently served STALE grounding would violate
"no hollow success". So reuse is gated on (a) age, (b) workdir fingerprint
match, (c) not forced fresh, (d) the user not mid-clarification — and every
reuse stamps a visible research_reused_from marker.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_server  # noqa: E402


def _packet():
    return {
        "summary": "cached research",
        "knowledge_brief": {"known_facts": ["x"], "execution_obligations": {"deliverables": ["a.md"]}},
        "query_rewrites": ["q1"],
        "source_quality": {"u": "high"},
    }


def test_save_then_load_hit(tmp_path, monkeypatch):
    monkeypatch.setattr(mercy_server, "_RESEARCH_CACHE_DIR", str(tmp_path / "cache"))
    wd = tmp_path / "wd"
    wd.mkdir()
    (wd / "HANDOUT.md").write_text("a handout", encoding="utf-8")
    mercy_server._save_research_packet("goal one", str(wd), _packet())
    loaded = mercy_server._load_cached_research_packet("goal one", str(wd))
    assert loaded is not None
    assert loaded["summary"] == "cached research"


def test_workdir_edit_invalidates(tmp_path, monkeypatch):
    monkeypatch.setattr(mercy_server, "_RESEARCH_CACHE_DIR", str(tmp_path / "cache"))
    wd = tmp_path / "wd"
    wd.mkdir()
    handout = wd / "HANDOUT.md"
    handout.write_text("a handout", encoding="utf-8")
    mercy_server._save_research_packet("goal one", str(wd), _packet())
    # edit the handout -> fingerprint changes -> cache miss (no stale grounding)
    handout.write_text("a handout, EDITED with more detail", encoding="utf-8")
    assert mercy_server._load_cached_research_packet("goal one", str(wd)) is None


def test_ttl_expiry(tmp_path, monkeypatch):
    monkeypatch.setattr(mercy_server, "_RESEARCH_CACHE_DIR", str(tmp_path / "cache"))
    wd = tmp_path / "wd"
    wd.mkdir()
    (wd / "HANDOUT.md").write_text("a handout", encoding="utf-8")
    mercy_server._save_research_packet("goal one", str(wd), _packet())
    far_future = 10**12
    assert mercy_server._load_cached_research_packet("goal one", str(wd), now=far_future) is None


def test_distinct_goal_or_workdir_misses(tmp_path, monkeypatch):
    monkeypatch.setattr(mercy_server, "_RESEARCH_CACHE_DIR", str(tmp_path / "cache"))
    wd = tmp_path / "wd"
    wd.mkdir()
    (wd / "HANDOUT.md").write_text("a handout", encoding="utf-8")
    mercy_server._save_research_packet("goal one", str(wd), _packet())
    assert mercy_server._load_cached_research_packet("a different goal", str(wd)) is None
    other = tmp_path / "wd2"
    other.mkdir()
    assert mercy_server._load_cached_research_packet("goal one", str(other)) is None


def test_missing_cache_is_none(tmp_path, monkeypatch):
    monkeypatch.setattr(mercy_server, "_RESEARCH_CACHE_DIR", str(tmp_path / "cache"))
    wd = tmp_path / "wd"
    wd.mkdir()
    assert mercy_server._load_cached_research_packet("never saved", str(wd)) is None


def test_maybe_reuse_returns_augmented_prior_on_hit(tmp_path, monkeypatch):
    monkeypatch.setattr(mercy_server, "_RESEARCH_CACHE_DIR", str(tmp_path / "cache"))
    wd = tmp_path / "wd"
    wd.mkdir()
    (wd / "HANDOUT.md").write_text("a handout", encoding="utf-8")
    mercy_server._save_research_packet("goal one", str(wd), _packet())
    reused = mercy_server._maybe_reuse_research_packet("goal one", str(wd), {}, None)
    assert reused is not None
    assert reused["preflight_complete"] is True
    assert reused["research_packet"]["summary"] == "cached research"
    assert reused["research_reused"] is True


def test_maybe_reuse_returns_none_on_guards(tmp_path, monkeypatch):
    monkeypatch.setattr(mercy_server, "_RESEARCH_CACHE_DIR", str(tmp_path / "cache"))
    wd = tmp_path / "wd"
    wd.mkdir()
    (wd / "HANDOUT.md").write_text("a handout", encoding="utf-8")
    mercy_server._save_research_packet("goal one", str(wd), _packet())
    # answers present -> mid-clarification, never reuse
    assert mercy_server._maybe_reuse_research_packet("goal one", str(wd), {}, {"interface_shape": "cli"}) is None
    # force fresh -> never reuse
    assert mercy_server._maybe_reuse_research_packet("goal one", str(wd), {}, None, force_fresh=True) is None
    # prior already carries a packet -> nothing to reuse
    assert mercy_server._maybe_reuse_research_packet(
        "goal one", str(wd), {"research_packet": {"summary": "live"}}, None) is None
    # no cache for this goal -> None
    assert mercy_server._maybe_reuse_research_packet("unseen goal", str(wd), {}, None) is None


def test_apply_packet_surfaces_reuse_marker():
    packet = dict(_packet())
    packet["research_reused_from"] = "2026-06-13T00:00:00Z"
    enriched = mercy_server._apply_stage4_research_packet({"status": "pending_approval"}, packet)
    assert enriched.get("research_reused_from") == "2026-06-13T00:00:00Z"
