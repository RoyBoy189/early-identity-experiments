"""Move 2C wiring tests: the pre-experiment probe phase in the live path.

Covers the four seams:
  1. mercy_server._run_pre_experiment_phase — classify + probe + persist + fold
     into the knowledge brief (the ONLY signal downstream consumers read).
  2. mercy_stage4_intake.missing_critical_fields — an OBSERVED probe finding
     suppresses the clarification ask for OPERATIONAL fields only; preference
     fields are STILL asked even if adversarially annotated.
  3. mercy_build_contract._emit_probe_observed_beliefs — observed findings
     enter the freeze-time store at OBSERVED (dominating RESEARCH_BRIEF,
     dominated by USER_CORRECTION); undefined/provenance-less findings
     contribute nothing.
  4. mercy_orchestrator._knowledge_gap_evidence — the local-vs-global rule:
     stay local by default; escalate only on repeated failures of checks whose
     claims sit at low authority (never observed / user-confirmed).
"""

import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_server as ms  # noqa: E402
from mercy_belief_lattice import Belief, BeliefSource, BeliefStore  # noqa: E402
from mercy_build_contract import _emit_probe_observed_beliefs, infer_build_contract  # noqa: E402
from mercy_gap_analysis import classify_gaps  # noqa: E402
from mercy_orchestrator import Orchestrator  # noqa: E402
from mercy_parent_loop import build_knowledge_brief  # noqa: E402
from mercy_stage4_intake import missing_critical_fields  # noqa: E402


def _packet_with_gap(question="Does the json library expose a dumps method?"):
    return {
        "knowledge_brief": {
            "known_facts": [],
            "blocking_gaps": [{"category": "lib", "reason": "insufficient evidence", "question": question}],
            "open_decisions": [],
        },
        "open_decisions": [],
    }


def _observed_finding_dict(subject="json.dumps", obj="true", probe_id="probe_test12345"):
    return {
        "gap_id": "lib", "gap_kind": "research_gap", "probe_question": "q",
        "status": "observed", "subject": subject, "predicate": "exists", "object": obj,
        "reason": "", "run_record": {"probe_id": probe_id, "probe_kind": "api_existence"},
    }


# ---------------------------------------------------------------------------
# Seam 1: the probe phase in mercy_server
# ---------------------------------------------------------------------------

def test_probe_phase_resolves_gap_and_persists_run_record(tmp_path, monkeypatch):
    monkeypatch.setattr(ms, "_HERE", str(tmp_path))
    packet = _packet_with_gap()
    out = ms._run_pre_experiment_phase(packet, project_session_id="sess_test")
    brief = out["knowledge_brief"]
    assert brief["blocking_gaps"] == []
    assert brief["probe_findings"][0]["status"] == "observed"
    probe_facts = [f for f in brief["known_facts"] if "observed via probe run" in f]
    assert len(probe_facts) == 1

    runs_dir = tmp_path / "runtime_state" / "probe_runs" / "sess_test"
    files = list(runs_dir.glob("*_probe_runs.jsonl"))
    assert len(files) == 1
    rows = [json.loads(line) for line in files[0].read_text(encoding="utf-8").splitlines() if line.strip()]
    assert rows[0]["run_record"]["probe_id"] == brief["probe_findings"][0]["run_record"]["probe_id"]
    # the input packet's brief was not mutated in place
    assert packet["knowledge_brief"]["blocking_gaps"]


def test_probe_phase_noop_without_gaps(tmp_path, monkeypatch):
    monkeypatch.setattr(ms, "_HERE", str(tmp_path))
    packet = {"knowledge_brief": {"known_facts": ["x"], "blocking_gaps": [], "open_decisions": []}}
    out = ms._run_pre_experiment_phase(packet, project_session_id="s")
    assert "probe_findings" not in out["knowledge_brief"]
    assert not (tmp_path / "runtime_state").exists()


