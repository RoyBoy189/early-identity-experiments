#!/usr/bin/env python3
"""
DeepSeek V3 preflight runner via Ollama Cloud API.

Runs the same parent-child control-signal preflight as the Claude runner,
but against DeepSeek V3 through Ollama's OpenAI-compatible cloud endpoint.

This allows direct comparison of packet/memory uptake behavior across models.

Usage:
    python run_deepseek_preflight.py --api-key YOUR_KEY
    python run_deepseek_preflight.py --model deepseek-v3.2:cloud --api-key YOUR_KEY
    python run_deepseek_preflight.py --analyze-only
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OLLAMA_API_BASE = "https://ollama.com"
OLLAMA_DEFAULT_MODEL = "deepseek-v3.1:671b-cloud"
DEFAULT_LOG_DIR = ROOT / "logs" / "deepseek_preflight"


def main() -> int:
    # Resolve API key from env if not on command line
    api_key = os.getenv("OLLAMA_API_KEY", "")

    # Build argv for the preflight runner with Ollama defaults
    # Any flags passed to this script are forwarded
    import argparse
    parser = argparse.ArgumentParser(description="DeepSeek V3 preflight via Ollama Cloud")
    parser.add_argument("--model", default=OLLAMA_DEFAULT_MODEL)
    parser.add_argument("--api-key", default=api_key)
    parser.add_argument("--api-base", default=OLLAMA_API_BASE)
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--packet-conditions", default="strong_packet,weak_packet,memory_only,true_null")
    args = parser.parse_args()

    if not args.api_key and not args.analyze_only:
        print("ERROR: No Ollama API key. Pass --api-key or set OLLAMA_API_KEY env var.")
        return 1

    print(f"=== DeepSeek Preflight via Ollama Cloud ===")
    print(f"Model:    {args.model}")
    print(f"API Base: {args.api_base}")
    print(f"Log Dir:  {args.log_dir}")
    print()

    # Forward to preflight main with ollama provider flags
    sys.argv = [
        "run_parent_child_trace_preflight.py",
        "--provider", "ollama",
        "--model", args.model,
        "--api-key", args.api_key,
        "--api-base", args.api_base,
        "--log-dir", args.log_dir,
        "--batch-size", str(args.batch_size),
        "--packet-conditions", args.packet_conditions,
    ]
    if args.analyze_only:
        sys.argv.append("--analyze-only")

    from run_parent_child_trace_preflight import main as preflight_main
    return preflight_main()


if __name__ == "__main__":
    raise SystemExit(main())
