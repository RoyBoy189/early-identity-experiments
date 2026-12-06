from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .config import (
    LOCKED_MEMORY_CONFIG_PATH,
    REPO_ROOT,
    PhoenixMemoryConfig,
    candidate_memory_configs,
    save_memory_config,
)
from .trace_replay import replay_trace_directory


DEFAULT_CALIBRATION_TRACE_DIR = REPO_ROOT / "trace_calibration"


@dataclass(frozen=True)
class CalibrationTraceResult:
    trace_path: str
    passed: bool
    replay_hash: Optional[str] = None
    error: Optional[str] = None

    def to_dict(self) -> dict[str, object]:
        return {
            "trace_path": self.trace_path,
            "passed": self.passed,
            "replay_hash": self.replay_hash,
            "error": self.error,
        }


@dataclass(frozen=True)
class CalibrationSweepResult:
    config: PhoenixMemoryConfig
    trace_results: list[CalibrationTraceResult]

    @property
    def passed_count(self) -> int:
        return sum(1 for result in self.trace_results if result.passed)

    @property
    def failed_count(self) -> int:
        return len(self.trace_results) - self.passed_count

    def to_dict(self) -> dict[str, object]:
        return {
            "config_id": self.config.config_id,
            "description": self.config.description,
            "passed_count": self.passed_count,
            "failed_count": self.failed_count,
            "trace_results": [result.to_dict() for result in self.trace_results],
        }


def calibration_trace_paths(trace_dir: Path = DEFAULT_CALIBRATION_TRACE_DIR) -> list[Path]:
    return sorted(trace_dir.glob("*.jsonl"))


def sweep_memory_configs(
    trace_dir: Path = DEFAULT_CALIBRATION_TRACE_DIR,
    configs: Optional[list[PhoenixMemoryConfig]] = None,
) -> list[CalibrationSweepResult]:
    trace_paths = calibration_trace_paths(trace_dir)
    if not trace_paths:
        raise ValueError(f"No calibration traces found in {trace_dir}")
    candidates = configs or candidate_memory_configs()
    results: list[CalibrationSweepResult] = []
    for config in candidates:
        trace_results: list[CalibrationTraceResult] = []
        for trace_path in trace_paths:
            try:
                report = replay_trace_directory(trace_path, memory_config=config)
            except Exception as exc:
                trace_results.append(
                    CalibrationTraceResult(
                        trace_path=trace_path.name,
                        passed=False,
                        error=f"{type(exc).__name__}: {exc}",
                    )
                )
                continue
            trace_results.append(
                CalibrationTraceResult(
                    trace_path=trace_path.name,
                    passed=True,
                    replay_hash=report.replay_hash,
                )
            )
        results.append(CalibrationSweepResult(config=config, trace_results=trace_results))
    return sorted(results, key=lambda result: (-result.passed_count, result.config.config_id))


def select_best_memory_config(results: list[CalibrationSweepResult]) -> CalibrationSweepResult:
    if not results:
        raise ValueError("No calibration sweep results provided.")
    best_score = max(result.passed_count for result in results)
    best_results = [result for result in results if result.passed_count == best_score]
    if len(best_results) != 1:
        config_ids = ", ".join(result.config.config_id for result in best_results)
        raise RuntimeError(
            "Calibration sweep produced a tie. Add more discriminating traces before locking a profile: "
            f"{config_ids}"
        )
    return best_results[0]


def lock_best_memory_config(
    trace_dir: Path = DEFAULT_CALIBRATION_TRACE_DIR,
    *,
    configs: Optional[list[PhoenixMemoryConfig]] = None,
    output_path: Path = LOCKED_MEMORY_CONFIG_PATH,
) -> CalibrationSweepResult:
    results = sweep_memory_configs(trace_dir=trace_dir, configs=configs)
    winner = select_best_memory_config(results)
    save_memory_config(winner.config, output_path)
    return winner


def calibration_summary(results: list[CalibrationSweepResult]) -> dict[str, object]:
    return {
        "trace_dir": str(DEFAULT_CALIBRATION_TRACE_DIR),
        "results": [result.to_dict() for result in results],
    }


if __name__ == "__main__":
    sweep = sweep_memory_configs()
    winner = select_best_memory_config(sweep)
    print(json.dumps({"winner": winner.to_dict(), "results": [result.to_dict() for result in sweep]}, indent=2))
