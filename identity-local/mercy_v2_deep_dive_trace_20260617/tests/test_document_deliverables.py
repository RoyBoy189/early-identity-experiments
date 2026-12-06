"""Move 4 follow-up: the planning layer must read referenced documents.

Four-handout finding (systematic, both completed runs): the deliverables
proposal came back EMPTY whenever the goal said "produce the deliverables the
handout recommends" without enumerating them — because reason_about_goal's
prompt never contained the document body, and the Tavily wave searches the web,
not the folder. Mercy asked the user to read its own input.

Two layers, both feeding the existing propose-and-confirm flow (user authority
unchanged):
  1. capability: bounded excerpts of goal-referenced local documents enter the
     parent reasoning payload;
  2. deterministic: a "recommended deliverables"-section extractor that works
     with no model at all, as the fallback proposal source.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_build_contract import extract_recommended_deliverables  # noqa: E402
from mercy_parent_loop import collect_document_excerpts  # noqa: E402
from mercy_server import _merge_contract_hypothesis_into_spec  # noqa: E402

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PHYSICS_HANDOUT = os.path.join(_ROOT, "registries", "handouts", "HANDOUT_PHYSICS_INTEGRATORS.md")


# ---------------------------------------------------------------------------
# Deterministic section extractor
# ---------------------------------------------------------------------------

def test_extracts_deliverables_from_real_physics_handout():
    text = open(PHYSICS_HANDOUT, encoding="utf-8").read()
    items = extract_recommended_deliverables(text)
    assert len(items) == 6
    joined = " | ".join(items).lower()
    assert "research brief" in joined
    assert "csv" in joined
    assert "jsonl" in joined or "run-matrix" in joined


def test_extractor_returns_empty_without_a_deliverables_section():
    assert extract_recommended_deliverables("# Title\n\nJust prose, no lists.") == []
    assert extract_recommended_deliverables("") == []


def test_extractor_stops_at_next_heading():
    text = (
        "## Recommended First Deliverables\n\n"
        "1. a research brief\n"
        "2. a taxonomy document\n\n"
        "## Something Else\n\n"
        "1. not a deliverable\n"
    )
    items = extract_recommended_deliverables(text)
    assert items == ["a research brief", "a taxonomy document"]


# ---------------------------------------------------------------------------
# Document excerpts for the reasoning payload
# ---------------------------------------------------------------------------

def test_collect_document_excerpts_bounded(tmp_path):
    doc = tmp_path / "HANDOUT.md"
    doc.write_text("# Handout\n" + ("x" * 10000), encoding="utf-8")
    missing = tmp_path / "absent.md"
    excerpts = collect_document_excerpts([str(doc), str(missing)])
    assert len(excerpts) == 1
    assert excerpts[0]["name"] == "HANDOUT.md"
    assert len(excerpts[0]["excerpt"]) <= 4200  # bounded
    assert excerpts[0]["truncated"] is True


def test_collect_document_excerpts_caps_doc_count(tmp_path):
    paths = []
    for index in range(4):
        p = tmp_path / f"d{index}.md"
        p.write_text("content", encoding="utf-8")
        paths.append(str(p))
    assert len(collect_document_excerpts(paths)) == 2  # max 2 docs


# ---------------------------------------------------------------------------
# Deterministic fallback proposal in the hypothesis merge
# ---------------------------------------------------------------------------

def test_merge_falls_back_to_document_scan_when_hypothesis_empty(tmp_path):
    import shutil
    shutil.copy(PHYSICS_HANDOUT, tmp_path / "HANDOUT_PHYSICS_INTEGRATORS.md")
    spec = {
        "intent": "build",
        "input_artifacts": ["HANDOUT_PHYSICS_INTEGRATORS.md"],
        "source_artifacts": ["HANDOUT_PHYSICS_INTEGRATORS.md"],
    }
    merged = _merge_contract_hypothesis_into_spec(
        spec, {"task_class": "research_delivery"},  # hypothesis with NO deliverables
        workdir=str(tmp_path),
        goal="Read HANDOUT_PHYSICS_INTEGRATORS.md and produce the first deliverables it recommends.",
    )
    proposal = merged.get("proposed_deliverables") or []
    assert proposal, "document-scan fallback produced no proposal"
    assert all(item.endswith((".md", ".csv", ".jsonl", ".py", ".txt")) for item in proposal)
    assert "HANDOUT_PHYSICS_INTEGRATORS.md" not in proposal  # the input never proposes itself


def test_merge_prefers_model_hypothesis_over_doc_scan(tmp_path):
    import shutil
    shutil.copy(PHYSICS_HANDOUT, tmp_path / "HANDOUT_PHYSICS_INTEGRATORS.md")
    spec = {"intent": "build", "input_artifacts": ["HANDOUT_PHYSICS_INTEGRATORS.md"]}
    merged = _merge_contract_hypothesis_into_spec(
        spec, {"deliverables": ["model_brief.md"]},
        workdir=str(tmp_path), goal="g",
    )
    assert merged["proposed_deliverables"] == ["model_brief.md"]