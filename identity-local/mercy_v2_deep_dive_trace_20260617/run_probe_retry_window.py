#!/usr/bin/env python3
"""Offline probe-retry window — Move 3B.

The live pre-experiment phase honestly defers work: probes that timed out, hit
a flaky environment, or exceeded the per-phase budget land as `undefined`
findings in runtime_state/probe_runs/, and repair loops that traced to
ungrounded claims persist re-research recommendations in
runtime_state/probe_retry/re_research_queue/. This runner is the offline
window that consumes both queues — bounded, idempotent, and visible.

Naming honesty: this is kairos-INSPIRED scheduling. M4 kairos
(mercy_v2_m4_kairos.py) is a deterministic ROUTER over (sanity, silence), not
a scheduler — we adopt its admission invariant (deferred/unresolved work never
acts as authority) and none of its code. This module imports nothing from the
kairos/dream/spine organs.

Authority rules:
- NEVER retried: `preference_refused` (the user's call, forever) and
  `unparseable_question` (re-running cannot parse it).
- Re-research claims are probed ONLY when their suggested_question parses into
  a deterministic API-existence target; everything else is REPORTED as
  needs_research — listed, never fabricated into a probe.
- Recovered findings land in the typed report ONLY. No brief is mutated, no
  ledger exists (deferred by plan); when one is built, this runner is its feed.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from mercy_pre_experiment import (  # noqa: E402
    DEFAULT_PROBE_TIMEOUT_SEC,
    PROBE_OBSERVED,
    parse_api_existence_target,
    run_api_existence_probe,
)

DEFAULT_ROOT = _HERE / "runtime_state" / "probe_retry"
DEFAULT_PROBE_RUNS_ROOT = _HERE / "runtime_state" / "probe_runs"
DEFAULT_MAX_REPROBES = 10

RETRYABLE_REASONS = frozenset({"timeout", "os_error", "nonzero_exit", "probe_budget_exceeded"})
NEVER_RETRY_REASONS = frozenset({"unparseable_question", "preference_refused"})


def reason_class(reason: str) -> str:
    return str(reason or "").split(":", 1)[0].strip()


def is_retryable(reason: str) -> bool:
    return reason_class(reason) in RETRYABLE_REASONS


def _load_cursor(root: Path) -> Dict[str, Dict[str, int]]:
    path = Path(root) / "consumed.json"
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {"probe_runs": {}, "re_research": {}}
    return {
        "probe_runs": {str(k): int(v) for k, v in dict(data.get("probe_runs") or {}).items()},
        "re_research": {str(k): int(v) for k, v in dict(data.get("re_research") or {}).items()},
    }


def _collect_jsonl(root: Path, pattern: str, consumed: Optional[Dict[str, int]]) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Read rows beyond each file's consumed cursor. Returns (rows, line_counts)."""
    consumed = dict(consumed or {})
    rows: List[Dict[str, Any]] = []
    counts: Dict[str, int] = {}
    root = Path(root)
    if not root.exists():
        return rows, counts
    for path in sorted(root.glob(pattern)):
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        counts[str(path)] = len(lines)
        start = int(consumed.get(str(path), 0))
        for index, line in enumerate(lines):
            if index < start or not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                obj["_source_file"] = str(path)
                rows.append(obj)
    return rows, counts


