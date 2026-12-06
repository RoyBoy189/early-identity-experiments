from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Sequence

from . import distutil
from .controllers import Controller, CostModel, free_layout
from .distutil import DistCtx
from .trace import Tracer


@dataclass
class ChainConfig:
    n: int = 1024               # matrix edge (must be divisible by world_size)
    iterations: int = 200
    regime: str = "switch"      # "static" | "switch" | "drift"
    switch_period: int = 100    # K: iterations per regime block (switch regime)
    seed: int = 0
    check_every: int = 50       # iterations between full-X checksum events


def regime_schedule(cfg: ChainConfig) -> list[str]:
    """Deterministic per-iteration regime sequence: "L" (Y = M @ X) or "R"."""
    import random

    rng = random.Random(cfg.seed)
    if cfg.regime == "static":
        return ["L"] * cfg.iterations
    if cfg.regime == "switch":
        return [
            "L" if (t // cfg.switch_period) % 2 == 0 else "R"
            for t in range(cfg.iterations)
        ]
    # drift: p(L) follows a slow random walk; regime resampled every iteration
    p = 0.5
    out: list[str] = []
    for _ in range(cfg.iterations):
        p = min(0.95, max(0.05, p + rng.uniform(-0.05, 0.05)))
        out.append("L" if rng.random() < p else "R")
    return out


def _make_matrices(cfg: ChainConfig, device: str) -> tuple[Any, Any]:
    """Identical replicated M and full X0 on every rank (same seed)."""
    import torch

    gen = torch.Generator(device="cpu").manual_seed(cfg.seed)
    scale = cfg.n ** -0.5
    M = torch.randn(cfg.n, cfg.n, generator=gen) * scale
    X0 = torch.randn(cfg.n, cfg.n, generator=gen) * scale
    return M.to(device), X0.to(device)


def calibrate_costs(ctx: DistCtx, cfg: ChainConfig, device: str, probes: int = 3) -> CostModel:
    """Measure gather/switch costs at runtime (what a real runtime would do)."""
    import torch

    n = cfg.n
    part = n // ctx.world_size
    shard = torch.zeros(part, n, device=device)
    gather_times: list[float] = []
    switch_times: list[float] = []
    for _ in range(probes + 1):  # first is warmup
        distutil.barrier(ctx)
        t0 = time.perf_counter()
        distutil.all_gather_shard(ctx, shard, dim=0)
        if device == "cuda":
            torch.cuda.synchronize()
        gather_times.append((time.perf_counter() - t0) * 1e3)

        distutil.barrier(ctx)
        t0 = time.perf_counter()
        shard = distutil.repartition(ctx, shard, "row", "col", n)
        if device == "cuda":
            torch.cuda.synchronize()
        switch_times.append((time.perf_counter() - t0) * 1e3)
        shard = distutil.repartition(ctx, shard, "col", "row", n)

    gather_times = gather_times[1:]
    switch_times = switch_times[1:]
    gather = sorted(gather_times)[len(gather_times) // 2]
    switch = sorted(switch_times)[len(switch_times) // 2]
    # Rank consensus: controllers derive layout decisions from this cost model
    # (telemetry switch threshold, oracle-dynamic DP). If ranks hold slightly
    # different medians, a borderline decision diverges -> one rank enters
    # repartition while the other doesn't (gloo a2a deadlock). Average the
    # medians across ranks so every rank decides from identical inputs.
    import torch
    import torch.distributed as dist

    buf = torch.tensor([gather, switch], dtype=torch.float64, device=device)
    dist.all_reduce(buf)
    gather, switch = (float(v) / ctx.world_size for v in buf.tolist())
    return CostModel(gather_ms=gather, switch_ms=switch)


def run_chain(
    ctx: DistCtx,
    cfg: ChainConfig,
    controller: Controller,
    tracer: Tracer,
    cost: CostModel | None = None,
) -> dict[str, Any]:
    """Run the distributed GEMM chain under a layout controller.

    Communication is deliberately exposed (not overlapped): exposed comm is
    the quantity the study measures. Total math is identical across layouts.
    """
    import torch

    n = cfg.n
    part = n // ctx.world_size
    r0, r1 = ctx.rank * part, (ctx.rank + 1) * part
    schedule = regime_schedule(cfg)

    M, X_full = _make_matrices(cfg, ctx.device)
    if cost is None:
        cost = calibrate_costs(ctx, cfg, ctx.device)
        tracer.event(
            "calibration",
            gather_ms=cost.gather_ms,
            switch_ms=cost.switch_ms,
        )
    controller.reset(schedule, cost)

    layout = controller.layout_at(0)
    # initial striping (from full X0; counts as setup, not timed)
    if layout == "row":
        shard = X_full[r0:r1, :].contiguous()
    else:
        shard = X_full[:, r0:r1].contiguous()

    cuda = ctx.device == "cuda"
    totals = {"iter_ms": 0.0, "comm_ms": 0.0, "compute_ms": 0.0, "switch_ms": 0.0,
              "sync_ms": 0.0, "switches": 0}

    for t in range(cfg.iterations):
        regime = schedule[t]
        desired = controller.layout_at(t)
        iter_t0 = time.perf_counter()

        if desired != layout:
            distutil.barrier(ctx)
            s0 = time.perf_counter()
            shard = distutil.repartition(ctx, shard, layout, desired, n)
            if cuda:
                torch.cuda.synchronize()
            sw = (time.perf_counter() - s0) * 1e3
            tracer.event("repartition", dur_ms=sw, t=t, frm=layout, to=desired)
            totals["switch_ms"] += sw
            totals["switches"] += 1
            layout = desired

        comm_ms = 0.0
        paying = free_layout(regime) != layout
        if paying:
            distutil.barrier(ctx)
            c0 = time.perf_counter()
            dim = 0 if layout == "row" else 1
            Xg = distutil.all_gather_shard(ctx, shard, dim=dim)
            if cuda:
                torch.cuda.synchronize()
            comm_ms = (time.perf_counter() - c0) * 1e3
            tracer.event("gather", dur_ms=comm_ms, t=t)
        else:
            Xg = None

        distutil.barrier(ctx)
        c0 = time.perf_counter()
        if regime == "L":  # Y = M @ X
            if layout == "col":
                shard = M @ shard
            else:
                shard = M[r0:r1, :] @ Xg
        else:              # Y = X @ M
            if layout == "row":
                shard = shard @ M
            else:
                shard = Xg @ M[:, r0:r1]
        if cuda:
            torch.cuda.synchronize()
        compute_ms = (time.perf_counter() - c0) * 1e3
        tracer.event("compute", dur_ms=compute_ms, t=t, regime=regime, layout=layout, paying=paying)

        iter_ms = (time.perf_counter() - iter_t0) * 1e3
        tracer.event("iteration", dur_ms=iter_ms, t=t)
        totals["iter_ms"] += iter_ms
        totals["comm_ms"] += comm_ms
        totals["compute_ms"] += compute_ms

        # Consensus: telemetry-driven controllers must make identical
        # decisions on every rank. Share comm_ms (tiny all_reduce) so the
        # EWMA — and therefore the switch decision — is rank-consistent.
        if getattr(controller, "needs_consensus", False):
            import torch.distributed as dist

            s0 = time.perf_counter()
            buf = torch.tensor([comm_ms], dtype=torch.float64, device=ctx.device)
            dist.all_reduce(buf)
            if cuda:
                torch.cuda.synchronize()
            totals["sync_ms"] += (time.perf_counter() - s0) * 1e3
            comm_ms = float(buf.item()) / ctx.world_size

        controller.observe(t, comm_ms, compute_ms)

        if (t + 1) % cfg.check_every == 0:
            dim = 0 if layout == "row" else 1
            full = distutil.all_gather_shard(ctx, shard.detach(), dim=dim)
            if ctx.is_main:
                tracer.event(
                    "checksum",
                    t=t,
                    x_sum=float(full.sum().item()),
                    x_norm=float(full.float().norm().item()),
                    layout=layout,
                )

    summary = {
        "controller": controller.name,
        "n": n,
        "iterations": cfg.iterations,
        "regime": cfg.regime,
        "switch_period": cfg.switch_period,
        "seed": cfg.seed,
        "mean_iter_ms": totals["iter_ms"] / cfg.iterations,
        "total_comm_ms": totals["comm_ms"],
        "total_compute_ms": totals["compute_ms"],
        "total_switch_ms": totals["switch_ms"],
        "total_sync_ms": totals["sync_ms"],
        "switches": totals["switches"],
        "emulated_a2a": ctx.emulated_a2a,
    }
    if ctx.is_main:
        tracer.event("summary", **summary)
    tracer.flush()
    return summary
