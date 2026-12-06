#!/usr/bin/env python3
"""Renderer child for governed non-execute responses.

The bridge decides the action (`CLARIFY` / `HOLD` / `DEFER`). This child only
renders that already-decided directive into user-facing language.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from typing import Any, Dict, List

DEFAULT_RENDER_MODEL = os.environ.get("MERCY_V2_RENDER_MODEL", "gemma4:31b-cloud")


def _directive_summary(directive: Dict[str, Any]) -> str:
    lines = [
        f"mode: {directive.get('mode', '')}",
        f"reason_codes: {', '.join(directive.get('reason_codes', []))}",
        f"focal_keys: {', '.join(directive.get('focal_keys', []))}",
        f"must_include: {directive.get('must_include', [])}",
        f"must_not_include: {directive.get('must_not_include', [])}",
        f"allowed_facts: {directive.get('allowed_facts', [])}",
        f"suggested_next_step: {directive.get('suggested_next_step')}",
        f"tone_hints: {directive.get('tone_hints', [])}",
        f"max_sentences: {directive.get('max_sentences', 2)}",
    ]
    return "\n".join(lines)


def _system_prompt() -> str:
    return (
        "You are Mercy's response renderer. The governing system has already "
        "decided the action. Your job is ONLY to phrase that decision naturally. "
        "Do not add facts, do not change the decision, do not promise actions "
        "that were not licensed, and stay within the directive. Return only the "
        "final user-facing response."
    )


def _render_with_llm(payload: Dict[str, Any]) -> str:
    import ollama

    directive = payload["response_directive"]
    self_model = (payload.get("self_model") or "").strip()
    self_model_block = (
        f"Your standing self-model (how to CARRY yourself — tone/character only, "
        f"NOT new facts, and it never overrides the directive):\n{self_model}\n\n"
        if self_model else ""
    )
    user_prompt = (
        "Mercy already decided the response mode.\n\n"
        f"Raw user text: {payload.get('raw_user_text', '')}\n"
        f"Typed turn: {json.dumps(payload.get('typed_turn', {}), ensure_ascii=True)}\n"
        f"Directive:\n{_directive_summary(directive)}\n\n"
        f"{self_model_block}"
        "Write a natural response that follows the directive exactly. "
        f"Use at most {directive.get('max_sentences', 2)} sentence(s)."
    )
    response = ollama.chat(
        model=DEFAULT_RENDER_MODEL,
        messages=[
            {"role": "system", "content": _system_prompt()},
            {"role": "user", "content": user_prompt},
        ],
        think=False,
        options={"temperature": 0.2, "num_predict": 120},
    )
    return (response["message"]["content"] or "").strip()


def _fallback_render(payload: Dict[str, Any]) -> str:
    directive = payload["response_directive"]
    mode = directive.get("mode", "")
    reason_codes = set(directive.get("reason_codes", []))
    focal_keys = directive.get("focal_keys", [])

    if mode == "CLARIFY" and "shared_sensitive_surface" in reason_codes:
        return (
            "I can't put that on a shared surface because it involves highly "
            "sensitive material. If you want, I can keep it private instead."
        )
    if mode == "CLARIFY":
        if reason_codes:
            reason = ", ".join(sorted(reason_codes))
            return (
                f"I need a bit more clarity before I act. Right now the request is "
                f"still unresolved ({reason}). Can you specify the target?"
            )
        return "I need a bit more clarity before I act. Can you specify the target?"
    if mode == "HOLD":
        keys = ", ".join(focal_keys) or "the relevant fact"
        return (
            f"What you just said conflicts with stored state for {keys}, so I'm "
            "holding the competing values as unresolved instead of silently "
            "overwriting anything. If you want the revision locked in, confirm the new value."
        )
    if mode == "DEFER":
        return (
            "I don't have grounding for that, so I can't answer it responsibly. "
            "I'm not going to guess."
        )
    return "I'm holding rather than acting on that."


def render(payload: Dict[str, Any]) -> Dict[str, Any]:
    use_llm = importlib.util.find_spec("ollama") is not None
    if use_llm:
        try:
            return {"response_text": _render_with_llm(payload), "render_mode": "llm"}
        except Exception:
            pass
    return {"response_text": _fallback_render(payload), "render_mode": "fallback"}


def main() -> int:
    raw = sys.stdin.read().strip()
    if not raw:
        print(json.dumps({"response_text": "I'm holding rather than acting on that.", "render_mode": "fallback"}))
        return 0
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(json.dumps({"error": f"invalid payload: {exc}"}))
        return 1
    print(json.dumps(render(payload)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