def collect_deferral_queue(
    probe_runs_root: Path = DEFAULT_PROBE_RUNS_ROOT,
    *,
    consumed: Optional[Dict[str, int]] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Undefined findings from the live probe phase, beyond the cursor."""
    rows, counts = _collect_jsonl(probe_runs_root, "*/*_probe_runs.jsonl", consumed)
    return [row for row in rows if row.get("status") == "undefined"], counts


def collect_re_research_queue(
    queue_root: Path,
    *,
    consumed: Optional[Dict[str, int]] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Persisted knowledge_gap_re_research recommendations, beyond the cursor."""
    return _collect_jsonl(queue_root, "*.jsonl", consumed)


def run_retry_window(
    *,
    root: Path = DEFAULT_ROOT,
    probe_runs_root: Path = DEFAULT_PROBE_RUNS_ROOT,
    max_reprobes: int = DEFAULT_MAX_REPROBES,
    dry_run: bool = False,
    timeout_sec: float = DEFAULT_PROBE_TIMEOUT_SEC,
) -> Dict[str, Any]:
    """One offline window: retry retryable deferrals + probe parseable
    re-research claims, bounded by max_reprobes; write a typed report and
    advance the consumed cursor. dry_run collects and reports the plan but
    writes NOTHING (every file stays byte-identical)."""
    root = Path(root)
    cursor = _load_cursor(root)
    deferrals, deferral_counts = collect_deferral_queue(probe_runs_root, consumed=cursor["probe_runs"])
    requests, request_counts = collect_re_research_queue(root / "re_research_queue", consumed=cursor["re_research"])

    never_retried: List[Dict[str, Any]] = []
    unparseable_retryable: List[Dict[str, Any]] = []
    jobs: List[Dict[str, Any]] = []
    seen_targets: set = set()

    for row in deferrals:
        reason = str(row.get("reason", "") or "")
        if reason_class(reason) in NEVER_RETRY_REASONS:
            never_retried.append({"gap_id": row.get("gap_id"), "reason_class": reason_class(reason),
                                  "source_file": row.get("_source_file")})
            continue
        if not is_retryable(reason):
            never_retried.append({"gap_id": row.get("gap_id"), "reason_class": reason_class(reason) or "unknown",
                                  "source_file": row.get("_source_file")})
            continue
        target = parse_api_existence_target(str(row.get("probe_question", "") or ""))
        if target is None:
            unparseable_retryable.append({"gap_id": row.get("gap_id"), "reason_class": reason_class(reason)})
            continue
        if target in seen_targets:
            continue
        seen_targets.add(target)
        jobs.append({"kind": "deferral_retry", "module": target[0], "attribute": target[1],
                     "gap_id": str(row.get("gap_id", "") or ""),
                     "probe_question": str(row.get("probe_question", "") or ""),
                     "original_reason": reason})

    needs_research: List[Dict[str, Any]] = []
    for row in requests:
        question = str(row.get("suggested_question", "") or "")
        target = parse_api_existence_target(question)
        if target is None:
            needs_research.append({"check_id": row.get("check_id"), "suggested_question": question,
                                   "sourced_from": row.get("sourced_from"),
                                   "project_session_id": row.get("project_session_id")})
            continue
        if target in seen_targets:
            continue
        seen_targets.add(target)
        jobs.append({"kind": "re_research_probe", "module": target[0], "attribute": target[1],
                     "gap_id": str(row.get("check_id", "") or ""), "probe_question": question,
                     "original_reason": "knowledge_gap_re_research"})

    budgeted = jobs[:max(0, int(max_reprobes))]
    over_budget = jobs[len(budgeted):]

    retried: List[Dict[str, Any]] = []
    recovered = 0
    still_undefined = 0
    if not dry_run:
        for job in budgeted:
            finding = run_api_existence_probe(
                job["module"], job["attribute"],
                gap_id=job["gap_id"], probe_question=job["probe_question"],
                timeout_sec=timeout_sec,
            )
            if finding.status == PROBE_OBSERVED:
                recovered += 1
            else:
                still_undefined += 1
            retried.append({**job, "finding": finding.as_dict()})

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    report = {
        "stamp": stamp,
        "dry_run": bool(dry_run),
        # VERIFIED: every entry under `retried` carries a full run record from a
        # real probe run this window. WIRED-ONLY: nothing here mutates briefs,
        # contracts, or memory — recovered findings are reported, not applied.
        "verified": {"retried": retried, "recovered": recovered, "still_undefined": still_undefined},
        "planned_jobs": len(jobs),
        "executed_jobs": len(budgeted) if not dry_run else 0,
        "over_budget_remaining": over_budget,
        "never_retried": never_retried,
        "unparseable_retryable": unparseable_retryable,
        "needs_research": needs_research,
        "deferral_rows_seen": len(deferrals),
        "re_research_rows_seen": len(requests),
    }
    if not dry_run:
        runs_dir = root / "runs"
        runs_dir.mkdir(parents=True, exist_ok=True)
        (runs_dir / f"{stamp}_retry_window.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8")
        cursor["probe_runs"].update(deferral_counts)
        cursor["re_research"].update(request_counts)
        root.mkdir(parents=True, exist_ok=True)
        (root / "consumed.json").write_text(json.dumps(cursor, indent=2), encoding="utf-8")
    return report


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-reprobes", type=int, default=DEFAULT_MAX_REPROBES)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    report = run_retry_window(max_reprobes=args.max_reprobes, dry_run=args.dry_run)
    verified = report["verified"]
    print(json.dumps({
        "dry_run": report["dry_run"],
        "planned_jobs": report["planned_jobs"],
        "executed_jobs": report["executed_jobs"],
        "recovered": verified["recovered"],
        "still_undefined": verified["still_undefined"],
        "never_retried": len(report["never_retried"]),
        "needs_research": len(report["needs_research"]),
        "over_budget_remaining": len(report["over_budget_remaining"]),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
