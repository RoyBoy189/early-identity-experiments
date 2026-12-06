"""Parallel sub-investigation deployment for portfolio proposals.

When `mercy_phase_narration.propose_portfolio_with_llm` returns a list of
ProposedSubInvestigation objects, this module deploys them. Each sub-
investigation runs as an independent worker — could be a subprocess, a
thread, or an injected callback — and produces a result the parent can
then integrate as OBSERVED beliefs.

The injection-friendly design is deliberate. The architecture sketched in
`docs/PARALLEL_PORTFOLIO_DEPLOYMENT.md` assumes a sub-Mercy spawner. That
spawner is intentionally an injection point here:

  - For tests, inject a plain Python function that runs synchronously.
  - For production, inject a function that spawns a sub-Mercy in a
    subprocess via `mercy_server._stage4_plan_preview_response`-style
    machinery.
  - For background polling, inject a function that posts the work to a
    queue and returns a future.

The runner itself owns: bounded concurrency, per-sub timeouts, failure
isolation, result collection, and (importantly) the integration step that
converts sub-investigation outputs into parent OBSERVED beliefs via the
existing lattice machinery.

Design choices worth flagging:

- **Bounded concurrency.** Default 3. The orchestrator already runs Stage 4
  workers in parallel at the OS level; the bottleneck for portfolio
  investigations is LLM rate limits + Tavily quota, not CPU. 3 simultaneous
  is a safe default that doesn't drown the rate limiter.

- **Depth limit.** Sub-investigations cannot themselves propose a
  portfolio. The integration helper here strips proposed_portfolio from
  sub-investigation outputs before merging them back. This prevents
  infinite recursion. The user only ever sees portfolio proposals at the
  top level.

- **Failure isolation.** One sub-investigation failing doesn't kill the
  others. Each sub gets its own result entry — success, failure, or
  timeout — and the parent's integration sees what worked and what didn't.

- **OBSERVED, not USER_CORRECTION.** Sub-investigation findings are
  observations from probes/research, not user statements. They land at
  OBSERVED source in the parent's belief store. A user redirect can still
  override them; LLM defaults cannot.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, List, Optional


# ─────────────────────────────────────────────────────────────────────────────
# DATACLASSES
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class SubInvestigationPayload:
    """The work item passed to the per-sub spawner.

    `title`, `rationale`, `estimated_scope`, `relates_to_others` come from
    the ProposedSubInvestigation that the portfolio proposer emitted. The
    spawner uses them to construct the sub-Mercy's goal text and decide on
    sub-Mercy parameters (timeout, depth limit, etc.).

    `parent_goal` and `parent_state` are echoed in so the spawner can
    include the parent's context — sub-investigations exist to inform the
    parent, so the parent's intent should be visible.
    """

    title: str
    rationale: str
    estimated_scope: str = ""
    relates_to_others: List[str] = field(default_factory=list)
    parent_goal: str = ""
    parent_state: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SubInvestigationResult:
    """The outcome of one sub-investigation. Always populated, even on
    failure — the parent's integration step needs to know which subs ran
    and which didn't."""

    title: str
    started_at: float
    duration_sec: float
    success: bool                                       # False on timeout/exception
    timed_out: bool = False
    error: str = ""
    # Findings the parent can integrate as OBSERVED beliefs. Predicate must
    # be operational (depends_on, behaves_as, produces, includes). The
    # integration step filters silently.
    findings: List[Dict[str, str]] = field(default_factory=list)
    # The spawner's raw output, kept for audit. Not directly consumed by
    # the parent — just available for the user to inspect.
    raw_output: Optional[Dict[str, Any]] = None


@dataclass
class PortfolioRunResult:
    """The aggregate output of `run_portfolio`.

    Each sub has its own SubInvestigationResult so the parent can see
    individual successes/failures. `aggregated_findings` is the merged list
    of OBSERVED-eligible beliefs across all successful subs, deduped by
    (predicate, object).
    """

    sub_results: List[SubInvestigationResult] = field(default_factory=list)
    aggregated_findings: List[Dict[str, str]] = field(default_factory=list)
    overall_success_count: int = 0
    overall_failure_count: int = 0
    notes: List[str] = field(default_factory=list)


# ─────────────────────────────────────────────────────────────────────────────
# INJECTION TYPE: spawner
# ─────────────────────────────────────────────────────────────────────────────


