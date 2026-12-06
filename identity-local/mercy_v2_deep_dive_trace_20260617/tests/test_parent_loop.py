import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_parent_loop import (  # noqa: E402
    GATE_FAST_PATH_ALLOWED,
    GATE_GROUNDING_REQUIRED,
    build_contract_revision_request,
    build_knowledge_brief,
    clarification_prompts_from_brief,
    contract_profile_subtype,
    deterministic_gate_decision,
    profiled_query_plan,
    scaffold_matches_frozen_contract,
)


def _substantive(brief):
    return [d for d in brief["open_decisions"] if d.get("decision_key", "").startswith("substantive::")]


def test_underspecified_build_goal_gets_substantive_questions():
    # 2026-06-11 eval finding: "Build me something to organize my reading list"
    # got ONLY workflow questions (format? interface?), auto-answers pushed it
    # through, and the build failed. A build goal with no concrete deliverables,
    # filenames, or behaviors must ask what the thing should DO — with no
    # default, so nothing can auto-answer past it.
    brief = build_knowledge_brief(
        "Build me something to help organize my reading list.",
        requested_outcome="build", research_profile="", spec={}, discovery={},
        gathered={"reasoning_plan": {
            "investigations": [],
            "expected_questions": [
                "Should the reading list track books, articles, or both?",
                "Do you want due dates and progress tracking?",
            ],
        }, "research": []},
        missing_fields=[],
    )
    questions = _substantive(brief)
    assert len(questions) == 2
    assert questions[0]["reason"] == "Should the reading list track books, articles, or both?"
    assert all(q["recommended_default"] == "" for q in questions)
    assert all(q["gap_refs"] == ["goal_underspecified"] for q in questions)
    # and the prompt builder renders the question text itself
    prompts = clarification_prompts_from_brief(
        {}, knowledge_brief=brief, missing_fields=[questions[0]["decision_key"]])
    assert prompts[0]["question"] == "Should the reading list track books, articles, or both?"


def test_underspecified_goal_without_model_questions_gets_deterministic_fallback():
    brief = build_knowledge_brief(
        "Build me something nice.",
        requested_outcome="build", research_profile="", spec={}, discovery={},
        gathered={"reasoning_plan": {"investigations": [], "expected_questions": []}, "research": []},
        missing_fields=[],
    )
    questions = _substantive(brief)
    assert len(questions) == 1
    assert "What should this actually do" in questions[0]["reason"]


def test_concrete_build_goal_gets_no_substantive_questions():
    brief = build_knowledge_brief(
        "Build csv_summary.py that writes summary.json.",
        requested_outcome="build", research_profile="",
        spec={"exact_filenames": ["csv_summary.py", "summary.json"]}, discovery={},
        gathered={"reasoning_plan": {"investigations": [],
                                     "expected_questions": ["irrelevant?"]}, "research": []},
        missing_fields=[],
    )
    assert _substantive(brief) == []


def test_research_delivery_gets_no_substantive_questions():
    brief = build_knowledge_brief(
        "Research proof barriers for P versus NP.",
        requested_outcome="research_delivery", research_profile="", spec={}, discovery={},
        gathered={"reasoning_plan": {"investigations": [],
                                     "expected_questions": ["which barrier?"]}, "research": []},
        missing_fields=[],
    )
    assert _substantive(brief) == []


