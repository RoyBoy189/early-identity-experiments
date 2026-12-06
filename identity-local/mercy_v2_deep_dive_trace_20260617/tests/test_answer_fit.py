"""Bet B (Move 4): answer-fit follow-up — typed fields never silently hold prose.

Held-out finding: a whole user sentence was stored raw as interface_shape.
The fix: a deterministic fit-check at merge time. Crisp answers store the
NORMALIZED value; unfitting answers store NOTHING and surface a
confirm-or-correct question ("You said '<raw>'. I read that as X — confirm or
correct.") whose affirmative answer stores the interpretation. Bounded by the
existing clarification round cap; the raw text always stays in the transcript.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_server import _default_answers_for_questions  # noqa: E402
from mercy_stage4_intake import (  # noqa: E402
    build_clarification_questions,
    extract_stage4_spec,
    merge_clarification_answers,
)

PROSE_ANSWER = (
    "Mostly documents - markdown files plus a JSONL benchmark file. "
    "A plain script is fine if anything needs validating."
)

ALLOWED_INTERFACE_VALUES = {"", "web_app", "notebook", "cli", "script", "library", "documents"}


def test_prose_answer_not_stored_pending_instead():
    merged = merge_clarification_answers(
        {"clarification_transcript": []}, {"interface_shape": PROSE_ANSWER})
    assert merged.get("interface_shape", "") == ""  # prose never lands in the typed field
    pending = merged["pending_confirmations"]
    assert len(pending) == 1
    assert pending[0]["field"] == "interface_shape"
    assert pending[0]["raw"] == PROSE_ANSWER
    # Post-4C vocabulary: this prose correctly interprets as "documents"
    # (it WAS a documents job — the held-out user said so in prose).
    assert pending[0]["interpretation"] == "documents"
    # raw stays in the transcript regardless
    assert any(e["answer"] == PROSE_ANSWER for e in merged["clarification_transcript"])


def test_crisp_answer_stores_normalized():
    merged = merge_clarification_answers({"clarification_transcript": []},
                                         {"interface_shape": "a plain script"})
    assert merged["interface_shape"] == "script"
    merged = merge_clarification_answers({"clarification_transcript": []},
                                         {"review_step": "Export directly."})
    assert merged["review_step"] == "export_directly"


def test_confirm_question_renders_and_affirmative_stores_interpretation():
    spec = {"pending_confirmations": [
        {"field": "interface_shape", "raw": PROSE_ANSWER, "interpretation": "script"}]}
    questions = build_clarification_questions(spec, ["interface_shape"], remaining_budget=5)
    question = next(q for q in questions if q["field"] == "interface_shape")
    assert "You said" in question["question"]
    assert "interface_shape=script" in question["question"]
    assert "confirm or correct" in question["question"].lower()
    assert question["recommended_default"] == "script"

    merged = merge_clarification_answers(dict(spec, clarification_transcript=[]),
                                         {"interface_shape": "yes, that's right"})
    assert merged["interface_shape"] == "script"
    assert merged["pending_confirmations"] == []


def test_correction_answer_overrides_interpretation():
    spec = {"pending_confirmations": [
        {"field": "interface_shape", "raw": PROSE_ANSWER, "interpretation": "script"}],
        "clarification_transcript": []}
    merged = merge_clarification_answers(spec, {"interface_shape": "documents actually - no, library"})
    # not affirmative, not crisp -> still pending, nothing stored
    assert merged.get("interface_shape", "") == ""
    merged2 = merge_clarification_answers(spec, {"interface_shape": "library"})
    assert merged2["interface_shape"] == "library"
    assert merged2["pending_confirmations"] == []


def test_unnormalizable_answer_pends_with_empty_interpretation():
    merged = merge_clarification_answers({"clarification_transcript": []},
                                         {"interface_shape": "whatever you think is best honestly"})
    pending = merged["pending_confirmations"]
    assert pending[0]["interpretation"] == ""
    assert merged.get("interface_shape", "") == ""


def test_vocabulary_guardrail_after_any_merge():
    for answer in (PROSE_ANSWER, "script", "yes", "make it a web app please",
                   "I do not know", "cli", "something command line shaped maybe"):
        merged = merge_clarification_answers({"clarification_transcript": []},
                                             {"interface_shape": answer})
        assert merged.get("interface_shape", "") in ALLOWED_INTERFACE_VALUES, answer


def test_pending_survives_round_trip_and_clears_when_field_set(tmp_path):
    pending = [{"field": "interface_shape", "raw": "x", "interpretation": "script"}]
    spec = extract_stage4_spec("Build something nice.", str(tmp_path),
                               prior_spec={"pending_confirmations": pending})
    assert spec["pending_confirmations"] == pending  # carried while field empty
    # Corrected semantics (live probability-handout finding, 2026-06-12): a
    # pending confirmation clears only when the field's value MATCHES the
    # user's interpretation — any-value clearing let an INFERRED value win
    # over the user's unconfirmed answer.
    spec2 = extract_stage4_spec("Build a script named t.py.", str(tmp_path),
                                prior_spec={"pending_confirmations": pending,
                                            "interface_shape": "script"})
    assert spec2["pending_confirmations"] == []  # value matches interpretation -> resolved
    spec3 = extract_stage4_spec("Build a CLI tool named t.py.", str(tmp_path),
                                prior_spec={"pending_confirmations": pending,
                                            "interface_shape": "cli"})
    assert spec3["pending_confirmations"] == pending  # mismatch -> still pending


PROSE_CORRECTION_ANSWER = (
    "Your proposed list is right except one: the pilot catalog must be a JSONL data file, "
    "not markdown. Use: research_brief.md, misspecification_taxonomy_v1.md, "
    "jsonl_scenario_schema_field.md, 20_scenario_pilot_catalog.jsonl, "
    "monte_carlo_protocol_document.md, analysis_plan_listing_likely.md"
)


def test_required_artifacts_prose_correction_extracts_clean_filenames():
    # Live probability-handout finding (2026-06-12): the comma-split accepted
    # the piece "not markdown. Use: research_brief.md" as a deliverable because
    # it ENDS in .md — prose landed in a typed list field, and the real
    # research_brief.md was swallowed inside the junk item.
    merged = merge_clarification_answers(
        {"clarification_transcript": []}, {"required_artifacts": PROSE_CORRECTION_ANSWER})
    expected = [
        "research_brief.md", "misspecification_taxonomy_v1.md",
        "jsonl_scenario_schema_field.md", "20_scenario_pilot_catalog.jsonl",
        "monte_carlo_protocol_document.md", "analysis_plan_listing_likely.md",
    ]
    assert merged["required_artifacts"] == expected
    assert all(" " not in item for item in merged["required_artifacts"])
    assert merged["exact_filenames"] == expected


def test_pending_confirmation_forces_reask_over_inferred_value():
    # Live finding: the user's "a set of documents (markdown and data files)"
    # was correctly held pending, but interface_shape already held INFERRED
    # "script", so the confirm-or-correct round never fired and the contract
    # gate refused with entry_script. A pending confirmation must surface as
    # missing even when the field holds a (non-user) value — and ahead of
    # other missing fields, so the question budget cannot starve it.
    from mercy_stage4_intake import missing_critical_fields
    spec = {
        "interface_shape": "script",
        "pending_confirmations": [
            {"field": "interface_shape",
             "raw": "a set of documents (markdown and data files)",
             "interpretation": "documents"}],
        "clarification_transcript": [],
    }
    missing = missing_critical_fields(spec)
    assert missing and missing[0] == "interface_shape"


def test_substantive_answers_are_consumed_not_dropped():
    # Final-measurement finding (third id-family hit by the silent-drop class):
    # answers to substantive:: questions vanished, leaving the fields "missing"
    # forever. They are user-authored requirements - they join required_features
    # and the transcript, and the question stops re-asking.
    merged = merge_clarification_answers(
        {"clarification_transcript": [], "required_features": ["existing behavior"]},
        {"substantive::01": "Purpose, research question, and success criteria - one page.",
         "substantive::02": "Use the handout's 12 disagreement classes verbatim."},
    )
    assert "Purpose, research question, and success criteria - one page." in merged["required_features"]
    assert "Use the handout's 12 disagreement classes verbatim." in merged["required_features"]
    assert "existing behavior" in merged["required_features"]
    answered_ids = {e["id"] for e in merged["clarification_transcript"]}
    assert {"substantive::01", "substantive::02"} <= answered_ids


def test_unknown_answer_ids_never_silently_vanish():
    merged = merge_clarification_answers(
        {"clarification_transcript": []}, {"mystery_field": "some answer"})
    assert any(e["id"] == "mystery_field" for e in merged["clarification_transcript"])


def test_answered_substantive_decisions_stop_reasking():
    from mercy_stage4_intake import missing_critical_fields
    spec = {
        "clarification_transcript": [{"id": "substantive::01", "answer": "covered"}],
        "knowledge_brief": {
            "open_decisions": [
                {"decision_key": "substantive::01", "reason": "What should it include?"},
                {"decision_key": "substantive::02", "reason": "Which categories?"},
            ],
        },
    }
    missing = missing_critical_fields(spec)
    assert "substantive::01" not in missing  # answered -> not re-asked
    assert "substantive::02" in missing      # unanswered -> still asked


def test_auto_answer_accepts_the_interpretation():
    questions = [{"id": "interface_shape", "question": "You said ... confirm or correct.",
                  "current_value": "", "recommended_default": "script"}]
    answers = _default_answers_for_questions(questions)
    assert answers["interface_shape"] == "script"


# ---------------------------------------------------------------------------
# A3 (2026-06-13): cross-run preference reuse. interface_shape/review_step were
# re-asked from cold in all four live runs though the answers were goal-evident
# every time. A stored global preference prefills the question as
# confirm-or-correct (never silently applied — user authority per project).
# ---------------------------------------------------------------------------

def test_a3_global_preference_prefills_clarification_question():
    qs = build_clarification_questions(
        {"clarification_transcript": []}, ["interface_shape"], remaining_budget=5,
        global_preferences={"interface_shape": "cli"})
    q = next(x for x in qs if x["field"] == "interface_shape")
    assert q["recommended_default"] == "cli"
    assert "last time" in q["question"].lower()


def test_a3_pending_confirmation_beats_global_preference():
    spec = {"clarification_transcript": [], "pending_confirmations": [
        {"field": "interface_shape", "raw": "a set of documents", "interpretation": "documents"}]}
    qs = build_clarification_questions(
        spec, ["interface_shape"], remaining_budget=5,
        global_preferences={"interface_shape": "cli"})
    q = next(x for x in qs if x["field"] == "interface_shape")
    assert q["recommended_default"] == "documents"  # pending interpretation wins
    assert "You said" in q["question"]


def test_a3_no_global_pref_leaves_question_cold():
    qs = build_clarification_questions(
        {"clarification_transcript": []}, ["interface_shape"], remaining_budget=5)
    q = next(x for x in qs if x["field"] == "interface_shape")
    assert not q.get("recommended_default")
    assert "last time" not in q["question"].lower()


def test_a3_crisp_preferences_recorded():
    from mercy_stage4_intake import crisp_preferences_to_record
    spec = {"interface_shape": "cli", "review_step": "required"}
    rec = crisp_preferences_to_record(spec, {"interface_shape": "a cli tool", "review_step": "yes"})
    assert rec == {"interface_shape": "cli", "review_step": "required"}


def test_a3_prose_answer_not_recorded():
    from mercy_stage4_intake import crisp_preferences_to_record
    # prose answer never lands canonically (it goes pending) -> not recorded
    merged = merge_clarification_answers(
        {"clarification_transcript": []}, {"interface_shape": "whatever you think honestly"})
    rec = crisp_preferences_to_record(merged, {"interface_shape": "whatever you think honestly"})
    assert "interface_shape" not in rec


def test_a3_field_not_answered_this_round_not_recorded():
    from mercy_stage4_intake import crisp_preferences_to_record
    # value carried from a prior round but not answered now -> not recorded
    spec = {"interface_shape": "cli"}
    assert crisp_preferences_to_record(spec, {"output_format": "csv"}) == {}
