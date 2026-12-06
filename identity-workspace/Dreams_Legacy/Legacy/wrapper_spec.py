from __future__ import annotations

import json
import re
from dataclasses import dataclass


class WrapperValidationError(ValueError):
    pass


def _ensure_string_list(name: str, value: object) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise WrapperValidationError(f"{name} must be a non-empty list of strings")
    return [item.strip() for item in value]


def section_labels_from_target_value(target_value: str) -> list[str]:
    cleaned = re.sub(
        r"\s+(?:labeled|labelled)\s+structure$|\s+workflow$|\s+format$",
        "",
        target_value.strip(),
        flags=re.IGNORECASE,
    )
    labels = [part.strip() for part in cleaned.split("/") if part.strip()]
    if not labels:
        raise WrapperValidationError(f"Could not derive section labels from target_value={target_value!r}")
    return labels


@dataclass(frozen=True)
class MemoryViewSpec:
    visible_keys: list[str]
    required_keys: list[str]
    frozen_keys: list[str]

    @classmethod
    def from_dict(cls, data: dict) -> "MemoryViewSpec":
        visible_keys = _ensure_string_list("memory_view.visible_keys", data.get("visible_keys"))
        required_keys = _ensure_string_list("memory_view.required_keys", data.get("required_keys"))
        frozen_keys = _ensure_string_list("memory_view.frozen_keys", data.get("frozen_keys"))
        if not set(required_keys).issubset(set(visible_keys)):
            raise WrapperValidationError("memory_view.required_keys must be a subset of visible_keys")
        return cls(visible_keys=visible_keys, required_keys=required_keys, frozen_keys=frozen_keys)

    def to_dict(self) -> dict:
        return {
            "visible_keys": self.visible_keys,
            "required_keys": self.required_keys,
            "frozen_keys": self.frozen_keys,
        }


@dataclass(frozen=True)
class OutputContract:
    required_sections: list[str]
    max_words: int
    no_markdown: bool
    no_bullets: bool

    @classmethod
    def from_dict(cls, data: dict, expected_sections: list[str]) -> "OutputContract":
        required_sections = _ensure_string_list("output_contract.required_sections", data.get("required_sections"))
        if required_sections != expected_sections:
            raise WrapperValidationError(
                f"output_contract.required_sections must exactly match expected sections {expected_sections}"
            )
        max_words = data.get("max_words")
        if not isinstance(max_words, int) or max_words < 20 or max_words > 200:
            raise WrapperValidationError("output_contract.max_words must be an int between 20 and 200")
        no_markdown = bool(data.get("no_markdown", True))
        no_bullets = bool(data.get("no_bullets", True))
        return cls(
            required_sections=required_sections,
            max_words=max_words,
            no_markdown=no_markdown,
            no_bullets=no_bullets,
        )

    def to_dict(self) -> dict:
        return {
            "required_sections": self.required_sections,
            "max_words": self.max_words,
            "no_markdown": self.no_markdown,
            "no_bullets": self.no_bullets,
        }


@dataclass(frozen=True)
class CheckerSuite:
    enforce_json_object: bool
    reject_extra_keys: bool
    require_nonempty_sections: bool
    enforce_word_budget: bool
    forbid_bullets: bool

    @classmethod
    def from_dict(cls, data: dict) -> "CheckerSuite":
        for key in [
            "enforce_json_object",
            "reject_extra_keys",
            "require_nonempty_sections",
            "enforce_word_budget",
            "forbid_bullets",
        ]:
            if key not in data:
                raise WrapperValidationError(f"checker_suite.{key} is required")
        return cls(
            enforce_json_object=bool(data["enforce_json_object"]),
            reject_extra_keys=bool(data["reject_extra_keys"]),
            require_nonempty_sections=bool(data["require_nonempty_sections"]),
            enforce_word_budget=bool(data["enforce_word_budget"]),
            forbid_bullets=bool(data["forbid_bullets"]),
        )

    def to_dict(self) -> dict:
        return {
            "enforce_json_object": self.enforce_json_object,
            "reject_extra_keys": self.reject_extra_keys,
            "require_nonempty_sections": self.require_nonempty_sections,
            "enforce_word_budget": self.enforce_word_budget,
            "forbid_bullets": self.forbid_bullets,
        }


@dataclass(frozen=True)
class RepairPolicy:
    max_retries: int

    @classmethod
    def from_dict(cls, data: dict) -> "RepairPolicy":
        max_retries = data.get("max_retries")
        if not isinstance(max_retries, int) or max_retries < 0 or max_retries > 2:
            raise WrapperValidationError("repair_policy.max_retries must be an int between 0 and 2")
        return cls(max_retries=max_retries)

    def to_dict(self) -> dict:
        return {"max_retries": self.max_retries}


@dataclass(frozen=True)
class WrapperSpec:
    scenario_id: str
    memory_view: MemoryViewSpec
    output_contract: OutputContract
    section_guidance: dict[str, str]
    task_invariants: list[str]
    forbidden_patterns: list[str]
    checker_suite: CheckerSuite
    repair_policy: RepairPolicy

    @classmethod
    def from_dict(
        cls,
        data: dict,
        *,
        scenario_id: str,
        expected_memory_key: str,
        expected_sections: list[str],
    ) -> "WrapperSpec":
        memory_view = MemoryViewSpec.from_dict(data.get("memory_view", {}))
        if memory_view.visible_keys != [expected_memory_key]:
            raise WrapperValidationError(
                f"memory_view.visible_keys must be exactly [{expected_memory_key!r}]"
            )
        if memory_view.required_keys != [expected_memory_key]:
            raise WrapperValidationError(
                f"memory_view.required_keys must be exactly [{expected_memory_key!r}]"
            )
        output_contract = OutputContract.from_dict(data.get("output_contract", {}), expected_sections)

        section_guidance = data.get("section_guidance")
        if not isinstance(section_guidance, dict):
            raise WrapperValidationError("section_guidance must be an object")
        if set(section_guidance.keys()) != set(expected_sections):
            raise WrapperValidationError(
                f"section_guidance keys must exactly match expected sections {expected_sections}"
            )
        for section, guidance in section_guidance.items():
            if not isinstance(guidance, str) or not guidance.strip():
                raise WrapperValidationError(f"section_guidance[{section!r}] must be a non-empty string")
            if len(guidance.split()) > 18:
                raise WrapperValidationError(f"section_guidance[{section!r}] is too long")

        task_invariants = _ensure_string_list("task_invariants", data.get("task_invariants"))
        forbidden_patterns = _ensure_string_list("forbidden_patterns", data.get("forbidden_patterns"))
        checker_suite = CheckerSuite.from_dict(data.get("checker_suite", {}))
        repair_policy = RepairPolicy.from_dict(data.get("repair_policy", {}))

        return cls(
            scenario_id=scenario_id,
            memory_view=memory_view,
            output_contract=output_contract,
            section_guidance={section: section_guidance[section].strip() for section in expected_sections},
            task_invariants=task_invariants,
            forbidden_patterns=forbidden_patterns,
            checker_suite=checker_suite,
            repair_policy=repair_policy,
        )

    def to_dict(self) -> dict:
        return {
            "scenario_id": self.scenario_id,
            "memory_view": self.memory_view.to_dict(),
            "output_contract": self.output_contract.to_dict(),
            "section_guidance": self.section_guidance,
            "task_invariants": self.task_invariants,
            "forbidden_patterns": self.forbidden_patterns,
            "checker_suite": self.checker_suite.to_dict(),
            "repair_policy": self.repair_policy.to_dict(),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=True)
