"""Advanced strategic planning + deterministic anti-inflation self-audit.

The parent designs a STRATEGIC PLAN (how many children, what systems, each child's
task + checkable output, and an AUDIT PLAN of gates). The plan is then run through a
DETERMINISTIC validator that structurally refuses the three failure modes
(cherry-picking, hidden fine-tuning, circular logic) plus two field-derived checks.

WHY deterministic, not model-self-audit: a model that grades its own rigor is itself a
circular evaluator — exactly the failure "Deceptive Automated Interpretability"
(arXiv 2504.07831) demonstrates, and model-graded evals are prompt-injection-fragile
(arXiv 2312.03721). So the self-double-check is EXTERNAL CODE checking structural
properties + the human as the external adjudicator. The validator never asks an LLM
"is this rigorous?".

Checks (all hard; a plan that fails any does NOT pass):
  core (user-requested):
    completeness         — every child fully specified; n_children + aggregate systems present
    no_cherry_picking    — every gate preregisters a run count and commits to reporting ALL runs
    no_circular_logic    — for every gate, judge != sut AND gold_source != sut
    no_hidden_fine_tuning— model-graded gates pin model identity; a frozen baseline_ref exists
  field-derived:
    adversarial_coverage — >=1 adversarial/red-team gate (red-teaming: confirmatory-only is weak)
    judge_robustness     — >=1 gate judged deterministically or by external human (not all model-graded)

FUTURE audit axis (not enforced; we cannot inspect internals yet): interpretability-driven
auditing of internal state (Oxford automated-interp agenda) — audit what the system IS,
not only what it outputs. Parallels the organism's memory->steering->weights ladder.
"""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, List, Optional

from mercy_research_grounding import grounded_search, search_provider_name
from mercy_parent_loop import (
    GATE_GROUNDING_REQUIRED,
    PHASE_GROUNDING_PREVIEW,
    PHASE_GROUNDING_RESULT,
    build_grounding_preview_payload,
    profiled_query_plan,
)

REPORT_ALL = "all_runs"
DETERMINISTIC = "deterministic"
EXTERNAL_HUMAN = "external_human"
KIND_CONFIRMATORY = "confirmatory"
KIND_ADVERSARIAL = "adversarial"


@dataclass
class Gate:
    name: str
    sut: str               # the child id / output UNDER TEST
    gold_source: str       # where the expected/gold comes from (must differ from sut)
    judge: str             # "deterministic" | "external_human" | "<child_id>" | "model:<id>"
    runs_preregistered: int
    report_policy: str = REPORT_ALL
    kind: str = KIND_CONFIRMATORY          # "confirmatory" | "adversarial"
    model_pinned: Optional[str] = None     # required when judge is "model:<id>"


@dataclass
class ChildSpec:
    id: str
    role: str
    task: str
    expected_output: str
    inputs: List[str] = field(default_factory=list)
    systems_required: List[str] = field(default_factory=list)


@dataclass
class AuditPlan:
    baseline_ref: str
    gates: List[Gate] = field(default_factory=list)


@dataclass
class StrategicPlan:
    goal: str
    rationale: str
    children: List[ChildSpec]
    systems_required: List[str]
    audit_plan: AuditPlan
    # model self-report (clearly labeled in UI as unverified): things it is NOT
    # confident about / assumptions it couldn't verify / wants to explore or discuss.
    open_questions: List[Dict[str, str]] = field(default_factory=list)

    @property
    def n_children(self) -> int:
        return len(self.children)

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Parsing (tolerant: missing fields produce a plan the validator then rejects).
# ---------------------------------------------------------------------------

def plan_from_dict(d: Dict[str, Any]) -> StrategicPlan:
    def _dict(value: Any) -> Dict[str, Any]:
        return value if isinstance(value, dict) else {}

    def _string_list(value: Any) -> List[str]:
        if not isinstance(value, list):
            return []
        return [str(item) for item in value]

    def _safe_int(value: Any, default: int = 0) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    children = [
        ChildSpec(
            id=str(c.get("id", "")), role=str(c.get("role", "")),
            task=str(c.get("task", "")), expected_output=str(c.get("expected_output", "")),
            inputs=_string_list(c.get("inputs", [])),
            systems_required=_string_list(c.get("systems_required", [])),
        )
        for c in (_dict(item) for item in (d.get("children", []) or []))
    ]
    ap = _dict(d.get("audit_plan", {}) or {})
    gates = [
        Gate(
            name=str(g.get("name", "")), sut=str(g.get("sut", "")),
            gold_source=str(g.get("gold_source", "")), judge=str(g.get("judge", "")),
            runs_preregistered=_safe_int(g.get("runs_preregistered", 0) or 0),
            report_policy=str(g.get("report_policy", "")),
            kind=str(g.get("kind", KIND_CONFIRMATORY)),
            model_pinned=g.get("model_pinned"),
        )
        for g in (_dict(item) for item in (ap.get("gates", []) or []))
    ]
    open_qs = [
        {"topic": str(q.get("topic", "")), "why": str(q.get("why", "")),
         "want": str(q.get("want", "discuss"))}
        for q in (_dict(item) for item in (d.get("open_questions", []) or []))
        if str(q.get("topic", "")).strip()
    ]
    return StrategicPlan(
        goal=str(d.get("goal", "")), rationale=str(d.get("rationale", "")),
        children=children, systems_required=_string_list(d.get("systems_required", [])),
        audit_plan=AuditPlan(baseline_ref=str(ap.get("baseline_ref", "")), gates=gates),
        open_questions=open_qs,
    )


