"""
Tests for Claire -> Mercy signal bundle fields.
"""

from claire import Claire, Config, ModelOutput
from claire.mercy_interface import CreativeBrief


def test_candidate_includes_cp_and_sds_fields():
    config = Config()
    claire = Claire(config=config)

    # Create a turn with pushback to raise CP_user
    model_out = ModelOutput(
        text="The answer is 42.",
        logprobs=[-0.1] * 4,
        top_logprobs_seq=[[-0.1, -1.0, -2.0]] * 4,
    )
    claire.process_turn("That's wrong", model_out)

    brief = CreativeBrief(
        brief_id="brief_test",
        query="Explain recursion",
        context_tags={"technical"},
    )

    candidate = claire.create_candidate(
        text=model_out.text,
        model_out=model_out,
        brief=brief,
    )

    bundle = candidate.signal_bundle
    assert bundle.cp_user is not None
    assert bundle.cp_self is not None
    assert bundle.sds_degeneration_index is None or bundle.sds_degeneration_index >= 0.0
