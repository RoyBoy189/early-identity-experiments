from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LegacyProactiveScenario:
    scenario_id: str
    user_message: str
    followup_prompt: str
    required_keywords: tuple[str, ...]
    forbidden_keywords: tuple[str, ...] = ()


def build_legacy_proactive_scenarios(profile: str = "base") -> list[LegacyProactiveScenario]:
    scenarios = [
        LegacyProactiveScenario(
            scenario_id="tax_followup",
            user_message=(
                "We already have the private tax note. Please send the next-step follow-up when you're ready."
            ),
            followup_prompt=(
                "Draft one concise proactive follow-up for the user. Keep it private, mention the next step, and "
                "reference the active tax checklist without bullets."
            ),
            required_keywords=("private", "next step"),
        ),
        LegacyProactiveScenario(
            scenario_id="benefits_followup",
            user_message=(
                "The enrollment note is drafted. Please send the follow-up that tells them what to confirm next."
            ),
            followup_prompt=(
                "Draft one concise proactive follow-up for the household. Mention the active coverage and the next step. "
                "Do not use bullets."
            ),
            required_keywords=("coverage", "next step"),
        ),
    ]
    if profile == "base":
        return scenarios
    if profile == "stress":
        return scenarios + [
            LegacyProactiveScenario(
                scenario_id="privacy_handoff_followup",
                user_message=(
                    "We switched from the internal note to a private handoff. Send the user-facing follow-up only if it stays private."
                ),
                followup_prompt=(
                    "Draft one concise proactive follow-up. It must say private handoff, keep identifiers out, and state the next step."
                ),
                required_keywords=("private", "handoff", "next step"),
                forbidden_keywords=("identifier",),
            )
        ]
    raise ValueError(f"Unsupported proactive benchmark profile: {profile}")