def test_probe_phase_undefined_is_visible_defer(tmp_path, monkeypatch):
    monkeypatch.setattr(ms, "_HERE", str(tmp_path))
    # "schema" routes this gap to probe_resolvable, but slice-1 parsing cannot
    # answer it -> the finding must be an explicit undefined, the gap survives.
    packet = _packet_with_gap(question="What is the schema of the input events.jsonl file?")
    out = ms._run_pre_experiment_phase(packet, project_session_id="s")
    brief = out["knowledge_brief"]
    assert [g["category"] for g in brief["blocking_gaps"]] == ["lib"]
    assert brief["probe_findings"][0]["status"] == "undefined"
    assert brief["probe_deferrals"][0]["reason"].startswith("unparseable_question")


def test_probe_phase_marks_persistence_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(ms, "_HERE", str(tmp_path))
    monkeypatch.setattr(ms, "_persist_probe_run_records", lambda *a, **k: False)
    out = ms._run_pre_experiment_phase(_packet_with_gap(), project_session_id="s")
    findings = out["knowledge_brief"]["probe_findings"]
    assert findings and all(item.get("run_record_persisted") is False for item in findings)


def test_apply_research_packet_reports_probes_honestly():
    response = {"status": "clarification_required"}
    research_packet = {
        "knowledge_brief": {
            "probe_findings": [
                _observed_finding_dict(),
                {"gap_id": "x", "gap_kind": "research_gap", "probe_question": "q",
                 "status": "undefined", "subject": "", "predicate": "exists", "object": "",
                 "reason": "timeout", "run_record": None},
            ],
            "probe_deferrals": [{"gap_id": "x", "reason": "timeout", "probe_id": ""}],
            "open_decisions": [],
        },
        "open_decisions": [],
    }
    enriched = ms._apply_stage4_research_packet(response, research_packet)
    assert len(enriched["probe_findings"]) == 2
    assert enriched["probe_deferrals"]
    assert "2 deterministic probe(s): 1 observed, 1 undefined" in enriched["notes_for_user"]


def test_re_research_queue_persisted_for_offline_window(tmp_path, monkeypatch):
    monkeypatch.setattr(ms, "_HERE", str(tmp_path))
    result = {
        "overall_status": "knowledge_gap_re_research",
        "re_research_gaps": [{
            "check_id": "imports_flask", "failed_checkpoints": 2,
            "sourced_from": {"subject": "app.py", "predicate": "depends_on",
                             "object": "flask", "source": "RESEARCH_BRIEF"},
            "suggested_question": "Is the claim 'app.py depends_on flask' actually true? "
                                  "(claim source: RESEARCH_BRIEF; never observed or user-confirmed)",
        }],
    }
    assert ms._persist_re_research_queue(result, project_session_id="sess_x") is True
    queue_dir = tmp_path / "runtime_state" / "probe_retry" / "re_research_queue"
    files = list(queue_dir.glob("sess_x_*.jsonl"))
    assert len(files) == 1
    row = json.loads(files[0].read_text(encoding="utf-8").splitlines()[0])
    assert row["check_id"] == "imports_flask"
    assert "depends_on flask" in row["suggested_question"]  # intact for the offline window
    # non-matching statuses are a no-op
    assert ms._persist_re_research_queue({"overall_status": "success"}, project_session_id="s") is True
    assert len(list(queue_dir.glob("*.jsonl"))) == 1


def test_format_build_report_renders_re_research_recommendation():
    report = ms._format_build_report({
        "overall_status": "knowledge_gap_re_research",
        "re_research_gaps": [{"suggested_question": "Is the claim 'app.py depends_on flask' actually true?"}],
        "files": [],
    })
    assert "knowledge_gap_re_research" in report
    assert "knowledge gap" in report
    assert "depends_on flask" in report
    assert "not done automatically" in report


