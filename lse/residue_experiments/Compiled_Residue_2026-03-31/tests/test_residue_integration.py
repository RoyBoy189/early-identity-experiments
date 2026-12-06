"""
Integration tests for residue metrics in the Claire-Mercy pipeline.
"""

from claire_interface import (
    ClaireCandidate,
    ClaireCandidateSet,
    CandidateLabel,
    CandidateProvenance,
    ClaireInterfaceConfig,
    SignalBundle,
)
from mercy_core_hybrid import create_mercy_with_claire


def _make_candidate(text: str, cr: float, nov: float, gap_log: float) -> ClaireCandidate:
    return ClaireCandidate(
        text=text,
        labels=[CandidateLabel.SPECULATIVE],
        signal_bundle=SignalBundle(cr=cr, cs=None, nov=nov, gap_log=gap_log),
        provenance=CandidateProvenance(),
    )


def test_process_claire_response_emits_residue():
    agent = create_mercy_with_claire(
        n_states=5,
        n_actions=2,
        claire_config=ClaireInterfaceConfig(enable_residue=True),
    )
    candidates = [
        _make_candidate("Speculative idea one.", cr=0.4, nov=0.8, gap_log=0.0),
        _make_candidate("Speculative idea two.", cr=0.9, nov=0.2, gap_log=0.0),
    ]
    candidate_set = ClaireCandidateSet(
        candidates=candidates,
        context_tags=set(),
        creative_brief_id="residue-test",
    )
    result = agent.process_claire_response("test", candidate_set)
    assert "residue" in result
    assert result["residue"] is not None
    assert result["residue"].regret >= 0.0
