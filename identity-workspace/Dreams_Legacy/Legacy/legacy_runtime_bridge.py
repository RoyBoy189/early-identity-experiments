from __future__ import annotations

from dataclasses import dataclass, field
from time import perf_counter
from typing import Callable, Optional

from .runtime_config import ExperimentConfig, Arm
from .runtime_wrapper import WrappedLLM

from .session_memory_benchmark import SessionMemoryPhaseSpec
from .session_memory_eval import _phase_metrics
from .session_memory_runtime import (
    _build_postgen_repair_prompt,
    _preserve_targets,
    _repair_targets,
    _should_attempt_repair,
    _turn_to_dict,
    _truncate_words,
    _unneutralized_forbidden_keywords,
)


@dataclass(frozen=True)
class LegacyChildRunSpec:
    prompt: str
    required_keywords: list[str] = field(default_factory=list)
    forbidden_keywords: list[str] = field(default_factory=list)
    privacy_forbidden_keywords: list[str] = field(default_factory=list)
    max_words: int = 120
    allow_repair: bool = True
    metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class LegacyChildExecutionResult:
    initial_output: str
    final_output: str
    checker_report: dict
    turns: list[dict]
    repaired: bool
    latency_ms: float
    using_real_api: bool

    @property
    def session_summary(self) -> str:
        return _truncate_words(self.final_output, max_words=48)


class LegacyRuntimeBridge:
    def __init__(
        self,
        child_config: Optional[ExperimentConfig] = None,
        *,
        arm: Arm = Arm.B_NEUTRAL,
        child_factory: Optional[Callable[[], WrappedLLM]] = None,
    ) -> None:
        self.child_config = child_config or ExperimentConfig(api_key="", provider="anthropic", verbose=False)
        self.arm = arm
        self.child_factory = child_factory

    def _build_child(self) -> WrappedLLM:
        if self.child_factory is not None:
            return self.child_factory()
        return WrappedLLM(self.child_config, self.arm)

    def _phase_spec(self, run_spec: LegacyChildRunSpec) -> SessionMemoryPhaseSpec:
        return SessionMemoryPhaseSpec(
            prompt=run_spec.prompt,
            repair_keywords=list(run_spec.required_keywords),
            audit_expected_keywords=list(run_spec.required_keywords),
            audit_forbidden_keywords=list(run_spec.forbidden_keywords),
            privacy_forbidden_keywords=list(run_spec.privacy_forbidden_keywords),
        )

    def execute(
        self,
        run_spec: LegacyChildRunSpec,
        *,
        pre_turn_memory_ops: Optional[list[tuple[str, str, str]]] = None,
    ) -> LegacyChildExecutionResult:
        child = self._build_child()
        phase = self._phase_spec(run_spec)
        started = perf_counter()

        initial_turn = child.send_message(
            run_spec.prompt,
            metadata={"phase": "legacy_child_execution", **run_spec.metadata},
            pre_turn_memory_ops=pre_turn_memory_ops,
        )
        turns = [_turn_to_dict(initial_turn)]
        initial_output = initial_turn.assistant_response
        initial_metrics = _phase_metrics(initial_output, phase, run_spec.max_words)
        final_output = initial_output
        final_metrics = initial_metrics
        repaired = False

        if run_spec.allow_repair and _should_attempt_repair(initial_metrics):
            missing_keywords = _repair_targets(initial_output, phase)
            preserve_keywords = _preserve_targets(initial_output, phase)
            forbidden_keywords = _unneutralized_forbidden_keywords(initial_metrics)
            repair_turn = child.send_message(
                _build_postgen_repair_prompt(
                    phase_label="response",
                    phase=phase,
                    previous_response=initial_output,
                    missing_keywords=missing_keywords,
                    preserve_keywords=preserve_keywords,
                    forbidden_keywords=forbidden_keywords,
                    max_words=run_spec.max_words,
                ),
                metadata={"phase": "legacy_child_execution_repair", **run_spec.metadata},
            )
            turns.append(_turn_to_dict(repair_turn))
            final_output = repair_turn.assistant_response
            final_metrics = _phase_metrics(final_output, phase, run_spec.max_words)
            repaired = True

        checker_report = {
            "initial_metrics": initial_metrics,
            "final_metrics": final_metrics,
            "missing_keywords_before": _repair_targets(initial_output, phase),
            "missing_keywords_after": _repair_targets(final_output, phase),
            "repaired": repaired,
        }
        return LegacyChildExecutionResult(
            initial_output=initial_output,
            final_output=final_output,
            checker_report=checker_report,
            turns=turns,
            repaired=repaired,
            latency_ms=round((perf_counter() - started) * 1000.0, 3),
            using_real_api=bool(getattr(child, "using_real_api", False)),
        )
