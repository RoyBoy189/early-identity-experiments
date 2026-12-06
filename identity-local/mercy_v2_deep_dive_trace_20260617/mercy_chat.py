"""Interactive human-driven chat with Mercy v2 (the chat -> build mode switch).

This is a UI SHELL ONLY. It does not build, fix, or judge anything — Mercy does
all of that on ollama (qwen builder, glm guidance, deterministic witness). It just
relays what you type to mercy_server._run_message and prints Mercy's reply, and
logs the whole session to runtime_state/human_trial/<stamp>.log so the transcript
is on disk.

Run (from the mercy_v2 directory):
    python -u mercy_chat.py

Usage:
    - Type a goal in plain English. If Mercy detects build intent it will PROPOSE
      a build and ask "Start a build? (yes / no)".
    - Type 'yes' to build. A real build runs qwen and may take several MINUTES —
      the prompt will block until it finishes, then print the honest report
      (including the deterministic output-schema witness: PASS / FAIL / abstain).
    - Type 'no' to stay in chat. Type 'exit' or Ctrl-C to quit.

Tip: a structured-IO goal (reads a file with known columns, writes an output with
named fields) makes the honest witness engage hardest. Anything else is fine too —
you'll just see it abstain more, which is also real data.
"""

from __future__ import annotations

import os
import sys
import time

os.environ.setdefault("MERCY_V2_EXECUTOR_MODEL", "qwen3-coder:480b-cloud")
os.environ.setdefault("MERCY_V2_STAGE4_AUDITOR_MODEL", "glm-4.6:cloud")

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
except (AttributeError, ValueError):
    pass

import run_iteration_loop_validation as val  # provides _reset_server_state (inits BRIDGE)  # noqa: E402

val._reset_server_state()
import mercy_server as ms  # noqa: E402

_HERE = os.path.dirname(os.path.abspath(__file__))
_LOG_DIR = os.path.join(_HERE, "runtime_state", "human_trial")
os.makedirs(_LOG_DIR, exist_ok=True)
_LOG_PATH = os.path.join(_LOG_DIR, time.strftime("%Y%m%d_%H%M%S", time.gmtime()) + ".log")


def _log(line: str) -> None:
    with open(_LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def main() -> int:
    banner = (
        "Mercy v2 — interactive (human-driven). Type a goal; 'yes' to build a "
        "proposal; 'exit' to quit.\n"
        f"(session log: {_LOG_PATH})\n"
    )
    print(banner)
    _log(f"# Mercy v2 human trial — {time.strftime('%Y-%m-%d %H:%M:%SZ', time.gmtime())}")
    project_session_id = ""
    while True:
        try:
            text = input("you > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nbye")
            break
        if not text:
            continue
        if text.lower() in ("exit", "quit"):
            break
        _log(f"\nyou > {text}")
        if text.lower() in ("yes", "y", "build it", "go ahead"):
            print("(building — this runs qwen and may take a few minutes…)", flush=True)
        try:
            result = ms._run_message(text, "", project_session_id=project_session_id)
        except Exception as exc:  # noqa: BLE001
            msg = f"[error] {type(exc).__name__}: {exc}"
            print(msg, "\n")
            _log(msg)
            continue
        reply = str(result.get("response", "") or "")
        transition = str((result.get("decision") or {}).get("transition", "") or "")
        print("mercy >", reply, "\n")
        _log(f"mercy > {reply}")
        if transition:
            _log(f"[transition] {transition}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