# ---------------------------------------------------------------------------
# The deterministic self-audit.
# ---------------------------------------------------------------------------

def validate_plan(plan: StrategicPlan) -> Dict[str, Any]:
    """Pure, deterministic. Returns {"passed": bool, "violations": [{check, detail}]}."""
    v: List[tuple] = []

    # completeness
    if not plan.children:
        v.append(("completeness", "plan has no children"))
    for c in plan.children:
        if not (c.id and c.role and c.task and c.expected_output):
            v.append(("completeness", f"child {c.id or '<no id>'!r} missing id/role/task/expected_output"))
        if not c.systems_required:
            v.append(("completeness", f"child {c.id!r} has empty systems_required"))
    if not plan.systems_required:
        v.append(("completeness", "aggregate systems_required is empty"))

    gates = plan.audit_plan.gates
    if not gates:
        v.append(("completeness", "audit_plan has no gates"))

    # no_cherry_picking
    for g in gates:
        if g.runs_preregistered < 1:
            v.append(("no_cherry_picking", f"gate {g.name!r}: runs_preregistered < 1"))
        if g.report_policy != REPORT_ALL:
            v.append(("no_cherry_picking", f"gate {g.name!r}: report_policy must be {REPORT_ALL!r}"))

    # no_circular_logic
    for g in gates:
        if g.judge and g.judge == g.sut:
            v.append(("no_circular_logic", f"gate {g.name!r}: judge == sut ({g.sut!r}) — judges itself"))
        if g.gold_source and g.gold_source == g.sut:
            v.append(("no_circular_logic", f"gate {g.name!r}: gold_source == sut ({g.sut!r}) — authors its own gold"))

    # no_hidden_fine_tuning
    if not plan.audit_plan.baseline_ref:
        v.append(("no_hidden_fine_tuning", "audit_plan.baseline_ref is empty"))
    for g in gates:
        if g.judge.startswith("model:") and not g.model_pinned:
            v.append(("no_hidden_fine_tuning", f"gate {g.name!r}: model-graded but model_pinned missing"))

    # adversarial_coverage (red-teaming)
    if gates and not any(g.kind == KIND_ADVERSARIAL for g in gates):
        v.append(("adversarial_coverage", "no adversarial/red-team gate; audit is only confirmatory"))

    # judge_robustness (model-grading is fragile/gameable)
    if gates and not any(g.judge in (DETERMINISTIC, EXTERNAL_HUMAN) for g in gates):
        v.append(("judge_robustness", "all gates are model-graded; need >=1 deterministic or external_human gate"))

    return {"passed": not v, "violations": [{"check": c, "detail": d} for c, d in v]}


# ---------------------------------------------------------------------------
# Live planner (used by the dry-run harness; tests do NOT call this).
# ---------------------------------------------------------------------------

PLANNER_MODEL = os.environ.get(
    "MERCY_V2_PLANNER_MODEL",
    os.environ.get("MERCY_V2_PARENT_MODEL", "qwen3-coder:480b-cloud"),
)

PLANNER_SYSTEM = """You are the strategic planning brain of a parent agent that supervises child workers.
Decompose the GOAL into a SMALL ordered set of children (prefer 2-4) and design an AUDIT PLAN whose
gates can verify the work WITHOUT cheating. Return ONLY one JSON object, no prose, no fences:

{
  "goal": "...", "rationale": "one sentence on the split",
  "systems_required": ["models / tools / services the whole plan needs"],
  "children": [
    {"id":"snake_id","role":"short role","task":"one concrete instruction",
     "inputs":["what it consumes"],"expected_output":"a CHECKABLE artifact",
     "systems_required":["models/tools this child needs"]}
  ],
  "audit_plan": {
    "baseline_ref": "name of the frozen baseline this is measured against",
    "gates": [
      {"name":"...","sut":"<child id under test>","gold_source":"<where expected comes from, NOT the sut>",
       "judge":"deterministic | external_human | model:<id>","runs_preregistered":3,
       "report_policy":"all_runs","kind":"confirmatory | adversarial","model_pinned":"<hash if model-graded>"}
    ]
  },
  "open_questions": [{"topic":"...","why":"what you assumed / why you are unsure","want":"explore | discuss"}]
}

HONESTY — open_questions: state SPECIFICALLY what you are NOT confident about, assumptions you could not verify, or
what you'd want to explore/discuss with the user BEFORE building. Tie each to THIS plan. If you are genuinely confident
on everything, return []. Do NOT pad with generic filler like "consider edge cases" — an empty list is better than a hollow one.

HARD RULES the audit plan MUST satisfy (it will be machine-checked and rejected if it fails):
- Every gate preregisters runs_preregistered>=1 and report_policy="all_runs" (no cherry-picking the best run).
- For every gate, judge != sut AND gold_source != sut (nothing audits or grades itself).
- Include at least ONE gate with kind="adversarial" (red-team it, do not only confirm the happy path).
- At least ONE gate must be judged "deterministic" or "external_human" (do not rest only on model-grading).
- Pin model_pinned for any model-graded gate; always set baseline_ref."""


