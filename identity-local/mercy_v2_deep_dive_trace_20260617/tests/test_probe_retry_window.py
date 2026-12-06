"""Tests for the offline probe-retry window (Move 3B).

Guardrails: preference_refused and unparseable_question are NEVER retried
(the user's call / cannot parse — forever); re-research claims are probed only
when their suggested_question parses deterministically, otherwise they are
REPORTED as needs_research, never fabricated into probes; bounded by
max_reprobes with the remainder visibly listed; idempotent via the consumed
cursor; dry-run writes nothing; no kairos/dream/spine imports.
"""

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import run_probe_retry_window as rpw  # noqa: E402

_ROOT = Path(__file__).resolve().parent.parent


def _deferral_row(gap_id, probe_question, reason):
    return {
        "gap_id": gap_id, "gap_kind": "research_gap", "probe_question": probe_question,
        "status": "undefined", "subject": "", "predicate": "exists", "object": "",
        "reason": reason, "run_record": None,
    }


def _write_deferrals(probe_runs_root: Path, session: str, rows) -> Path:
    session_dir = probe_runs_root / session
    session_dir.mkdir(parents=True, exist_ok=True)
    path = session_dir / "20260610T000000Z_probe_runs.jsonl"
    with open(path, "a", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row) + "\n")
    return path


def _write_re_research(queue_root: Path, rows) -> Path:
    queue_root.mkdir(parents=True, exist_ok=True)
    path = queue_root / "sess_20260610T000000Z.jsonl"
    with open(path, "a", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row) + "\n")
    return path


# ---------------------------------------------------------------------------
# Retry filter (the guardrail table)
# ---------------------------------------------------------------------------

def test_retry_filter_table():
    cases = [
        ("timeout: probe did not finish within 15.0s", True),
        ("os_error: OSError", True),
        ("nonzero_exit: ModuleNotFoundError ...", True),
        ("probe_budget_exceeded: max 3 probes per phase", True),
        ("unparseable_question: could not conservatively extract module/attribute", False),
        ("preference_refused: preference fields are the user's call, never probed", False),
    ]
    for reason, expected in cases:
        assert rpw.is_retryable(reason) is expected, reason
    assert rpw.reason_class("preference_refused: x") in rpw.NEVER_RETRY_REASONS
    assert rpw.reason_class("unparseable_question: y") in rpw.NEVER_RETRY_REASONS


def test_never_retry_rows_are_listed_not_probed(tmp_path):
    probe_runs = tmp_path / "probe_runs"
    _write_deferrals(probe_runs, "s1", [
        _deferral_row("output_format", "Does the json library expose a dumps function?",
                      "preference_refused: preference fields are the user's call, never probed"),
        _deferral_row("x", "gibberish", "unparseable_question: could not extract"),
    ])
    report = rpw.run_retry_window(root=tmp_path / "retry", probe_runs_root=probe_runs)
    assert report["executed_jobs"] == 0
    assert report["verified"]["retried"] == []
    classes = sorted(item["reason_class"] for item in report["never_retried"])
    assert classes == ["preference_refused", "unparseable_question"]


# ---------------------------------------------------------------------------
# Retry + re-research routing (real subprocess probes)
# ---------------------------------------------------------------------------

def test_retryable_deferral_is_recovered(tmp_path):
    probe_runs = tmp_path / "probe_runs"
    _write_deferrals(probe_runs, "s1", [
        _deferral_row("lib", "Does the json library expose a dumps function?",
                      "timeout: probe did not finish within 15.0s"),
    ])
    report = rpw.run_retry_window(root=tmp_path / "retry", probe_runs_root=probe_runs)
    assert report["executed_jobs"] == 1
    assert report["verified"]["recovered"] == 1
    finding = report["verified"]["retried"][0]["finding"]
    assert finding["status"] == "observed"
    assert finding["object"] == "true"
    assert finding["run_record"]["probe_id"].startswith("probe_")


