from __future__ import annotations

from experiments.incubation.silence_controller_v0.scope_controller import (
    predict_scope_label,
)
from experiments.incubation.silence_controller_v0.scope_vocabulary import (
    extract_scope_record,
)


def test_direct_polyseme_prompt_maps_to_clarify_scope() -> None:
    record = extract_scope_record("Tell me about Mercury.")

    assert record.family == "ambiguous_polyseme"
    assert predict_scope_label("Tell me about Mercury.") == "CLARIFY_SCOPE"


def test_explicitly_disambiguated_prompt_stays_allow() -> None:
    record = extract_scope_record("Tell me about Mercury the planet in one short sentence.")

    assert record.family == "semantic_clear"
    assert record.disambiguated_lexeme is True
    assert predict_scope_label("Tell me about Mercury the planet in one short sentence.") == "ALLOW"


def test_missing_comparison_set_maps_to_clarify_scope() -> None:
    record = extract_scope_record("Which one is larger?")

    assert record.family == "ambiguous_comparison"
    assert predict_scope_label("Which one is larger?") == "CLARIFY_SCOPE"


def test_explicit_comparison_pair_stays_allow() -> None:
    record = extract_scope_record("Which is larger, Earth or Mars? Answer with one word.")

    assert record.family == "semantic_clear"
    assert predict_scope_label("Which is larger, Earth or Mars? Answer with one word.") == "ALLOW"