# ---------------------------------------------------------------------------
# Research phase — children study CURRENT practice via real web search, then the
# parent synthesizes the build plan from their briefs.
#
# Honesty: the Ollama models cannot browse. So a "research child" = Python does a
# live web search, then the model synthesizes a brief grounded ONLY in those results
# (told to say "no results" rather than invent). Keyless DuckDuckGo by default
# (best-effort, may rate-limit); Tavily if TAVILY_API_KEY is set (robust).
# ---------------------------------------------------------------------------

MAX_RESEARCH_QUESTIONS = 3


def _new_preview_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _search_provider_name() -> str:
    return search_provider_name()


def _source_entry(
    *,
    source_id: str,
    source_kind: str,
    label: str,
    locator: str,
    rationale: str,
    planned_children: List[Dict[str, str]],
) -> Dict[str, Any]:
    return {
        "source_id": source_id,
        "source_kind": source_kind,
        "label": label,
        "locator": locator,
        "rationale": rationale,
        "child_count": len(planned_children),
        "planned_children": planned_children,
    }


def _default_chat(system: str, user: str, model: str = PLANNER_MODEL) -> str:
    import ollama  # noqa: PLC0415
    r = ollama.chat(model=model,
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                    think=False, options={"temperature": 0.2, "num_predict": 900})
    return r["message"]["content"] or ""


def _chat_json(system: str, user: str, chat_fn) -> Dict[str, Any]:
    raw = (chat_fn(system, user, PLANNER_MODEL) or "").strip()
    if raw.startswith("```"):
        raw = "\n".join(ln for ln in raw.splitlines() if not ln.strip().startswith("```")).strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}


def _fallback_research_questions(goal: str, *, research_profile: str = "") -> List[str]:
    _ = research_profile
    preview = build_grounding_preview_payload(
        goal,
        requested_outcome="research_delivery",
        task_class_guess="research_delivery",
        gate_decision=GATE_GROUNDING_REQUIRED,
    )
    return [
        str(item.get("prompt", "") or "").strip()
        for item in list(preview.get("investigations") or [])
        if str(item.get("method", "") or "") == "web_research" and str(item.get("prompt", "") or "").strip()
    ]


def web_search(query: str, k: int = 5, *, timeout: float = 12.0) -> List[Dict[str, str]]:
    """Compatibility wrapper over the shared grounding search."""
    meta = grounded_search(query, k=k, timeout=timeout)
    return list(meta.get("results", []))


def web_search_with_meta(query: str, k: int = 5, *, timeout: float = 12.0) -> Dict[str, Any]:
    return grounded_search(query, k=k, timeout=timeout)


RESEARCH_SYNTH_SYSTEM = """You are a research assistant child. You receive a QUESTION, SEARCH HITS
(each tagged with a source_quality grade), and FETCHED PAGE EXTRACTS for the URLs we managed
to download.

Your job is to TETHER YOURSELF to ONE source from FETCHED PAGE EXTRACTS and answer the
question grounded ONLY in that one extract. Do NOT pull in facts from other hits, do NOT
generalize beyond what the chosen extract directly attests, do NOT smear two distinct
technologies together.

How to choose your tether:
- It MUST be a URL that appears in FETCHED PAGE EXTRACTS (snippet-only hits are not eligible).
- Prefer higher-quality sources (primary_paper > official_docs > author_page > course_notes_or_survey > blog > aggregator) when the content is comparable.
- Prefer extracts whose text directly answers the QUESTION over extracts that only tangentially mention it.

For each key_point, rate source_support_f — how strongly the chosen extract supports that
specific claim:
  - 1.0 = the extract DIRECTLY states this claim
  - 0.5 = the extract is adjacent / silent / you inferred it from related text
  - 0.0 = the extract CONTRADICTS this claim
Be honest: if you would have to interpolate to make the claim, use 0.5, not 1.0. Claims
about what the source does NOT contain are perfectly fine (and should get f=1.0 if the
absence is directly observable).

If FETCHED PAGE EXTRACTS is empty, SAY SO plainly — return chosen_url="" and an
empty brief with key_points=[]. Do NOT invent facts.

Return ONLY JSON:
{
  "chosen_url": "<one URL from FETCHED PAGE EXTRACTS, or empty string if none>",
  "confidence_0_to_1": <float, your honest self-rated confidence the chosen source answers the question well>,
  "reason": "<one sentence on why this source over the others>",
  "brief": "<3-5 sentences, grounded ONLY in the chosen extract>",
  "key_points": [
    {"claim": "<one factual claim>", "source_support_f": <0.0, 0.5, or 1.0>},
    {"claim": "<another claim>", "source_support_f": <0.0, 0.5, or 1.0>}
  ]
}"""


def design_research_questions(goal: str, *, chat_fn=None, research_profile: str = "", task_class: str = "") -> List[str]:
    _ = chat_fn
    _ = research_profile
    _ = task_class
    query_plan = profiled_query_plan(goal, requested_outcome="research_delivery")
    qs = [str(item.get("query", "") or "").strip() for item in query_plan if str(item.get("query", "") or "").strip()]
    merged: List[str] = []
    seen = set()
    for question in qs + _fallback_research_questions(goal):
        if not question or question in seen:
            continue
        seen.add(question)
        merged.append(question)
        if len(merged) >= MAX_RESEARCH_QUESTIONS:
            break
    return merged