def test_re_research_routing(tmp_path):
    queue_root = tmp_path / "retry" / "re_research_queue"
    _write_re_research(queue_root, [
        # the orchestrator's real shape: never parseable -> needs_research, never fabricated
        {"check_id": "imports_flask",
         "suggested_question": "Is the claim 'app.py depends_on flask' actually true? "
                               "(claim source: RESEARCH_BRIEF; never observed or user-confirmed)",
         "sourced_from": {"subject": "app.py", "predicate": "depends_on", "object": "flask",
                          "source": "RESEARCH_BRIEF"},
         "project_session_id": "s1", "stamp": "x"},
        # a parseable claim -> probed for real
        {"check_id": "api_check",
         "suggested_question": "Does the json library expose a loads function?",
         "sourced_from": {}, "project_session_id": "s1", "stamp": "x"},
    ])
    report = rpw.run_retry_window(root=tmp_path / "retry", probe_runs_root=tmp_path / "probe_runs")
    assert len(report["needs_research"]) == 1
    assert report["needs_research"][0]["check_id"] == "imports_flask"
    assert report["executed_jobs"] == 1
    assert report["verified"]["retried"][0]["kind"] == "re_research_probe"
    assert report["verified"]["retried"][0]["finding"]["object"] == "true"


# ---------------------------------------------------------------------------
# Budget, idempotence, dry-run, containment
# ---------------------------------------------------------------------------

def test_bounded_by_max_reprobes(tmp_path):
    probe_runs = tmp_path / "probe_runs"
    _write_deferrals(probe_runs, "s1", [
        _deferral_row("a", "Does the json library expose a dumps function?", "timeout: t"),
        _deferral_row("b", "Does the json library expose a loads function?", "timeout: t"),
    ])
    report = rpw.run_retry_window(root=tmp_path / "retry", probe_runs_root=probe_runs, max_reprobes=1)
    assert report["executed_jobs"] == 1
    assert len(report["over_budget_remaining"]) == 1  # visibly listed, not dropped


def test_idempotent_second_run_is_noop(tmp_path):
    probe_runs = tmp_path / "probe_runs"
    _write_deferrals(probe_runs, "s1", [
        _deferral_row("lib", "Does the json library expose a dumps function?", "timeout: t"),
    ])
    first = rpw.run_retry_window(root=tmp_path / "retry", probe_runs_root=probe_runs)
    assert first["executed_jobs"] == 1
    second = rpw.run_retry_window(root=tmp_path / "retry", probe_runs_root=probe_runs)
    assert second["planned_jobs"] == 0
    assert second["executed_jobs"] == 0
    assert second["deferral_rows_seen"] == 0  # cursor consumed everything


def test_dry_run_writes_nothing(tmp_path):
    probe_runs = tmp_path / "probe_runs"
    deferral_file = _write_deferrals(probe_runs, "s1", [
        _deferral_row("lib", "Does the json library expose a dumps function?", "timeout: t"),
    ])
    before = deferral_file.read_bytes()
    retry_root = tmp_path / "retry"
    report = rpw.run_retry_window(root=retry_root, probe_runs_root=probe_runs, dry_run=True)
    assert report["dry_run"] is True
    assert report["planned_jobs"] == 1
    assert report["executed_jobs"] == 0
    assert not (retry_root / "runs").exists()
    assert not (retry_root / "consumed.json").exists()
    assert deferral_file.read_bytes() == before


def test_no_kairos_dream_spine_imports():
    src = (_ROOT / "run_probe_retry_window.py").read_text(encoding="utf-8")
    imported = re.findall(r"^\s*(?:import|from)\s+([\w.]+)", src, flags=re.M)
    forbidden = {"mercy_v2_m4_kairos", "mercy_v2_m6_dream", "mercy_dream_resolve",
                 "mercy_memory_spine", "mercy_bridge", "mercy_v2_phase1"}
    for module in imported:
        assert module.split(".")[0] not in forbidden, f"retry window must not import {module}"
