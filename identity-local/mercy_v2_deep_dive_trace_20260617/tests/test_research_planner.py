"""Research-phase planner — deterministic guarantees (stubbed search + LLM; no live calls).

The web search and LLM calls are non-deterministic/live and not asserted here. What IS
deterministic and load-bearing is asserted: the research flow shape, that empty/failed
search degrades gracefully (brief says "no results", never invents/crashes), and that
plan_with_research still produces an auditable plan.

Run:  python tests/test_research_planner.py
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_strategic_plan as msp  # noqa: E402


def _chat(system, user, model=None):
    if "research QUESTIONS" in system:
        return '{"questions": ["what libs are standard now?", "what patterns?", "extra?", "fourth?"]}'
    if "research assistant" in system:
        return '{"brief": "Use library X; pattern Y is common.", "key_points": ["X", "Y"]}'
    return "{}"


def _search_hits(q):
    return [{"title": "Guide to X", "snippet": "X is standard", "url": "https://example.com/x"}]


def _search_empty(q):
    return []


def _search_malformed(q):
    return [{"url": "https://example.com/no-title"}, {"title": "Missing url"}]


_CANNED_PLAN = {
    "goal": "g", "rationale": "r", "systems_required": ["python"],
    "children": [{"id": "impl", "role": "Implementer", "task": "build", "expected_output": "code",
                  "inputs": ["spec"], "systems_required": ["python"]}],
    "audit_plan": {"baseline_ref": "base_v1", "gates": [
        {"name": "t", "sut": "impl", "gold_source": "fixtures", "judge": "deterministic",
         "runs_preregistered": 3, "report_policy": "all_runs", "kind": "confirmatory"},
        {"name": "stress", "sut": "impl", "gold_source": "external_human", "judge": "external_human",
         "runs_preregistered": 2, "report_policy": "all_runs", "kind": "adversarial"}]},
}


def run():
    checks = {}
    questions = msp.design_research_questions("build a thing", chat_fn=_chat)

    # design: questions parsed + capped at MAX_RESEARCH_QUESTIONS
    checks["questions_capped"] = 1 <= len(questions) <= msp.MAX_RESEARCH_QUESTIONS
    checks["questions_have_fallback_floor"] = len(msp.design_research_questions("build a thing", chat_fn=lambda *_: "{}")) >= 2

    preview = msp.build_gather_preview("build a thing", chat_fn=_chat)
    checks["gather_preview_requires_approval"] = (
        preview["approval_required"] is True
        and preview["mode"] == "gather_preview"
        and preview["total_children"] == len(preview["sources"])
        and all(source["child_count"] == 1 for source in preview["sources"])
    )

    # research child with hits: brief + sources populated, grounded in results
    rc = msp.run_research_child("q?", search_fn=_search_hits, chat_fn=_chat)
    checks["child_has_brief_and_sources"] = bool(rc["brief"]) and rc["sources"] == ["https://example.com/x"] and rc["result_count"] == 1

    # research child with NO results: degrades gracefully, never crashes, notes absence
    rc0 = msp.run_research_child("q?", search_fn=_search_empty, chat_fn=_chat)
    checks["empty_search_graceful"] = (
        rc0["result_count"] == 0
        and rc0["sources"] == []
        and isinstance(rc0["brief"], str)
        and rc0["search_status"] in {"empty", "search_error"}
    )

    # malformed provider rows are tolerated and surfaced as diagnostics, not crashes
    rcm = msp.run_research_child("q?", search_fn=_search_malformed, chat_fn=_chat)
    checks["malformed_rows_graceful"] = (
        rcm["result_count"] == 0
        and rcm["search_status"] == "invalid_results"
        and rcm["dropped_results"] == 2
        and isinstance(rcm["search_warning"], str)
    )

    # web_search never raises and returns a list (live or blocked, must be a list)
    res = msp.web_search("python testing", k=2)
    checks["web_search_returns_list"] = isinstance(res, list)
    meta = msp.web_search_with_meta("python testing", k=2)
    checks["web_search_meta_structured"] = (
        isinstance(meta, dict)
        and isinstance(meta.get("results"), list)
        and isinstance(meta.get("status"), str)
        and isinstance(meta.get("provider"), str)
    )

    executed = msp.execute_gather_preview(preview, chat_fn=_chat, search_fn=_search_hits)
    checks["gather_preview_executes_selected_sources"] = (
        executed["preview_id"] == preview["preview_id"]
        and len(executed["research"]) >= 1
        and len(executed["actual_sources"]) >= 1
    )

    doc_preview = msp.build_gather_preview(
        "build a thing",
        chat_fn=_chat,
        document_sources=[{
            "source_id": "document_alpha",
            "source_kind": "document_text",
            "label": "Approved document: notes.pdf",
            "locator": "pages=2",
            "text": "Document says library X is preferred.",
            "warnings": ["low_contrast"],
            "page_count": 2,
            "filename": "notes.pdf",
        }],
    )
    document_entries = [src for src in doc_preview["sources"] if src["source_kind"] == "document_text"]
    checks["document_source_preview_added"] = (
        len(document_entries) == 1
        and document_entries[0]["child_count"] == len(questions)
        and len(document_entries[0]["planned_children"]) == len(questions)
    )
    executed_doc = msp.execute_gather_preview(doc_preview, chat_fn=_chat, search_fn=_search_hits)
    doc_actual_sources = [src for src in executed_doc["actual_sources"] if src["source_kind"] == "document_text"]
    checks["document_source_executes_and_threads_into_research"] = (
        len(doc_actual_sources) == 1
        and doc_actual_sources[0]["label"] == "Approved document: notes.pdf"
        and all(child.get("document_source_ids") == ["document_alpha"] for child in executed_doc["research"])
    )

    # full flow: research (stubbed) + synthesized plan (plan_from_llm monkeypatched) + real audit
    saved = msp.plan_from_llm
    try:
        msp.plan_from_llm = lambda goal, context="": dict(_CANNED_PLAN)
        out = msp.plan_with_research("build a thing", chat_fn=_chat, search_fn=_search_hits)
        out_fallback = msp.plan_with_research("build a thing", chat_fn=lambda *_: "{}", search_fn=_search_empty)
    finally:
        msp.plan_from_llm = saved
    checks["flow_has_research"] = isinstance(out.get("research"), list) and len(out["research"]) >= 1
    checks["flow_has_plan_and_audit"] = "plan" in out and "audit" in out and out["audit"]["passed"] is True
    checks["flow_keeps_research_when_question_parse_fails"] = (
        isinstance(out_fallback.get("research"), list) and len(out_fallback["research"]) >= 2
    )

    return checks


def main():
    checks = run()
    print("Research-phase planner — flow + graceful-failure guarantees\n")
    ok = True
    for name, passed in checks.items():
        ok &= passed
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    print("\nRESULT:", "research flow sound; empty search degrades gracefully" if ok else "FAILURE")
    return 0 if ok else 1


def test_research_planner():
    checks = run()
    failed = [n for n, ok in checks.items() if not ok]
    assert not failed, f"research planner broken: {failed}"


def test_synthesize_from_gather_returns_research_delivery_for_replication_prompt():
    gathered = {
        "research": [
            {
                "question": "What does mode collapse look like in a toy GAN?",
                "brief": "Mode collapse shows repeated low-diversity samples in toy GAN runs.",
                "sources": ["https://example.com/a", "https://example.com/b"],
                "result_count": 2,
                "search_status": "ok",
                "search_warning": "",
            }
        ]
    }
    out = msp.synthesize_from_gather(
        "Research the machine learning phenomenon of mode collapse in a toy GAN, summarize the strongest evidence, and produce a concise replication plan.",
        gathered,
    )
    # Slice 3: the synthesizer is now grounded in the briefs, not a hard-coded
    # stub. The contract under test is BEHAVIORAL — a non-empty deliverable that
    # references content actually present in the supplied brief — not the
    # specific phrasing of the removed canned response.
    assert out["mode"] == "research_delivery"
    assert out["status"] == "completed"
    deliverable = (out.get("final_deliverable") or "").lower()
    assert deliverable, "final_deliverable must be non-empty for a healthy gather"
    # Grounded: at least one key concept from the brief survives into the deliverable.
    assert any(token in deliverable for token in ("gan", "mode collapse", "diversity", "replication")), (
        f"deliverable not grounded in the brief: {deliverable[:200]}"
    )
    assert out["strongest_evidence"][0]["question"] == gathered["research"][0]["question"]


def test_synthesize_from_gather_returns_insufficient_grounding_for_thin_research_delivery():
    gathered = {
        "research": [
            {
                "question": "What does mode collapse look like in a toy GAN?",
                "brief": "no usable search results",
                "sources": [],
                "result_count": 0,
                "search_status": "empty",
                "search_warning": "",
            }
        ]
    }
    out = msp.synthesize_from_gather(
        "Research the machine learning phenomenon of mode collapse in a toy GAN, summarize the strongest evidence, and produce a concise replication plan.",
        gathered,
    )
    assert out["mode"] == "research_delivery"
    assert out["status"] == "insufficient_grounding"
    assert out["final_deliverable"] == ""
    assert any("Thin research on:" in item for item in out["limitations"])


if __name__ == "__main__":
    raise SystemExit(main())
