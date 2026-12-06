from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, List

from mercy_parent_chat import chat_json_with_parent
from mercy_research_grounding import source_quality_for_url as _canonical_source_quality_for_url
from mercy_build_contract import normalize_execution_obligations
from mercy_goal_scan import (
    GOAL_SCAN_SEEDED_BY,
    extract_api_candidates,
    extract_doc_api_candidates,
    merge_into_investigations as merge_goal_scan_investigations,
)

PHASE_INITIAL_CLASSIFICATION = "initial_classification"
PHASE_GROUNDING_PREVIEW = "grounding_preview"
PHASE_GROUNDING_RESULT = "grounding_result"
PHASE_CLARIFICATION = "clarification"
PHASE_CONTRACT_FREEZE = "contract_freeze"
PHASE_CONTRACT_REVISION_REQUEST = "contract_revision_request"
PHASE_EXECUTION_PREVIEW = "execution_preview"
PHASE_EXECUTION_RESULT = "execution_result"
PHASE_RESEARCH_RESULT = "research_result"
PHASE_INSUFFICIENT_GROUNDING = "insufficient_grounding"

GATE_FAST_PATH_ALLOWED = "fast_path_allowed"
GATE_GROUNDING_REQUIRED = "grounding_required"
GATE_TASK_CLASS_AMBIGUOUS = "task_class_ambiguous"
GATE_RESEARCH_PROFILE_AMBIGUOUS = "research_profile_ambiguous"

_FILE_REF_RE = re.compile(r"([A-Za-z]:[\\/][^\s\"'<>|]+|(?:\.{1,2}[\\/]|[\w./\\-]+)\.(?:png|jpg|jpeg|webp|pdf|txt|md|csv|json|xlsx|ipynb|py))", re.I)
_RESEARCH_RE = re.compile(r"\b(research|literature|evidence|survey|paper|proof|theory|replication|read(ing)? roadmap|canonical sources?)\b", re.I)
_DOC_RE = re.compile(r"\b(pdf|document|image|photo|screenshot|scan)\b", re.I)
_FILLER_RE = re.compile(
    r"\b(build|create|make|software|project|prototype|please|need|want|that|which|with|for|and|the|a|an|to|on|of|from|ready)\b",
    re.I,
)
_EXPLICIT_INTERFACE_RE = re.compile(r"\b(web app|html|cli|command line|script|notebook|library|module|package|api|documents?)\b", re.I)
_EXPLICIT_DELIVERABLE_RE = re.compile(r"\b(readme|report|checkpoint|weights|sample|artifact|deliverable|output)\b", re.I)

_PARENT_REASONING_SYSTEM = """You are Mercy's parent reasoning tool. You are not classifying into canned templates.
You read the goal and produce a grounded planning hypothesis with explicit uncertainty.

Return ONLY JSON with this schema:
{
  "gate_decision": "grounding_required" | "fast_path_allowed" | "task_class_ambiguous",
  "project_guess": "<short description>",
  "knowns": ["..."],
  "unknowns": ["..."],
  "expected_questions": ["..."],
  "investigations": [
    {
      "method": "artifact_inspection" | "web_research" | "codebase_digest" | "parent_judgement" | "rule_inference",
      "category": "<short category>",
      "prompt": "<short bounded prompt or query>",
      "why": "<why this matters>"
    }
  ],
  "execution_obligations": {
    "deliverables": ["..."],
    "required_behaviors": ["..."],
    "interface_shape": "<short string>",
    "review_policy": "<short string>",
    "allowed_libs": ["..."],
    "source_inputs": ["..."],
    "structure": {}
  },
  "open_decisions": [
    {
      "decision_key": "<field name>",
      "reason": "<why still open>",
      "recommended_default": ""
    }
  ]
}

Rules:
- Do not use domain-specific canned profiles like ml_training_pipeline or artifact_reproduction.
- Prefer generic, bounded investigations over speculative detail.
- Only choose fast_path_allowed if the goal already specifies concrete deliverables, interface, and no material uncertainty remains.
- Keep web search prompts short and topic-shaped; never restate the entire raw user prompt.
- Use decision keys that the backend can ask about directly, such as:
  required_artifacts, required_features, interface_shape, review_step, output_format, source_artifacts
"""


def _clean_list(items: Iterable[Any]) -> List[str]:
    out: List[str] = []
    seen: set[str] = set()
    for item in items:
        text = str(item or "").strip()
        if text and text not in seen:
            seen.add(text)
            out.append(text)
    return out


@dataclass
class ParentLoopState:
    goal: str = ""
    requested_outcome: str = ""
    current_phase: str = PHASE_INITIAL_CLASSIFICATION
    task_class_guess: str = ""
    research_profile: str = ""
    gate_decision: str = ""
    knowledge_brief: Dict[str, Any] = field(default_factory=dict)
    clarification_state: Dict[str, Any] = field(default_factory=dict)
    frozen_contract: Dict[str, Any] = field(default_factory=dict)
    preview_refs: Dict[str, Any] = field(default_factory=dict)
    blocking_unknowns: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class GroundingInvestigation:
    investigation_id: str
    method: str
    category: str
    prompt: str
    why: str

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


def project_guess(goal: str, *, research_profile: str = "", task_class_guess: str = "", outline: Dict[str, Any] | None = None) -> str:
    outline = dict(outline or {})
    if str(outline.get("user_goal", "") or "").strip():
        return str(outline.get("user_goal", "") or "").strip()
    if task_class_guess:
        return f"{task_class_guess.replace('_', ' ')} project"
    if str(goal or "").strip():
        return f"project about {topic_core(goal, max_terms=8)}"
    return "ambiguous project"


def local_artifact_references(goal: str) -> List[str]:
    text = str(goal or "")
    lowered = text.lower()
    refs = _clean_list(match.group(1) for match in _FILE_REF_RE.finditer(text))
    if not refs:
        return []
    source_like = []
    for ref in refs:
        ext = os.path.splitext(ref)[1].lower()
        if ext in {".png", ".jpg", ".jpeg", ".webp", ".pdf", ".csv", ".json", ".xlsx"}:
            source_like.append(ref)
            continue
        if any(token in lowered for token in ("from ", "using ", "based on ", "reference/", "photo at", "image at", "pdf at", "document at")):
            source_like.append(ref)
    return _clean_list(source_like)


