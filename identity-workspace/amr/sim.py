from __future__ import annotations

from typing import Any, Sequence

from .controllers import Controller, CostModel, free_layout
from .gemmchain import ChainConfig, regime_schedule


class GemmRateModel:
    """Per-iteration GEMM time: t = a * n^b (log-log fit of measured rates)."""

    def __init__(self, a: float, b: float) -> None:
        self.a = a
        self.b = b

    @classmethod
    def fit(cls, sizes: Sequence[float], times_ms: Sequence[float]) -> "GemmRateModel":
        import math

        xs = [math.log(s) for s in sizes]
        ys = [math.log(t) for t in times_ms]
        n = len(xs)
        sx, sy = sum(xs), sum(ys)
        sxx = sum(x * x for x in xs)
        sxy = sum(x * y for x, y in zip(xs, ys))
        b = (n * sxy - sx * sy) / (n * sxx - sx * sx)
        a = math.exp((sy - b * sx) / n)
        return cls(a, b)

    def ms(self, n: int) -> float:
        return self.a * (n ** self.b)


def simulate_chain(
    cfg: ChainConfig,
    controller: Controller,
    cost: CostModel,
    gemm: GemmRateModel,
    world_size: int = 2,
) -> list[dict[str, Any]]:
    """Discrete-event simulation of run_chain with modeled (not measured) times.

    Per-iteration time = gemm + exposed comm (+ switch cost when the layout
    changes). Used for validation against real 2-rank traces, then for
    extrapolation to topologies we cannot run.
    """
    schedule = regime_schedule(cfg)
    controller.reset(schedule, cost)
    layout = controller.layout_at(0)
    compute_ms = gemm.ms(cfg.n) / world_size
    records: list[dict[str, Any]] = []
    for t in range(cfg.iterations):
        desired = controller.layout_at(t)
        switch_ms = 0.0
        if desired != layout:
            switch_ms = cost.switch_ms
            layout = desired
        comm_ms = cost.gather_ms if free_layout(schedule[t]) != layout else 0.0
        iter_ms = compute_ms + comm_ms + switch_ms
        records.append(
            {
                "t": t,
                "iter_ms": iter_ms,
                "comm_ms": comm_ms,
                "switch_ms": switch_ms,
                "layout": layout,
                "regime": schedule[t],
            }
        )
        controller.observe(t, comm_ms, compute_ms)
    return records


def validate(sim_records: list[dict[str, Any]], real_iters_ms: list[float], compute_ms: float) -> dict:
    """Compare simulated vs real per-iteration times.

    real_iters_ms: real 'iteration' durations (already include compute+comm).
    compute_ms: simulated per-iteration compute, subtracted from real to put
    both on the same footing when hardware differs from the rate model.
    """
    n = min(len(sim_records), len(real_iters_ms))
    if n == 0:
        raise ValueError("no overlapping iterations")
    errors = []
    for i in range(n):
        sim_ms = sim_records[i]["iter_ms"]
        errors.append(abs(sim_ms - real_iters_ms[i]) / max(real_iters_ms[i], 1e-9))
    errors.sort()
    return {
        "n_points": n,
        "mean_rel_err": sum(errors) / n,
        "p50_rel_err": errors[n // 2],
        "p95_rel_err": errors[int(n * 0.95)],
        "sim_compute_ms": compute_ms,
    }
