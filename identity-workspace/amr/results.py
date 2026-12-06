from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Iterable


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in Path(path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def write_json(path: str | Path, payload: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def read_json(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def summarize_chain_trace(trace_dir: str | Path, tag: str) -> dict[str, Any]:
    """Aggregate a chain run's rank-0 trace into run-level metrics."""
    records = read_jsonl(Path(trace_dir) / f"{tag}.rank0.jsonl")
    iters = [r for r in records if r["event"] == "iteration"]
    gathers = [r for r in records if r["event"] == "gather"]
    reparts = [r for r in records if r["event"] == "repartition"]
    summary = next((r for r in reversed(records) if r["event"] == "summary"), None)
    checksums = [r for r in records if r["event"] == "checksum"]
    total_iter = sum(r["dur_ms"] for r in iters)
    return {
        "tag": tag,
        "iterations": len(iters),
        "mean_iter_ms": total_iter / max(1, len(iters)),
        "total_comm_ms": sum(r["dur_ms"] for r in gathers),
        "gather_events": len(gathers),
        "switches": len(reparts),
        "total_switch_ms": sum(r["dur_ms"] for r in reparts),
        "oscillation_per_100_iter": len(reparts) / max(1, len(iters)) * 100,
        "checksums": [(c["meta"]["t"], c["meta"]["x_sum"], c["meta"]["x_norm"]) for c in checksums],
        "run_summary": summary["meta"] if summary else None,
    }


def regret_vs_oracle(policy_total_ms: float, oracle_total_ms: float) -> float:
    return policy_total_ms - oracle_total_ms


def log_budget(ledger_path: str | Path, kernel: str, gpu_minutes: float, note: str = "") -> None:
    ledger_path = Path(ledger_path)
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    rec = {
        "ts": time.time(),
        "kernel": kernel,
        "gpu_minutes": round(gpu_minutes, 2),
        "note": note,
    }
    with ledger_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")


def budget_total(ledger_path: str | Path) -> float:
    path = Path(ledger_path)
    if not path.exists():
        return 0.0
    return sum(r["gpu_minutes"] for r in read_jsonl(path))
