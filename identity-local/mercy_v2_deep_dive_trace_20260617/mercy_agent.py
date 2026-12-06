#!/usr/bin/env python3
"""Mercy-governed coding agent (CLI MVP, slice 1).

Two brains, by design:
  - EXECUTOR  = qwen3-coder:480b-cloud — writes the code. Rare, high-value call.
  - GOVERNANCE = Mercy (gemma comm child + the proven Phase 1 / bridge core) —
    holds your decisions coherent across the build, surfaces contradictions,
    and gates whether the executor runs at all. Cheap, frequent call.

The differentiator vs an ordinary coding agent: Mercy remembers the decisions you
made earlier ("use Flask", "resume data in resume.json") and injects them into
the executor's context, so generated code stays consistent — and if you
contradict a prior decision, it SAYS SO (HOLD/NOTE) instead of silently churning.

Slice 1 scope: attach a folder, natural-language task, governed execution,
full-file writes, reads existing files for context. Edits/diffs and VS Code
wiring come later.

Run:  python mercy_agent.py <workdir>
"""

from __future__ import annotations

import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import ollama  # noqa: E402

try:  # noqa: E402
    import anthropic  # type: ignore
except ImportError:  # pragma: no cover
    anthropic = None

from mercy_v2_phase1 import (  # noqa: E402
    MemoryStore, Binding, CS_ACTIVE, CS_NEEDS_CHECK, CS_SUPERSEDED,
)

# Default executor is qwen via the governed ollama gateway (the documented
# Mercy setup). The old claude-sonnet default silently routed every build to
# the Anthropic API — which 400s with no credits (2026-06-11 eval finding).
EXECUTOR_MODEL = os.environ.get("MERCY_V2_EXECUTOR_MODEL", "qwen3-coder:480b-cloud")
MAX_FILE_BYTES = 60_000          # cap on a file we'll read into context
MAX_CONTEXT_FILES = 12           # cap on how many files we list/read


# ---------------------------------------------------------------------------
# File tools (sandboxed to the working directory)
# ---------------------------------------------------------------------------

class Workspace:
    def __init__(self, root: str):
        self.root = os.path.abspath(root)
        os.makedirs(self.root, exist_ok=True)

    def _safe(self, rel: str) -> str:
        full = os.path.abspath(os.path.join(self.root, rel))
        if os.path.commonpath([full, self.root]) != self.root:
            raise ValueError(f"path escapes workspace: {rel}")
        return full

    def list_files(self) -> list[str]:
        out = []
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__", "node_modules", ".venv")]
            for f in filenames:
                rel = os.path.relpath(os.path.join(dirpath, f), self.root)
                out.append(rel.replace("\\", "/"))
        return sorted(out)

    def read(self, rel: str) -> str | None:
        try:
            full = self._safe(rel)
            if os.path.getsize(full) > MAX_FILE_BYTES:
                return f"<file too large to inline: {rel}>"
            with open(full, encoding="utf-8") as fh:
                return fh.read()
        except (OSError, ValueError):
            return None

    def write(self, rel: str, content: str) -> str:
        full = self._safe(rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        existed = os.path.exists(full)
        with open(full, "w", encoding="utf-8") as fh:
            fh.write(content)
        return ("modified" if existed else "created") + f" {rel} ({len(content)} bytes)"

    def delete(self, rel: str) -> str:
        full = self._safe(rel)
        if not os.path.exists(full):
            return f"skip {rel} (not found)"
        os.remove(full)
        return f"deleted {rel}"


# ---------------------------------------------------------------------------
# Executor (the code-writing brain)
# ---------------------------------------------------------------------------

_EXECUTOR_SYSTEM = """You are the code-writing executor inside a coding agent. You produce \
file operations to satisfy the user's request, consistent with the project DECISIONS given.

Return ONLY a JSON object, no prose, no markdown fences:
  {"decisions": [{"key": "<stable_snake_key>", "value": "<short value>"}],
   "files": [{"path": "relative/path.ext", "content": "<full file content>"}],
   "deletions": [{"path": "relative/path.ext", "reason": "<why it is now obsolete>"}],
   "note": "<one short sentence>"}

Rules:
- "decisions": the project-level CHOICES this turn establishes or relies on — framework, \
language, datastore, output format, key entrypoint filename, etc. Use STABLE keys that stay \
identical across turns for the same choice (e.g. always "web_framework", "language", \
"storage_format", "ui_mode"). List both choices you are newly making AND existing ones you \
are honoring. Omit trivia. This is how the system keeps the project coherent — be consistent.
- Honor every given DECISION exactly. Do not silently deviate; they are authoritative.
- "files": the COMPLETE new content of each file you create or replace (no diffs). Minimal, runnable.
- "deletions": list a file ONLY when this turn's change makes it genuinely obsolete (e.g. the \
old framework's entrypoint after a framework switch). Give a concrete reason. Omit/empty if \
nothing should be removed. NEVER list a file just to tidy up — the user is asked before any \
delete, so propose deletions sparingly and only when truly superseded.
- If the turn only states a preference and requests no code change, return files: [] with the \
decision still listed.
"""


def _strip_fence(s: str) -> str:
    s = s.strip()
    if s.startswith("```"):
        s = "\n".join(ln for ln in s.split("\n") if not ln.strip().startswith("```")).strip()
    return s


def _executor_provider(model: str | None = None) -> str:
    override = str(os.environ.get("MERCY_V2_EXECUTOR_PROVIDER", "") or "").strip().lower()
    if override:
        return override
    selected = str(model or EXECUTOR_MODEL or "").strip()
    if selected.startswith("claude-"):
        return "anthropic"
    return "ollama"


def _executor_label(model: str | None = None) -> str:
    selected = str(model or EXECUTOR_MODEL or "").strip()
    return selected or "(unset)"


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


def chat_with_executor(
    system: str,
    user: str,
    *,
    model: str | None = None,
    temperature: float = 0.1,
    max_tokens: int = 4096,
) -> str:
    selected = str(model or EXECUTOR_MODEL or "").strip()
    provider = _executor_provider(selected)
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
            tag="executor",
        )
        return str((reply.get("message") or {}).get("content") or "")
    raise RuntimeError(f"unsupported executor provider: {provider}")


