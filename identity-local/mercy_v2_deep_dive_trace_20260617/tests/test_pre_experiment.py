"""Behavior tests for the pre-experiment probe organ (Move 2B).

Covers: conservative probe-question parsing, real end-to-end API-existence
probes against the stdlib, the seam with mercy_gap_analysis (REAL classify_gaps
output feeds run_probes - no hand-built fixtures at the seam, so a field rename
on either side fails loudly here), the probe budget, JSON round-trips, the
finding->Belief mapping, and apply_probe_findings_to_brief semantics.
"""

import dataclasses
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_belief_lattice import BeliefSource, BeliefType  # noqa: E402
from mercy_gap_analysis import classify_gaps  # noqa: E402
from mercy_pre_experiment import (  # noqa: E402
    MAX_PROBES_PER_PHASE,
    PROBE_KIND_API_EXISTENCE,
    PROBE_OBSERVED,
    PROBE_UNDEFINED,
    apply_probe_findings_to_brief,
    finding_to_belief,
    parse_api_existence_target,
    probe_run_records_payload,
    run_api_existence_probe,
    run_probes,
)


# ---------------------------------------------------------------------------
# Parsing (conservative: unsure -> None, never a guess)
# ---------------------------------------------------------------------------

def test_parse_api_existence_target_table():
    cases = [
        ("Does the requests library expose a Session.mount method?", ("requests", "Session.mount")),
        ("Does the json library expose a dumps method?", ("json", "dumps")),
        ("does the collections module have a Counter class?", ("collections", "Counter")),
        ("does `json.dumps` exist?", ("json", "dumps")),
        ("Is os.path.join available?", ("os", "path.join")),
        # Conservative refusals:
        ("Does numpy expose a method for X?", None),          # no library/module keyword
        ("Which modeling approach is most appropriate here?", None),
        ("What is the schema of the input events.jsonl file?", None),
        ("", None),
        # Two distinct candidates -> refuse:
        ("Does the requests library expose a Session.mount method, or does `json.dumps` exist?", None),
    ]
    for question, expected in cases:
        assert parse_api_existence_target(question) == expected, question


# ---------------------------------------------------------------------------
# Real probes against the stdlib (deterministic, no LLM)
# ---------------------------------------------------------------------------

def test_probe_observes_true_for_existing_api():
    f = run_api_existence_probe("json", "dumps", gap_id="g", probe_question="q")
    assert f.status == PROBE_OBSERVED
    assert f.object == "true"
    assert f.subject == "json.dumps"
    assert f.predicate == "exists"


def test_probe_walks_dotted_attributes():
    f = run_api_existence_probe("os", "path.join", gap_id="g", probe_question="q")
    assert f.status == PROBE_OBSERVED
    assert f.object == "true"


def test_probe_handles_dotted_package_modules():
    # xml.etree.ElementTree.parse only resolves if the probe imports the longest
    # importable module prefix instead of naively importing "xml".
    f = run_api_existence_probe("xml", "etree.ElementTree.parse", gap_id="g", probe_question="q")
    assert f.status == PROBE_OBSERVED
    assert f.object == "true"


# ---------------------------------------------------------------------------
# Seam with mercy_gap_analysis (Move 2A -> 2B contract, locked on real output)
# ---------------------------------------------------------------------------

def test_run_probes_consumes_real_classify_gaps_output():
    classified = classify_gaps(
        [{"category": "lib", "question": "Does the json library expose a dumps method?"}],
        [],
    )
    assert len(classified["probe_resolvable"]) == 1  # the 2A contract still holds
    findings = run_probes(classified["probe_resolvable"])
    assert len(findings) == 1
    f = findings[0]
    assert f.gap_id == "lib"
    assert f.gap_kind == "research_gap"
    assert f.status == PROBE_OBSERVED
    assert f.object == "true"
    assert f.probe_question  # carried through from the classified gap


# ---------------------------------------------------------------------------
# Budget + robustness
# ---------------------------------------------------------------------------

