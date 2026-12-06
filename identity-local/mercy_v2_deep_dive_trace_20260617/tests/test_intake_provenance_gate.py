"""Locks Finding #1's fix: the deterministic provenance gate that fires
clarification for preference fields lacking USER_CORRECTION provenance.

The gate is implemented in mercy_stage4_intake._provenance_gate_for_intake
and wired into missing_critical_fields. Together they ensure Mercy CANNOT
skip clarification when LLM defaults filled a preference — the LLM emitting
open_decisions=[] no longer load-bearing.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_stage4_intake as msi  # noqa: E402


def _spec_with_research(
    *,
    interface_shape: str = "cli",
    artifact_formats: list | None = None,
    review_step: str = "export_directly",
    transcript: list | None = None,
) -> dict:
    """Build a minimal spec that LOOKS like research has run (knowledge_brief present)."""
    return {
        "interface_shape": interface_shape,
        "artifact_formats": artifact_formats if artifact_formats is not None else ["json"],
        "review_step": review_step,
        "clarification_transcript": list(transcript or []),
        "knowledge_brief": {"learned_summary": ["fake"]},  # any non-empty dict triggers the gate
    }


def test_provenance_gate_no_op_when_no_research_packet():
    """If knowledge_brief is empty, the gate doesn't fire and returns [].

    Goals that don't trigger research (e.g. explicit goal text in tests) keep
    working under the existing "smart inference" path.
    """
    spec_without_research = {
        "interface_shape": "cli",
        "artifact_formats": ["json"],
        "review_step": "export_directly",
        # NO knowledge_brief
    }
    assert msi._provenance_gate_for_intake(spec_without_research) == []


def test_provenance_gate_flags_all_preferences_when_no_transcript():
    """After research, preferences filled without any clarification are flagged.

    This is the gguf-demo case: research_packet filled interface_shape /
    output_format / review_step from contract_hypothesis at LLM precedence,
    and clarification_transcript is empty. All three should surface.
    """
    spec = _spec_with_research(transcript=[])
    flagged = msi._provenance_gate_for_intake(spec)
    assert "interface_shape" in flagged
    assert "output_format" in flagged
    assert "review_step" in flagged


def test_provenance_gate_skips_user_answered_fields():
    """A preference recorded in the clarification_transcript is USER_CORRECTION and skipped."""
    spec = _spec_with_research(
        transcript=[
            {"id": "interface_shape", "answer": "cli"},
            {"id": "review_step", "answer": "export directly"},
        ],
    )
    flagged = msi._provenance_gate_for_intake(spec)
    assert "interface_shape" not in flagged
    assert "review_step" not in flagged
    # output_format wasn't answered — still flagged.
    assert "output_format" in flagged


def test_provenance_gate_does_not_flag_empty_fields():
    """Empty values are caught by missing_contract_fields upstream, not this gate.

    The gate's job is specifically to flag VALUES THAT EXIST BUT LACK USER PROVENANCE.
    Empty values become a different kind of "missing" (no recommended_default).
    """
    spec = _spec_with_research(
        interface_shape="",  # empty — should NOT be in our list (handled elsewhere)
        artifact_formats=[],  # empty
        review_step="export_directly",  # filled
    )
    flagged = msi._provenance_gate_for_intake(spec)
    assert "interface_shape" not in flagged
    assert "output_format" not in flagged
    assert "review_step" in flagged


def test_missing_critical_fields_includes_gate_output():
    """The wired-in gate adds preference field names to the missing list.

    End-to-end: missing_critical_fields collects fields from missing_contract_fields,
    LLM-emitted open_decisions, AND the provenance gate. The gate's contribution
    is what fixes Finding #1.
    """
    spec = _spec_with_research(transcript=[])
    # Attach an execution_obligations so missing_contract_fields doesn't complain
    # about every contract field separately — we just want to verify the gate's
    # additions get merged in.
    spec["execution_obligations"] = {
        "deliverables": ["main.py"],
        "interface_shape": "cli",
        "review_policy": "export_directly",
        "artifact_formats": ["json"],
        "required_behaviors": ["something"],
    }

    missing = msi.missing_critical_fields(spec)
    # Gate flags interface_shape, output_format, review_step. They should all
    # appear in missing, regardless of whether missing_contract_fields had them.
    assert "interface_shape" in missing
    assert "output_format" in missing
    assert "review_step" in missing


def test_missing_critical_fields_drops_gate_output_once_user_answers():
    """After the user answers via clarification_transcript, the gate stops flagging.

    Locks the round-trip: gate flags → user answers → transcript records →
    gate doesn't re-flag. This is what makes clarification eventually terminate.
    """
    spec = _spec_with_research(
        transcript=[
            {"id": "interface_shape", "answer": "cli"},
            {"id": "output_format", "answer": "json"},
            {"id": "review_step", "answer": "export directly"},
        ],
    )
    spec["execution_obligations"] = {
        "deliverables": ["main.py"],
        "interface_shape": "cli",
        "review_policy": "export_directly",
        "artifact_formats": ["json"],
        "required_behaviors": ["something"],
    }

    missing = msi.missing_critical_fields(spec)
    # Now that the user has answered all three preferences, the gate should add nothing.
    assert "interface_shape" not in missing
    assert "output_format" not in missing
    assert "review_step" not in missing