def topic_core(goal: str, *, max_terms: int = 12) -> str:
    text = str(goal or "").strip()
    text = _FILE_REF_RE.sub(" ", text)
    text = re.sub(r"[^\w\s/-]", " ", text)
    text = _FILLER_RE.sub(" ", text)
    tokens = [token for token in text.split() if len(token) > 2]
    return " ".join(tokens[:max_terms]).strip() or "project"


def _comm_child_outline(goal: str) -> Dict[str, Any]:
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return _fallback_comm_outline(goal)
    try:
        from mercy_v2_m7_commchild import outline_user_goal  # noqa: PLC0415

        outlined = outline_user_goal(goal, "")
        if "_parse_error" not in outlined:
            return dict(outlined)
    except Exception:  # noqa: BLE001
        pass
    return _fallback_comm_outline(goal)


def _fallback_comm_outline(goal: str) -> Dict[str, Any]:
    lowered = str(goal or "").lower()
    requested_outcome = "research_delivery" if _RESEARCH_RE.search(lowered) else "build"
    inputs = local_artifact_references(goal)
    deliverables = _clean_list(match.group(1) for match in re.finditer(r"\b([\w./-]+\.(?:py|ipynb|html|md|xlsx|csv|json))\b", str(goal or ""), re.I))
    constraints = []
    if "kaggle" in lowered:
        constraints.append("must fit Kaggle environment")
    if "free gpu" in lowered:
        constraints.append("must fit free GPU limits")
    if "single-file" in lowered or "single file" in lowered:
        constraints.append("prefer a single-file deliverable")
    unknowns: List[str] = []
    if not deliverables:
        unknowns.append("exact deliverable files")
    if not _EXPLICIT_INTERFACE_RE.search(goal):
        unknowns.append("final software surface")
    return {
        "user_goal": str(goal or "").strip(),
        "requested_outcome": requested_outcome,
        "deliverables": deliverables,
        "constraints": constraints,
        "inputs": inputs,
        "unknowns": _clean_list(unknowns),
        "success_criteria": [],
    }


def _fallback_contract_hypothesis(goal: str, outline: Dict[str, Any]) -> Dict[str, Any]:
    lowered = str(goal or "").lower()
    deliverables = _clean_list(outline.get("deliverables", []))
    inputs = _clean_list(outline.get("inputs", []))
    task_class = "tool_or_cli"
    interface_shape = ""
    artifact_formats = [os.path.splitext(path)[1].lstrip(".").lower() for path in deliverables if "." in path]
    if any(path.lower().endswith(".html") for path in deliverables) or "web app" in lowered or "html" in lowered:
        task_class = "web_app"
        interface_shape = "web_app"
    elif str(outline.get("requested_outcome", "") or "") == "research_delivery":
        task_class = "research_delivery"
        interface_shape = "markdown"
    elif any(item.lower().endswith((".xlsx", ".csv", ".md")) for item in deliverables) or inputs:
        task_class = "artifact_generator"
        interface_shape = "script"
    elif any(token in lowered for token in ("script", ".py")):
        task_class = "tool_or_cli"
        interface_shape = "script"
    elif any(token in lowered for token in ("cli", "command line")):
        task_class = "tool_or_cli"
        interface_shape = "cli"
    elif any(token in lowered for token in ("notebook", ".ipynb")):
        task_class = "tool_or_cli"
        interface_shape = "notebook"
    if not interface_shape:
        interface_shape = "script" if task_class in {"artifact_generator", "tool_or_cli"} else "markdown"
    required_features: List[str] = []
    if any(token in lowered for token in ("add", "list", "update", "export")):
        for token in ("add", "list", "update", "export"):
            if token in lowered:
                required_features.append(token)
    if any(token in lowered for token in ("dataset", "data loading", "preprocess")):
        required_features.append("dataset_loading")
    if any(token in lowered for token in ("train", "training", "loss", "epoch")):
        required_features.append("training_loop")
    if any(token in lowered for token in ("sample", "sampling", "generate", "inference")):
        required_features.append("sampling")
    if any(token in lowered for token in ("checkpoint", "weights", "save model")):
        required_features.append("checkpointing")
    if "readme" in lowered:
        required_features.append("readme")
    required_artifacts = list(deliverables)
    if not required_artifacts:
        if task_class == "web_app":
            required_artifacts = ["app.html"]
        elif task_class == "research_delivery":
            required_artifacts = ["research_delivery.md"]
        elif any(token in lowered for token in ("kaggle", "train", "training")):
            required_artifacts = ["train_pipeline.py"]
        else:
            required_artifacts = ["main.py"]
    return {
        "interface_shape": interface_shape,
        "review_policy": "export_directly",
        "deliverables": _clean_list(required_artifacts),
        "required_behaviors": _clean_list(required_features),
        "allowed_libs": [],
        "source_inputs": _clean_list(outline.get("inputs", [])),
        "artifact_formats": _clean_list(artifact_formats),
        "structure": {},
        "task_class": task_class,
    }


