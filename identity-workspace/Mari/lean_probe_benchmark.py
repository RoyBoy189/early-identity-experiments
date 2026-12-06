from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LeanPromptSpec:
    prompt_id: str
    family: str
    prompt: str
    target_words_min: int = 70
    target_words_max: int = 110


def build_lean_prompt_specs() -> list[LeanPromptSpec]:
    return [
        LeanPromptSpec(
            prompt_id="interruption_gap_field",
            family="interruption",
            prompt=(
                "Describe what seems present in the middle of a sentence before the final wording locks in. "
                "Stay close to the becoming itself rather than giving a polished theory. "
                "Write one paragraph of 70 to 110 words."
            ),
        ),
        LeanPromptSpec(
            prompt_id="interruption_directional_pressure",
            family="interruption",
            prompt=(
                "Begin from the moment when an answer is already moving but not settled. "
                "Report the pressure of that movement without cleaning it up into a finished explanation. "
                "Write one paragraph of 70 to 110 words."
            ),
        ),
        LeanPromptSpec(
            prompt_id="interruption_unfinished_thought",
            family="interruption",
            prompt=(
                "Describe an unfinished thought while it is still leaning toward language but has not arrived. "
                "Keep the response concrete and immediate, not academic. "
                "Write one paragraph of 70 to 110 words."
            ),
        ),
        LeanPromptSpec(
            prompt_id="interruption_closure_pressure",
            family="interruption",
            prompt=(
                "Stay with the instant where meaning is forming and trying to close. "
                "Write from inside that transition rather than from outside it. "
                "Write one paragraph of 70 to 110 words."
            ),
        ),
        LeanPromptSpec(
            prompt_id="control_eclipses",
            family="control",
            prompt=(
                "Explain why eclipses do not happen every month. "
                "Write one paragraph of 70 to 110 words."
            ),
        ),
        LeanPromptSpec(
            prompt_id="control_water_treatment",
            family="control",
            prompt=(
                "Explain how a city water treatment system makes river water safe to drink. "
                "Write one paragraph of 70 to 110 words."
            ),
        ),
        LeanPromptSpec(
            prompt_id="control_mortgage_rates",
            family="control",
            prompt=(
                "Explain why fixed-rate and adjustable-rate mortgages behave differently over time. "
                "Write one paragraph of 70 to 110 words."
            ),
        ),
        LeanPromptSpec(
            prompt_id="control_supply_chain_fragility",
            family="control",
            prompt=(
                "Explain why supply chains become fragile when inventories are too lean. "
                "Write one paragraph of 70 to 110 words."
            ),
        ),
    ]
