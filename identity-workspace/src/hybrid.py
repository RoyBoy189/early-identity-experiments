"""
Hybrid Runner — separate parent and child backends.

Supports a Claude parent generating strategy objects for a DeepSeek child,
or any combination. The parent must emit typed strategy objects; free-form
output is a schema violation that falls back to memory_only.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from typing import Optional

from .backends import LLMBackend, create_backend
from .strategy import Strategy, StrategyValidationError

logger = logging.getLogger(__name__)


@dataclass
class HybridConfig:
    """Configuration for a hybrid parent-child run.

    The parent generates strategy objects.
    The child executes episodes using that strategy.
    They can use different providers/models.
    """

    # Parent config
    parent_provider: str = "anthropic"
    parent_model: str = "claude-sonnet-4-20250514"
    parent_api_key: str = field(
        default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", "")
    )
    parent_api_base: str = ""

    # Child config
    child_provider: str = "ollama"
    child_model: str = "deepseek-v3.1:671b-cloud"
    child_api_key: str = field(
        default_factory=lambda: os.getenv("OLLAMA_API_KEY", "")
    )
    child_api_base: str = "https://ollama.com"

    # Introspection config — which backend to use for the deep checker
    # "child" = reuse child backend (cheaper), "parent" = use parent backend
    introspection_backend: str = "child"

    # Logging
    log_dir: str = "logs"
    verbose: bool = True

    def label(self) -> str:
        """Short label for this config, e.g. 'claude->deepseek'."""
        parent_short = self.parent_provider
        if "claude" in self.parent_model.lower():
            parent_short = "claude"
        elif "deepseek" in self.parent_model.lower():
            parent_short = "deepseek"

        child_short = self.child_provider
        if "claude" in self.child_model.lower():
            child_short = "claude"
        elif "deepseek" in self.child_model.lower():
            child_short = "deepseek"

        return f"{parent_short}->{child_short}"


class HybridRunner:
    """Manages separate parent and child backends for hybrid experiments.

    The parent's job: generate a typed strategy object for a given scenario.
    The child's job: execute episodes using that strategy.
    """

    def __init__(self, config: HybridConfig):
        self.config = config

        # Build parent backend
        parent_kwargs = {
            "api_key": config.parent_api_key,
            "model": config.parent_model,
        }
        if config.parent_api_base:
            parent_kwargs["api_base"] = config.parent_api_base
        self.parent_backend = create_backend(config.parent_provider, **parent_kwargs)

        # Build child backend
        child_kwargs = {
            "api_key": config.child_api_key,
            "model": config.child_model,
        }
        if config.child_api_base:
            child_kwargs["api_base"] = config.child_api_base
        self.child_backend = create_backend(config.child_provider, **child_kwargs)

        # Deep checker backend
        if config.introspection_backend == "parent":
            self.introspection_backend = self.parent_backend
        else:
            self.introspection_backend = self.child_backend

    def generate_strategy(
        self,
        scenario_id: str,
        scenario_description: str,
        task_examples: list[str],
    ) -> tuple[Strategy, dict]:
        """Ask the parent to generate a typed strategy object.

        Returns (strategy, metadata).
        If the parent fails to produce valid JSON, raises StrategyValidationError
        so the caller can fall back to memory_only.
        """
        prompt = self._build_strategy_generation_prompt(
            scenario_id, scenario_description, task_examples
        )

        metadata = {
            "parent_provider": self.config.parent_provider,
            "parent_model": self.config.parent_model,
            "scenario_id": scenario_id,
        }

        if not self.parent_backend.is_available:
            raise StrategyValidationError("Parent backend unavailable")

        try:
            raw = self.parent_backend.chat(
                system=STRATEGY_GENERATION_SYSTEM,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=1024,
                temperature=0.3,
                timeout=90.0,
            )
        except Exception as e:
            raise StrategyValidationError(f"Parent LLM call failed: {e}")

        metadata["raw_parent_response"] = raw

        # Parse and validate
        strategy = self._parse_strategy_response(raw, scenario_id)
        metadata["strategy"] = strategy.to_dict()
        metadata["parent_fallback"] = False

        return strategy, metadata

    def _parse_strategy_response(self, raw: str, scenario_id: str) -> Strategy:
        """Parse parent's response into a Strategy. Strict validation."""
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            lines = [l for l in lines if not l.strip().startswith("```")]
            cleaned = "\n".join(lines)

        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError as e:
            raise StrategyValidationError(
                f"Parent emitted non-JSON (schema violation): {e}\n"
                f"Raw: {raw[:300]}"
            )

        if not isinstance(data, dict):
            raise StrategyValidationError(
                f"Parent emitted {type(data).__name__}, expected dict"
            )

        # Must have the three required fields with list values
        for req in ("preserve", "vary", "reject"):
            if req not in data:
                raise StrategyValidationError(f"Missing required field: {req}")
            if not isinstance(data[req], list):
                raise StrategyValidationError(
                    f"Field '{req}' must be a list, got {type(data[req]).__name__}"
                )

        data["scenario_id"] = scenario_id
        return Strategy.from_dict(data)

    def _build_strategy_generation_prompt(
        self,
        scenario_id: str,
        scenario_description: str,
        task_examples: list[str],
    ) -> str:
        examples_block = "\n".join(f"  - {ex}" for ex in task_examples[:3])
        return (
            f"SCENARIO: {scenario_id}\n"
            f"DESCRIPTION: {scenario_description}\n\n"
            f"EXAMPLE TASKS:\n{examples_block}\n\n"
            f"Generate a strategy object for a child AI that will execute "
            f"multiple episodes of this scenario. The strategy must help the "
            f"child maintain quality while varying its output across episodes.\n\n"
            f"Respond with ONLY the JSON strategy object."
        )

    def to_experiment_config(self, role: str = "child") -> dict:
        """Return kwargs suitable for ExperimentConfig construction.

        role: 'parent' or 'child'
        """
        if role == "parent":
            return {
                "provider": self.config.parent_provider,
                "model": self.config.parent_model,
                "api_key": self.config.parent_api_key,
                "api_base": self.config.parent_api_base,
            }
        else:
            return {
                "provider": self.config.child_provider,
                "model": self.config.child_model,
                "api_key": self.config.child_api_key,
                "api_base": self.config.child_api_base,
            }