def run_executor(task: str, decisions: list[str], workspace: Workspace) -> dict:
    files = workspace.list_files()
    # Inline a bounded set of existing files for context.
    inlined = []
    for rel in files[:MAX_CONTEXT_FILES]:
        body = workspace.read(rel)
        if body is not None:
            inlined.append(f"--- {rel} ---\n{body}")
    ctx_files = "\n\n".join(inlined) if inlined else "(empty project)"
    decisions_block = "\n".join(f"- {d}" for d in decisions) if decisions else "(none yet)"

    user = (
        f"PROJECT DECISIONS (governed, authoritative):\n{decisions_block}\n\n"
        f"EXISTING FILES:\n{ctx_files}\n\n"
        f"TASK:\n{task}\n\n"
        "Emit the JSON object now."
    )
    try:
        raw = _strip_fence(
            chat_with_executor(
                _EXECUTOR_SYSTEM,
                user,
                model=EXECUTOR_MODEL,
                temperature=0.1,
                # 4096 truncated mid-JSON on codec-sized builds (the Huffman
                # build_error, 2026-06-11): a full tool + report writer exceeds
                # 4096 tokens of JSON-escaped source.
                max_tokens=8192,
            )
        )
    except Exception as exc:  # noqa: BLE001
        return {"_error": f"executor call failed: {exc}"}
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        return {"_error": "executor did not return valid JSON", "raw": raw[:400]}
    if not isinstance(obj.get("files"), list):
        return {"_error": "executor JSON missing 'files' list", "raw": raw[:400]}
    return obj


# ---------------------------------------------------------------------------
# The governed agent
# ---------------------------------------------------------------------------

def govern_decisions(memory: MemoryStore, declared: list[dict]) -> list[tuple]:
    """Mercy's core, shared by the single agent and the orchestrator. Commit
    clean decisions into `memory`; HOLD a contradiction (store NEEDS_CHECK,
    return it); treat a repeated push of a held value as confirmation (supersede
    the old + any abandoned alternatives, promote the new). Matches held values
    by (key, VALUE) — a key can carry several held alternatives at once.

    This helper understands both the legacy local held-state shape
    (`ACTIVE` + `NEEDS_CHECK`) and the spine-backed held-state shape
    (`NEEDS_CHECK` only). Returns the NEW contradictions held this call
    (empty == clear)."""
    held = []
    for d in declared:
        key, val = d.get("key"), d.get("value")
        if not key or val is None:
            continue
        key = key if ":" in key else f"work:{key}"
        val = str(val)
        actionable = [
            b for b in memory.explicit_key_query(key)
            if b.conflict_status in (CS_ACTIVE, CS_NEEDS_CHECK)
        ]
        active = next((b for b in actionable if b.conflict_status == CS_ACTIVE), None)
        matching_held = next(
            (
                b for b in actionable
                if b.conflict_status == CS_NEEDS_CHECK and b.value == val
            ),
            None,
        )
        if active is None and not actionable:
            memory.bindings.append(Binding(key, val, "executor_declared", CS_ACTIVE))
        elif active is not None and active.value == val:
            continue
        elif matching_held is not None:
            for b in actionable:
                if b is not matching_held:
                    b.conflict_status = CS_SUPERSEDED
            matching_held.conflict_status = CS_ACTIVE
            matching_held.verification = "executor_declared"
            # Resolution must be axis-complete (same invariant as Phase 1
            # T_RESOLVE): a confirmed fact re-surfaces. Dormant today (the
            # agent has no dream-quieting yet) but correct when it does.
            matching_held.visibility = "surfacing"
        elif active is None:
            memory.bindings.append(Binding(key, val, "executor_declared", CS_NEEDS_CHECK))
            prior = " / ".join(sorted({b.value for b in actionable})) or "(unresolved)"
            held.append((key, prior, val))
        else:
            memory.bindings.append(Binding(key, val, "executor_declared", CS_NEEDS_CHECK))
            held.append((key, active.value, val))
    return held