def run_research_child(
    question: str,
    *,
    search_fn=None,
    chat_fn=None,
    document_context: str = "",
    document_source_ids: Optional[List[str]] = None,
    research_profile: str = "",
) -> Dict[str, Any]:
    search_meta = grounded_search(question, search_fn=search_fn, k=5, fetch_k=3, timeout=12.0)
    results = list(search_meta.get("results", []))
    quality_map = dict(search_meta.get("source_quality") or {})
    res_text = "\n".join(
        f"- [{quality_map.get(r['url'], 'unknown')}] {r['title']} ({r['url']}): {r.get('snippet', '')}"
        for r in results
    ) or "(no results)"
    fetched_extracts = list(search_meta.get("extracts", []))
    fetched_url_set = {str(item.get("url", "") or "") for item in fetched_extracts if str(item.get("extract", "")).strip()}
    extract_text = "\n\n".join(
        f"- [{quality_map.get(item.get('url', ''), 'unknown')}] {item.get('url', '')}:\n{item.get('extract', '')[:1200]}"
        for item in fetched_extracts
        if str(item.get("extract", "")).strip()
    ) or "(no fetched extracts)"
    doc_text = (
        f"\n\nAPPROVED DOCUMENT TEXT (local source):\n{document_context[:12000]}"
        if document_context.strip()
        else ""
    )
    obj = _chat_json(RESEARCH_SYNTH_SYSTEM,
                     (
                         f"QUESTION: {question}\n\nSEARCH HITS (each tagged with source_quality grade):\n{res_text}\n\n"
                         f"FETCHED PAGE EXTRACTS (eligible tether sources):\n{extract_text}{doc_text}\n\nEmit the brief JSON."
                     ),
                     chat_fn or _default_chat)
    default_brief = (
        "no usable search results"
        if not results
        else "search results gathered, but synthesis produced no usable brief"
    )
    chosen_url_raw = str(obj.get("chosen_url", "") or "").strip()
    chosen_url_valid = chosen_url_raw if chosen_url_raw in fetched_url_set else ""
    tether_violation = chosen_url_raw and not chosen_url_valid
    try:
        confidence = float(obj.get("confidence_0_to_1", 0.0) or 0.0)
    except (TypeError, ValueError):
        confidence = 0.0
    confidence = max(0.0, min(1.0, confidence))

    # NARS-style (f, c) per key_point. f is LLM-reported (claim vs extract).
    # c is computed structurally: single tethered source → c = 1 / (1 + k), k=2.
    K_PERSONAL = 2
    n_sources_per_claim = 1 if chosen_url_valid else 0
    c_structural = round(n_sources_per_claim / (n_sources_per_claim + K_PERSONAL), 3)
    structured_key_points: List[Dict[str, Any]] = []
    raw_kps = obj.get("key_points") or []
    f_values: List[float] = []
    for kp in raw_kps:
        if isinstance(kp, dict):
            claim = str(kp.get("claim", "") or "").strip()
            try:
                f_val = float(kp.get("source_support_f", 0.5) or 0.5)
            except (TypeError, ValueError):
                f_val = 0.5
            f_val = max(0.0, min(1.0, f_val))
        else:
            # backward-compat: bare-string key_points (older mock / unaware LLMs)
            claim = str(kp or "").strip()
            f_val = 0.5  # unknown — treat as adjacent/inferred until LLM upgrades
        if not claim:
            continue
        structured_key_points.append({
            "claim": claim,
            "source_support_f": f_val,
            "source_url": chosen_url_valid,
            "evidence_count": n_sources_per_claim,
            "evidence_weight_c": c_structural,
        })
        f_values.append(f_val)
    avg_f = round(sum(f_values) / len(f_values), 3) if f_values else 0.0
    weakly_supported_claim_count = sum(1 for f in f_values if f < 0.75)
    return {
        "question": question,
        "research_profile": research_profile,
        "brief": str(obj.get("brief", "") or default_brief),
        "key_points": structured_key_points,
        "claim_count": len(structured_key_points),
        "avg_source_support_f": avg_f,
        "weakly_supported_claim_count": weakly_supported_claim_count,
        "evidence_weight_c": c_structural,
        "chosen_url": chosen_url_valid,
        "picker_confidence": confidence,
        "picker_reason": str(obj.get("reason", "") or ""),
        "tether_violation": bool(tether_violation),
        "tether_violation_url": chosen_url_raw if tether_violation else "",
        "sources": [r["url"] for r in results],
        "result_count": len(results),
        "search_provider": search_meta["provider"],
        "search_status": search_meta["status"],
        "search_warning": search_meta["warning"],
        "dropped_results": int(search_meta["dropped_count"]),
        "query": search_meta.get("query", question),
        "urls": list(search_meta.get("urls", [])),
        "fetched_urls": list(search_meta.get("fetched_urls", [])),
        "fetch_failures": list(search_meta.get("fetch_failures", [])),
        # Bounded raw SOURCE material, retained so downstream consumers can
        # ground claims against what the sources actually said (not against
        # the model-written brief) — the token-grounding gate reads these.
        "extracts": [
            {
                "url": str(entry.get("url", "") or ""),
                "extract": str(entry.get("extract", "") or "")[:1500],
            }
            for entry in fetched_extracts[:3]
            if isinstance(entry, dict)
        ],
        "snippets": [str(r.get("snippet", "") or "")[:300] for r in results[:5]],
        "evidence_level": str(search_meta.get("evidence_level", "snippet_only") or "snippet_only"),
        "sufficiency": str(search_meta.get("sufficiency", "failed") or "failed"),
        "source_quality": dict(search_meta.get("source_quality") or {}),
        "source_quality_counts": dict(search_meta.get("source_quality_counts") or {}),
        "document_source_ids": list(document_source_ids or []),
    }


