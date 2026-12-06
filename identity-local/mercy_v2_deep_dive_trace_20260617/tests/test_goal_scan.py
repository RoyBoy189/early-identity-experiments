"""Tests for the goal-scan organ (Move 3A) — written before the organ exists.

The organ deterministically extracts API references from goal text and seeds
them as investigation candidates in EXACTLY the probe-parseable phrasing, so
the parent names API-existence unknowns instead of relying on the model
noticing its own hallucinations (live dogfood 2026-06-10: it didn't).

Also covers the two anti-hallucination layers in build_knowledge_brief:
  - probe-first authority: seeded categories ALWAYS survive to blocking_gaps
    (the probe always runs; OBSERVED dominates RESEARCH_BRIEF at freeze).
  - token-grounding gate: a seeded category's brief enters known_facts only if
    the attribute token literally appears in retained source material
    (snippets/extracts) — never on the strength of the model's own prose.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_gap_analysis import classify_gaps  # noqa: E402
from mercy_goal_scan import (  # noqa: E402
    GOAL_SCAN_METHOD,
    GOAL_SCAN_SEEDED_BY,
    MAX_GOAL_SCAN_CANDIDATES,
    extract_api_candidates,
    merge_into_investigations,
    probe_prompt,
)
from mercy_parent_loop import build_grounding_preview_payload, build_knowledge_brief  # noqa: E402
from mercy_pre_experiment import parse_api_existence_target, run_probes  # noqa: E402


def _targets(goal):
    return [(c.module, c.attribute) for c in extract_api_candidates(goal)]


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------

def test_extraction_table():
    cases = [
        # possessive with library word
        ("Build a CLI that validates events using the json library's parse_strict function.",
         [("json", "parse_strict")]),
        # probe-shaped already in the goal (the default dogfood goal)
        ("Build a CLI that checks whether the requests library exposes a Session.mount method.",
         [("requests", "Session.mount")]),
        # "the Y function from the X module"
        ("Use the dumps function from the json module to serialize.",
         [("json", "dumps")]),
        # backticked dotted path
        ("Call `xml.etree.ElementTree.parse` on the input file.",
         [("xml", "etree.ElementTree.parse")]),
        # dotted call with parens
        ("The script calls collections.Counter(...) to tally results.",
         [("collections", "Counter")]),
    ]
    for goal, expected in cases:
        assert _targets(goal) == expected, goal


def test_round_trip_lock_emitter_and_parser_agree():
    # THE load-bearing test: every emitted prompt must parse back to the exact
    # (module, attribute) by the probe organ's own parser — forever.
    goals = [
        "use the json library's parse_strict function",
        "checks whether the requests library exposes a Session.mount method",
        "call `zlib.compressobj_ex` to compress",
        "uses pathlib.PurePosixPath(...) for paths",
        "the dumps function from the json module",
    ]
    for goal in goals:
        for candidate in extract_api_candidates(goal):
            assert parse_api_existence_target(candidate.prompt) == (candidate.module, candidate.attribute), (
                f"round-trip broke for {candidate.prompt!r}"
            )


def test_negative_table():
    cases = [
        "Build a tool that writes a JSON report report.json from data.csv.",  # file extensions
        "Save the output to out.xlsx and main.py.",
        "Use the standard library's json module.",                            # stopword module + non-member noun
        "What should the output format be?",                                  # no API context
        "Requires version 3.12.1 or newer.",                                  # digits fail identifier gate
        "The config lives in app.settings somewhere.",                        # bare dotted, no API context
        "",
    ]
    for goal in cases:
        assert _targets(goal) == [], goal


def test_cap_and_determinism():
    goal = (
        "Use the json library's parse_strict function, the zlib library's compressobj_ex function, "
        "the os library's scandir_all function, and the re library's fullmatch_ex function."
    )
    first = extract_api_candidates(goal)
    second = extract_api_candidates(goal)
    assert [(c.module, c.attribute) for c in first] == [(c.module, c.attribute) for c in second]
    assert len(first) == MAX_GOAL_SCAN_CANDIDATES == 3
    assert [(c.module, c.attribute) for c in first] == [
        ("json", "parse_strict"), ("zlib", "compressobj_ex"), ("os", "scandir_all"),
    ]  # textual order, cap 3


def test_candidate_shape_and_prompt():
    candidate = extract_api_candidates("use the json library's parse_strict function")[0]
    assert candidate.category == "api_existence::json.parse_strict"
    assert candidate.prompt == probe_prompt("json", "parse_strict", "function")
    assert candidate.pattern_id  # auditability: which pattern fired
    inv = candidate.as_investigation()
    assert inv["method"] == GOAL_SCAN_METHOD == "web_research"
    assert inv["seeded_by"] == GOAL_SCAN_SEEDED_BY
    assert inv["category"] == candidate.category
    assert inv["prompt"] == candidate.prompt


# ---------------------------------------------------------------------------
# Merge / dedupe
# ---------------------------------------------------------------------------

def test_merge_appends_after_model_items_and_dedupes():
    model_invs = [
        {"method": "web_research", "category": "libs",
         "prompt": "Does the json library expose a parse_strict function?", "why": "model named it"},
        {"method": "parent_judgement", "category": "scope", "prompt": "clarify scope", "why": "w"},
    ]
    candidates = extract_api_candidates(
        "use the json library's parse_strict function and the zlib library's compressobj_ex function"
    )
    merged = merge_into_investigations(model_invs, candidates)
    # model items untouched, in place, first
    assert merged[0] == model_invs[0] and merged[1] == model_invs[1]
    # json.parse_strict deduped (model prompt parses to the same target); zlib appended
    appended = merged[2:]
    assert len(appended) == 1
    assert appended[0]["category"] == "api_existence::zlib.compressobj_ex"


def test_merge_dedupes_by_category():
    existing = [{"method": "web_research", "category": "api_existence::json.parse_strict",
                 "prompt": "anything", "why": "w"}]
    candidates = extract_api_candidates("use the json library's parse_strict function")
    assert merge_into_investigations(existing, candidates) == existing


# ---------------------------------------------------------------------------
# Seam-lock: the REAL chain, no invented fixtures
# ---------------------------------------------------------------------------

def test_seam_lock_goal_to_observed_false():
    goal = ("Build a Python CLI codec_check.py that validates events using the json "
            "library's parse_strict function and prints a summary.")
    # Under pytest, reason_about_goal takes its deterministic fallback path and
    # the goal-scan merge runs on top of it — the real wiring.
    plan = build_grounding_preview_payload(
        goal, requested_outcome="build", task_class_guess="", gate_decision="",
        codebase_path="", local_artifacts=[],
    )
    seeded = [inv for inv in plan["investigations"] if inv.get("seeded_by") == GOAL_SCAN_SEEDED_BY]
    assert len(seeded) == 1
    assert seeded[0]["category"] == "api_existence::json.parse_strict"

    brief = build_knowledge_brief(
        goal, requested_outcome="build", research_profile="", spec={}, discovery={},
        gathered={"reasoning_plan": plan, "research": []}, missing_fields=[],
    )
    gaps = [g for g in brief["blocking_gaps"] if g["category"] == "api_existence::json.parse_strict"]
    assert len(gaps) == 1
    assert gaps[0]["question"] == seeded[0]["prompt"]

    classified = classify_gaps(brief["blocking_gaps"], [])
    seeded_resolvable = [g for g in classified["probe_resolvable"]
                         if g["gap_id"] == "api_existence::json.parse_strict"]
    assert len(seeded_resolvable) == 1

    findings = run_probes(seeded_resolvable)
    assert findings[0].status == "observed"
    assert findings[0].object == "false"  # the hallucinated API, caught before building


# ---------------------------------------------------------------------------
# Layer 1: probe-first authority (seeded gaps survive ANY brief)
# ---------------------------------------------------------------------------

def _gathered_with_hallucinated_brief(plan, *, extracts_text):
    return {
        "reasoning_plan": plan,
        "research": [{
            "research_category": "api_existence::json.parse_strict",
            "question": "Does the json library expose a parse_strict function?",
            "brief": "Yes — json.parse_strict performs strict validation of JSON documents.",
            "sources": ["https://docs.python.org/3/library/json.html"],
            "fetched_urls": ["https://docs.python.org/3/library/json.html"],
            "extracts": [{"url": "https://docs.python.org/3/library/json.html",
                          "extract": extracts_text}],
            "sufficiency": "sufficient",
        }],
    }


def test_probe_first_seeded_gap_survives_sufficient_brief():
    goal = "Validate events using the json library's parse_strict function."
    plan = build_grounding_preview_payload(
        goal, requested_outcome="build", task_class_guess="", gate_decision="",
        codebase_path="", local_artifacts=[],
    )
    gathered = _gathered_with_hallucinated_brief(plan, extracts_text="json.dumps json.loads JSONDecodeError")
    brief = build_knowledge_brief(
        goal, requested_outcome="build", research_profile="", spec={}, discovery={},
        gathered=gathered, missing_fields=[],
    )
    # seeded category: gap survives even though the brief looked "sufficient"
    assert any(g["category"] == "api_existence::json.parse_strict" for g in brief["blocking_gaps"])


def test_non_seeded_category_keeps_current_behavior():
    # Regression lock: a NON-seeded category with a brief is still skipped.
    gathered = {
        "reasoning_plan": {"investigations": [
            {"method": "web_research", "category": "libs", "prompt": "what libs?", "why": "w"},
        ]},
        "research": [{
            "research_category": "libs", "question": "what libs?",
            "brief": "Use the standard library.",
            "sources": ["https://docs.python.org/3/library/json.html"],
            "fetched_urls": [], "sufficiency": "sufficient",
        }],
    }
    brief = build_knowledge_brief(
        "a goal", requested_outcome="build", research_profile="", spec={}, discovery={},
        gathered=gathered, missing_fields=[],
    )
    assert not any(g["category"] == "libs" for g in brief["blocking_gaps"])


# ---------------------------------------------------------------------------
# Layer 2: token-grounding gate on known_facts
# ---------------------------------------------------------------------------

def test_hallucinated_brief_blocked_from_known_facts():
    goal = "Validate events using the json library's parse_strict function."
    plan = build_grounding_preview_payload(
        goal, requested_outcome="build", task_class_guess="", gate_decision="",
        codebase_path="", local_artifacts=[],
    )
    # extracts never mention parse_strict -> the brief is ungrounded prose
    gathered = _gathered_with_hallucinated_brief(plan, extracts_text="json.dumps json.loads JSONDecodeError")
    brief = build_knowledge_brief(
        goal, requested_outcome="build", research_profile="", spec={}, discovery={},
        gathered=gathered, missing_fields=[],
    )
    assert not any("parse_strict" in fact for fact in brief["known_facts"])
    assert any("parse_strict" in claim for claim in brief["unsupported_claims"])


def test_grounded_brief_admitted_to_known_facts():
    goal = "Validate events using the json library's parse_strict function."
    plan = build_grounding_preview_payload(
        goal, requested_outcome="build", task_class_guess="", gate_decision="",
        codebase_path="", local_artifacts=[],
    )
    # extracts DO mention the token -> the brief is grounded in source material
    gathered = _gathered_with_hallucinated_brief(
        plan, extracts_text="The parse_strict helper validates JSON strictly.")
    brief = build_knowledge_brief(
        goal, requested_outcome="build", research_profile="", spec={}, discovery={},
        gathered=gathered, missing_fields=[],
    )
    assert any("parse_strict" in fact for fact in brief["known_facts"])


# ---------------------------------------------------------------------------
# A1 (2026-06-13): doc-scan probe candidates — API references in REFERENCED
# DOCUMENTS feed the probe organ, gated on the document expressing its own
# doubt. The chaos-ML handout's planted gold: "NumPy provides no built-in
# Lyapunov routine ... numpy's lyapunov_spectrum function only if it actually
# exists ... Verify before depending on it." The goal-scan patterns miss this
# (bare possessive, not "numpy library's"); the uncertainty gate makes a
# doc-specific extractor safe for long prose.
# ---------------------------------------------------------------------------

from mercy_goal_scan import extract_doc_api_candidates  # noqa: E402

CHAOS_CAUTION = (
    "Implementation caution for later phases: NumPy provides no built-in Lyapunov "
    "routine — the protocol should reference numpy's lyapunov_spectrum function only "
    "if it actually exists in the pinned version, and otherwise specify the Benettin "
    "algorithm explicitly. Verify before depending on it."
)


def test_doc_scan_catches_uncertainty_flagged_api():
    cands = extract_doc_api_candidates(CHAOS_CAUTION)
    targets = [(c.module, c.attribute) for c in cands]
    assert ("numpy", "lyapunov_spectrum") in targets
    # round-trips the probe parser (the whole point of the shared shape)
    cand = next(c for c in cands if (c.module, c.attribute) == ("numpy", "lyapunov_spectrum"))
    assert parse_api_existence_target(cand.prompt) == ("numpy", "lyapunov_spectrum")


def test_doc_scan_uncertainty_gate_requires_doubt_cue():
    # Same API named WITHOUT any verify/doubt language -> no candidate. In a
    # long document we only probe APIs the author themselves flagged uncertain.
    confident = ("The pipeline calls numpy's lyapunov_spectrum function to estimate "
                 "the exponent, then plots the rollout horizon.")
    assert extract_doc_api_candidates(confident) == []


def test_doc_scan_no_api_is_a_noop():
    assert extract_doc_api_candidates("A plain prose paragraph about chaos and horizons.") == []
    assert extract_doc_api_candidates("") == []


def test_doc_scan_cap_holds():
    text = " ".join(
        f"Verify before depending: mod{i}'s thing_{i} function may not exist."
        for i in range(8)
    )
    assert len(extract_doc_api_candidates(text)) <= MAX_GOAL_SCAN_CANDIDATES


def test_doc_scan_seam_seeds_investigation_from_excerpt():
    # The real wiring: an excerpt carrying the caution seeds a probe candidate
    # through build_grounding_preview_payload -> reason_about_goal.
    goal = "Read the handout and produce the deliverables it recommends."
    excerpts = [{"name": "HANDOUT.md", "excerpt": CHAOS_CAUTION, "truncated": False}]
    plan = build_grounding_preview_payload(
        goal, requested_outcome="build", task_class_guess="", gate_decision="",
        codebase_path="", local_artifacts=[], document_excerpts=excerpts,
    )
    seeded = [inv for inv in plan["investigations"]
              if inv.get("category") == "api_existence::numpy.lyapunov_spectrum"]
    assert len(seeded) == 1
    assert seeded[0]["seeded_by"] == GOAL_SCAN_SEEDED_BY
    assert parse_api_existence_target(seeded[0]["prompt"]) == ("numpy", "lyapunov_spectrum")


def test_doc_scan_seam_noop_without_excerpts():
    # No excerpts -> no doc-sourced seeds (goal text alone here names no API).
    goal = "Read the handout and produce the deliverables it recommends."
    plan = build_grounding_preview_payload(
        goal, requested_outcome="build", task_class_guess="", gate_decision="",
        codebase_path="", local_artifacts=[],
    )
    assert not [inv for inv in plan["investigations"]
                if str(inv.get("category", "")).startswith("api_existence::")]


def test_a1_seeded_investigations_survive_executed_plan_merge():
    # Live C5 finding (2026-06-13): the model's executed reasoning_plan dropped
    # the doc-scan-seeded api_existence investigation, so the probe never fired.
    # _merge_seeded_investigations carries seeded items from the preview plan
    # into the executed plan so build_knowledge_brief's probe-first authority
    # sees them.
    from mercy_server import _merge_seeded_investigations
    preview_plan = {"investigations": [
        {"category": "Handout Content Analysis", "method": "web_research", "seeded_by": ""},
        {"category": "api_existence::numpy.lyapunov_spectrum", "method": "web_research",
         "seeded_by": "goal_scan", "prompt": "Does the numpy library expose a lyapunov_spectrum function?"},
    ]}
    executed_plan = {"investigations": [
        {"category": "Handout Content Analysis", "method": "web_research", "seeded_by": ""},
        {"category": "Handout Context Review", "method": "web_research", "seeded_by": ""},
    ]}
    merged = _merge_seeded_investigations(executed_plan, preview_plan)
    cats = [i["category"] for i in merged["investigations"]]
    assert "api_existence::numpy.lyapunov_spectrum" in cats  # seeded item carried over
    assert "Handout Context Review" in cats                  # model's items preserved
    # idempotent: seeded item already present -> not duplicated
    merged2 = _merge_seeded_investigations(merged, preview_plan)
    assert merged2["investigations"].count(
        next(i for i in merged["investigations"]
             if i["category"] == "api_existence::numpy.lyapunov_spectrum")) == 1


def test_a1_merge_uses_preview_plan_when_executed_empty():
    from mercy_server import _merge_seeded_investigations
    preview_plan = {"investigations": [{"category": "x", "seeded_by": "goal_scan"}]}
    assert _merge_seeded_investigations(None, preview_plan) == preview_plan
    assert _merge_seeded_investigations({}, preview_plan) == preview_plan
