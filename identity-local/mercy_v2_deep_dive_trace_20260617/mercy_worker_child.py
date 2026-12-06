#!/usr/bin/env python3
"""Single-purpose Stage 4 worker subprocess.

The worker receives one JSON request on stdin, works only inside its sandbox,
returns one JSON result on stdout, and exits. It never writes durable parent
state directly.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict, List

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from mercy_agent import Workspace, run_executor  # noqa: E402
import mercy_code_digest as mcd  # noqa: E402


def _snapshot(workspace: Workspace) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for rel in workspace.list_files():
        body = workspace.read(rel)
        out[rel] = body if body is not None else "<unreadable>"
    return out


def _diff(before: Dict[str, str], after: Dict[str, str]) -> Dict[str, List[str]]:
    before_keys = set(before)
    after_keys = set(after)
    written = sorted(
        key for key in after_keys
        if key not in before_keys or before.get(key) != after.get(key)
    )
    deleted = sorted(before_keys - after_keys)
    return {"written": written, "deleted": deleted}


def _memory_lines(bindings: List[Dict[str, Any]]) -> str:
    active = [
        item for item in bindings
        if item.get("conflict_status") == "ACTIVE"
    ]
    if not active:
        return "(none)"
    return "\n".join(f"- {item.get('key')} = {item.get('value')}" for item in active)


def _worker_task(payload: Dict[str, Any]) -> str:
    explicit_prompt = str(payload.get("worker_prompt", "") or "").strip()
    if explicit_prompt:
        return explicit_prompt
    task = str(payload.get("task", "") or "")
    role = str(payload.get("role", "") or "worker")
    self_model = str(payload.get("self_model", "") or "")
    shared_self = f"{self_model}\n\n" if self_model else ""
    return (
        f"You are the '{role}' worker inside one parent Mercy runtime. "
        "You do not have your own durable identity. Work only inside the sandbox "
        "and return a proposal bundle only; the parent decides what becomes real.\n\n"
        f"{shared_self}"
        f"Shared active memory:\n{_memory_lines(list(payload.get('visible_memory', [])))}\n\n"
        f"Do exactly this and nothing else:\n{task}"
    )


def _apply_build_proposals(workspace: Workspace, proposal: Dict[str, Any]) -> None:
    for item in proposal.get("files", []) or []:
        path = item.get("path")
        content = item.get("content")
        if isinstance(path, str) and isinstance(content, str):
            workspace.write(path, content)
    for item in proposal.get("deletions", []) or []:
        path = item.get("path")
        if isinstance(path, str):
            try:
                workspace.delete(path)
            except OSError:
                continue


def _run_build(payload: Dict[str, Any], workspace: Workspace) -> Dict[str, Any]:
    proposal = run_executor(
        _worker_task(payload),
        [str(item) for item in (payload.get("decisions") or [])],
        workspace,
    )
    if "_error" in proposal:
        return {
            "child_id": payload.get("child_id", ""),
            "mode": "build",
            "status": "error",
            "summary": "",
            "decisions": [],
            "files": [],
            "deletions": [],
            "important_files": [],
            "key_items": [],
            "risks": [],
            "open_questions": [],
            "coverage_paths": [],
            "sandbox_diff": {"written": [], "deleted": []},
            "error": str(proposal.get("_error", "")),
        }
    _apply_build_proposals(workspace, proposal)
    return {
        "child_id": payload.get("child_id", ""),
        "mode": "build",
        "status": "ok",
        "summary": str(proposal.get("note", "") or ""),
        "decisions": list(proposal.get("decisions", [])),
        "files": list(proposal.get("files", [])),
        "deletions": list(proposal.get("deletions", [])),
        "important_files": [],
        "key_items": [],
        "risks": [],
        "open_questions": [],
        "coverage_paths": [],
        "sandbox_diff": {"written": [], "deleted": []},
        "error": "",
    }


def _run_recon(payload: Dict[str, Any], workspace: Workspace) -> Dict[str, Any]:
    requested = [str(path) for path in (payload.get("coverage_paths") or []) if str(path).strip()]
    files = [
        {
            "rel": rel,
            "abs": os.path.join(workspace.root, rel.replace("/", os.sep)),
            "size": os.path.getsize(os.path.join(workspace.root, rel.replace("/", os.sep))),
        }
        for rel in requested
        if os.path.exists(os.path.join(workspace.root, rel.replace("/", os.sep)))
    ]
    label = str(payload.get("locator", "") or payload.get("child_id", "recon"))
    chunk = {
        "label": label,
        "files": [item["rel"] for item in files],
        "_files": files,
    }
    digest = mcd.digest_chunk(chunk)
    return {
        "child_id": payload.get("child_id", ""),
        "mode": "recon",
        "status": "ok",
        "summary": str(digest.get("digest", "") or ""),
        "decisions": [],
        "files": [],
        "deletions": [],
        "important_files": list(digest.get("files", [])),
        "key_items": list(digest.get("key_items", [])),
        "risks": [],
        "open_questions": [],
        "coverage_paths": list(digest.get("files", [])),
        "sandbox_diff": {"written": [], "deleted": []},
        "error": "",
    }


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError as exc:
        print(json.dumps({"status": "error", "error": f"invalid request JSON: {exc}"}))
        return 1

    sandbox_path = str(payload.get("sandbox_path", "") or "").strip()
    if not sandbox_path:
        print(json.dumps({"status": "error", "error": "missing sandbox_path"}))
        return 1

    workspace = Workspace(sandbox_path)
    before = _snapshot(workspace)
    mode = str(payload.get("mode", "build") or "build").strip().lower()
    try:
        if mode == "recon":
            result = _run_recon(payload, workspace)
        else:
            result = _run_build(payload, workspace)
    except Exception as exc:  # noqa: BLE001
        result = {
            "child_id": payload.get("child_id", ""),
            "mode": mode,
            "status": "error",
            "summary": "",
            "decisions": [],
            "files": [],
            "deletions": [],
            "important_files": [],
            "key_items": [],
            "risks": [],
            "open_questions": [],
            "coverage_paths": [],
            "sandbox_diff": {"written": [], "deleted": []},
            "error": f"{type(exc).__name__}: {exc}",
        }
    after = _snapshot(workspace)
    result["sandbox_diff"] = _diff(before, after)
    print(json.dumps(result))
    return 0 if result.get("status") != "error" else 1


if __name__ == "__main__":
    raise SystemExit(main())