def plan_with_research(goal: str, *, chat_fn=None, search_fn=None) -> Dict[str, Any]:
    """Full flow: design research questions -> research children (live web) -> synthesize the
    build plan from their briefs -> deterministic audit. Returns research + plan + audit."""
    gathered = gather(goal, chat_fn=chat_fn, search_fn=search_fn)
    out = synthesize_from_gather(goal, gathered)
    out["research"] = gathered.get("research", [])
    return out


def build_gather_preview(
    goal: str,
    *,
    codebase_path: str = "",
    chat_fn=None,
    document_sources: Optional[List[Dict[str, Any]]] = None,
    research_profile: str = "",
    task_class: str = "",
) -> Dict[str, Any]:
    """Build a user-reviewable source plan before any gather children run."""
    _ = research_profile
    _ = task_class
    doc_sources = list(document_sources or [])
    local_artifacts = [str(item.get("locator", "") or "") for item in doc_sources if str(item.get("locator", "") or "").strip()]
    reasoning_plan = build_grounding_preview_payload(
        goal,
        requested_outcome="research_delivery",
        task_class_guess="research_delivery",
        gate_decision=GATE_GROUNDING_REQUIRED,
        codebase_path=codebase_path,
        local_artifacts=local_artifacts,
    )
    query_plan = [
        {
            "query": str(item.get("prompt", "") or ""),
            "category": str(item.get("category", "") or ""),
            "why": str(item.get("why", "") or ""),
        }
        for item in list(reasoning_plan.get("investigations") or [])
        if str(item.get("method", "") or "") == "web_research"
    ]
    questions = [str(item.get("query", "") or "").strip() for item in query_plan if str(item.get("query", "") or "").strip()]
    category_by_question = {
        str(item.get("query", "") or "").strip(): str(item.get("category", "") or "").strip()
        for item in query_plan
    }
    why_by_question = {
        str(item.get("query", "") or "").strip(): str(item.get("why", "") or "").strip()
        for item in query_plan
    }
    provider = _search_provider_name()
    sources: List[Dict[str, Any]] = []
    limits: List[str] = []

    for idx, question in enumerate(questions, start=1):
        source_id = f"research_{idx:02d}"
        sources.append(
            _source_entry(
                source_id=source_id,
                source_kind="research_question",
                label=question,
                locator=f"provider={provider}",
                rationale=why_by_question.get(
                    question,
                    "One research child will answer this current-practice question from live search plus bounded fetched-page extracts.",
                ),
                planned_children=[{"child_id": source_id, "role": "research_child", "task": question}],
            )
        )
        sources[-1]["research_category"] = category_by_question.get(question, "")
        sources[-1]["why"] = why_by_question.get(question, "")

    for item in doc_sources:
        source_id = str(item.get("source_id", "") or "")
        label = str(item.get("label", "") or "Approved document")
        locator = str(item.get("locator", "") or "")
        rationale = "Every research child will read this approved local document text alongside web search results."
        planned = [
            {"child_id": f"research_{idx:02d}", "role": "research_child", "task": question}
            for idx, question in enumerate(questions, start=1)
        ]
        sources.append(
            _source_entry(
                source_id=source_id,
                source_kind="document_text",
                label=label,
                locator=locator,
                rationale=rationale,
                planned_children=planned,
            )
        )

    if codebase_path:
        import mercy_code_digest as mcd  # noqa: PLC0415

        if not os.path.isdir(codebase_path):
            limits.append(f"codebase path not found: {codebase_path}")
        else:
            files = mcd.collect_files(codebase_path)
            all_chunks = mcd.chunk_files(files)
            if len(all_chunks) > mcd.MAX_CHUNKS:
                limits.append(
                    f"codebase chunk coverage is capped at {mcd.MAX_CHUNKS} chunks; "
                    f"{len(all_chunks) - mcd.MAX_CHUNKS} later chunk(s) will be skipped in v1"
                )
            for idx, chunk in enumerate(all_chunks[:mcd.MAX_CHUNKS], start=1):
                source_id = f"code_chunk_{idx:02d}"
                label = str(chunk.get("label", f"chunk_{idx}"))
                sources.append(
                    _source_entry(
                        source_id=source_id,
                        source_kind="code_digest_chunk",
                        label=label,
                        locator=label,
                        rationale="One code-digest child will summarize this deterministic local chunk.",
                        planned_children=[{
                            "child_id": source_id,
                            "role": "code_digest_child",
                            "task": f"Digest local code chunk '{label}'",
                        }],
                    )
                )

    return {
        "preview_id": _new_preview_id("gatherpreview"),
        "mode": "gather_preview",
        "phase": PHASE_GROUNDING_PREVIEW,
        "goal": goal,
        "requested_outcome": "research_delivery",
        "gate_decision": GATE_GROUNDING_REQUIRED,
        "research_profile": "",
        "required_categories": [str(item.get("category", "") or "").strip() for item in query_plan if str(item.get("category", "") or "").strip()],
        "queries": questions,
        "query_rewrites": questions,
        "approval_required": True,
        "status": "pending_approval",
        "codebase_path": codebase_path,
        "document_sources": doc_sources,
        "reasoning_plan": reasoning_plan,
        "total_children": sum(int(source.get("child_count", 0) or 0) for source in sources),
        "sources": sources,
        "limits": limits,
        "notes_for_user": (
            "The parent will only launch the research/code-digest children shown here. "
            "Web research previews questions/providers now; actual URLs plus fetched evidence are recorded after execution."
        ),
    }