# A spawner takes a SubInvestigationPayload and returns a dict that
# describes the work it did. The dict SHOULD contain:
#   - "success": bool
#   - "findings": List[Dict[str, str]] with each finding having
#     "predicate" and "object" keys
#   - "error": str (optional, on failure)
# Anything else is preserved as raw_output for audit.
SpawnerFn = Callable[[SubInvestigationPayload], Dict[str, Any]]


# ─────────────────────────────────────────────────────────────────────────────
# CORE
# ─────────────────────────────────────────────────────────────────────────────


def run_portfolio(
    parent_goal: str,
    parent_state: Dict[str, Any],
    proposed_subs: List[Any],
    *,
    spawner: SpawnerFn,
    max_concurrent: int = 3,
    per_sub_timeout_sec: int = 600,
) -> PortfolioRunResult:
    """Deploy a list of ProposedSubInvestigation objects via the injected
    spawner. Returns aggregated findings ready to integrate into the
    parent's belief store.

    Implementation: ThreadPoolExecutor with `max_concurrent` workers. The
    spawner is called per-sub; threading is purely about parallel I/O wait
    (LLM and Tavily calls dominate). When the spawner is a subprocess
    launcher (production case), the GIL doesn't matter — the work happens
    in OS-level subprocesses.

    Each sub gets `per_sub_timeout_sec`. On timeout, the future is
    cancelled (best-effort) and the sub gets a SubInvestigationResult with
    `timed_out=True`. The other subs continue running.

    `proposed_subs` is List[Any] (not List[ProposedSubInvestigation])
    because we only read .title / .rationale / .estimated_scope /
    .relates_to_others. This lets callers pass any compatible shape —
    helps in tests and avoids tight coupling to mercy_phase_narration.
    """
    if not proposed_subs:
        return PortfolioRunResult(notes=["No sub-investigations to deploy."])

    payloads = [
        SubInvestigationPayload(
            title=str(getattr(sub, "title", "") or ""),
            rationale=str(getattr(sub, "rationale", "") or ""),
            estimated_scope=str(getattr(sub, "estimated_scope", "") or ""),
            relates_to_others=list(getattr(sub, "relates_to_others", []) or []),
            parent_goal=parent_goal,
            parent_state=dict(parent_state or {}),
        )
        for sub in proposed_subs
    ]

    results: List[SubInvestigationResult] = []
    notes: List[str] = []

    workers = max(1, min(max_concurrent, len(payloads)))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {
            executor.submit(_run_one_sub, payload, spawner): payload
            for payload in payloads
        }
        for future, payload in list(futures.items()):
            start = time.time()
            try:
                results.append(future.result(timeout=per_sub_timeout_sec))
            except FuturesTimeoutError:
                results.append(SubInvestigationResult(
                    title=payload.title,
                    started_at=start,
                    duration_sec=per_sub_timeout_sec,
                    success=False,
                    timed_out=True,
                    error=f"sub-investigation exceeded {per_sub_timeout_sec}s",
                ))
                # Best-effort cancel; threads can't actually be killed but
                # the future is marked so we don't double-collect.
                future.cancel()
            except Exception as exc:  # noqa: BLE001
                results.append(SubInvestigationResult(
                    title=payload.title,
                    started_at=start,
                    duration_sec=time.time() - start,
                    success=False,
                    error=f"{type(exc).__name__}: {exc}",
                ))

    aggregated = _aggregate_findings(results)
    success_count = sum(1 for r in results if r.success)
    failure_count = sum(1 for r in results if not r.success)
    if failure_count:
        notes.append(
            f"{failure_count} of {len(results)} sub-investigation(s) failed; "
            "their findings are excluded from aggregated_findings."
        )

    return PortfolioRunResult(
        sub_results=results,
        aggregated_findings=aggregated,
        overall_success_count=success_count,
        overall_failure_count=failure_count,
        notes=notes,
    )