def test_parent_loop_deterministic_gate():
    spreadsheet = deterministic_gate_decision(
        "Build software that creates a spreadsheet from the photo at reference/input.png.",
        requested_outcome="build",
        task_class_guess="artifact_generator",
        input_types=["image"],
        artifact_formats=["xlsx"],
    )
    ml = deterministic_gate_decision(
        "Build a Kaggle-ready sprite GAN training pipeline with checkpoints and sample images.",
        requested_outcome="build",
        task_class_guess="tool_or_cli",
    )
    theory = deterministic_gate_decision(
        "Research proof barriers for P versus NP and produce a reading roadmap with evidence.",
        requested_outcome="research_delivery",
    )
    calculator = deterministic_gate_decision(
        "Build a single-file calculator web app named calculator_app.html with add subtract multiply divide and clear.",
        requested_outcome="build",
        task_class_guess="web_app",
    )

    assert spreadsheet["gate_decision"] == GATE_GROUNDING_REQUIRED
    assert ml["gate_decision"] == GATE_GROUNDING_REQUIRED
    assert theory["gate_decision"] == GATE_GROUNDING_REQUIRED
    assert calculator["gate_decision"] == GATE_GROUNDING_REQUIRED


def test_parent_loop_query_rewrites_are_bounded_and_shaped():
    goal = (
        "Research the proof barriers for P versus NP: relativization, natural proofs, and algebrization. "
        "Compare what each barrier blocks, list the canonical papers, and produce a graduate reading roadmap "
        "plus one narrow open direction for further study."
    )
    plan = profiled_query_plan(goal, research_profile="research_delivery")
    queries = [item["query"] for item in plan]
    assert queries
    assert len(queries) <= 6
    assert all(len(query.split()) <= 20 for query in queries)
    assert not any(query.strip() == goal.strip() for query in queries)
    assert any("canonical paper" in query or "survey" in query for query in queries)


def test_parent_loop_knowledge_brief_traces_clarification_to_evidence_and_gaps():
    spec = {
        "research_profile": "ml_training_pipeline",
        "artifact_formats": [],
        "required_row_labels": [],
    }
    gathered = {
        "research_profile": "ml_training_pipeline",
        "research": [
            {
                "question": "sprite pipeline Kaggle free GPU lightweight architecture constraints",
                "brief": "Kaggle free GPU runs are safer with small DCGAN-style baselines and a narrow first deliverable.",
                "research_category": "environment constraints",
                "sources": ["https://docs.pytorch.org/tutorials/beginner/dcgan_faces_tutorial.html"],
                "fetched_urls": ["https://docs.pytorch.org/tutorials/beginner/dcgan_faces_tutorial.html"],
                "fetch_failures": [],
                "evidence_level": "fetched_extract",
                "sufficiency": "sufficient",
            }
        ],
        "actual_sources": [{"source_id": "rq1"}],
    }
    brief = build_knowledge_brief(
        "Build a Kaggle-ready pixel-art sprite generator.",
        requested_outcome="build",
        research_profile="ml_training_pipeline",
        spec=spec,
        discovery={},
        gathered=gathered,
        missing_fields=["delivery_shape", "output_artifacts", "generation_scope"],
    )
    prompts = clarification_prompts_from_brief(
        spec,
        knowledge_brief=brief,
        missing_fields=["delivery_shape", "output_artifacts", "generation_scope"],
    )
    assert brief["open_decisions"]
    assert all(item["evidence_refs"] or item["gap_refs"] for item in brief["open_decisions"])
    assert all(prompt["why_this_question_is_needed"] for prompt in prompts)
    assert all(("evidence_refs" in prompt and "gap_refs" in prompt) for prompt in prompts)


def test_parent_loop_contract_subtypes_and_scaffold_match():
    ml_contract = {
        "task_class": "tool_or_cli",
        "deliverables": ["train_pipeline.py", "train_pipeline.ipynb", "README.md"],
        "structure": {"pipeline_kind": "ml_training"},
        "artifact_formats": [],
    }
    cli_contract = {
        "task_class": "tool_or_cli",
        "deliverables": ["job_tracker.py"],
        "structure": {},
        "artifact_formats": [],
    }
    assert contract_profile_subtype(ml_contract) == "software_obligations"
    assert contract_profile_subtype(cli_contract) == "software_obligations"
    assert scaffold_matches_frozen_contract({"deliverables": ["train_pipeline.py", "README.md"]}, {"artifact_paths": ["train_pipeline.py", "README.md"]}) is True
    assert scaffold_matches_frozen_contract({"deliverables": ["train_pipeline.py", "README.md"]}, {"artifact_paths": ["other.py"]}) is False