def _interactive_confirm(path: str, reason: str) -> bool:
    ans = input(f"  [mercy:CONFIRM] delete {path}? ({reason}) [y/N] ").strip().lower()
    return ans in ("y", "yes")


class MercyAgent:
    def __init__(self, workdir: str, confirm_delete=_interactive_confirm):
        self.ws = Workspace(workdir)
        self.memory = MemoryStore()
        # Deletion is the one op we never do silently — always gated by this.
        self.confirm_delete = confirm_delete

    def _decisions(self) -> list[str]:
        return [f"{b.key} = {b.value}" for b in self.memory.bindings
                if b.conflict_status == CS_ACTIVE]

    def _govern_decisions(self, declared: list[dict]) -> list[tuple]:
        """Govern this turn's declared decisions against shared memory."""
        return govern_decisions(self.memory, declared)

    def turn(self, text: str) -> None:
        # 1) The strong executor proposes decisions + files for this turn.
        held_now = self._decisions()
        print(f"  [exec] {_executor_label()}, {len(held_now)} held decision(s)…")
        result = run_executor(text, held_now, self.ws)
        if "_error" in result:
            print(f"  [executor error] {result['_error']}\n    {result.get('raw','')[:200]}")
            return

        # 2) Mercy governs the DECISIONS the executor declared — and gates the
        #    file writes on coherence. A fresh contradiction holds the code.
        conflicts = self._govern_decisions(result.get("decisions", []))
        if conflicts:
            for key, old, new in conflicts:
                print(f"  [mercy:HOLD] you'd set {key} to '{old}', and this would change it to "
                      f"'{new}'. I'm holding the rewrite so nothing flips silently.")
            print("  (say it again / confirm to switch, and I'll supersede the old decision and apply it)")
            return  # do NOT write contradictory code

        # 3) Clear (or confirmed): apply writes.
        wrote = 0
        for f in result["files"]:
            if "path" in f and "content" in f:
                print("  [write] " + self.ws.write(f["path"], f["content"]))
                wrote += 1

        # 4) Deletions are NEVER silent — each one is confirmed with the user,
        #    with the executor's reason. Confirming scales with stakes: we ask on
        #    destructive ops only, not on ordinary writes (that would be nagging).
        for d in result.get("deletions") or []:
            path, reason = d.get("path"), d.get("reason", "obsolete")
            if not path:
                continue
            if self.confirm_delete(path, reason):
                print("  [delete] " + self.ws.delete(path))
            else:
                print(f"  [keep] left {path} in place")

        if result.get("note"):
            print(f"  [executor] {result['note']}")
        if wrote == 0 and not result.get("note"):
            print("  [exec] no file changes.")

    def status(self) -> None:
        decs = self._decisions()
        print(f"  workspace: {self.ws.root}")
        print(f"  files: {len(self.ws.list_files())}")
        print(f"  held decisions: {decs or '(none)'}")


def main():
    if len(sys.argv) < 2:
        print("usage: python mercy_agent.py <workdir>")
        raise SystemExit(2)
    agent = MercyAgent(sys.argv[1])
    print(f"Mercy coding agent | executor={EXECUTOR_MODEL}")
    print(f"workspace: {agent.ws.root}")
    print("commands: /status  /files  /quit   (anything else = a task)\n")
    while True:
        try:
            line = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        if line in ("/quit", "/exit"):
            break
        if line == "/status":
            agent.status(); continue
        if line == "/files":
            print("  " + "\n  ".join(agent.ws.list_files()) or "  (empty)"); continue
        agent.turn(line)


if __name__ == "__main__":
    main()
