"""Deterministic Stage 4 planning from generic execution obligations."""

from __future__ import annotations

import math
import os
import re
from typing import Any, Dict, List

# Bet D (Move 4): one child owning many files exceeds per-call output capacity
# (the held-out 7-file build emitted 1 file; the repair worker timed out
# re-emitting everything). Above the threshold, deliverables split into
# dependency-ordered children; the wave scheduler turns depends_on into waves
# and repair stays per-child. At or below the threshold the single-child plan
# is byte-identical to the pre-split behavior (the verified lanes' mixed
# code+data contracts must never split).
SPLIT_THRESHOLD = 3
MAX_PLAN_CHILDREN = 5

_FOUNDATION_DOC_RE = re.compile(r"(schema|taxonomy|guideline|brief|readme)", re.IGNORECASE)


def _clean_list(items: List[Any]) -> List[str]:
    out: List[str] = []
    seen: set[str] = set()
    for item in items:
        text = str(item or "").strip()
        if text and text not in seen:
            seen.add(text)
            out.append(text)
    return out


def _deliverables(obligations: Dict[str, Any]) -> List[str]:
    return _clean_list(list(obligations.get("deliverables") or obligations.get("required_artifacts") or []))


def _behaviors(obligations: Dict[str, Any]) -> List[str]:
    return _clean_list(list(obligations.get("required_behaviors") or obligations.get("required_features") or []))


def _source_inputs(obligations: Dict[str, Any]) -> List[str]:
    return _clean_list(list(obligations.get("source_inputs") or obligations.get("source_artifacts") or []))


def _allowed_libs(obligations: Dict[str, Any]) -> List[str]:
    return _clean_list(list(obligations.get("allowed_libs") or []))


def _primary_builder_path(deliverables: List[str], interface_shape: str) -> str:
    if interface_shape == "web_app":
        html = next((path for path in deliverables if path.lower().endswith(".html")), "")
        if html:
            return html
    py = next((path for path in deliverables if path.lower().endswith(".py")), "")
    if py:
        return py
    ipynb = next((path for path in deliverables if path.lower().endswith(".ipynb")), "")
    if ipynb:
        return ipynb
    md = next((path for path in deliverables if path.lower().endswith(".md")), "")
    if md:
        return md
    return deliverables[0] if deliverables else "main.py"


def _group_deliverables(deliverables: List[str]) -> List[Dict[str, Any]]:
    """Deterministic grouping: foundation docs first (schema/taxonomy/
    guidelines/brief/readme), remaining docs packed ~2 per child, data files
    (.jsonl/.csv) as one child depending on the foundation child, code
    (.py/.ipynb) as one child depending on the data child. Capped at
    MAX_PLAN_CHILDREN by packing docs denser when needed."""
    data = [d for d in deliverables if d.lower().endswith((".jsonl", ".csv"))]
    code = [d for d in deliverables if d.lower().endswith((".py", ".ipynb"))]
    docs = [d for d in deliverables if d not in data and d not in code]
    foundation = [d for d in docs if _FOUNDATION_DOC_RE.search(os.path.basename(d))]
    ordered_docs = foundation + [d for d in docs if d not in foundation]

    groups: List[Dict[str, Any]] = []
    if ordered_docs:
        doc_budget = max(1, MAX_PLAN_CHILDREN - (1 if data else 0) - (1 if code else 0))
        n_children = min(doc_budget, max(1, math.ceil(len(ordered_docs) / 2)))
        size = math.ceil(len(ordered_docs) / n_children)
        for index in range(n_children):
            files = ordered_docs[index * size:(index + 1) * size]
            if files:
                groups.append({
                    "id": f"document_builder_{index + 1:02d}",
                    "role": "document_builder",
                    "files": files,
                    "depends_on": [],
                })
    anchor = groups[0]["id"] if groups else ""
    data_anchor = anchor
    if data:
        groups.append({
            "id": "data_builder",
            "role": "document_builder",
            "files": data,
            "depends_on": [anchor] if anchor else [],
        })
        data_anchor = "data_builder"
    if code:
        groups.append({
            "id": "code_builder",
            "role": "implementation_builder",
            "files": code,
            "depends_on": [data_anchor] if data_anchor else [],
        })
    return groups