def test_parent_loop_contract_revision_request_has_diff_summary():
    payload = build_contract_revision_request(
        {"deliverables": ["job_tracker.py"], "interface_shape": "cli"},
        {"deliverables": ["train_pipeline.py", "train_pipeline.ipynb"], "interface_shape": "script"},
        reason="user clarified the deliverables and software surface",
    )
    assert payload["phase"] == "contract_revision_request"
    assert payload["reason"] == "user clarified the deliverables and software surface"
    assert payload["diff_summary"]


# ---------------------------------------------------------------------------
# A2 (2026-06-13): answer-from-evidence-before-asking. When Mercy's own
# proposal already answers a "which deliverables" substantive question, render
# it confirm-or-correct instead of open-asking (the substantive::01-while-the-
# proposal-already-lists-them class, seen in all four live runs).
# ---------------------------------------------------------------------------

def _brief_with_substantive(question_text, decision_key="substantive::01"):
    return {
        "open_decisions": [
            {"decision_key": decision_key, "reason": question_text,
             "gap_refs": ["goal_underspecified"]},
        ],
    }


def test_a2_deliverables_list_question_gets_proposal_confirm():
    brief = _brief_with_substantive(
        "What specific deliverables does the handout recommend as first priorities?")
    spec = {"proposed_deliverables": ["research_brief.md", "taxonomy_v1.md", "catalog.jsonl"]}
    prompts = clarification_prompts_from_brief(
        spec, knowledge_brief=brief, missing_fields=["substantive::01"])
    q = prompts[0]
    assert "confirm or correct" in q["question"].lower()
    assert "research_brief.md" in q["question"]
    assert q["recommended_default"] == ["research_brief.md", "taxonomy_v1.md", "catalog.jsonl"]


def test_a2_format_question_stays_open_even_with_proposal():
    # "What FORMAT should the deliverables be produced in?" is NOT a
    # which-deliverables question — the file list must not be stuffed into it.
    brief = _brief_with_substantive(
        "What format should the deliverables be produced in?", decision_key="substantive::02")
    spec = {"proposed_deliverables": ["research_brief.md", "catalog.jsonl"]}
    prompts = clarification_prompts_from_brief(
        spec, knowledge_brief=brief, missing_fields=["substantive::02"])
    q = prompts[0]
    assert q["question"] == "What format should the deliverables be produced in?"
    assert not q.get("recommended_default")


def test_a2_no_proposal_leaves_substantive_question_open():
    brief = _brief_with_substantive(
        "What specific deliverables does the handout recommend as first priorities?")
    prompts = clarification_prompts_from_brief(
        {}, knowledge_brief=brief, missing_fields=["substantive::01"])
    q = prompts[0]
    assert q["question"] == "What specific deliverables does the handout recommend as first priorities?"
    assert not q.get("recommended_default")


# ---------------------------------------------------------------------------
# A3 (2026-06-13): cross-run preference reuse in the brief path.
# ---------------------------------------------------------------------------

def test_a3_brief_path_prefills_preference():
    prompts = clarification_prompts_from_brief(
        {}, knowledge_brief={"open_decisions": []}, missing_fields=["interface_shape"],
        global_preferences={"interface_shape": "documents"})
    q = prompts[0]
    assert q["recommended_default"] == "documents"
    assert "last time" in q["question"].lower()


def test_a3_brief_path_no_pref_stays_cold():
    prompts = clarification_prompts_from_brief(
        {}, knowledge_brief={"open_decisions": []}, missing_fields=["interface_shape"])
    assert not prompts[0].get("recommended_default")
    assert "last time" not in prompts[0]["question"].lower()
