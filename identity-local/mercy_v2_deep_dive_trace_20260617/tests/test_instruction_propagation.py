"""Track 2b (2026-06-12): instruction propagation — imperative obligations
stated by referenced source documents must reach required_behaviors instead
of being dropped (the audit's 3-strike pattern: the "state in every report"
disclaimer, protocol operationalization, "two values of n").

Overfitting discipline (Roy's standing challenge): the extraction patterns
are authored from general English imperative grammar — the "in every <noun>"
construction and modal obligations addressed to a document-class subject —
NOT from the handouts' phrasing. Tests against the real handout fixtures
below count as "mechanism fires" evidence only; generalization claims need
held-out documents. Fail-closed: no match is a no-op (today's behavior is
that ALL obligations are dropped).
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_build_contract import extract_imperative_obligations  # noqa: E402
from mercy_server import _merge_contract_hypothesis_into_spec  # noqa: E402

HANDOUTS_DIR = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "registries", "handouts"))


def test_in_every_family_extracts_generic_disclaimer():
    text = (
        "Background prose.\n\n"
        "This method does not certify correctness alone; acknowledge this "
        "limitation and state it in every summary you produce.\n\n"
        "More prose."
    )
    obligations = extract_imperative_obligations(text)
    assert len(obligations) == 1
    assert "in every summary" in obligations[0]


def test_modal_family_requires_document_class_subject():
    # An obligation addressed to a document-class subject is extracted...
    text_doc = "The protocol must specify concrete timeout values and seeds."
    assert extract_imperative_obligations(text_doc) == [
        "The protocol must specify concrete timeout values and seeds"]
    # ...generic narrative modals are not (fail-closed beats false capture).
    text_narrative = "We must specify our goals before starting the project."
    assert extract_imperative_obligations(text_narrative) == []


def test_no_imperatives_is_a_noop():
    assert extract_imperative_obligations("Just a plain description.") == []
    assert extract_imperative_obligations("") == []


def test_dedup_and_cap():
    sentence = "The report must include the seed values."
    text = "\n\n".join([sentence] * 4 + [
        f"The report must include field number {i}." for i in range(10)])
    obligations = extract_imperative_obligations(text, max_items=6)
    assert len(obligations) == 6
    assert len({o.lower() for o in obligations}) == 6


def test_mechanism_fires_on_real_physics_handout():
    # "Mechanism fires" evidence only (fixture is implementer-authored).
    path = os.path.join(HANDOUTS_DIR, "HANDOUT_PHYSICS_INTEGRATORS.md")
    with open(path, encoding="utf-8") as fh:
        obligations = extract_imperative_obligations(fh.read())
    assert any("in every report" in o for o in obligations), obligations


def test_mechanism_fires_on_real_computation_handout():
    path = os.path.join(HANDOUTS_DIR, "HANDOUT_COMPUTATION_HARDNESS.md")
    with open(path, encoding="utf-8") as fh:
        obligations = extract_imperative_obligations(fh.read())
    assert any("in every report" in o for o in obligations), obligations


def test_obligations_seed_contract_via_hypothesis_merge(tmp_path):
    doc = tmp_path / "SOURCE_HANDOUT.md"
    doc.write_text(
        "# Source\n\n"
        "This is not a ranking exercise (it is not - state this in every report).\n\n"
        "The protocol must specify solver names and timeout values.\n",
        encoding="utf-8",
    )
    spec = {
        "input_artifacts": ["SOURCE_HANDOUT.md"],
        "source_artifacts": ["SOURCE_HANDOUT.md"],
        "required_features": ["user stated behavior"],
    }
    merged = _merge_contract_hypothesis_into_spec(
        spec, {"task_class": "research_delivery"},
        workdir=str(tmp_path), goal="produce the deliverables")
    contract = merged["execution_obligations"]
    behaviors = list(contract.get("required_behaviors") or [])
    assert any("in every report" in b for b in behaviors), behaviors
    assert any("must specify solver names" in b for b in behaviors), behaviors
    # user-confirmed entries are never displaced
    assert "user stated behavior" in merged.get("required_features", [])


def test_merge_without_documents_stays_a_noop(tmp_path):
    spec = {"input_artifacts": [], "source_artifacts": []}
    merged = _merge_contract_hypothesis_into_spec(
        spec, {"task_class": "research_delivery"},
        workdir=str(tmp_path), goal="produce the deliverables")
    contract = merged.get("execution_obligations") or {}
    assert not contract.get("required_behaviors")
