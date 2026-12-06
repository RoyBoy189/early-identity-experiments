from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from typing import Any


@dataclass
class DistCtx:
    backend: str          # "nccl" | "gloo"
    rank: int
    world_size: int
    device: str           # "cuda" | "cpu"
    emulated_a2a: bool    # True when all_to_all is emulated via all_gather (gloo)

    @property
    def is_main(self) -> bool:
        return self.rank == 0


def is_worker() -> bool:
    return os.environ.get("AMR_ROLE") == "worker"


def pick_backend() -> str:
    import torch

    if torch.cuda.is_available() and torch.distributed.is_nccl_available():
        return "nccl"
    return "gloo"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def init_from_env() -> DistCtx:
    """Initialize a worker process from AMR_* environment variables."""
    import torch
    import torch.distributed as dist

    rank = int(os.environ["AMR_RANK"])
    world_size = int(os.environ["AMR_WORLD_SIZE"])
    backend = os.environ.get("AMR_BACKEND") or pick_backend()
    if backend == "nccl":
        if torch.cuda.device_count() < world_size:
            raise RuntimeError(
                f"nccl requested but only {torch.cuda.device_count()} CUDA devices visible"
            )
        torch.cuda.set_device(rank)
        device = "cuda"
    else:
        device = "cpu"
    init_file = os.environ.get("AMR_INIT_FILE")
    if init_file:
        dist.init_process_group(
            backend, init_method=f"file:///{init_file}", rank=rank, world_size=world_size
        )
    else:
        os.environ.setdefault("MASTER_ADDR", "127.0.0.1")
        os.environ.setdefault("MASTER_PORT", str(_free_port()))
        dist.init_process_group(backend, init_method="env://", rank=rank, world_size=world_size)
    return DistCtx(
        backend=backend,
        rank=rank,
        world_size=world_size,
        device=device,
        emulated_a2a=(backend != "nccl"),
    )


def shutdown() -> None:
    import torch.distributed as dist

    if dist.is_available() and dist.is_initialized():
        dist.destroy_process_group()


def launch(
    entry_path: str,
    world_size: int,
    backend: str | None = None,
    timeout_s: float = 180.0,
) -> int:
    """Spawn `world_size` worker subprocesses running `entry_path`.

    The entry file must dispatch on amr.distutil.is_worker() under its
    __main__ guard. Returns 0 when all workers exit 0; 1 on nonzero exit;
    2 on timeout (all workers killed). Worker stdio is inherited so
    tracebacks stream to the caller's console.
    """
    backend = backend or pick_backend()
    init_dir = tempfile.mkdtemp(prefix="amr_pg_")
    init_file = os.path.join(init_dir, "group_init").replace("\\", "/")
    master_port = _free_port()
    procs: list[subprocess.Popen[Any]] = []
    for rank in range(world_size):
        env = dict(os.environ)
        env.update(
            {
                "AMR_ROLE": "worker",
                "AMR_RANK": str(rank),
                "AMR_WORLD_SIZE": str(world_size),
                "AMR_BACKEND": backend,
                "AMR_INIT_FILE": init_file,
                "MASTER_ADDR": "127.0.0.1",
                "MASTER_PORT": str(master_port),
            }
        )
        procs.append(
            subprocess.Popen([sys.executable, entry_path], env=env)
        )
    deadline = time.monotonic() + timeout_s
    codes: list[int | None] = [None] * len(procs)
    pending = set(range(len(procs)))
    while pending and time.monotonic() < deadline:
        for i in list(pending):
            codes[i] = procs[i].poll()
            if codes[i] is not None:
                pending.discard(i)
        if pending:
            time.sleep(0.05)
    if pending:
        for i in pending:
            procs[i].kill()
        for proc in procs:
            proc.wait()
        return 2
    return 0 if all(code == 0 for code in codes) else 1


def barrier(ctx: DistCtx) -> None:
    import torch.distributed as dist

    dist.barrier()


# ---------------------------------------------------------------------------
# Collectives used by the GEMM-chain engine.
# All shards are equal-sized; n must be divisible by world_size.
# ---------------------------------------------------------------------------

def all_gather_shard(ctx: DistCtx, shard: "Any", dim: int) -> "Any":
    """Gather equal shards from all ranks and concatenate along `dim`."""
    import torch
    import torch.distributed as dist

    shard = shard.contiguous()
    parts = [torch.empty_like(shard) for _ in range(ctx.world_size)]
    dist.all_gather(parts, shard)
    return torch.cat(parts, dim=dim)


def repartition(ctx: DistCtx, shard: "Any", from_layout: str, to_layout: str, n: int) -> "Any":
    """Switch an (n x n) matrix shard between "row" and "col" striping.

    Uses a single all_to_all_single on BOTH nccl and gloo (gloo supports
    it): this is the true S(n) switching cost. The emulation flag is kept
    for trace labeling but is no longer used.
    """
    import torch
    import torch.distributed as dist

    if from_layout == to_layout:
        return shard
    world = ctx.world_size
    part = n // world

    out = torch.empty((world, part, part), dtype=shard.dtype, device=shard.device)
    if from_layout == "row":
        # shard (n/P, n) -> chunks (P, n/P, n/P) indexed by dest col-block
        inp = shard.view(part, world, part).permute(1, 0, 2).contiguous()
        dist.all_to_all_single(out, inp)
        return out.reshape(n, part)                             # col shard
    # col -> row
    inp = shard.view(world, part, part).contiguous()
    dist.all_to_all_single(out, inp)
    return out.permute(1, 0, 2).reshape(part, n).contiguous()   # row shard