def test_probe_budget_is_capped_and_visible():
    gap = {
        "gap_id": "lib", "kind": "research_gap",
        "question": "Does the json library expose a dumps method?",
        "classification": "probe_resolvable", "reason": "empirical",
        "probe_question": "Does the json library expose a dumps method?",
    }
    findings = run_probes([dict(gap, gap_id=f"lib{i}") for i in range(4)], max_probes=2)
    assert len(findings) == 4  # over-budget gaps still get a VISIBLE finding
    statuses = [f.status for f in findings]
    assert statuses[:2] == [PROBE_OBSERVED, PROBE_OBSERVED]
    assert statuses[2:] == [PROBE_UNDEFINED, PROBE_UNDEFINED]
    assert all(f.reason.startswith("probe_budget_exceeded") for f in findings[2:])
    assert MAX_PROBES_PER_PHASE >= 1


def test_run_probes_handles_none_and_nondict():
    assert run_probes(None) == []
    findings = run_probes(["bad", None, {"gap_id": "x", "kind": "research_gap", "probe_question": ""}])
    assert len(findings) == 1
    assert findings[0].status == PROBE_UNDEFINED


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------

def test_payload_round_trips_through_json():
    findings = run_probes([
        {"gap_id": "lib", "kind": "research_gap",
         "probe_question": "Does the json library expose a dumps method?"},
        {"gap_id": "x", "kind": "research_gap", "probe_question": "gibberish"},
    ])
    payload = probe_run_records_payload(findings)
    assert len(payload) == 2
    restored = json.loads(json.dumps(payload))
    assert restored[0]["status"] == PROBE_OBSERVED
    assert restored[0]["run_record"]["probe_kind"] == PROBE_KIND_API_EXISTENCE
    assert restored[1]["status"] == PROBE_UNDEFINED
    assert restored[1]["run_record"] is None


# ---------------------------------------------------------------------------
# Finding -> Belief (matches the lattice docstring shape)
# ---------------------------------------------------------------------------

def test_finding_to_belief_field_by_field():
    f = run_api_existence_probe("json", "dumps", gap_id="lib", probe_question="q")
    belief = finding_to_belief(f)
    assert belief.subject == "json.dumps"
    assert belief.predicate == "exists"
    assert belief.object == "true"
    assert belief.source == BeliefSource.OBSERVED
    assert belief.confidence == 1.0
    assert belief.type == BeliefType.FACT
    assert belief.evidence_url == f"probe:{f.run_record.probe_id}"
    metadata = dict(belief.metadata)
    assert metadata["probe_id"] == f.run_record.probe_id
    assert metadata["gap_id"] == "lib"
    assert metadata["exit_code"] == "0"
    assert metadata["command"]


# ---------------------------------------------------------------------------
# apply_probe_findings_to_brief (pure; the only signal 2C consumes)
# ---------------------------------------------------------------------------

def _brief():
    return {
        "known_facts": ["existing: fact"],
        "blocking_gaps": [
            {"category": "lib", "reason": "insufficient evidence",
             "question": "Does the json library expose a dumps method?"},
            {"category": "other", "reason": "insufficient evidence", "question": "?"},
        ],
        "open_decisions": [
            {"decision_key": "required_features", "reason": "need behaviors"},
            {"decision_key": "output_format", "reason": "need a format"},
        ],
    }


def test_observed_research_gap_removes_blocking_gap_and_adds_fact():
    findings = run_probes([{"gap_id": "lib", "kind": "research_gap",
                            "probe_question": "Does the json library expose a dumps method?"}])
    out = apply_probe_findings_to_brief(_brief(), findings)
    assert [g["category"] for g in out["blocking_gaps"]] == ["other"]
    probe_facts = [fact for fact in out["known_facts"] if "observed via probe run" in fact]
    assert len(probe_facts) == 1
    assert "json.dumps exists=true" in probe_facts[0]
    assert findings[0].run_record.probe_id in probe_facts[0]
    assert out["probe_findings"][0]["status"] == PROBE_OBSERVED