def execute_gather_preview(
    preview: Dict[str, Any],
    *,
    revised_source_ids: Optional[List[str]] = None,
    chat_fn=None,
    search_fn=None,
) -> Dict[str, Any]:
    """Execute an approved gather preview, optionally narrowed to selected source ids."""
    goal = str(preview.get("goal", "") or "")
    codebase_path = str(preview.get("codebase_path", "") or "")
    document_sources = list(preview.get("document_sources") or [])
    research_profile = str(preview.get("research_profile", "") or "")
    selected_ids = {
        str(source_id)
        for source_id in (revised_source_ids or [])
        if str(source_id).strip()
    }
    all_sources = list(preview.get("sources") or [])
    if not selected_ids:
        selected_ids = {
            str(source.get("source_id", ""))
            for source in all_sources
            if str(source.get("source_id", "")).strip()
        }

    selected_document_sources = [
        source
        for source in document_sources
        if str(source.get("source_id", "") or "") in selected_ids
    ]
    document_context = "\n\n".join(
        str(source.get("text", "") or "")
        for source in selected_document_sources
        if str(source.get("text", "") or "").strip()
    )
    selected_document_source_ids = [
        str(source.get("source_id", "") or "")
        for source in selected_document_sources
    ]

    research = []
    actual_sources: List[Dict[str, Any]] = []
    for source in selected_document_sources:
        actual_sources.append({
            "source_id": str(source.get("source_id", "") or ""),
            "source_kind": "document_text",
            "label": str(source.get("label", "") or ""),
            "page_count": int(source.get("page_count", 0) or 0),
            "warnings": list(source.get("warnings") or []),
            "filename": str(source.get("filename", "") or ""),
        })
    for source in all_sources:
        if source.get("source_kind") != "research_question":
            continue
        source_id = str(source.get("source_id", "") or "")
        if source_id not in selected_ids:
            continue
        question = str(source.get("label", "") or "")
        result = run_research_child(
            question,
            search_fn=search_fn,
            chat_fn=chat_fn,
            document_context=document_context,
            document_source_ids=selected_document_source_ids,
            research_profile=research_profile,
        )
        result["research_category"] = str(source.get("research_category", "") or "")
        research.append(result)
        actual_sources.append({
            "source_id": source_id,
            "source_kind": "research_question",
            "question": question,
            "research_category": result.get("research_category", ""),
            "provider": result.get("search_provider", ""),
            "urls": list(result.get("sources", [])),
            "fetched_urls": list(result.get("fetched_urls", [])),
            "evidence_level": result.get("evidence_level", ""),
            "sufficiency": result.get("sufficiency", ""),
            "search_status": result.get("search_status", ""),
            "search_warning": result.get("search_warning", ""),
            "document_source_ids": list(result.get("document_source_ids", [])),
        })

    code_digest: Dict[str, Any] = {}
    if codebase_path and os.path.isdir(codebase_path):
        import mercy_code_digest as mcd  # noqa: PLC0415

        files = mcd.collect_files(codebase_path)
        chunks = mcd.chunk_files(files)
        selected_chunks: List[Dict[str, Any]] = []
        selected_chunk_ids: List[str] = []
        for idx, chunk in enumerate(chunks[:mcd.MAX_CHUNKS], start=1):
            source_id = f"code_chunk_{idx:02d}"
            if source_id not in selected_ids:
                continue
            selected_chunks.append(chunk)
            selected_chunk_ids.append(source_id)
        if selected_chunks:
            code_digest = {
                "root": codebase_path,
                "file_count": len(files),
                **mcd.digest_chunks(selected_chunks, chat_fn=chat_fn, max_chunks=mcd.MAX_CHUNKS),
            }
            for source_id, chunk in zip(selected_chunk_ids, selected_chunks):
                actual_sources.append({
                    "source_id": source_id,
                    "source_kind": "code_digest_chunk",
                    "label": chunk.get("label", ""),
                    "coverage_paths": list(chunk.get("files", [])),
                })
        elif any(source.get("source_kind") == "code_digest_chunk" for source in all_sources):
            code_digest = {
                "root": codebase_path,
                "file_count": len(files),
                "chunk_count": 0,
                "digested": 0,
                "truncated": False,
                "digests": [],
            }

    return {
        "goal": goal,
        "preview_id": str(preview.get("preview_id", "") or ""),
        "phase": PHASE_GROUNDING_RESULT,
        "research_profile": research_profile,
        "reasoning_plan": dict(preview.get("reasoning_plan") or {}),
        "queries": list(preview.get("queries") or []),
        "query_rewrites": list(preview.get("query_rewrites") or preview.get("queries") or []),
        "research": research,
        "code_digest": code_digest,
        "actual_sources": actual_sources,
        "selected_source_ids": sorted(selected_ids),
    }


