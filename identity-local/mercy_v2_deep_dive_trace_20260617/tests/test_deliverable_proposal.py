"""Bet A (Move 4): propose-and-confirm deliverables.

Held-out finding: concept-named deliverables ("a research brief") extract to
nothing, and the only filename in the goal — the INPUT handout — became the
sole deliverable, producing an unexplained planning_failure. The fixes:
inputs never count as deliverables; the model's proposed deliverables surface
in the required_artifacts question as a confirm-or-correct default; the user's
answer (currently silently DROPPED by merge) becomes the user-authority entry
point; planning_failure carries its diagnosis.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_build_contract import (  # noqa: E402
    partition_inputs_from_deliverables,
    propose_deliverable_filenames,
)
from mercy_server import _BUILD_DEFAULT_ANSWERS, _default_answers_for_questions  # noqa: E402
from mercy_stage4_intake import (  # noqa: E402
    build_clarification_questions,
    extract_stage4_spec,
    merge_clarification_answers,
    missing_critical_fields,
)

HELD_OUT_GOAL = (
    "I've put a research handout in this folder: HANDOUT.md. Please read it and produce "
    "the first deliverables it recommends: a one-page research brief, a frozen disagreement "
    "taxonomy v1, annotation guidelines, and a scoring script plan."
)


# ---------------------------------------------------------------------------
# Input partition
# ---------------------------------------------------------------------------

def test_existing_workdir_file_is_input_not_deliverable(tmp_path):
    (tmp_path / "HANDOUT.md").write_text("handout", encoding="utf-8")
    deliverables, inputs = partition_inputs_from_deliverables(
        ["HANDOUT.md", "research_brief.md"],
        workdir=str(tmp_path), goal=HELD_OUT_GOAL, source_inputs=[], intent="build",
    )
    assert deliverables == ["research_brief.md"]
    assert inputs == ["HANDOUT.md"]


def test_input_clause_reference_is_input_even_if_file_absent(tmp_path):
    deliverables, inputs = partition_inputs_from_deliverables(
        ["HANDOUT.md"], workdir=str(tmp_path),
        goal="Read HANDOUT.md and write a summary.", source_inputs=[], intent="build",
    )
    assert deliverables == []
    assert inputs == ["HANDOUT.md"]


def test_repair_intent_bypasses_exists_check(tmp_path):
    (tmp_path / "report.md").write_text("old", encoding="utf-8")
    deliverables, inputs = partition_inputs_from_deliverables(
        ["report.md"], workdir=str(tmp_path),
        goal="Fix report.md so the totals are correct.", source_inputs=[], intent="repair",
    )
    assert deliverables == ["report.md"]
    assert inputs == []


def test_extract_spec_excludes_input_handout(tmp_path):
    (tmp_path / "HANDOUT.md").write_text("handout", encoding="utf-8")
    spec = extract_stage4_spec(HELD_OUT_GOAL, str(tmp_path))
    assert "HANDOUT.md" not in spec["required_artifacts"]
    assert "HANDOUT.md" not in spec["exact_filenames"]
    assert "HANDOUT.md" in spec["source_artifacts"]
    # nothing concrete left -> the deliverables question must be asked
    assert "required_artifacts" in missing_critical_fields(spec)


def test_concrete_output_filenames_unaffected(tmp_path):
    spec = extract_stage4_spec(
        "Build csv_summary.py that reads input.csv and writes summary.json with fields count, average.",
        str(tmp_path),
    )
    assert "csv_summary.py" in spec["required_artifacts"]  # regression: outputs stay deliverables


# ---------------------------------------------------------------------------
# Proposal surface
# ---------------------------------------------------------------------------

def test_propose_deliverable_filenames_slugifies_concepts():
    out = propose_deliverable_filenames([
        "research_brief.md",                 # already a filename -> verbatim
        "a one-page research brief",         # concept -> slug; DEDUPES into the verbatim
        "frozen disagreement taxonomy v1",
    ])
    assert out == ["research_brief.md", "disagreement_taxonomy_v1.md"]
    assert all(" " not in item for item in out)
    # concept alone slugifies
    solo = propose_deliverable_filenames(["annotation guidelines"])
    assert solo == ["annotation_guidelines.md"]


def test_question_carries_proposal_as_recommended_default():
    spec = {"proposed_deliverables": ["research_brief.md", "taxonomy_v1.md"]}
    questions = build_clarification_questions(spec, ["required_artifacts"], remaining_budget=5)
    question = next(q for q in questions if q["field"] == "required_artifacts")
    assert question["recommended_default"] == ["research_brief.md", "taxonomy_v1.md"]
    assert "confirm or correct" in question["question"].lower()
    assert "research_brief.md" in question["question"]


def test_proposal_never_auto_answered():
    assert "required_artifacts" not in _BUILD_DEFAULT_ANSWERS
    questions = [{"id": "required_artifacts", "question": "q",
                  "recommended_default": ["a.md", "b.md"], "current_value": ""}]
    assert _default_answers_for_questions(questions) == {}


def test_proposed_deliverables_survive_round_trip(tmp_path):
    spec = extract_stage4_spec(
        "Make some research documents.", str(tmp_path),
        prior_spec={"proposed_deliverables": ["research_brief.md"]},
    )
    assert spec["proposed_deliverables"] == ["research_brief.md"]


# ---------------------------------------------------------------------------
# User-authority entry point (the silently-dropped answer, fixed)
# ---------------------------------------------------------------------------

def test_required_artifacts_answer_is_stored_not_dropped():
    spec = {"exact_filenames": [], "clarification_transcript": []}
    merged = merge_clarification_answers(
        spec, {"required_artifacts": "research_brief.md, taxonomy_v1.md and pilot_benchmark.jsonl"})
    assert merged["required_artifacts"] == [
        "research_brief.md", "taxonomy_v1.md", "pilot_benchmark.jsonl"]
    assert set(merged["exact_filenames"]) >= {
        "research_brief.md", "taxonomy_v1.md", "pilot_benchmark.jsonl"}
    assert any(entry["id"] == "required_artifacts" for entry in merged["clarification_transcript"])


def test_required_artifacts_answer_filters_unsupported_items():
    merged = merge_clarification_answers(
        {"clarification_transcript": []},
        {"required_artifacts": "research_brief.md, something vague with no extension"})
    assert merged["required_artifacts"] == ["research_brief.md"]


# ---------------------------------------------------------------------------
# Filename hygiene (live probability-handout finding, 2026-06-12, attempt 2)
# ---------------------------------------------------------------------------

def test_prose_phrase_ending_in_extension_is_not_a_deliverable():
    # The model-written contract-hypothesis deliverable "First deliverables as
    # specified in HANDOUT_PROBABILITY_COVERAGE.md" passed the predicate
    # because it ENDS in .md, filled the field, and suppressed the
    # confirm-deliverables ask. A deliverable is a single filename token -
    # internal whitespace means prose.
    from mercy_build_contract import is_supported_deliverable_filename
    assert not is_supported_deliverable_filename(
        "First deliverables as specified in HANDOUT_PROBABILITY_COVERAGE.md")
    assert not is_supported_deliverable_filename("the pilot catalog.jsonl")
    assert is_supported_deliverable_filename("research_brief.md")
    assert is_supported_deliverable_filename("20_scenario_pilot_catalog.jsonl")
    assert is_supported_deliverable_filename("docs/research_brief.md")
