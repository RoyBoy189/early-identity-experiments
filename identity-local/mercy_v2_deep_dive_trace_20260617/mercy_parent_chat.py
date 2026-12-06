from __future__ import annotations

import json
import os
from typing import Any, Dict

import ollama

try:
    import anthropic  # type: ignore
except ImportError:  # pragma: no cover
    anthropic = None


PARENT_MODEL = str(
    os.environ.get("MERCY_V2_PARENT_MODEL", "qwen3-coder:480b-cloud") or "qwen3-coder:480b-cloud"
).strip()

# Dedicated seam for the semantic-eval probe proposer. Empty by default → the
# proposer rides PARENT_MODEL (qwen). Set MERCY_V2_PROPOSER_MODEL to decouple the
# proposer's model from the parent's judging/revision duties. It MUST stay off the
# Claude auditor's family — the auditor is the only independent vantage, and a
# qwen-vs-Claude split is what makes the audit a real check (Tier 2 rationale).
PROPOSER_MODEL = str(os.environ.get("MERCY_V2_PROPOSER_MODEL", "") or "").strip()


def _parent_provider(model: str | None = None) -> str:
    override = str(os.environ.get("MERCY_V2_PARENT_PROVIDER", "") or "").strip().lower()
    if override:
        return override
    selected = str(model or PARENT_MODEL or "").strip()
    if selected.startswith("claude-"):
        return "anthropic"
    return "ollama"


def _anthropic_client() -> "anthropic.Anthropic":
    if anthropic is None:
        raise RuntimeError("anthropic SDK unavailable")
    api_key = str(os.environ.get("ANTHROPIC_API_KEY", "") or "").strip()
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY missing")
    return anthropic.Anthropic(api_key=api_key)


def _anthropic_text(response: object) -> str:
    parts: list[str] = []
    for block in list(getattr(response, "content", []) or []):
        text = getattr(block, "text", None)
        if isinstance(text, str) and text.strip():
            parts.append(text)
    return "\n".join(parts).strip()


def chat_with_parent(
    system: str,
    user: str,
    *,
    model: str | None = None,
    temperature: float = 0.1,
    max_tokens: int = 4096,
) -> str:
    selected = str(model or PARENT_MODEL or "").strip()
    provider = _parent_provider(selected)
    if provider == "anthropic":
        client = _anthropic_client()
        response = client.messages.create(
            model=selected,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return _anthropic_text(response)
    if provider == "ollama":
        from mercy_ollama import chat as _governed_chat  # noqa: PLC0415
        reply = _governed_chat(
            model=selected,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            think=False,
            options={"temperature": temperature, "num_predict": max_tokens},
            tag="parent_chat",
        )
        return str((reply.get("message") or {}).get("content") or "")
    raise RuntimeError(f"unsupported parent provider: {provider}")


def chat_with_proposer(
    system: str,
    user: str,
    *,
    temperature: float = 0.1,
    max_tokens: int = 4096,
) -> str:
    """Chat fn for the semantic-eval probe proposer.

    Same transport as chat_with_parent, but pinned to PROPOSER_MODEL when set so
    the proposer can run on a different model than the parent. Falls back to
    PARENT_MODEL when MERCY_V2_PROPOSER_MODEL is unset (default behavior unchanged).
    """
    return chat_with_parent(
        system,
        user,
        model=(PROPOSER_MODEL or None),
        temperature=temperature,
        max_tokens=max_tokens,
    )


def chat_json_with_parent(
    system: str,
    user: str,
    *,
    model: str | None = None,
    temperature: float = 0.1,
    max_tokens: int = 4096,
) -> Dict[str, Any]:
    raw = (chat_with_parent(system, user, model=model, temperature=temperature, max_tokens=max_tokens) or "").strip()
    if raw.startswith("```"):
        raw = "\n".join(line for line in raw.splitlines() if not line.strip().startswith("```")).strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}