def _split_child_task(
    files: List[str],
    earlier_files: List[str],
    behaviors: List[str],
    source_inputs: List[str],
    allowed_libs: List[str],
    interface_shape: str,
) -> str:
    lines = [
        "Use the parent-owned execution obligations in `.mercy_acceptance/contract_manifest.json` as the authority.",
        "Do not create unrelated files.",
        "This worker owns ONLY these deliverables - emit complete final contents for each:",
    ]
    lines.extend(f"- {path}" for path in files)
    if earlier_files:
        lines.append(
            "Files produced earlier in this build exist in the workspace - read them; "
            "do not recreate or modify them:"
        )
        lines.extend(f"- {path}" for path in earlier_files)
    if behaviors:
        lines.append("Required behaviors (for the build as a whole):")
        lines.extend(f"- {behavior}" for behavior in behaviors)
    if source_inputs:
        lines.append("Authoritative source inputs:")
        lines.extend(f"- {path}" for path in source_inputs)
    if allowed_libs:
        lines.append("Allowed implementation libraries:")
        lines.extend(f"- {lib}" for lib in allowed_libs)
    if interface_shape == "documents":
        lines.extend([
            "Markdown files need real headings and substantive body text - never placeholders.",
            "JSONL files need exactly one JSON object per line.",
        ])
    return "\n".join(lines)


def build_contract_plan(goal: str, contract: Dict[str, Any]) -> Dict[str, Any]:
    deliverables = _deliverables(contract)
    behaviors = _behaviors(contract)
    source_inputs = _source_inputs(contract)
    allowed_libs = _allowed_libs(contract)
    interface_shape = str(contract.get("interface_shape", "") or "").strip().lower()

    if len(deliverables) > SPLIT_THRESHOLD:
        groups = _group_deliverables(deliverables)
        if len(groups) >= 2:
            children: List[Dict[str, Any]] = []
            produced_so_far: List[str] = []
            forbidden_base = (
                ["README.md", "test_template.py"]
                if not any(path.lower() == "readme.md" for path in deliverables)
                else ["test_template.py"]
            )
            for group in groups:
                children.append({
                    "id": group["id"],
                    "role": group["role"],
                    "task": _split_child_task(
                        group["files"], list(produced_so_far), behaviors,
                        source_inputs, allowed_libs, interface_shape,
                    ),
                    "depends_on": list(group["depends_on"]),
                    "expected_output": ", ".join(group["files"]),
                    "mode": "build",
                    "owned_paths": list(group["files"]),
                    "required_outputs": list(group["files"]),
                    "forbidden_stale_paths": list(forbidden_base),
                })
                produced_so_far.extend(group["files"])
            return {
                "rationale": (
                    f"Split {len(deliverables)} deliverables across {len(children)} "
                    "dependency-ordered workers so each child's output stays within "
                    "per-call capacity and repair stays file-scoped."
                ),
                "children": children,
                "validation": [],
                "acceptance": [],
            }
    primary_path = _primary_builder_path(deliverables, interface_shape)
    if interface_shape == "documents":
        role = "document_builder"
    elif primary_path.lower().endswith(".html"):
        role = "web_builder"
    else:
        role = "implementation_builder"

    task_lines = [
        f"Build the requested deliverables rooted at `{primary_path}`.",
        "Use the parent-owned execution obligations in `.mercy_acceptance/contract_manifest.json` as the authority.",
        "Do not create unrelated files.",
    ]
    if interface_shape == "documents":
        task_lines.extend([
            "These deliverables are DOCUMENTS and DATA FILES: emit complete final file contents, never placeholders.",
            "Markdown files need real headings and substantive body text.",
            "JSONL files need exactly one JSON object per line.",
            "Do not write code unless a .py file is explicitly named as a deliverable.",
        ])
    if deliverables:
        task_lines.append("Required deliverables:")
        task_lines.extend(f"- {path}" for path in deliverables)
    if behaviors:
        task_lines.append("Required behaviors:")
        task_lines.extend(f"- {behavior}" for behavior in behaviors)
    if source_inputs:
        task_lines.append("Authoritative source inputs:")
        task_lines.extend(f"- {path}" for path in source_inputs)
    if allowed_libs:
        task_lines.append("Allowed implementation libraries:")
        task_lines.extend(f"- {lib}" for lib in allowed_libs)
    if interface_shape:
        task_lines.append(f"Software surface: {interface_shape}")

    expected_output = ", ".join(deliverables) if deliverables else "requested deliverables"
    return {
        "rationale": "Use one parent-constrained implementation child and keep the plan grounded in explicit deliverables and behaviors.",
        "children": [
            {
                "id": role,
                "role": role,
                "task": "\n".join(task_lines),
                "depends_on": [],
                "expected_output": expected_output,
                "mode": "build",
                "owned_paths": deliverables or [primary_path],
                "required_outputs": deliverables or [primary_path],
                "forbidden_stale_paths": ["README.md", "test_template.py"] if not any(path.lower() == "readme.md" for path in deliverables) else ["test_template.py"],
            }
        ],
        "validation": [],
        "acceptance": [],
    }