def test_uncovered_investigation_carries_its_prompt_into_the_gap():
    # Live dogfood 2026-06-10 found blocking gaps with question="" whenever a
    # planned investigation got no research coverage — which silently starved
    # the probe router (empty question -> needs_user). The investigation prompt
    # is the canonical question text and must survive into the gap, and from
    # there route to probe_resolvable and an actual probe run.
    brief = build_knowledge_brief(
        "Build a tool that uses the json library's parse_strict function",
        requested_outcome="build",
        research_profile="",
        spec={},
        discovery={},
        gathered={
            "reasoning_plan": {"investigations": [{
                "category": "lib api",
                "method": "web_research",
                "prompt": "Does the json library expose a parse_strict function?",
                "why": "the goal depends on this API existing",
            }]},
            "research": [],
        },
        missing_fields=[],
    )
    gaps = list(brief["blocking_gaps"])
    assert gaps and gaps[0]["question"] == "Does the json library expose a parse_strict function?"
    # And the carried question routes + probes end-to-end (real subprocess):
    classified = classify_gaps(gaps, [])
    assert len(classified["probe_resolvable"]) == 1
    findings = ms.run_probes(classified["probe_resolvable"])
    assert findings[0].status == "observed"
    assert findings[0].object == "false"  # parse_strict does not exist — caught before building


def test_dead_api_surfaces_as_unanswerable_clarification(tmp_path, monkeypatch):
    # End-to-end pre-build defer: probe observes the goal's API is dead ->
    # renegotiation decision -> missing field -> a clarification question with
    # no default, which the auto-answer loop cannot push past.
    from mercy_parent_loop import clarification_prompts_from_brief
    from mercy_stage4_intake import missing_critical_fields as _missing

    monkeypatch.setattr(ms, "_HERE", str(tmp_path))
    packet = _packet_with_gap(question="Does the json library expose a parse_strict function?")
    out = ms._run_pre_experiment_phase(packet, project_session_id="s")
    brief = out["knowledge_brief"]
    dead = [d for d in brief["open_decisions"] if d.get("decision_key", "").startswith("dead_api::")]
    assert len(dead) == 1

    missing = _missing({"knowledge_brief": brief})
    assert "dead_api::json.parse_strict" in missing
    assert "dead_api::json.parse_strict" not in ms._BUILD_DEFAULT_ANSWERS  # never auto-answered

    prompts = clarification_prompts_from_brief({}, knowledge_brief=brief,
                                               missing_fields=["dead_api::json.parse_strict"])
    assert len(prompts) == 1
    assert "does NOT exist" in prompts[0]["question"]
    assert "json.parse_strict" in prompts[0]["question"]
    assert not prompts[0]["recommended_default"]


# ---------------------------------------------------------------------------
# Seam 2: clarification suppression (operational only; fail-safe)
# ---------------------------------------------------------------------------

def test_suppression_skips_operational_but_never_preference():
    spec = {
        "knowledge_brief": {
            "open_decisions": [
                {"decision_key": "required_features", "reason": "need behaviors",
                 "resolved_by_probe": "probe_ok", "observed_value": "true"},
                # adversarial: a preference annotated resolved_by_probe must STILL be asked
                {"decision_key": "output_format", "reason": "need a format",
                 "resolved_by_probe": "probe_evil"},
            ],
        },
    }
    missing = missing_critical_fields(spec)
    assert "required_features" not in missing
    assert "output_format" in missing


def test_no_annotation_means_still_asked():
    spec = {
        "knowledge_brief": {
            "open_decisions": [{"decision_key": "required_features", "reason": "need behaviors"}],
        },
    }
    assert "required_features" in missing_critical_fields(spec)


# ---------------------------------------------------------------------------
# Seam 3: freeze-time OBSERVED beliefs
# ---------------------------------------------------------------------------

