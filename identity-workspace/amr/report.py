"""Structural-equivalence guard for layout-study results.

Ranking arms by mean_iter_ms is only meaningful between arms that differ in
their *communication structure* — the number of (gather_events, switches)
they perform. Arms inside the same structure class execute the same
collective pattern (e.g. all-zero-gather/settle-on-col in the static regime),
so their timing differences are measurement noise, not adaptation signal.

    group_rows(rows)            -> per-cell structural partition
    guarded_table(rows)        -> rankable classes only, ties annotated
"""
from __future__ import annotations

import statistics as _stats
from collections import defaultdict
from typing import Any, Iterator


def structural_key(row: dict[str, Any]) -> tuple[int, int]:
    """(gather_events, switches): the communication fingerprint of an arm."""
    return (int(row.get("gather_events", 0)), int(row.get("switches", 0)))


def _cell_id(row: dict[str, Any]) -> tuple:
    return (row.get("regime"), row.get("n"), row.get("switch_period"))


def group_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Partition layout rows into (cell -> structure -> arms) and score each.

    cell = (regime, n) (+ switch_period where set); class = (gathers, switches).
    Returns one report dict per cell with a "classes" list; each class carries
    the pooled per-iteration time over its arms/seeds and a rank flag.
    """
    cells: dict[tuple, dict] = defaultdict(dict)
    for row in rows or []:
        cid = _cell_id(row)
        key = structural_key(row)
        cells[cid].setdefault(key, {"arms": defaultdict(list)})
        arm = cells[cid][key]["arms"]
        arm.setdefault(row.get("policy"), []).append(row.get("mean_iter_ms"))

    out: list[dict[str, Any]] = []
    for cid in sorted(cells):
        regime, n, K = cid
        classes: list[dict[str, Any]] = []
        for key in sorted(cells[cid]):
            arms = cells[cid][key]["arms"]
            times = [t for ts in arms.values() for t in ts]
            classes.append(
                {
                    "gather_events": key[0],
                    "switches": key[1],
                    "n_arms": len(arms),
                    "policies": sorted(arms),
                    "n_samples": len(times),
                    "mean_iter_ms": _stats.mean(times) if times else None,
                    "spread_ms": (max(times) - min(times)) if times else 0.0,
                }
            )
        out.append(
            {
                "regime": cid[0],
                "n": n,
                "switch_period": K,
                "classes": classes,
                "cross_class_rankable": len(classes) > 1,
            }
        )
    return out


def guard_table(rows: list[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    """Yield one row per *rankable* comparison (cross-class only).

    Within-class ranking is suppressed: those arms carry "rank": None and
    "note": "structurally identical; not rankable". Cross-class arms get
    ordinal rank among rankable structures.
    """
    for cell in group_rows(rows):
        ordered = sorted(cell["classes"], key=lambda c: (c["mean_iter_ms"] or 0.0))
        rankable = [c for c in ordered if c["n_arms"] == 1]
        ranks = {id(c): i + 1 for i, c in enumerate(rankable)} if len(rankable) >= 2 else {}
        for c in ordered:
            rank = ranks.get(id(c))
            note = ""
            if c["n_arms"] > 1:
                note = f"{c['n_arms']} structurally identical arms — not rankable"
            elif not ranks:
                note = "no cross-structure competitor in this cell"
            yield {
                "cell": f'{cell["regime"]} n={cell["n"]} K={cell["switch_period"]}',
                "policies": ",".join(c["policies"]),
                "gather_events": c["gather_events"],
                "switches": c["switches"],
                "n_arms": c["n_arms"],
                "mean_iter_ms": round(c["mean_iter_ms"] or 0.0, 3),
                "spread_ms": round(c["spread_ms"] or 0.0, 3),
                "rank": rank,
                "note": note,
            }


def _arm_label(c: dict[str, Any]) -> str:
    if c["n_arms"] == 1:
        return ",".join(c["policies"])
    return f"{c['n_arms']} arms ({','.join(c['policies'])})"


def cross_class_claim(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Summarize ONLY the cross-structure comparisons (the honest claims)."""
    claims: list[dict[str, Any]] = []
    for cell in group_rows(rows):
        if len(cell["classes"]) < 2:
            continue
        by_mean = sorted(cell["classes"], key=lambda c: c["mean_iter_ms"] or 1e9)
        winner = by_mean[0]
        for c in by_mean[1:]:
            claims.append(
                {
                    "cell": f'{cell["regime"]} n={cell["n"]} K={cell["switch_period"]}',
                    "better": {
                        "name": _arm_label(winner),
                        "gathers": winner["gather_events"],
                        "switches": winner["switches"],
                        "mean_iter_ms": round(winner["mean_iter_ms"] or 0.0, 3),
                    },
                    "vs": {
                        "name": _arm_label(c),
                        "gathers": c["gather_events"],
                        "switches": c["switches"],
                        "mean_iter_ms": round(c["mean_iter_ms"] or 0.0, 3),
                    },
                }
            )
    return claims