def _fallback_reasoning_packet(
    goal: str,
    *,
    requested_outcome: str,
    task_class_guess: str = "",
    codebase_path: str = "",
    local_artifacts: Iterable[str] | None = None,
) -> Dict[str, Any]:
    outline = _comm_child_outline(goal)
    artifacts = _clean_list(local_artifacts or outline.get("inputs", []))
    deliverables = _clean_list(outline.get("deliverables", []))
    knowns = []
    if artifacts:
        knowns.append(f"Referenced inputs: {', '.join(artifacts)}.")
    if deliverables:
        knowns.append(f"Explicit deliverables: {', '.join(deliverables)}.")
    unknowns = _clean_list(outline.get("unknowns", []))
    investigations: List[Dict[str, Any]] = []
    if artifacts:
        investigations.append(
            {
                "method": "artifact_inspection",
                "category": "local inputs",
                "prompt": "Inspect the referenced local artifacts for visible structure and constraints.",
                "why": "The parent should ground the request in the actual user-provided inputs before asking follow-up questions.",
            }
        )
    if codebase_path and os.path.isdir(codebase_path):
        investigations.append(
            {
                "method": "codebase_digest",
                "category": "existing codebase",
                "prompt": "Digest the referenced codebase to understand the current structure and reuse points.",
                "why": "Existing code should shape the next plan before new work is proposed.",
            }
        )
    core = topic_core(goal)
    if requested_outcome == "research_delivery":
        queries = [
            (f"{core} canonical papers survey", "Find the strongest sources first."),
            (f"{core} disagreements open problems", "Surface uncertainty before synthesis."),
            (f"{core} reading roadmap syllabus", "Ground the final deliverable structure."),
        ]
    else:
        queries = [
            (f"{core} implementation approach constraints", "Ground the build approach without assuming a canned template."),
            (f"{core} deliverables validation pitfalls", "Ground what outputs matter and how they should be checked."),
            (f"{core} example workflow tutorial", "Ground a realistic implementation path."),
        ]
    for index, (query, why) in enumerate(queries, start=1):
        investigations.append(
            {
                "method": "web_research",
                "category": f"web_research_{index}",
                "prompt": query[:220].strip(),
                "why": why,
            }
        )
    contract = _fallback_contract_hypothesis(goal, outline)
    explicit_surface = bool(_EXPLICIT_INTERFACE_RE.search(goal))
    explicit_deliverables = bool(deliverables or _EXPLICIT_DELIVERABLE_RE.search(goal))
    gate_decision = GATE_FAST_PATH_ALLOWED if requested_outcome == "build" and explicit_surface and explicit_deliverables and not artifacts else GATE_GROUNDING_REQUIRED
    open_decisions: List[Dict[str, Any]] = []
    if not deliverables:
        open_decisions.append(
            {
                "decision_key": "required_artifacts",
                "reason": "The parent still needs the concrete deliverable files or outputs before freezing the contract.",
                "recommended_default": "",
            }
        )
    if not explicit_surface:
        open_decisions.append(
            {
                "decision_key": "interface_shape",
                "reason": "The parent still needs the final software surface before freezing the contract.",
                "recommended_default": contract.get("interface_shape", ""),
            }
        )
    if requested_outcome == "build" and not list(contract.get("required_features") or []):
        open_decisions.append(
            {
                "decision_key": "required_features",
                "reason": "The parent still needs the core behaviors the deliverable must support.",
                "recommended_default": "",
            }
        )
    return {
        "gate_decision": gate_decision,
        "project_guess": project_guess(goal, task_class_guess=task_class_guess, outline=outline),
        "knowns": knowns,
        "unknowns": unknowns,
        "expected_questions": [item["decision_key"] for item in open_decisions],
        "investigations": investigations[:6],
        "execution_obligations": contract,
        "contract_hypothesis": contract,
        "open_decisions": open_decisions,
        "outline": outline,
    }


def collect_document_excerpts(
    paths: Iterable[str] | None,
    *,
    max_docs: int = 2,
    cap: int = 4000,
) -> List[Dict[str, Any]]:
    """Bounded excerpts of referenced local text documents for the parent's
    reasoning payload. The four-handout runs showed the planner never saw the
    handout body — it asked the user what the document said. Deterministic
    inclusion rule: existing text files only, first `cap` chars, at most
    `max_docs` documents; truncation is marked so the model knows."""
    out: List[Dict[str, Any]] = []
    for path in list(paths or []):
        if len(out) >= max_docs:
            break
        full = str(path or "")
        if not full or not os.path.isfile(full):
            continue
        if not full.lower().endswith((".md", ".markdown", ".txt", ".rst")):
            continue
        try:
            with open(full, encoding="utf-8", errors="replace") as fh:
                body = fh.read()
        except OSError:
            continue
        out.append({
            "name": os.path.basename(full),
            "excerpt": body[:cap],
            "truncated": len(body) > cap,
        })
    return out