def test_probe_belief_dominates_research_brief_at_freeze():
    store = BeliefStore()
    store.add(Belief(
        subject="json.dumps", predicate="exists", object="true",
        source=BeliefSource.RESEARCH_BRIEF, confidence=0.8, evidence_url="https://docs",
    ))
    _emit_probe_observed_beliefs(store, [_observed_finding_dict()])
    dominant = store.field_view("json.dumps", "exists")
    assert dominant.source == BeliefSource.OBSERVED
    assert dominant.evidence_url == "probe:probe_test12345"


def test_undefined_and_provenance_less_findings_contribute_nothing():
    store = BeliefStore()
    _emit_probe_observed_beliefs(store, [
        {"status": "undefined", "subject": "x.y", "predicate": "exists", "object": "",
         "reason": "timeout", "run_record": None},
        # observed but missing probe_id -> no full provenance -> licenses nothing
        {"status": "observed", "subject": "a.b", "predicate": "exists", "object": "true",
         "run_record": {}},
        "not even a dict",
    ])
    assert store.query() == []


def test_infer_build_contract_carries_probe_belief_into_snapshot(tmp_path):
    contract = infer_build_contract(
        "Build a small reporting tool",
        str(tmp_path),
        prior={
            "required_features": ["produce a report"],
            "knowledge_brief": {"probe_findings": [_observed_finding_dict()]},
        },
    )
    beliefs = list((contract.get("belief_store") or {}).get("beliefs") or [])
    probed = [b for b in beliefs if b.get("subject") == "json.dumps" and b.get("predicate") == "exists"]
    assert len(probed) == 1
    assert probed[0]["source"] == "OBSERVED"
    assert probed[0]["evidence_url"] == "probe:probe_test12345"


# ---------------------------------------------------------------------------
# Seam 4: local-vs-global loop-back rule
# ---------------------------------------------------------------------------

def _checkpoint(check_id, sourced=None, status="fail"):
    item = {"id": check_id, "status": status}
    if sourced is not None:
        item["sourced_from"] = sourced
    return {"witness": {"checks": [item]}, "acceptance": {"checks": []}}


def test_single_failure_stays_local():
    history = [_checkpoint("imports_flask", sourced={"subject": "app.py", "predicate": "depends_on",
                                                     "object": "flask", "source": "RESEARCH_BRIEF"})]
    assert Orchestrator._knowledge_gap_evidence(history) == []


def test_repeated_low_authority_failure_is_knowledge_gap_evidence():
    sourced = {"subject": "app.py", "predicate": "depends_on", "object": "flask", "source": "RESEARCH_BRIEF"}
    history = [_checkpoint("imports_flask", sourced=sourced), _checkpoint("imports_flask", sourced=sourced)]
    evidence = Orchestrator._knowledge_gap_evidence(history)
    assert len(evidence) == 1
    assert evidence[0]["check_id"] == "imports_flask"
    assert evidence[0]["failed_checkpoints"] == 2
    assert evidence[0]["sourced_from"]["source"] == "RESEARCH_BRIEF"
    assert "app.py depends_on flask" in evidence[0]["suggested_question"]


def test_repeated_failure_of_user_confirmed_claim_stays_local():
    sourced = {"subject": "app.py", "predicate": "depends_on", "object": "flask", "source": "USER_CORRECTION"}
    history = [_checkpoint("imports_flask", sourced=sourced), _checkpoint("imports_flask", sourced=sourced)]
    assert Orchestrator._knowledge_gap_evidence(history) == []


def test_repeated_failure_without_provenance_stays_local():
    # Absence of grounding is never grounds to escalate (conservative default).
    history = [_checkpoint("smoke_run"), _checkpoint("smoke_run")]
    assert Orchestrator._knowledge_gap_evidence(history) == []


def test_passing_checks_are_not_evidence():
    sourced = {"subject": "a", "predicate": "p", "object": "o", "source": "INFERRED"}
    history = [
        _checkpoint("check_a", sourced=sourced, status="pass"),
        _checkpoint("check_a", sourced=sourced, status="pass"),
    ]
    assert Orchestrator._knowledge_gap_evidence(history) == []
