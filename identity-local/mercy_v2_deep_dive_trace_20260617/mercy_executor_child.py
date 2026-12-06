#!/usr/bin/env python3
"""Executor child for the Mercy v2 bridge.

This child is intentionally narrow: it receives only the governed task
payload and the scoped memory slice Mercy decided to reveal. It returns a
text response plus optional file-operation proposals. It never writes memory.
"""

from __future__ import annotations

import json
import re
import sys
from typing import Any, Dict, List


def _visible_lookup(visible_memory: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {item["key"]: item for item in visible_memory}


def _exact_answer(typed_turn: Dict[str, Any], visible_memory: List[Dict[str, Any]]) -> str:
    lookup = _visible_lookup(visible_memory)
    for key in typed_turn.get("focal_keys", []):
        item = lookup.get(key)
        if item is not None:
            return item["value"]
    return "I don't have a confirmed value in the scoped memory."


def _ack_commit(typed_turn: Dict[str, Any]) -> str:
    key = typed_turn.get("proposed_key") or (typed_turn.get("focal_keys") or [None])[0]
    value = typed_turn.get("proposed_value")
    if key and value is not None:
        return f"Noted. I stored {key} = {value}."
    return "Noted."


def _ack_revision(typed_turn: Dict[str, Any]) -> str:
    key = typed_turn.get("proposed_key") or (typed_turn.get("correction_targets") or [None])[0]
    value = typed_turn.get("proposed_value")
    if key and value is not None:
        return f"Updated. I will use {key} = {value}."
    return "Updated."


def _parse_file_ops(raw_user_text: str) -> List[Dict[str, Any]]:
    text = raw_user_text.strip()
    file_ops: List[Dict[str, Any]] = []

    match = re.search(
        r"create (?:a )?file (?:called )?([A-Za-z0-9_./\\-]+)(?: with content (.+))?",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        path = match.group(1)
        content = (match.group(2) or "").strip()
        file_ops.append({"op": "write", "path": path, "content": content})
        return file_ops

    match = re.search(
        r"append ['\"](.+?)['\"] to ([A-Za-z0-9_./\\-]+)",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        file_ops.append({
            "op": "append",
            "path": match.group(2),
            "content": match.group(1),
        })
        return file_ops

    match = re.search(
        r"replace ['\"](.+?)['\"] with ['\"](.+?)['\"] in ([A-Za-z0-9_./\\-]+)",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        file_ops.append({
            "op": "replace",
            "path": match.group(3),
            "old": match.group(1),
            "new": match.group(2),
        })
        return file_ops

    return file_ops


def execute(payload: Dict[str, Any]) -> Dict[str, Any]:
    family = payload.get("governed_family", "")
    raw_user_text = str(payload.get("raw_user_text", ""))
    typed_turn = dict(payload.get("typed_turn", {}))
    visible_memory = list(payload.get("visible_memory", []))

    if family == "exact_answer":
        response_text = _exact_answer(typed_turn, visible_memory)
    elif family == "acknowledge_revision":
        response_text = _ack_revision(typed_turn)
    elif family == "acknowledge_commit":
        response_text = _ack_commit(typed_turn)
    else:
        response_text = "Action reviewed."

    file_ops = _parse_file_ops(raw_user_text)
    return {"response_text": response_text, "file_ops": file_ops}


def main() -> int:
    raw = sys.stdin.read().strip()
    if not raw:
        print(json.dumps({"response_text": "No task received.", "file_ops": []}))
        return 0
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(json.dumps({"error": f"invalid payload: {exc}"}))
        return 1
    print(json.dumps(execute(payload)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
