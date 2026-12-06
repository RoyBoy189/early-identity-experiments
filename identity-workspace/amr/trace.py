from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1


class Tracer:
    """Buffered JSONL event tracer. One file per rank: <tag>.rank<r>.jsonl

    Event record:
        {"v", "ts", "rank", "event", "dur_ms", "bytes", "meta"}
    """

    def __init__(self, out_dir: str | Path, tag: str, rank: int = 0) -> None:
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.rank = rank
        self.path = self.out_dir / f"{tag}.rank{rank}.jsonl"
        self._fh = self.path.open("w", encoding="utf-8")

    def event(
        self,
        name: str,
        dur_ms: float | None = None,
        nbytes: int | None = None,
        **meta: Any,
    ) -> None:
        rec = {
            "v": SCHEMA_VERSION,
            "ts": time.time(),
            "rank": self.rank,
            "event": name,
            "dur_ms": dur_ms,
            "bytes": nbytes,
            "meta": meta,
        }
        self._fh.write(json.dumps(rec) + "\n")

    def flush(self) -> None:
        self._fh.flush()

    def close(self) -> None:
        if not self._fh.closed:
            self._fh.close()

    def __enter__(self) -> "Tracer":
        return self

    def __exit__(self, *_exc: Any) -> None:
        self.close()


class Timer:
    """Context manager timing a region and recording it to a Tracer.

    Uses torch.cuda.synchronize when cuda=True (correct for async GPU work),
    plain perf_counter otherwise.
    """

    def __init__(self, tracer: Tracer, name: str, cuda: bool = False, **meta: Any) -> None:
        self.tracer = tracer
        self.name = name
        self.cuda = cuda
        self.meta = meta
        self.elapsed_ms = 0.0

    def _sync(self) -> None:
        if self.cuda:
            import torch

            torch.cuda.synchronize()

    def __enter__(self) -> "Timer":
        self._sync()
        self._t0 = time.perf_counter()
        return self

    def __exit__(self, *_exc: Any) -> None:
        self._sync()
        self.elapsed_ms = (time.perf_counter() - self._t0) * 1e3
        self.tracer.event(self.name, dur_ms=self.elapsed_ms, **self.meta)
