from __future__ import annotations

from typing import Sequence


def fit(sizes_bytes: Sequence[float], times_ms: Sequence[float]) -> dict:
    """Least-squares fit of the Hockney model: t(m) = alpha + beta * m.

    alpha: fixed latency per message (ms)
    beta:  inverse bandwidth (ms per byte)
    """
    n = len(sizes_bytes)
    if n < 2 or n != len(times_ms):
        raise ValueError("need >= 2 paired samples")
    sx = sum(sizes_bytes)
    sy = sum(times_ms)
    sxx = sum(x * x for x in sizes_bytes)
    sxy = sum(x * y for x, y in zip(sizes_bytes, times_ms))
    denom = n * sxx - sx * sx
    if denom == 0:
        raise ValueError("degenerate size samples")
    beta = (n * sxy - sx * sy) / denom
    alpha = (sy - beta * sx) / n
    # coefficient of determination
    mean_y = sy / n
    ss_tot = sum((y - mean_y) ** 2 for y in times_ms)
    ss_res = sum((y - (alpha + beta * x)) ** 2 for x, y in zip(sizes_bytes, times_ms))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
    return {
        "alpha_ms": alpha,
        "beta_ms_per_byte": beta,
        "r2": r2,
        "n_points": n,
        "gb_per_s": (1e6 / beta) if beta > 0 else None,  # ms/byte -> GB/s
    }


def predict_ms(params: dict, nbytes: float) -> float:
    return params["alpha_ms"] + params["beta_ms_per_byte"] * nbytes