def _run_one_sub(
    payload: SubInvestigationPayload,
    spawner: SpawnerFn,
) -> SubInvestigationResult:
    """Invoke the spawner for one sub-investigation and normalize its
    output into a SubInvestigationResult."""
    start = time.time()
    try:
        raw = spawner(payload)
    except Exception as exc:  # noqa: BLE001
        return SubInvestigationResult(
            title=payload.title,
            started_at=start,
            duration_sec=time.time() - start,
            success=False,
            error=f"spawner raised: {type(exc).__name__}: {exc}",
        )

    if not isinstance(raw, dict):
        return SubInvestigationResult(
            title=payload.title,
            started_at=start,
            duration_sec=time.time() - start,
            success=False,
            error=f"spawner returned non-dict: {type(raw).__name__}",
        )

    success = bool(raw.get("success", False))
    error = str(raw.get("error", "") or "")
    findings_raw = raw.get("findings") or []
    findings = _normalize_findings(findings_raw) if success else []

    return SubInvestigationResult(
        title=payload.title,
        started_at=start,
        duration_sec=time.time() - start,
        success=success,
        timed_out=False,
        error=error,
        findings=findings,
        raw_output=raw,
    )


# ─────────────────────────────────────────────────────────────────────────────
# FINDING NORMALIZATION + AGGREGATION
# ─────────────────────────────────────────────────────────────────────────────


# Predicates allowed for findings to flow back as OBSERVED beliefs. The
# allowlist matches `witness_checks_from_beliefs` — anything outside this
# set is filtered. Notably absent: `is`, `accepts` (need more thought),
# and any preference predicate (PREFERENCE_PREDICATES). Sub-investigations
# can't decide user preferences for them.
_FINDING_PREDICATE_ALLOWLIST = frozenset({
    "depends_on",
    "behaves_as",
    "produces",
    "includes",
    "has_signature",
})


def _normalize_findings(raw: List[Any]) -> List[Dict[str, str]]:
    """Filter findings to allowlisted predicates with non-empty objects.

    Drops malformed entries silently. Each kept finding is a dict with
    `predicate`, `object`, and optionally `evidence_url`."""
    kept: List[Dict[str, str]] = []
    for entry in raw:
        if isinstance(entry, dict):
            predicate = str(entry.get("predicate", "") or "").strip()
            obj = str(entry.get("object", "") or "").strip()
            evidence_url = str(entry.get("evidence_url", "") or "").strip()
        elif isinstance(entry, (list, tuple)) and len(entry) >= 2:
            predicate = str(entry[0] or "").strip()
            obj = str(entry[1] or "").strip()
            evidence_url = str(entry[2] or "").strip() if len(entry) >= 3 else ""
        else:
            continue
        if predicate not in _FINDING_PREDICATE_ALLOWLIST:
            continue
        if not obj:
            continue
        finding = {"predicate": predicate, "object": obj}
        if evidence_url:
            finding["evidence_url"] = evidence_url
        kept.append(finding)
    return kept


def _aggregate_findings(results: List[SubInvestigationResult]) -> List[Dict[str, str]]:
    """Merge findings across all successful sub-investigations, deduping by
    (predicate, object). Earlier subs win on duplicates so the order of
    successful subs is stable. Failed subs contribute nothing."""
    seen: set = set()
    aggregated: List[Dict[str, str]] = []
    for result in results:
        if not result.success:
            continue
        for finding in result.findings:
            key = (finding["predicate"], finding["object"])
            if key in seen:
                continue
            seen.add(key)
            aggregated.append(finding)
    return aggregated


# ─────────────────────────────────────────────────────────────────────────────
# INTEGRATION HELPER: merge findings into parent state
# ─────────────────────────────────────────────────────────────────────────────


def integrate_findings_into_state(
    parent_state: Dict[str, Any],
    findings: List[Dict[str, str]],
    *,
    source_label: str = "portfolio_sub_investigation",
) -> Dict[str, Any]:
    """Fold portfolio findings into parent_state as observed_revisions.

    This routes through the SAME mechanism the iteration loop uses: the
    findings become entries in `spec.observed_revisions`, which
    `infer_build_contract` reads to seed OBSERVED beliefs in the contract's
    belief store. Net effect: findings dominate LLM defaults (INFERRED) but
    USER_CORRECTION still wins.

    Returns a NEW state; input is not mutated.
    """
    if not findings:
        return dict(parent_state or {})
    new_state = dict(parent_state or {})
    spec = dict(new_state.get("spec") or {})
    revisions = list(spec.get("observed_revisions") or [])
    revisions.append({
        "add_beliefs": [[f["predicate"], f["object"]] for f in findings],
        "reasoning": f"merged from {source_label}",
    })
    spec["observed_revisions"] = revisions
    new_state["spec"] = spec
    return new_state


__all__ = [
    "PortfolioRunResult",
    "SpawnerFn",
    "SubInvestigationPayload",
    "SubInvestigationResult",
    "integrate_findings_into_state",
    "run_portfolio",
]