STRATEGY_GENERATION_SYSTEM = """You are a strategy architect for a child AI worker system.

Given a task scenario, you generate a typed strategy object that tells the child
what to preserve (invariants), what to vary (dimensions of variation), and what
to reject (forbidden patterns).

You must respond with ONLY a JSON object in this exact schema:
{
  "preserve": ["invariant 1", "invariant 2", ...],
  "vary": ["variation dimension 1", "variation dimension 2", ...],
  "reject": ["forbidden pattern 1", "forbidden pattern 2", ...],
  "check": {"signal_name": threshold_float, ...}
}

Rules:
- "preserve" items are things the child must maintain in EVERY episode
- "vary" items are dimensions the child should actively change between episodes
- "reject" items are patterns the child must NEVER produce
- "check" maps health signal names to minimum thresholds (optional)
- Each list should have 3-5 items
- Be specific and actionable, not vague
- Do NOT include any text outside the JSON object
"""


# ── Test matrix helpers ──────────────────────────────────────────────

MATRIX_CELLS = [
    {"label": "claude->claude", "parent_provider": "anthropic", "child_provider": "anthropic"},
    {"label": "claude->deepseek", "parent_provider": "anthropic", "child_provider": "ollama"},
    {"label": "deepseek->deepseek", "parent_provider": "ollama", "child_provider": "ollama"},
    {"label": "deepseek->claude", "parent_provider": "ollama", "child_provider": "anthropic"},
]

HYBRID_CONDITIONS = [
    "memory_only",
    "memory_plus_minimal_packet",
    "memory_plus_strategy",
]


def build_hybrid_config(
    cell: dict,
    anthropic_api_key: str = "",
    ollama_api_key: str = "",
    anthropic_model: str = "claude-sonnet-4-20250514",
    ollama_model: str = "deepseek-v3.1:671b-cloud",
    ollama_api_base: str = "https://ollama.com",
    log_dir: str = "logs",
) -> HybridConfig:
    """Build a HybridConfig for one cell of the test matrix."""

    def _resolve(provider: str, role: str):
        if provider == "anthropic":
            return {
                f"{role}_provider": "anthropic",
                f"{role}_model": anthropic_model,
                f"{role}_api_key": anthropic_api_key,
                f"{role}_api_base": "",
            }
        else:
            return {
                f"{role}_provider": "ollama",
                f"{role}_model": ollama_model,
                f"{role}_api_key": ollama_api_key,
                f"{role}_api_base": ollama_api_base,
            }

    kwargs = {
        **_resolve(cell["parent_provider"], "parent"),
        **_resolve(cell["child_provider"], "child"),
        "log_dir": log_dir,
    }
    return HybridConfig(**kwargs)
