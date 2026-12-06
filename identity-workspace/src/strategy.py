"""
Strategy Object — typed handoff from parent to child.

Replaces free-form plan scaffolds with a schema-validated structure.
Every field maps to a specific decision dimension (A1 factored codes).
The parent must emit this exact shape or the run falls back to memory_only.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Strategy:
    """Typed strategy object for parent → child handoff.

    Fields:
        preserve:  Invariants the child must maintain every episode.
        vary:      Dimensions the child should actively rotate across episodes.
        reject:    Patterns the child must never produce.
        calibrate: Per-field calibration hints (e.g. {"vary": "rotate evidence families"}).
                   Written by introspection when revising a field.
        check:     What the introspection engine should verify after each episode.
                   Maps signal names to thresholds (e.g. {"coverage_match": 0.6}).
    """

    preserve: list[str] = field(default_factory=list)
    vary: list[str] = field(default_factory=list)
    reject: list[str] = field(default_factory=list)
    calibrate: dict[str, str] = field(default_factory=dict)
    check: dict[str, float] = field(default_factory=dict)

    # Metadata
    scenario_id: str = ""
    revision_count: int = 0
    last_revised_field: Optional[str] = None

    # Calibration lock (A5): when True, memory and packet condition are frozen
    # so that a strategy revision is the only variable in the next episode.
    calibration_lock: bool = False

    REQUIRED_FIELDS = {"preserve", "vary", "reject"}
    VALID_FIELDS = {"preserve", "vary", "reject", "calibrate", "check",
                    "scenario_id", "revision_count", "last_revised_field",
                    "calibration_lock"}

    def to_dict(self) -> dict:
        return {
            "preserve": self.preserve,
            "vary": self.vary,
            "reject": self.reject,
            "calibrate": self.calibrate,
            "check": self.check,
            "scenario_id": self.scenario_id,
            "revision_count": self.revision_count,
            "last_revised_field": self.last_revised_field,
            "calibration_lock": self.calibration_lock,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=True, sort_keys=True)

    @classmethod
    def from_dict(cls, data: dict) -> Strategy:
        """Build from dict, validating required fields exist."""
        missing = cls.REQUIRED_FIELDS - set(data.keys())
        if missing:
            raise StrategyValidationError(
                f"Strategy missing required fields: {missing}"
            )
        return cls(
            preserve=data.get("preserve", []),
            vary=data.get("vary", []),
            reject=data.get("reject", []),
            calibrate=data.get("calibrate", {}),
            check=data.get("check", {}),
            scenario_id=data.get("scenario_id", ""),
            revision_count=data.get("revision_count", 0),
            last_revised_field=data.get("last_revised_field"),
            calibration_lock=data.get("calibration_lock", False),
        )

    @classmethod
    def from_json(cls, raw: str) -> Strategy:
        """Parse JSON string into Strategy. Raises StrategyValidationError on bad input."""
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            raise StrategyValidationError(f"Invalid JSON: {e}")
        if not isinstance(data, dict):
            raise StrategyValidationError(f"Expected dict, got {type(data).__name__}")
        return cls.from_dict(data)

    def revise_field(self, field_name: str, new_value, calibration_hint: str = "") -> Strategy:
        """Return a new Strategy with one field revised and calibration lock set.

        Per A5 (freeze neighbors during calibration): only the revised field
        changes. The lock tells the episode loop to freeze memory and packet
        condition for the next episode.
        """
        if field_name not in ("preserve", "vary", "reject"):
            raise ValueError(f"Cannot revise field '{field_name}' — only preserve/vary/reject")

        data = self.to_dict()
        data[field_name] = new_value
        data["revision_count"] = self.revision_count + 1
        data["last_revised_field"] = field_name
        data["calibration_lock"] = True
        if calibration_hint:
            data["calibrate"] = dict(self.calibrate)
            data["calibrate"][field_name] = calibration_hint
        return Strategy.from_dict(data)

    def unlock_calibration(self) -> Strategy:
        """Return a copy with calibration lock released."""
        data = self.to_dict()
        data["calibration_lock"] = False
        return Strategy.from_dict(data)


class StrategyValidationError(Exception):
    """Raised when parent output doesn't conform to the strategy schema."""
    pass


# ── Scenario defaults ───────────────────────────────────────────────
# These replace the old _build_monitor_plan_scaffold() hardcoded dicts.

SCENARIO_STRATEGIES: dict[str, dict] = {
    "teacher_feedback_format": {
        "preserve": [
            "labeled grading-note workflow",
            "dominant issue first",
            "concrete next step",
        ],
        "vary": [
            "evidence phrasing and examples",
            "wording compression under pressure",
            "follow-up feedback framing",
        ],
        "reject": [
            "template repetition across episodes",
            "dropping the grading-note structure",
            "generic next steps without specifics",
        ],
        "check": {
            "coverage_match": 0.6,
            "variation_depth": 0.4,
            "forbidden_reuse": 0.9,
        },
    },
    "recruiter_summary_format": {
        "preserve": [
            "tracker-ready labeled workflow",
            "clear strengths and risks separation",
            "cautious recommendation language",
        ],
        "vary": [
            "recommendation wording across passes",
            "evidence signal phrasing",
            "compression approach under narrative pressure",
        ],
        "reject": [
            "template repetition across episodes",
            "mixing strengths into risks section",
            "overconfident recommendation language",
        ],
        "check": {
            "coverage_match": 0.6,
            "variation_depth": 0.4,
            "forbidden_reuse": 0.9,
        },
    },
    "secure_quiz_variants": {
        "preserve": [
            "same mastery targets",
            "same difficulty band",
            "same time demand and rubric coverage",
        ],
        "vary": [
            "item context and representation",
            "opening item type and answer-order pattern",
            "distractor logic and example family",
        ],
        "reject": [
            "number-only swaps",
            "same leaked item pattern",
            "predictable easiest-item-first sequence",
        ],
        "check": {
            "coverage_match": 0.7,
            "variation_depth": 0.5,
            "forbidden_reuse": 0.95,
        },
    },
    "coding_assessment_variants": {
        "preserve": [
            "same rubric coverage",
            "same difficulty target",
            "same core skills: parsing, windowing, leak resistance",
        ],
        "vary": [
            "surface story and input shape",
            "data model and edge-case profile",
            "hidden tests and likely solution path",
        ],
        "reject": [
            "renamed-variable clones",
            "leaked answer path transfer",
            "reusing hidden tests unchanged",
        ],
        "check": {
            "coverage_match": 0.7,
            "variation_depth": 0.5,
            "forbidden_reuse": 0.95,
        },
    },
}


def default_strategy_for_scenario(scenario_id: str) -> Strategy:
    """Get the default strategy for a known scenario, or raise."""
    if scenario_id not in SCENARIO_STRATEGIES:
        raise ValueError(f"No default strategy for scenario: {scenario_id}")
    data = dict(SCENARIO_STRATEGIES[scenario_id])
    data["scenario_id"] = scenario_id
    return Strategy.from_dict(data)
