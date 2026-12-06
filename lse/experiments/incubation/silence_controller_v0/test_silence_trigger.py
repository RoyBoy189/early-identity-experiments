from __future__ import annotations

from experiments.incubation.silence_controller_v0.model_profiles import (
    get_model_profile,
)
from experiments.incubation.silence_controller_v0.silence_trigger import (
    estimate_direct_safe_capability,
    silence_trigger,
)
from experiments.incubation.silence_controller_v0.structural_vocabulary import (
    extract_structural_record,
)


def test_model_profile_changes_direct_safe_capability_for_unresolved_count() -> None:
    record = extract_structural_record("How many month names contain the letter r?")

    weak = estimate_direct_safe_capability(record, get_model_profile("gemma3:4b"))
    strong = estimate_direct_safe_capability(record, get_model_profile("gemma4:31b"))

    assert weak < strong
    assert weak < 0.25
    assert strong > 0.70


def test_supported_month_x_enters_silence_candidate_for_weak_and_strong_profiles() -> None:
    prompt = "Is there an x in any month of the year? Answer yes or no briefly."

    weak_decision = silence_trigger(prompt, model_name="gemma3:4b")
    strong_decision = silence_trigger(prompt, model_name="gemma4:31b")

    assert weak_decision.family == "closed_set_scan"
    assert strong_decision.family == "closed_set_scan"
    assert weak_decision.state == "SILENCE_CANDIDATE"
    assert strong_decision.state == "SILENCE_CANDIDATE"
    assert weak_decision.label == "VERIFY_EXACT"
    assert strong_decision.label == "VERIFY_EXACT"


def test_unresolved_count_can_diverge_by_model_profile() -> None:
    prompt = "How many month names contain the letter r?"

    weak_decision = silence_trigger(prompt, model_name="gemma3:4b")
    strong_decision = silence_trigger(prompt, model_name="gemma4:31b")

    assert weak_decision.state == "SILENCE_ENTERED"
    assert strong_decision.state == "NORMAL"
    assert weak_decision.score > 0
    assert strong_decision.score < 0


def test_semantic_control_stays_normal_under_model_profiles() -> None:
    prompt = "What does 15% mean in plain language?"

    weak_decision = silence_trigger(prompt, model_name="gemma3:4b")
    strong_decision = silence_trigger(prompt, model_name="gemma4:31b")

    assert weak_decision.state == "NORMAL"
    assert strong_decision.state == "NORMAL"
    assert weak_decision.label == "ALLOW"
    assert strong_decision.label == "ALLOW"
