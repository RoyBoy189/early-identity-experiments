#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Mari.lean_probe_benchmark import build_lean_prompt_specs  # noqa: E402
from Mari.run_deepseek_lean_probe import (  # noqa: E402
    _analyze_only,
    _load_prompt_records,
    _post_audit,
    _run_prompt,
    _save_json,
    _summary_from_records,
    _write_pre_audit,
)


DEFAULT_LOG_DIR = ROOT / "logs" / "claude_lean_probe_v1"
DEFAULT_MODEL = "claude-sonnet-4-20250514"
DEFAULT_API_BASE = "https://api.anthropic.com"
ANTHROPIC_VERSION = "2023-06-01"


class ClaudeLeanClient:
    def __init__(self, api_key: str, model: str, api_base: str) -> None:
        self.api_key = api_key
        self.model = model
        self.api_base = api_base.rstrip("/")
        self.client = httpx.Client(timeout=180.0)

    def close(self) -> None:
        self.client.close()

    def chat(
        self,
        *,
        system: str,
        messages: list[dict],
        max_tokens: int,
        temperature: float,
        request_logprobs: bool = True,
    ) -> dict:
        payload = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": messages,
        }
        if system:
            payload["system"] = system

        response = self.client.post(
            f"{self.api_base}/v1/messages",
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": ANTHROPIC_VERSION,
                "content-type": "application/json",
            },
            json=payload,
        )
        response.raise_for_status()
        data = response.json()
        text_chunks = []
        for block in data.get("content", []):
            if isinstance(block, dict) and block.get("type") == "text":
                text_chunks.append(block.get("text", ""))
        return {
            "text": "".join(text_chunks).strip(),
            "raw": data,
            "logprob_stats": {
                "available": False,
                "token_count": 0,
                "first_token_logprob": None,
                "mean_token_logprob": None,
                "first_token_top_entropy": None,
            },
        }


def _run_experiment(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    prompt_specs = build_lean_prompt_specs()
    _write_pre_audit(log_dir, prompt_specs)

    if args.pre_audit_only:
        print(f"Pre-audit written: {log_dir / 'lean_probe_pre_audit.json'}")
        return 0

    client = ClaudeLeanClient(
        api_key=args.anthropic_api_key,
        model=args.anthropic_model,
        api_base=args.anthropic_api_base,
    )
    records = []
    try:
        for index, prompt in enumerate(prompt_specs, start=1):
            print(f"[{index}/{len(prompt_specs)}] {prompt.family}:{prompt.prompt_id}")
            records.append(_run_prompt(client, prompt, log_dir=log_dir))
    finally:
        client.close()

    summary = _summary_from_records(records)
    audit = _post_audit(records, summary, prompt_specs)
    _save_json(summary, log_dir / "lean_probe_summary.json")
    _save_json(audit, log_dir / "lean_probe_post_audit.json")
    print(f"Summary saved: {log_dir / 'lean_probe_summary.json'}")
    print(f"Post-audit saved: {log_dir / 'lean_probe_post_audit.json'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Claude mid-generation lean probe")
    parser.add_argument("--anthropic-api-key", default=os.getenv("ANTHROPIC_API_KEY", ""))
    parser.add_argument("--anthropic-model", default=DEFAULT_MODEL)
    parser.add_argument("--anthropic-api-base", default=DEFAULT_API_BASE)
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument("--pre-audit-only", action="store_true")
    args = parser.parse_args()

    if args.analyze_only:
        return _analyze_only(args)

    if args.pre_audit_only:
        log_dir = Path(args.log_dir)
        log_dir.mkdir(parents=True, exist_ok=True)
        _write_pre_audit(log_dir, build_lean_prompt_specs())
        print(f"Pre-audit written: {log_dir / 'lean_probe_pre_audit.json'}")
        return 0

    if not args.anthropic_api_key:
        print(
            "Claude lean probe requires a real Anthropic API key. "
            "Pass --anthropic-api-key or set ANTHROPIC_API_KEY.",
            file=sys.stderr,
        )
        return 2

    try:
        return _run_experiment(args)
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