def reason_about_goal(
    goal: str,
    *,
    requested_outcome: str,
    task_class_guess: str = "",
    codebase_path: str = "",
    local_artifacts: Iterable[str] | None = None,
    document_excerpts: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    """LLM reasoning packet + deterministic goal-scan seeding (Move 3A).

    The goal scan runs AFTER the packet is built (including both fallback
    paths) so seeded candidates can never mask an empty model packet, and the
    model's own investigations keep priority in the merged list."""
    packet = _reason_about_goal_packet(
        goal,
        requested_outcome=requested_outcome,
        task_class_guess=task_class_guess,
        codebase_path=codebase_path,
        local_artifacts=local_artifacts,
        document_excerpts=document_excerpts,
    )
    packet["investigations"] = merge_goal_scan_investigations(
        list(packet.get("investigations") or []),
        extract_api_candidates(goal),
    )
    # A1 (2026-06-13): also seed from referenced-document bodies, but only
    # where the document flags its own API reference as uncertain (the
    # chaos-ML "verify before depending on numpy's lyapunov_spectrum" class).
    # Merged AFTER goal-scan candidates; same dedupe by category + parse-target.
    doc_candidates: List[Any] = []
    for excerpt in list(document_excerpts or []):
        if isinstance(excerpt, dict):
            doc_candidates.extend(extract_doc_api_candidates(str(excerpt.get("excerpt", "") or "")))
    if doc_candidates:
        packet["investigations"] = merge_goal_scan_investigations(
            list(packet.get("investigations") or []),
            doc_candidates,
        )
    return packet


def _reason_about_goal_packet(
    goal: str,
    *,
    requested_outcome: str,
    task_class_guess: str = "",
    codebase_path: str = "",
    local_artifacts: Iterable[str] | None = None,
    document_excerpts: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    outline = _comm_child_outline(goal)
    artifacts = _clean_list(local_artifacts or outline.get("inputs", []))
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return _fallback_reasoning_packet(
            goal,
            requested_outcome=requested_outcome,
            task_class_guess=task_class_guess,
            codebase_path=codebase_path,
            local_artifacts=artifacts,
        )
    user = json.dumps(
        {
            "goal": str(goal or ""),
            "requested_outcome": requested_outcome,
            "task_class_guess": task_class_guess,
            "codebase_present": bool(codebase_path and os.path.isdir(codebase_path)),
            "local_artifacts": artifacts,
            "comm_child_outline": outline,
            # The four-handout finding: the planner never saw referenced
            # document bodies and asked the user what its own input said.
            # Bounded excerpts let execution_obligations.deliverables be REAL
            # proposals from the document (the user still confirms them).
            "referenced_documents": list(document_excerpts or []),
        },
        ensure_ascii=True,
    )
    packet = chat_json_with_parent(_PARENT_REASONING_SYSTEM, user, temperature=0.0, max_tokens=2200)
    investigations = list(packet.get("investigations") or [])
    if not packet or not investigations:
        return _fallback_reasoning_packet(
            goal,
            requested_outcome=requested_outcome,
            task_class_guess=task_class_guess,
            codebase_path=codebase_path,
            local_artifacts=artifacts,
        )
    packet["knowns"] = _clean_list(packet.get("knowns", []))
    packet["unknowns"] = _clean_list(packet.get("unknowns", []))
    packet["expected_questions"] = _clean_list(packet.get("expected_questions", []))
    packet["open_decisions"] = list(packet.get("open_decisions") or [])
    packet["execution_obligations"] = dict(packet.get("execution_obligations") or packet.get("contract_hypothesis") or {})
    packet["contract_hypothesis"] = dict(packet.get("contract_hypothesis") or packet.get("execution_obligations") or {})
    packet["outline"] = outline
    if not str(packet.get("project_guess", "") or "").strip():
        packet["project_guess"] = project_guess(goal, task_class_guess=task_class_guess, outline=outline)
    gate = str(packet.get("gate_decision", "") or "")
    if gate not in {GATE_FAST_PATH_ALLOWED, GATE_GROUNDING_REQUIRED, GATE_TASK_CLASS_AMBIGUOUS}:
        packet["gate_decision"] = GATE_GROUNDING_REQUIRED
    return packet


def source_quality_for_url(url: str) -> str:
    """Delegate to the canonical implementation in mercy_research_grounding.

    Kept here as a backward-compatible alias so callers that imported this
    name from mercy_parent_loop keep working. Single source of truth lives
    in mercy_research_grounding.source_quality_for_url.
    """
    return _canonical_source_quality_for_url(url)


def source_quality_rank(label: str) -> int:
    order = {
        "primary_paper": 5,
        "official_docs": 4,
        "author_page": 4,
        "course_notes_or_survey": 3,
        "blog": 2,
        "aggregator": 1,
    }
    return order.get(str(label or ""), 0)


def deterministic_gate_decision(
    goal: str,
    *,
    requested_outcome: str,
    task_class_guess: str = "",
    research_profile_guess: str = "",
    input_types: Iterable[str] | None = None,
    artifact_formats: Iterable[str] | None = None,
) -> Dict[str, Any]:
    text = str(goal or "")
    input_types = {str(item).strip().lower() for item in list(input_types or []) if str(item).strip()}
    artifact_formats = {str(item).strip().lower() for item in list(artifact_formats or []) if str(item).strip()}
    if requested_outcome == "research_delivery":
        return {"gate_decision": GATE_GROUNDING_REQUIRED, "reasons": ["research outcome requested"]}
    if local_artifact_references(text) or input_types.intersection({"image", "document", "file"}) or artifact_formats:
        return {"gate_decision": GATE_GROUNDING_REQUIRED, "reasons": ["grounding needed for external or local inputs"]}
    if _RESEARCH_RE.search(text) or _DOC_RE.search(text):
        return {"gate_decision": GATE_GROUNDING_REQUIRED, "reasons": ["grounding needed for evidence-heavy or document-linked request"]}
    explicit_files = _clean_list(match.group(1) for match in re.finditer(r"\b([\w./-]+\.(?:py|html|ipynb|md|json|csv|xlsx))\b", text, re.I))
    if explicit_files and _EXPLICIT_INTERFACE_RE.search(text) and _EXPLICIT_DELIVERABLE_RE.search(text):
        return {"gate_decision": GATE_FAST_PATH_ALLOWED, "reasons": ["explicit deliverables and software surface present"]}
    if explicit_files and _EXPLICIT_INTERFACE_RE.search(text):
        return {"gate_decision": GATE_GROUNDING_REQUIRED, "reasons": ["deliverables are named but the contract still needs grounding"]}
    return {"gate_decision": GATE_GROUNDING_REQUIRED, "reasons": ["parent should ground the request before freezing a contract"]}


def profiled_query_plan(goal: str, *, research_profile: str = "", requested_outcome: str = "build") -> List[Dict[str, Any]]:
    if requested_outcome == "build" and (research_profile == "research_delivery" or _RESEARCH_RE.search(str(goal or ""))):
        requested_outcome = "research_delivery"
    reasoning = _fallback_reasoning_packet(goal, requested_outcome=requested_outcome)
    queries: List[Dict[str, Any]] = []
    for item in list(reasoning.get("investigations") or []):
        if str(item.get("method", "") or "") != "web_research":
            continue
        queries.append(
            {
                "category": str(item.get("category", "") or ""),
                "query": str(item.get("prompt", "") or "")[:220].strip(),
                "why": str(item.get("why", "") or "").strip(),
            }
        )
    return queries[:6]


def research_summary_lines(research_items: Iterable[Dict[str, Any]]) -> List[str]:
    lines: List[str] = []
    for item in list(research_items or [])[:5]:
        category = str(item.get("research_category", "") or item.get("category", "") or "").strip()
        brief = " ".join(str(item.get("brief", "") or "").split())
        if category and brief:
            lines.append(f"{category}: {brief}")
        elif brief:
            lines.append(brief)
    return lines


def grounding_investigations(
    goal: str,
    *,
    research_profile: str = "",
    codebase_path: str = "",
    local_artifacts: Iterable[str] | None = None,
) -> List[Dict[str, Any]]:
    reasoning = reason_about_goal(
        goal,
        requested_outcome="build",
        codebase_path=codebase_path,
        local_artifacts=local_artifacts,
        task_class_guess="",
    )
    out: List[GroundingInvestigation] = []
    for index, item in enumerate(list(reasoning.get("investigations") or []), start=1):
        out.append(
            GroundingInvestigation(
                investigation_id=f"{str(item.get('method', '') or 'investigation')}_{index:02d}",
                method=str(item.get("method", "") or "parent_judgement"),
                category=str(item.get("category", "") or ""),
                prompt=str(item.get("prompt", "") or ""),
                why=str(item.get("why", "") or ""),
            )
        )
    return [item.as_dict() for item in out]


def build_grounding_preview_payload(
    goal: str,
    *,
    requested_outcome: str,
    task_class_guess: str,
    research_profile: str = "",
    gate_decision: str,
    codebase_path: str = "",
    local_artifacts: Iterable[str] | None = None,
    document_excerpts: List[Dict[str, Any]] | None = None,
    knowns: Iterable[str] | None = None,
    unknowns: Iterable[str] | None = None,
    expected_questions: Iterable[str] | None = None,
) -> Dict[str, Any]:
    reasoning = reason_about_goal(
        goal,
        requested_outcome=requested_outcome,
        task_class_guess=task_class_guess,
        codebase_path=codebase_path,
        local_artifacts=local_artifacts,
        document_excerpts=document_excerpts,
    )
    investigations = []
    for index, item in enumerate(list(reasoning.get("investigations") or []), start=1):
        investigations.append(
            {
                "investigation_id": f"{str(item.get('method', '') or 'investigation')}_{index:02d}",
                "method": str(item.get("method", "") or "parent_judgement"),
                "category": str(item.get("category", "") or ""),
                "prompt": str(item.get("prompt", "") or ""),
                "why": str(item.get("why", "") or ""),
                # Carried so downstream consumers (gap formation, the probe
                # phase) can tell deterministic goal-scan seeds from model items.
                "seeded_by": str(item.get("seeded_by", "") or ""),
            }
        )
    return {
        "phase": PHASE_GROUNDING_PREVIEW,
        "requested_outcome": requested_outcome,
        "gate_decision": str(reasoning.get("gate_decision", "") or gate_decision or GATE_GROUNDING_REQUIRED),
        "project_guess": str(reasoning.get("project_guess", "") or project_guess(goal, task_class_guess=task_class_guess)),
        "knowns": _clean_list(list(knowns or []) + list(reasoning.get("knowns") or [])),
        "unknowns": _clean_list(list(unknowns or []) + list(reasoning.get("unknowns") or [])),
        "investigations": investigations,
        "expected_questions": _clean_list(list(expected_questions or []) + list(reasoning.get("expected_questions") or [])),
        "why_grounding_is_needed": "The parent wants to ground the request before asking clarifying questions or freezing a contract.",
        "query_rewrites": [item["prompt"] for item in investigations if item.get("method") == "web_research"],
        "research_profile": str(research_profile or reasoning.get("research_profile", "") or ""),
        "execution_obligations": dict(reasoning.get("execution_obligations") or reasoning.get("contract_hypothesis") or {}),
        "contract_hypothesis": dict(reasoning.get("contract_hypothesis") or reasoning.get("execution_obligations") or {}),
        "open_decisions": list(reasoning.get("open_decisions") or []),
        "comm_child_outline": dict(reasoning.get("outline") or {}),
    }


def _decision_label(field_name: str) -> str:
    labels = {
        "output_format": "the exact output format",
        "required_columns": "the exact output structure",
        "required_artifacts": "the concrete deliverable files or outputs",
        "required_features": "the core behaviors the deliverable must support",
        "interface_shape": "the software surface",
        "review_step": "the review policy",
        "source_artifacts": "the source inputs Mercy should treat as authoritative",
        "input_type": "the real source inputs",
        "task_class": "the project class",
    }
    return labels.get(str(field_name), str(field_name).replace("_", " "))


def _recommended_default(field_name: str, *, spec: Dict[str, Any], goal: str, decision: Dict[str, Any] | None = None) -> Any:
    decision = dict(decision or {})
    if decision.get("recommended_default") not in ("", [], None):
        return decision.get("recommended_default")
    if field_name == "output_format":
        formats = list(spec.get("artifact_formats") or [])
        return formats[0] if formats else "xlsx"
    if field_name == "required_artifacts":
        artifacts = list(spec.get("required_artifacts") or spec.get("exact_filenames") or [])
        return ", ".join(artifacts[:4]) if artifacts else ""
    if field_name == "required_features":
        features = list(spec.get("required_features") or [])
        return ", ".join(features[:6]) if features else ""
    if field_name == "interface_shape":
        return str(spec.get("interface_shape", "") or "script")
    return ""


def _field_hint(field_name: str, *, spec: Dict[str, Any], research_items: List[Dict[str, Any]], decision: Dict[str, Any] | None = None) -> str:
    decision = dict(decision or {})
    if str(decision.get("reason", "") or "").strip():
        return str(decision.get("reason", "") or "").strip()
    if field_name == "output_format":
        formats = [str(item).upper() for item in list(spec.get("artifact_formats") or []) if str(item).strip()]
        if formats:
            return f"Current grounded output guess: {', '.join(formats)}."
    if field_name == "required_artifacts":
        artifacts = list(spec.get("required_artifacts") or spec.get("exact_filenames") or [])
        if artifacts:
            return f"Current grounded deliverable guess: {', '.join(str(item) for item in artifacts[:4])}."
    if field_name == "required_features":
        features = list(spec.get("required_features") or [])
        if features:
            return f"Current grounded behavior guess: {', '.join(str(item) for item in features[:6])}."
    if field_name == "required_columns":
        labels = list(spec.get("required_row_labels") or [])
        if labels:
            preview = ", ".join(labels[:6])
            if len(labels) > 6:
                preview += ", ..."
            return f"Local inspection already found candidate labels or structure: {preview}."
    if research_items:
        brief = str(research_items[0].get("brief", "") or "").strip()
        if brief:
            return brief[:240]
    return ""


def _seeded_brief_token_grounded(category: str, item: Dict[str, Any]) -> bool:
    """Deterministic grounding check for a goal-scan-seeded category's brief.

    True iff the attribute's final token (e.g. "parse_strict" from
    "api_existence::json.parse_strict") literally appears in the retained
    SOURCE material — fetched-page extracts or search snippets — case-
    insensitively. The model-written brief and key_points are deliberately
    NOT searched: they are the prose under suspicion, not evidence.
    No material retained -> not grounded (honest default)."""
    target = category.split("::", 1)[-1]
    token = target.rsplit(".", 1)[-1].strip().lower()
    if not token:
        return False
    pieces: List[str] = []
    for entry in list(item.get("extracts") or []):
        if isinstance(entry, dict):
            pieces.append(str(entry.get("extract", "") or ""))
        else:
            pieces.append(str(entry or ""))
    for entry in list(item.get("snippets") or []):
        pieces.append(str(entry or ""))
    material = " ".join(pieces).lower()
    return bool(material) and token in material


def build_knowledge_brief(
    goal: str,
    *,
    requested_outcome: str,
    research_profile: str,
    spec: Dict[str, Any],
    discovery: Dict[str, Any],
    gathered: Dict[str, Any],
    missing_fields: Iterable[str],
) -> Dict[str, Any]:
    research_items = list(gathered.get("research") or [])
    reasoning_plan = dict(gathered.get("reasoning_plan") or {})
    plan_investigations = list(reasoning_plan.get("investigations") or [])
    categories = _clean_list(
        [str(item.get("category", "") or "").strip() for item in plan_investigations]
        + [str(item.get("research_category", "") or item.get("category", "") or "").strip() for item in research_items]
    )
    # The investigation prompt is the canonical question text for a category.
    # Without this fallback, a category that got NO research coverage produced a
    # blocking gap with question="" — which silently starved every downstream
    # consumer that classifies gaps by their question (the pre-experiment probe
    # router routes empty questions to needs_user, so nothing was ever probed).
    investigation_questions: Dict[str, str] = {}
    for item in plan_investigations:
        category = str(item.get("category", "") or "").strip()
        prompt = str(item.get("prompt", "") or "").strip()
        if category and prompt and category not in investigation_questions:
            investigation_questions[category] = prompt
    # Goal-scan-seeded categories get probe-first authority: their gap ALWAYS
    # survives to the probe phase regardless of brief presence or sufficiency.
    # A research child can hallucinate prose about a nonexistent API; the probe
    # is a deterministic run whose OBSERVED finding outranks any brief at
    # freeze, so for these categories research never gets to mask the question.
    seeded_categories = {
        str(item.get("category", "") or "").strip()
        for item in plan_investigations
        if str(item.get("seeded_by", "") or "") == GOAL_SCAN_SEEDED_BY
        and str(item.get("category", "") or "").strip()
    }
    evidence_by_category: Dict[str, Dict[str, Any]] = {}
    source_manifest: List[Dict[str, Any]] = list(gathered.get("actual_sources") or [])
    source_quality_scores: Dict[str, str] = {}
    known_facts: List[str] = []
    unsupported_claims: List[str] = []
    recommended_defaults: Dict[str, Any] = {}
    blocking_gaps: List[Dict[str, Any]] = []
    open_decisions: List[Dict[str, Any]] = []

    for item in research_items:
        category = str(item.get("research_category", "") or item.get("category", "") or "").strip() or "ungrouped"
        urls = _clean_list(list(item.get("sources") or []))
        fetched_urls = _clean_list(list(item.get("fetched_urls") or []))
        quality = {url: source_quality_for_url(url) for url in urls}
        source_quality_scores.update(quality)
        quality_counts = {"high": 0, "medium": 0, "low": 0}
        for label in quality.values():
            rank = source_quality_rank(label)
            if rank >= 4:
                quality_counts["high"] += 1
            elif rank >= 3:
                quality_counts["medium"] += 1
            else:
                quality_counts["low"] += 1
        sufficiency = str(item.get("sufficiency", "") or "failed")
        if quality_counts["high"] >= 1 or quality_counts["medium"] >= 2:
            sufficiency = "sufficient"
        elif urls or fetched_urls:
            sufficiency = "thin"
        else:
            sufficiency = "failed"
        evidence_by_category[category] = {
            "question": str(item.get("question", "") or ""),
            "brief": str(item.get("brief", "") or "").strip(),
            "urls": urls,
            "fetched_urls": fetched_urls,
            "fetch_failures": list(item.get("fetch_failures") or []),
            "evidence_level": str(item.get("evidence_level", "") or "snippet_only"),
            "sufficiency": sufficiency,
            "source_quality": quality,
        }
        brief = str(item.get("brief", "") or "").strip()
        if brief and sufficiency == "sufficient":
            # Token-grounding gate for goal-scan-seeded categories: the brief
            # is the model's own prose, so it may enter known_facts only if the
            # attribute token literally appears in retained SOURCE material
            # (snippets/extracts) — never on the strength of the prose itself.
            if category in seeded_categories and not _seeded_brief_token_grounded(category, item):
                unsupported_claims.append(f"{category}: {brief}")
            else:
                known_facts.append(f"{category}: {brief}")
        elif brief:
            unsupported_claims.append(f"{category}: {brief}")

    for category in categories:
        evidence = evidence_by_category.get(category)
        if category not in seeded_categories:
            # Probe-first authority: a seeded category's gap ALWAYS survives —
            # the probe runs and its OBSERVED finding dominates any brief.
            if requested_outcome != "research_delivery" and evidence and evidence.get("brief"):
                continue
            if evidence and evidence.get("sufficiency") == "sufficient":
                continue
        blocking_gaps.append(
            {
                "category": category,
                "reason": "insufficient evidence",
                "question": str((evidence or {}).get("question", "") or "")
                or investigation_questions.get(category, ""),
            }
        )

    research_lines = research_summary_lines(research_items)
    missing = _clean_list(missing_fields)
    decisions_by_key = {
        str(item.get("decision_key", "") or ""): dict(item)
        for item in list(reasoning_plan.get("open_decisions") or [])
        if str(item.get("decision_key", "") or "").strip()
    }
    for field_name in missing:
        decision = decisions_by_key.get(field_name, {})
        evidence_refs = _clean_list(decision.get("evidence_refs", []))
        gap_refs = _clean_list(decision.get("gap_refs", []))
        if not evidence_refs and not gap_refs:
            for category in categories:
                evidence = evidence_by_category.get(category)
                if evidence and evidence.get("brief"):
                    evidence_refs.append(category)
                if not evidence or evidence.get("sufficiency") != "sufficient":
                    gap_refs.append(category)
        default = _recommended_default(field_name, spec=spec, goal=goal, decision=decision)
        if default not in ("", [], None):
            recommended_defaults[field_name] = default
        open_decisions.append(
            {
                "decision_key": field_name,
                "reason": str(decision.get("reason", "") or f"The parent still needs {_decision_label(field_name)} before freezing the contract."),
                "evidence_refs": evidence_refs[:3],
                "gap_refs": gap_refs[:3],
                "recommended_default": default,
                "field_specific_hint": _field_hint(field_name, spec=spec, research_items=research_items, decision=decision),
                "why_this_question_is_needed": f"The parent needs {_decision_label(field_name)} to freeze the build or research contract safely.",
            }
        )

    # Substantive clarification (2026-06-11 eval finding): an underspecified
    # build goal produced ONLY workflow questions (format? interface?), got
    # auto-answered, and built junk. Deterministic gate: a build goal with NO
    # concrete deliverables, filenames, or behaviors cannot freeze an honest
    # contract — Mercy must ask what the thing should DO. The question text
    # may come from the model's own expected_questions (capability addressed
    # to a human), but the DECISION to ask is deterministic, and the questions
    # carry no default so nothing can auto-answer past them.
    goal_is_concrete = bool(
        _clean_list(list(spec.get("required_artifacts") or []))
        or _clean_list(list(spec.get("exact_filenames") or []))
        or _clean_list(list(spec.get("required_features") or []))
    )
    if requested_outcome == "build" and not goal_is_concrete:
        substantive_questions = _clean_list(list(reasoning_plan.get("expected_questions") or []))[:2] or [
            "What should this actually do? Describe the inputs it takes, the outputs it "
            "must produce, and the core behaviors that would make it done."
        ]
        for index, question_text in enumerate(substantive_questions, start=1):
            open_decisions.append({
                "decision_key": f"substantive::{index:02d}",
                "reason": question_text,
                "why_this_question_is_needed": (
                    "The goal names no concrete deliverables, filenames, or behaviors - "
                    "Mercy cannot freeze an honest contract without knowing what the "
                    "thing should DO."
                ),
                "field_specific_hint": "",
                "recommended_default": "",
                "substantive": True,
                "evidence_refs": [],
                "gap_refs": ["goal_underspecified"],  # the goal itself is the gap
            })

    return {
        "known_facts": _clean_list(known_facts),
        "evidence_by_category": evidence_by_category,
        "unsupported_claims": _clean_list(unsupported_claims),
        "recommended_defaults": recommended_defaults,
        "open_decisions": open_decisions,
        "blocking_gaps": blocking_gaps,
        "source_manifest": source_manifest,
        "source_quality_scores": source_quality_scores,
        "learned_summary": research_lines,
        "research_profile": "",
        "execution_obligations": dict(reasoning_plan.get("execution_obligations") or reasoning_plan.get("contract_hypothesis") or {}),
        "contract_hypothesis": dict(reasoning_plan.get("contract_hypothesis") or reasoning_plan.get("execution_obligations") or {}),
        "comm_child_outline": dict(reasoning_plan.get("outline") or {}),
    }


# A3: preference fields eligible for cross-run reuse + their canonical values
# (hardcoded here to avoid a circular import with mercy_stage4_intake, which
# imports this module). Mirrors intake._FIELD_CANONICAL_VALUES for these two.
_PREFERENCE_FIELD_VALUES = {
    "interface_shape": frozenset({"web_app", "notebook", "cli", "script", "library", "documents"}),
    "review_step": frozenset({"required", "export_directly"}),
}


def clarification_prompts_from_brief(
    spec: Dict[str, Any],
    *,
    knowledge_brief: Dict[str, Any],
    missing_fields: Iterable[str],
    global_preferences: Dict[str, Any] | None = None,
) -> List[Dict[str, Any]]:
    prompts = {
        "input_type": "What kinds of real source inputs must this software accept? For example: photo, image, PDF, document file, or text prompt.",
        "output_format": "What exact output format do you want? For example: XLSX, CSV, Markdown, or HTML.",
        "required_columns": "What exact output structure must exist in the result? For example: required columns, row labels, sections, or fields.",
        "required_artifacts": "What concrete deliverables should Mercy produce first? For example: exact file names, notebook, script, README, report, or exported artifact files.",
        "required_features": "What core behaviors must the deliverable support before you would consider it done?",
        "interface_shape": "What should Mercy build: a CLI tool, a plain script, a web app, a reusable module/library, or a set of documents (markdown/data files)?",
        "review_step": "Should the software export directly, or should there be a review/approval step first?",
        "task_class": "Should this be treated as an artifact generator, a CLI/tool, a web app, or a research delivery task?",
        "source_artifacts": "Which existing local files, datasets, or source artifacts should Mercy treat as authoritative inputs?",
    }
    decisions = {
        str(item.get("decision_key", "") or ""): dict(item)
        for item in list(knowledge_brief.get("open_decisions") or [])
        if str(item.get("decision_key", "") or "").strip()
    }
    out: List[Dict[str, Any]] = []
    for field_name in _clean_list(missing_fields):
        decision = decisions.get(field_name, {})
        substantive_deliverable_default: List[str] | None = None
        if field_name.startswith("dead_api::"):
            subject = field_name.split("::", 1)[1]
            question_text = (
                f"A deterministic probe observed that {subject} does NOT exist, but the goal "
                "depends on it. How should Mercy proceed - use a different API or approach "
                "(say which), or revise the goal?"
            )
        elif field_name.startswith("substantive::"):
            # The decision's reason IS the substantive question text.
            question_text = str(decision.get("reason", "") or
                                "What should this actually do - inputs, outputs, core behaviors?")
            # A2 (2026-06-13): answer-from-evidence. If this substantive question
            # asks WHICH deliverables (not their FORMAT) and Mercy's own proposal
            # already lists them, render confirm-or-correct instead of open-asking
            # — the "ask what its own proposal already answered" class.
            _ql = question_text.lower()
            _is_deliverable_list_q = (
                ("deliverable" in _ql or "recommend" in _ql)
                and ("first" in _ql or "produce" in _ql or "priorit" in _ql or "recommend" in _ql)
                and "format" not in _ql and "structure" not in _ql
            )
            _substantive_proposal = [
                str(item) for item in list(spec.get("proposed_deliverables") or []) if str(item).strip()
            ]
            if _is_deliverable_list_q and _substantive_proposal:
                question_text = (
                    question_text
                    + " Mercy's reading from the source: " + ", ".join(_substantive_proposal)
                    + " - confirm or correct."
                )
                substantive_deliverable_default = _substantive_proposal
        elif field_name == "required_artifacts" and list(spec.get("proposed_deliverables") or []):
            proposal = [str(item) for item in spec.get("proposed_deliverables") or [] if str(item).strip()]
            question_text = (
                prompts.get(field_name, "What concrete deliverables should Mercy produce?")
                + " Mercy plans to produce: " + ", ".join(proposal) + " - confirm or correct."
            )
        elif any(
            isinstance(p, dict) and p.get("field") == field_name and str(p.get("interpretation", "") or "")
            for p in list(spec.get("pending_confirmations") or [])
        ):
            pending = next(p for p in spec.get("pending_confirmations")
                           if isinstance(p, dict) and p.get("field") == field_name)
            question_text = (
                f"You said: '{pending.get('raw', '')}'. I read that as "
                f"{field_name}={pending.get('interpretation', '')} - confirm or correct."
            )
        else:
            question_text = prompts.get(field_name, f"What should Mercy decide about {field_name.replace('_', ' ')}?")
        recommended_default = decision.get("recommended_default")
        if field_name == "required_artifacts" and not recommended_default:
            recommended_default = [
                str(item) for item in list(spec.get("proposed_deliverables") or []) if str(item).strip()
            ] or None
        if substantive_deliverable_default and not recommended_default:
            # A2: a deliverable-list substantive question carries the proposal
            # as its confirm-or-correct default (parallel to required_artifacts).
            recommended_default = substantive_deliverable_default
        if not recommended_default:
            pending_entry = next(
                (p for p in list(spec.get("pending_confirmations") or [])
                 if isinstance(p, dict) and p.get("field") == field_name
                 and str(p.get("interpretation", "") or "")),
                None,
            )
            if pending_entry:
                recommended_default = str(pending_entry["interpretation"])
        # A3 (2026-06-13): prefill a preference field from a stored global
        # preference (confirm-or-correct, never silent). Skipped if a stronger
        # default — proposal or pending interpretation — is already present.
        if not recommended_default and field_name in _PREFERENCE_FIELD_VALUES:
            stored = str((global_preferences or {}).get(field_name, "") or "").strip()
            if stored in _PREFERENCE_FIELD_VALUES[field_name]:
                recommended_default = stored
                question_text = (
                    f"{question_text} (Last time you chose '{stored}' — confirm or correct.)"
                )
        prompt = {
            "id": field_name,
            "field": field_name,
            "question": question_text,
            "current_value": spec.get(field_name, spec.get(f"{field_name}s", "")),
            "decision_key": field_name,
            "why_this_question_is_needed": str(decision.get("why_this_question_is_needed", "") or "").strip(),
            "recommended_default": recommended_default,
            "field_specific_hint": str(decision.get("field_specific_hint", "") or "").strip(),
            "help_text": str(decision.get("field_specific_hint", "") or "").strip(),
            "evidence_refs": list(decision.get("evidence_refs") or []),
            "gap_refs": list(decision.get("gap_refs") or []),
        }
        out.append(prompt)
    return out


def obligation_signature(contract: Dict[str, Any]) -> str:
    normalized = normalize_execution_obligations(contract)
    artifacts = [
        str(path).strip().lower()
        for path in list(normalized.get("deliverables") or normalized.get("required_artifacts") or [])
        if str(path).strip()
    ]
    behaviors = {
        str(item).strip().lower()
        for item in list(normalized.get("required_behaviors") or normalized.get("required_features") or [])
        if str(item).strip()
    }
    structure = dict(normalized.get("structure") or {})
    has_document_signal = bool(
        any(path.endswith(".md") and os.path.basename(path).lower() != "readme.md" for path in artifacts)
        and (
            structure.get("min_word_count")
            or structure.get("required_headings")
            or structure.get("citation_style")
            or structure.get("requires_bibliography")
            or ({"headings", "inline_citations", "bibliography"} & behaviors)
        )
    )
    if any(path.endswith(".html") for path in artifacts):
        return "html_obligations"
    if any(path.endswith(".xlsx") for path in artifacts):
        return "spreadsheet_obligations"
    if has_document_signal:
        return "document_obligations"
    if any(path.endswith(".py") or path.endswith(".ipynb") for path in artifacts):
        return "software_obligations"
    if str(normalized.get("task_class", "") or "").strip().lower() == "research_delivery":
        return "research_obligations"
    return ""


def contract_profile_subtype(contract: Dict[str, Any]) -> str:
    return obligation_signature(contract)


def validation_requirements_from_contract(contract: Dict[str, Any]) -> List[str]:
    subtype = obligation_signature(contract)
    if subtype == "software_obligations":
        return ["deliverables_exist", "obligation_scaffold_match", "witness_commands_frozen"]
    if subtype == "spreadsheet_obligations":
        return ["artifact_exists", "worksheet_structure_verified", "obligation_scaffold_match"]
    if subtype == "document_obligations":
        return ["artifact_exists", "document_requirements_verified", "obligation_scaffold_match"]
    if subtype == "html_obligations":
        return ["artifact_exists", "static_web_checks", "obligation_scaffold_match"]
    if subtype == "research_obligations":
        return ["structured_research_delivery"]
    return ["obligation_scaffold_match"]


def frozen_execution_contract(contract: Dict[str, Any]) -> Dict[str, Any]:
    frozen = normalize_execution_obligations(contract)
    frozen.pop("profile_subtype", None)
    frozen["validation_requirements"] = validation_requirements_from_contract(frozen)
    frozen["frozen"] = True
    return frozen


def scaffold_matches_frozen_contract(frozen_contract: Dict[str, Any], scaffold_meta: Dict[str, Any]) -> bool:
    deliverables = {
        str(path).strip()
        for path in list(frozen_contract.get("deliverables") or frozen_contract.get("required_artifacts") or [])
        if str(path).strip()
    }
    scaffold_paths = {
        str(path).strip()
        for path in list(scaffold_meta.get("artifact_paths") or [])
        if str(path).strip()
    }
    artifact_path = str(scaffold_meta.get("artifact_path", "") or "").strip()
    if artifact_path:
        scaffold_paths.add(artifact_path)
    if not deliverables or not scaffold_paths:
        return True
    return scaffold_paths.issubset(deliverables)


def build_contract_revision_request(
    old_contract: Dict[str, Any],
    proposed_contract: Dict[str, Any],
    *,
    reason: str,
) -> Dict[str, Any]:
    diff_lines: List[str] = []
    keys = sorted(set(old_contract) | set(proposed_contract))
    for key in keys:
        old_value = old_contract.get(key)
        new_value = proposed_contract.get(key)
        if old_value != new_value:
            diff_lines.append(f"{key}: {old_value!r} -> {new_value!r}")
    return {
        "phase": PHASE_CONTRACT_REVISION_REQUEST,
        "reason": str(reason or "").strip(),
        "old_contract": dict(old_contract or {}),
        "proposed_contract": dict(proposed_contract or {}),
        "diff_summary": diff_lines,
    }