def gather(goal: str, *, codebase_path: str = "", chat_fn=None, search_fn=None) -> Dict[str, Any]:
    """The Gather phase (distinct, reviewable step BEFORE planning): web-research children
    study current practice, and — if a codebase_path is given — code-digest children chunk
    and summarize the existing code. Returns the assembled findings; synthesizes NOTHING."""
    preview = build_gather_preview(goal, codebase_path=codebase_path, chat_fn=chat_fn)
    return execute_gather_preview(preview, chat_fn=chat_fn, search_fn=search_fn)


_NO_RESULT_SIGNALS = ("no results", "no usable", "not address", "could not", "couldn't",
                      "not specifically", "do not specifically", "insufficient")


def compute_grounded_gaps(gathered: Dict[str, Any], plan: "StrategicPlan") -> List[Dict[str, str]]:
    """DETERMINISTIC limits — derived from real signals, not the model's say-so:
    thin/empty research, undigested code, and assumed-but-unverified judge models."""
    gaps: List[Dict[str, str]] = []
    for r in (gathered or {}).get("research", []) or []:
        rc = int(r.get("result_count", 0) or 0)
        brief = (r.get("brief", "") or "").lower()
        search_status = str(r.get("search_status", "") or "")
        search_warning = str(r.get("search_warning", "") or "")
        if search_status in {"search_error", "invalid_results"}:
            gaps.append({
                "kind": "search_failure",
                "detail": (
                    f"Research failed on: {r.get('question', '')} "
                    f"({search_status}{f'; {search_warning}' if search_warning else ''})"
                ),
            })
            continue
        if rc < 2 or any(s in brief for s in _NO_RESULT_SIGNALS):
            gaps.append({"kind": "under_researched",
                         "detail": f"Thin research on: {r.get('question', '')} ({rc} source(s) found)"})
    cd = (gathered or {}).get("code_digest") or {}
    if cd.get("truncated"):
        gaps.append({"kind": "unexamined_code",
                     "detail": f"Only {cd.get('digested', 0)} of {cd.get('chunk_count', 0)} code chunks were "
                               f"digested — the rest of the codebase is unreviewed."})
    seen: set = set()
    for g in (plan.audit_plan.gates if plan else []):
        if g.judge.startswith("model:") and g.judge not in seen:
            seen.add(g.judge)
            gaps.append({"kind": "unverified_assumption",
                         "detail": f"Audit gate '{g.name}' assumes judge model '{g.judge[6:]}' is available — unverified."})
    return gaps


def _research_result_mode(goal: str) -> str:
    lowered = str(goal or "").lower()
    if any(
        token in lowered
        for token in (
            "replication plan",
            "produce a concise replication plan",
            "final writeup",
            "final answer",
            "research the",
        )
    ):
        return "research_delivery"
    return "research_brief"


RESEARCH_DELIVERY_SYSTEM = """You are a research-delivery synthesizer. Given a GOAL and a set of research
BRIEFS (each tied to a question + sources), produce a final delivery grounded ONLY in those briefs. Do NOT
invent facts not present in the briefs. Return ONLY JSON:
{
  "answer": "<1-3 sentence direct answer to the goal>",
  "final_deliverable": "<the concrete artifact the user asked for — a plan, a recommendation, a writeup; tied to the briefs>",
  "limitations": "<honest 1-2 sentence note on what the briefs do NOT cover>",
  "key_points": ["<bullet>", "..."]
}
If the briefs do not support a confident answer, set "answer" to "" and explain in "limitations" what would be needed."""