def test_observed_open_decision_annotates_never_deletes():
    findings = run_probes([{"gap_id": "required_features", "kind": "open_decision",
                            "probe_question": "Does the json library expose a dumps method?"}])
    out = apply_probe_findings_to_brief(_brief(), findings)
    decisions = {d["decision_key"]: d for d in out["open_decisions"]}
    assert len(out["open_decisions"]) == 2  # nothing deleted
    assert decisions["required_features"]["resolved_by_probe"] == findings[0].run_record.probe_id
    assert decisions["required_features"]["observed_value"] == "true"
    assert "resolved_by_probe" not in decisions["output_format"]


def test_undefined_finding_lands_in_deferrals_and_gap_survives():
    findings = run_probes([{"gap_id": "lib", "kind": "research_gap",
                            "probe_question": "entirely unparseable question"}])
    out = apply_probe_findings_to_brief(_brief(), findings)
    assert [g["category"] for g in out["blocking_gaps"]] == ["lib", "other"]  # untouched
    assert len(out["probe_deferrals"]) == 1
    assert out["probe_deferrals"][0]["gap_id"] == "lib"
    assert out["probe_deferrals"][0]["reason"].startswith("unparseable_question")


def test_preference_decision_never_annotated_even_if_observed():
    # Defense in depth: run_probes refuses preferences, but apply must also
    # refuse to annotate one if handed an observed preference finding directly.
    real = run_api_existence_probe("json", "dumps", gap_id="output_format", probe_question="q")
    forced = dataclasses.replace(real, gap_kind="open_decision")
    out = apply_probe_findings_to_brief(_brief(), [forced])
    decisions = {d["decision_key"]: d for d in out["open_decisions"]}
    assert "resolved_by_probe" not in decisions["output_format"]


def test_observed_false_creates_dead_api_renegotiation_decision():
    # The 2026-06-11 eval finding: the probe KNEW parse_strict was false before
    # the build, but nothing acted on it — the build proceeded and failed late.
    # An observed-false finding on a goal-referenced API must surface a
    # RENEGOTIATION decision with NO default, so auto-answers cannot push past
    # it and the user decides before any build.
    findings = run_probes([{"gap_id": "api_existence::json.parse_strict", "kind": "research_gap",
                            "probe_question": "Does the json library expose a parse_strict function?"}])
    assert findings[0].object == "false"
    out = apply_probe_findings_to_brief(_brief(), findings)
    dead = [d for d in out["open_decisions"] if d.get("decision_key", "").startswith("dead_api::")]
    assert len(dead) == 1
    assert dead[0]["decision_key"] == "dead_api::json.parse_strict"
    assert dead[0]["recommended_default"] == ""  # substantive: never auto-answerable
    assert dead[0]["dead_api"] is True
    assert findings[0].run_record.probe_id in dead[0]["reason"]
    # the existence QUESTION itself is answered (gap resolved + fact recorded)
    assert any("exists=false" in fact for fact in out["known_facts"])


def test_observed_true_creates_no_dead_api_decision():
    findings = run_probes([{"gap_id": "lib", "kind": "research_gap",
                            "probe_question": "Does the json library expose a dumps method?"}])
    assert findings[0].object == "true"
    out = apply_probe_findings_to_brief(_brief(), findings)
    assert not any(d.get("decision_key", "").startswith("dead_api::") for d in out["open_decisions"])


def test_dead_api_decision_not_duplicated():
    findings = run_probes([{"gap_id": "api_existence::json.parse_strict", "kind": "research_gap",
                            "probe_question": "Does the json library expose a parse_strict function?"}])
    brief = apply_probe_findings_to_brief(_brief(), findings)
    again = apply_probe_findings_to_brief(brief, findings)
    dead = [d for d in again["open_decisions"] if d.get("decision_key", "").startswith("dead_api::")]
    assert len(dead) == 1


def test_apply_does_not_mutate_input_brief():
    brief = _brief()
    findings = run_probes([{"gap_id": "lib", "kind": "research_gap",
                            "probe_question": "Does the json library expose a dumps method?"}])
    apply_probe_findings_to_brief(brief, findings)
    assert len(brief["blocking_gaps"]) == 2
    assert "probe_findings" not in brief
