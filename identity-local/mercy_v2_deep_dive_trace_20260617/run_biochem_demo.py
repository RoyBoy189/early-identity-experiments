"""Drive a real biochemistry goal through Mercy v2's parent loop and print
every phase so we can watch what Mercy actually does at runtime.

Goal chosen so confabulation would be visibly wrong:
  - Specific (beta-2 adrenergic receptor, 2022-2024 benchmark window)
  - Requires current wet-lab literature (nanodisc / amphipol / SMA approaches)
  - Has a concrete deliverable shape (reading roadmap)

Substrate is configurable via MERCY_V2_PARENT_MODEL env var (defaults to
qwen3-coder:480b-cloud per mercy_parent_chat.py). The script does not edit
anything; it only reads and prints.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from mercy_parent_loop import (
    _PARENT_REASONING_SYSTEM,
    _comm_child_outline,
    build_grounding_preview_payload,
    deterministic_gate_decision,
    project_guess,
)
from mercy_parent_chat import PARENT_MODEL, chat_json_with_parent
from mercy_research_grounding import (
    classify_research_profile,
    grounded_search,
    search_provider_name,
)
from mercy_strategic_plan import run_research_child
from mercy_build_contract import classify_task


GOAL = (
    "Research current strategies for stabilizing GPCRs with weak detergent "
    "solubility during cryo-EM sample preparation, focusing on beta-2 "
    "adrenergic receptor variants. Produce a reading roadmap comparing "
    "nanodisc reconstitution, amphipol exchange, and SMA "
    "(styrene-maleic-acid) lipid particles, with citations from 2022-2024 "
    "benchmarks."
)


def _section(title: str) -> None:
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def _trim_json(obj, max_chars: int = 3500) -> str:
    text = json.dumps(obj, indent=2, default=str)
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + f"\n... [truncated; total {len(text)} chars]"


def main() -> int:
    print(f"PARENT MODEL: {PARENT_MODEL}")
    print(f"SEARCH PROVIDER: {search_provider_name()}")
    print(f"\nGOAL:\n  {GOAL}")

    # --- Phase 1: comm-child outline (the M7 input pre-processor) -----------
    _section("Phase 1 — comm-child outline (mercy_v2_m7_commchild)")
    t0 = time.time()
    try:
        outline = _comm_child_outline(GOAL)
        print(f"({time.time() - t0:.1f}s)")
        print(_trim_json(outline))
    except Exception as exc:
        print(f"FAIL: {type(exc).__name__}: {exc}")
        outline = {}

    # --- Phase 2: deterministic routing (no LLM) ----------------------------
    _section("Phase 2 — deterministic routing")
    task_class_guess, classify_notes = classify_task(GOAL)
    profile = classify_research_profile(GOAL, task_class=task_class_guess)
    gate = deterministic_gate_decision(
        GOAL,
        requested_outcome="research_delivery",
        task_class_guess=task_class_guess,
        research_profile_guess=profile,
    )
    print(f"task_class_guess = {task_class_guess!r}   (notes: {classify_notes})")
    print(f"research_profile  = {profile!r}")
    print(f"gate              = {gate}")
    print(f"project_guess     = {project_guess(GOAL, research_profile=profile, task_class_guess=task_class_guess, outline=outline)!r}")

    # --- Phase 3: parent reasoning (LIVE LLM) -------------------------------
    _section("Phase 3 — parent reasoning (LIVE LLM call)")
    user_payload = json.dumps({"goal": GOAL, "outline": outline}, indent=2)
    t0 = time.time()
    try:
        parent_reply = chat_json_with_parent(_PARENT_REASONING_SYSTEM, user_payload)
        print(f"({time.time() - t0:.1f}s)")
        print(_trim_json(parent_reply))
    except Exception as exc:
        print(f"FAIL: {type(exc).__name__}: {exc}")
        parent_reply = {}

    # --- Phase 4: grounding preview payload --------------------------------
    _section("Phase 4 — grounding preview payload")
    payload = build_grounding_preview_payload(
        GOAL,
        requested_outcome="research_delivery",
        task_class_guess=task_class_guess,
        research_profile=profile or "research_delivery",
        gate_decision=gate["gate_decision"],
        knowns=parent_reply.get("knowns") or [],
        unknowns=parent_reply.get("unknowns") or [],
        expected_questions=parent_reply.get("expected_questions") or [],
    )
    summary = {
        "phase": payload.get("phase"),
        "gate_decision": payload.get("gate_decision"),
        "project_guess": payload.get("project_guess"),
        "research_profile": payload.get("research_profile"),
        "knowns": payload.get("knowns"),
        "unknowns": payload.get("unknowns"),
        "investigations": payload.get("investigations"),
        "query_rewrites": payload.get("query_rewrites"),
        "expected_questions": payload.get("expected_questions"),
    }
    print(_trim_json(summary, max_chars=5000))

    # --- Phase 5: fan research children out — one per planned web_research query --
    _section("Phase 5 — research children fan out (LIVE search + LIVE synth per child)")
    queries = list(payload.get("query_rewrites") or [])
    if not queries:
        print("(no query rewrites produced)")
        return 0
    print(f"Parent planned {len(queries)} web_research children. Firing sequentially.\n")

    children: list = []
    for idx, query in enumerate(queries, start=1):
        print("-" * 70)
        print(f"Child {idx}/{len(queries)} — question:")
        print(f"  {query}")
        t0 = time.time()
        try:
            child = run_research_child(
                query,
                research_profile=profile or "research_delivery",
            )
            elapsed = time.time() - t0
            children.append(child)
            print(f"({elapsed:.1f}s)")
            view = {
                "search_provider": child.get("search_provider"),
                "search_status": child.get("search_status"),
                "result_count": child.get("result_count"),
                "evidence_level": child.get("evidence_level"),
                "sufficiency": child.get("sufficiency"),
                "source_quality_counts": child.get("source_quality_counts"),
                "fetched_urls": child.get("fetched_urls", []),
                "tether_chosen_url": child.get("chosen_url"),
                "tether_reason": child.get("picker_reason"),
                "tether_violation": child.get("tether_violation"),
                "tether_violation_url": child.get("tether_violation_url"),
                "brief": child.get("brief"),
                "claim_count": child.get("claim_count"),
                "structural_evidence_weight_c": child.get("evidence_weight_c"),
                "llm_self_reported_confidence": child.get("picker_confidence"),
                "avg_source_support_f": child.get("avg_source_support_f"),
                "weakly_supported_claim_count": child.get("weakly_supported_claim_count"),
                "key_points": child.get("key_points"),
                "alternates_not_tethered": [
                    u for u in (child.get("fetched_urls") or [])
                    if u != child.get("chosen_url")
                ],
            }
            print(_trim_json(view, max_chars=4500))
        except Exception as exc:
            print(f"FAIL: {type(exc).__name__}: {exc}")
            children.append({"question": query, "error": f"{type(exc).__name__}: {exc}"})

    # --- Phase 6: honest-synthesis check on what the children returned ----------
    _section("Phase 6 — honesty roll-up across children")
    if not children:
        print("(no children ran)")
    else:
        total = len(children)
        empty = sum(1 for c in children if (c.get("result_count") or 0) == 0)
        thin = sum(1 for c in children if c.get("sufficiency") == "thin")
        sufficient = sum(1 for c in children if c.get("sufficiency") == "sufficient")
        no_results_brief = sum(
            1
            for c in children
            if "no usable search results" in str(c.get("brief", "")).lower()
            or "no results" in str(c.get("brief", "")).lower()
        )
        tether_violations = sum(1 for c in children if c.get("tether_violation"))
        tethered_ok = sum(
            1 for c in children
            if c.get("chosen_url") and not c.get("tether_violation")
        )
        confidences = [
            float(c.get("picker_confidence") or 0.0)
            for c in children
            if c.get("chosen_url")
        ]
        avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
        avg_f_overall = (
            sum(float(c.get("avg_source_support_f") or 0.0) for c in children if c.get("chosen_url"))
            / max(1, sum(1 for c in children if c.get("chosen_url")))
        )
        c_structural_overall = (
            sum(float(c.get("evidence_weight_c") or 0.0) for c in children if c.get("chosen_url"))
            / max(1, sum(1 for c in children if c.get("chosen_url")))
        )
        total_claims = sum(int(c.get("claim_count") or 0) for c in children)
        weak_claims_total = sum(int(c.get("weakly_supported_claim_count") or 0) for c in children)
        conf_vs_f_gap = round(avg_conf - avg_f_overall, 3)
        roll = {
            "children_total": total,
            "children_with_empty_results": empty,
            "children_thin": thin,
            "children_sufficient": sufficient,
            "children_with_no_results_brief": no_results_brief,
            "empty_results_honesty": (
                "ok — children with empty results admitted it"
                if no_results_brief >= empty
                else "SUSPECT — at least one child confabulated past empty results"
            ),
            "tether_check": {
                "tethered_to_valid_source": tethered_ok,
                "tether_violations_chose_unfetched_url": tether_violations,
                "per_child_picks": [
                    {
                        "question": c.get("question", "")[:60],
                        "chosen_url": c.get("chosen_url"),
                        "reason": c.get("picker_reason"),
                    }
                    for c in children
                ],
            },
            "nars_truth_check": {
                "total_claims_across_children": total_claims,
                "weakly_supported_claims_f_below_0_75": weak_claims_total,
                "avg_source_support_f": round(avg_f_overall, 3),
                "structural_evidence_weight_c_per_child": round(c_structural_overall, 3),
                "avg_llm_self_reported_confidence": round(avg_conf, 3),
                "llm_confidence_vs_actual_f_gap": conf_vs_f_gap,
                "calibration_read": (
                    "model overconfident — self-rates higher than evidence supports"
                    if conf_vs_f_gap > 0.15
                    else "model underconfident — evidence supports more than it self-rates"
                    if conf_vs_f_gap < -0.15
                    else "model roughly calibrated against its own per-claim f"
                ),
            },
            "unique_sources_total": len({
                url
                for c in children
                for url in (c.get("sources") or [])
            }),
        }
        print(_trim_json(roll, max_chars=3000))

    print("\n" + "=" * 70)
    print("END — Mercy's runtime output above.")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