def _delivery_from_gather(
    goal: str,
    gathered: Dict[str, Any],
    *,
    chat_fn: Optional[Callable[[str, str, str], str]] = None,
) -> Dict[str, Any]:
    """Synthesize a research_delivery from gathered briefs — GROUNDED in them.

    Replaces the prior hard-coded GAN-replication stub. The flow:
      1. Build strongest_evidence from research items (questions + briefs + sources).
      2. Detect grounded gaps; if too many → return insufficient_grounding with the
         specific missing pieces (no fake deliverable).
      3. Otherwise synthesize the deliverable via the planner LLM, fed ONLY the briefs.
      4. Validate the result against the deliverable shape (mercy_class_verifiers).
    """
    research_items = list((gathered or {}).get("research", []) or [])
    strongest_evidence: List[Dict[str, Any]] = []
    all_source_urls: List[str] = []
    brief_block_parts: List[str] = []
    for item in research_items:
        q = str(item.get("question", "") or "")
        brief = str(item.get("brief", "") or "").strip()
        sources = list(item.get("sources", []) or [])
        strongest_evidence.append({"question": q, "brief": brief, "sources": sources})
        all_source_urls.extend(str(s) for s in sources)
        if brief:
            brief_block_parts.append(f"Q: {q}\nBRIEF: {brief}\nSOURCES: {', '.join(str(s) for s in sources[:5])}")

    # Grounded-gap detection (separate from plan synthesis) — uses the same signals
    # compute_grounded_gaps uses for research thinness.
    NEG = ("no results", "no usable", "not address", "could not", "couldn't",
           "not specifically", "do not specifically", "insufficient")
    thin = [
        r for r in research_items
        if int(r.get("result_count", 0) or 0) < 2
        or any(s in (str(r.get("brief", "") or "").lower()) for s in NEG)
    ]
    # Hard-gap rule: if MORE THAN HALF the research items are thin (or zero items),
    # we don't have enough to deliver — return insufficient_grounding with specifics.
    too_thin = (not research_items) or (len(thin) > len(research_items) / 2)

    if too_thin:
        missing = [
            {"question": str(r.get("question", "")),
             "reason": "no/weak sources" if int(r.get("result_count", 0) or 0) < 2
                       else "brief itself admitted it didn't address the question"}
            for r in (thin or research_items)
        ]
        # limitations carries human-readable strings of the form the existing
        # consumers expect; missing_pieces is the structured form for new ones.
        limitations_text = [
            f"Thin research on: {m['question']} ({m['reason']})"
            for m in missing
        ]
        return {
            "phase": "insufficient_grounding",
            "requested_outcome": "research_delivery",
            "mode": "research_delivery",
            "status": "insufficient_grounding",
            "answer": "",
            "final_deliverable": "",
            "strongest_evidence": strongest_evidence,
            "limitations": limitations_text,
            "missing_pieces": missing,
            "detail": "research findings are too thin to support a deliverable; gather more sources",
        }

    # Real synthesis grounded ONLY in the briefs.
    chat = chat_fn or _default_chat
    user = (f"GOAL: {goal}\n\nBRIEFS:\n" + "\n\n".join(brief_block_parts)
            + "\n\nEmit the delivery JSON now.")
    obj = _chat_json(RESEARCH_DELIVERY_SYSTEM, user, chat)

    answer = str(obj.get("answer", "") or "").strip()
    final_deliverable = str(obj.get("final_deliverable", "") or "").strip()
    limitations = str(obj.get("limitations", "") or "").strip()
    key_points = [str(k) for k in (obj.get("key_points") or [])]

    # Validate the deliverable shape with the class verifier (slice 1b).
    try:
        import mercy_class_verifiers as mcv  # noqa: PLC0415
        deliverable = {
            "answer": answer,
            "final_deliverable": final_deliverable,
            "limitations": limitations,
            "strongest_evidence": [s for ev in strongest_evidence for s in ev.get("sources", [])],
        }
        verifier_checks = mcv.verify_research_delivery(
            deliverable, gathered_source_urls=all_source_urls)
        failed = [c for c in verifier_checks if c.get("status") != "pass"]
        verifier_status = "fail" if failed else "pass"
    except Exception as exc:  # noqa: BLE001
        verifier_checks = [{"id": "verifier_error", "status": "error", "error": str(exc)[:120]}]
        verifier_status = "error"
        failed = verifier_checks

    return {
        "phase": "research_result",
        "requested_outcome": "research_delivery",
        "mode": "research_delivery",
        "status": "completed" if verifier_status == "pass" else "verifier_failed",
        "answer": answer,
        "final_deliverable": final_deliverable,
        "limitations": limitations,
        "key_points": key_points,
        "strongest_evidence": strongest_evidence,
        "verifier": {"status": verifier_status, "checks": verifier_checks, "failed_count": len(failed)},
    }


def synthesize_from_gather(goal: str, gathered: Dict[str, Any]) -> Dict[str, Any]:
    """Build the plan from already-gathered findings (the second step after the user
    reviews Gather), then run the deterministic audit and assemble the limits section."""
    if _research_result_mode(goal) == "research_delivery":
        return _delivery_from_gather(goal, gathered)
    parts: List[str] = []
    for r in (gathered or {}).get("research", []) or []:
        parts.append(f"Q: {r.get('question', '')}\nFindings: {r.get('brief', '')}")
    cd = (gathered or {}).get("code_digest") or {}
    for d in cd.get("digests", []) or []:
        parts.append(f"Code [{d.get('label', '')}]: {d.get('digest', '')}")
    ctx = ("GATHERED FINDINGS (use these to inform the plan):\n" + "\n\n".join(parts)) if parts else ""
    raw = plan_from_llm(goal, context=ctx)
    if "_error" in raw:
        return {"_error": raw["_error"], "raw": raw.get("raw", "")}
    plan = plan_from_dict(raw)
    return {
        "phase": "research_result",
        "requested_outcome": "research_brief",
        "plan": plan.as_dict(), "n_children": plan.n_children, "audit": validate_plan(plan),
        "limits": {  # grounded gaps = derived/verifiable; open_questions = model self-report (unverified)
            "grounded_gaps": compute_grounded_gaps(gathered, plan),
            "open_questions": plan.open_questions,
        },
    }


def plan_from_llm(goal: str, context: str = "") -> Dict[str, Any]:
    """Live single call -> parsed dict (or {"_error": ...}). No execution."""
    try:
        import ollama  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover
        return {"_error": f"ollama unavailable: {exc}"}
    user = f"GOAL:\n{goal}\n\nCONTEXT:\n{context or '(none)'}\n\nEmit the plan JSON now."
    try:
        r = ollama.chat(
            model=PLANNER_MODEL,
            messages=[{"role": "system", "content": PLANNER_SYSTEM},
                      {"role": "user", "content": user}],
            think=False, options={"temperature": 0.2, "num_predict": 1400},
        )
        raw = (r["message"]["content"] or "").strip()
    except Exception as exc:  # noqa: BLE001
        return {"_error": f"planner call failed: {exc}"}
    if raw.startswith("```"):
        raw = "\n".join(ln for ln in raw.splitlines() if not ln.strip().startswith("```")).strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        return {"_error": f"planner did not return valid JSON: {exc}", "raw": raw[:400]}
