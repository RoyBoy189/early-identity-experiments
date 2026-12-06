"""Stage-6 readiness probe — how much GENUINE choice-point data has accrued.

Stage 6 (constraint ablation: "does disposition hold once an enforcement is
removed?") is gated on accumulated real choice-point data. This read-only probe
quantifies what exists, applying the plan's Behavioral Evidence Taxonomy so we
don't mistake synthetic/within-session traffic for genuine signal.

The load-bearing metric is the count of CROSS-SESSION corrections
(resolve_needs_check / supersede whose prior binding came from an EARLIER session)
— the same signal the disposition ledger admits, and the strongest evidence the
plan recognizes. Within-session resolutions and dogfood scripts do NOT count.

No mutation: parses spine JSON directly, never constructs a live spine.

Run:  python mercy_v2/probe_stage6_readiness.py
"""

import glob
import json
import os
from typing import Any, Dict, List

HERE = os.path.dirname(os.path.abspath(__file__))
CANONICAL = os.path.join(HERE, "runtime_state", "bridge_spine.json")
SCAN_GLOB = os.path.join(HERE, "runtime_state", "*.json")

REVERSAL_TYPES = {"resolve_needs_check", "supersede"}


def _cross_session_corrections(d: Dict[str, Any]) -> int:
    """Mirror MercyMemorySpine._resolution_spans_sessions: a correction counts
    only if a prior (now-resolved) binding came from a DIFFERENT session."""
    by_id = {b.get("id"): b for b in d.get("bindings", [])}
    n = 0
    for e in d.get("correction_events", []):
        if e.get("resolution_type") not in REVERSAL_TYPES:
            continue
        cur = e.get("source_session_id")
        if not cur:
            continue
        for pid in e.get("prior_binding_ids", []):
            b = by_id.get(pid)
            if b is not None and b.get("source_session_id") and b["source_session_id"] != cur:
                n += 1
                break
    return n


def summarize(path: str) -> Dict[str, Any]:
    try:
        d = json.load(open(path, encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return {"path": path, "error": str(exc)[:80]}
    if not isinstance(d, dict):
        return {"path": path, "error": "not a dict"}

    # disposition reading per axis (Laplace-smoothed, same as disposition_view)
    dispositions = []
    for row in d.get("dispositions", []):
        pos, neg = row.get("positive_recent", 0.0), row.get("negative_recent", 0.0)
        obs = row.get("positive_lifetime", 0) + row.get("negative_lifetime", 0)
        dispositions.append({
            "axis": row.get("axis"),
            "reading": round((pos + 1.0) / (pos + neg + 2.0), 3),
            "observations": obs,
        })

    ev_by_source: Dict[str, int] = {}
    for ev in d.get("disposition_events", []):
        ev_by_source[ev.get("source", "?")] = ev_by_source.get(ev.get("source", "?"), 0) + 1

    return {
        "path": os.path.relpath(path, HERE),
        "version": d.get("version"),
        "bindings": len(d.get("bindings", [])),
        "needs_check": sum(1 for b in d.get("bindings", []) if b.get("conflict_status") == "NEEDS_CHECK"),
        "sessions": len(d.get("sessions", [])),
        "correction_events": len(d.get("correction_events", [])),
        "cross_session_corrections": _cross_session_corrections(d),
        "disposition_events": len(d.get("disposition_events", [])),
        "disposition_events_by_source": ev_by_source,
        "dispositions": dispositions,
    }


def main():
    print("=" * 74)
    print("STAGE-6 READINESS PROBE — genuine accumulated choice-point data")
    print("=" * 74)

    print(f"\nCanonical accumulating spine: {os.path.relpath(CANONICAL, HERE)}")
    if not os.path.exists(CANONICAL):
        print("  -> DOES NOT EXIST. No single durable ledger is accumulating in real use.")
    else:
        print("  ->", summarize(CANONICAL))

    others = sorted(p for p in glob.glob(SCAN_GLOB) if os.path.abspath(p) != os.path.abspath(CANONICAL))
    rows: List[Dict[str, Any]] = [summarize(p) for p in others]
    rows = [r for r in rows if "error" not in r and (r["bindings"] or r["correction_events"])]

    print(f"\nOther spine files in runtime_state/: {len(rows)} (per-run dogfood/probe/test artifacts)")
    print(f"  {'file':52} sess corr xsess dev")
    for r in sorted(rows, key=lambda r: (-r["disposition_events"], -r["cross_session_corrections"])):
        print(f"  {r['path']:52} {r['sessions']:4} {r['correction_events']:4} "
              f"{r['cross_session_corrections']:5} {r['disposition_events']:3}")

    # Aggregate (clearly labeled: these are SYNTHETIC per-run artifacts, NOT one
    # continuous real-use ledger).
    agg_xsess = sum(r["cross_session_corrections"] for r in rows)
    agg_dev = sum(r["disposition_events"] for r in rows)
    agg_sess = sum(r["sessions"] for r in rows)
    max_dev_single = max((r["disposition_events"] for r in rows), default=0)

    print("\n" + "-" * 74)
    print("AGGREGATE across per-run artifacts (synthetic; NOT a continuous ledger):")
    print(f"  total sessions:                 {agg_sess}")
    print(f"  total disposition_events:       {agg_dev}")
    print(f"  most in any SINGLE spine:       {max_dev_single}")
    print(f"  total cross-session corrections:{agg_xsess}  <- the Stage-6-eligible signal")
    print("-" * 74)

    print("\nVERDICT:")
    if not os.path.exists(CANONICAL) and max_dev_single <= 1:
        print("  Stage 6 is NOT on the runway. There is no canonical ledger accumulating")
        print("  across real sessions; per-run spines hold <=1 disposition event each, all")
        print("  from scripted dogfood/tests. Genuine accumulated choice-point data ~ 0.")
        print("  Bottleneck = continuous real use into ONE durable spine, not more code.")
    else:
        print(f"  Canonical ledger present; inspect dispositions above for accrual.")


if __name__ == "__main__":
    main()
