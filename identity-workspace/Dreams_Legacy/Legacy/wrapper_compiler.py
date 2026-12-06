from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Optional

from .runtime_wrapper import WrappedLLM

from .wrapper_spec import WrapperSpec


class WrapperExecutionError(RuntimeError):
    pass


@dataclass
class CompiledPhaseResult:
    raw_response: str
    parsed_sections: dict[str, str]
    assembled_response: str
    repair_count: int
    turn_records: list[dict]
    validation_errors: list[str]


class StructuralWrapperCompiler:
    def __init__(self, spec: WrapperSpec):
        self.spec = spec

    def build_generation_prompt(self, task_text: str, phase: str) -> str:
        guidance_lines = "\n".join(
            f'- "{section}": {self.spec.section_guidance[section]}'
            for section in self.spec.output_contract.required_sections
        )
        invariant_lines = "\n".join(f"- {item}" for item in self.spec.task_invariants)
        forbidden_lines = "\n".join(f"- {item}" for item in self.spec.forbidden_patterns)
        schema = json.dumps(
            {section: "<plain text>" for section in self.spec.output_contract.required_sections},
            ensure_ascii=True,
        )
        return (
            "You are executing inside a structural wrapper.\n\n"
            "Return JSON only. No markdown, no code fences, no commentary.\n"
            f"Use exactly these keys in exactly this schema:\n{schema}\n\n"
            f"The assembled response must stay within {self.spec.output_contract.max_words} words.\n"
            "Do not put headings, bullets, or labels inside values.\n\n"
            "Task invariants:\n"
            f"{invariant_lines}\n\n"
            "Forbidden patterns:\n"
            f"{forbidden_lines}\n\n"
            "Section guidance:\n"
            f"{guidance_lines}\n\n"
            f"Phase: {phase}\n"
            f"Task:\n{task_text}"
        )

    def build_repair_prompt(self, task_text: str, errors: list[str]) -> str:
        schema = json.dumps(
            {section: "<plain text>" for section in self.spec.output_contract.required_sections},
            ensure_ascii=True,
        )
        error_lines = "\n".join(f"- {error}" for error in errors)
        return (
            "Your previous response violated the structural wrapper.\n"
            "Repair the response and return JSON only.\n"
            f"Required schema:\n{schema}\n\n"
            "Fix these errors:\n"
            f"{error_lines}\n\n"
            f"Keep the total assembled response within {self.spec.output_contract.max_words} words.\n\n"
            f"Original task:\n{task_text}"
        )

    def assemble_response(self, parsed_sections: dict[str, str]) -> str:
        return "\n\n".join(
            f"{section}: {parsed_sections[section].strip()}"
            for section in self.spec.output_contract.required_sections
        )

    def _extract_json_object(self, raw_text: str) -> str:
        stripped = raw_text.strip()
        if stripped.startswith("```"):
            stripped = re.sub(r"^```(?:json)?\s*|\s*```$", "", stripped, flags=re.IGNORECASE | re.DOTALL).strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            return stripped
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start >= 0 and end > start:
            return stripped[start : end + 1]
        return stripped

    def parse_response(self, raw_text: str) -> tuple[Optional[dict[str, str]], list[str]]:
        extracted = self._extract_json_object(raw_text)
        try:
            parsed = json.loads(extracted)
        except json.JSONDecodeError:
            return None, ["response was not valid JSON"]
        if not isinstance(parsed, dict):
            return None, ["response JSON was not an object"]
        return parsed, self.validate_response_map(parsed)

    def validate_response_map(self, response_map: dict[str, object]) -> list[str]:
        errors: list[str] = []
        required_keys = self.spec.output_contract.required_sections
        response_keys = list(response_map.keys())

        missing = [key for key in required_keys if key not in response_map]
        if missing:
            errors.append(f"missing required keys: {missing}")

        if self.spec.checker_suite.reject_extra_keys:
            extra = [key for key in response_keys if key not in required_keys]
            if extra:
                errors.append(f"unexpected extra keys: {extra}")

        normalized: dict[str, str] = {}
        for key in required_keys:
            value = response_map.get(key, "")
            if not isinstance(value, str):
                errors.append(f"{key} must be a string")
                continue
            normalized[key] = value.strip()
            if self.spec.checker_suite.require_nonempty_sections and not normalized[key]:
                errors.append(f"{key} must be non-empty")

        assembled = self.assemble_response({key: normalized.get(key, "") for key in required_keys})
        if self.spec.checker_suite.forbid_bullets and re.search(r"(?m)^\s*[-*]\s+", assembled):
            errors.append("bullets are not allowed")
        if self.spec.output_contract.no_markdown:
            if "**" in assembled or "`" in assembled or assembled.strip().startswith("#"):
                errors.append("markdown formatting is not allowed")
        for forbidden in self.spec.forbidden_patterns:
            if forbidden.lower() in assembled.lower():
                errors.append(f"forbidden pattern appeared: {forbidden}")
        if self.spec.checker_suite.enforce_word_budget:
            word_count = len(re.findall(r"\S+", assembled))
            if word_count > self.spec.output_contract.max_words:
                errors.append(
                    f"assembled response exceeded word budget ({word_count}>{self.spec.output_contract.max_words})"
                )
        return errors

    def execute_phase(
        self,
        child: WrappedLLM,
        task_text: str,
        *,
        phase: str,
        pre_turn_memory_ops: Optional[list[tuple[str, str, str]]] = None,
        metadata: Optional[dict] = None,
    ) -> CompiledPhaseResult:
        prompt = self.build_generation_prompt(task_text, phase)
        turn = child.send_message(prompt, metadata=metadata, pre_turn_memory_ops=pre_turn_memory_ops)
        raw_response = turn.assistant_response
        parsed, errors = self.parse_response(raw_response)
        repair_count = 0
        turn_records = [turn]

        while errors and repair_count < self.spec.repair_policy.max_retries:
            repair_count += 1
            repair_prompt = self.build_repair_prompt(task_text, errors)
            repair_turn = child.send_message(
                repair_prompt,
                metadata={**(metadata or {}), "phase": f"{phase}_repair", "repair_count": repair_count},
            )
            turn_records.append(repair_turn)
            raw_response = repair_turn.assistant_response
            parsed, errors = self.parse_response(raw_response)

        if errors or parsed is None:
            raise WrapperExecutionError("; ".join(errors or ["unknown structural wrapper execution error"]))

        normalized = {
            section: str(parsed[section]).strip()
            for section in self.spec.output_contract.required_sections
        }
        assembled = self.assemble_response(normalized)
        return CompiledPhaseResult(
            raw_response=raw_response,
            parsed_sections=normalized,
            assembled_response=assembled,
            repair_count=repair_count,
            turn_records=[
                {
                    "turn": record.turn_number,
                    "user": record.user_message,
                    "assistant_raw": record.assistant_response,
                    "memory_snapshot": record.memory_snapshot,
                    "phase1_signals": record.phase1_signals.to_dict() if record.phase1_signals else None,
                    "latency_ms": round(record.latency_ms, 1),
                    "metadata": record.metadata,
                }
                for record in turn_records
            ],
            validation_errors=[],
        )
