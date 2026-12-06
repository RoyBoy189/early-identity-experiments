"""Code-digest children — understand a large codebase before planning changes to it.

Same lifecycle as research children: a scoped, ephemeral worker reads its chunk, returns
ONLY the essential info, and is discarded. The parent assembles per-chunk digests into a
compact understanding. Here the "source" is local files (deterministic file/directory
chunking) instead of the web.

Honest limits: digests are LOSSY by design (the point is compression). Very large repos
would need iterative file selection; v1 caps files/bytes/chunks and skips junk/binaries.
The Ollama model doesn't read files itself — Python reads + chunks, the model digests.
"""

from __future__ import annotations

import os
from typing import Any, Callable, Dict, List, Optional

DIGEST_MODEL = os.environ.get("MERCY_V2_DIGEST_MODEL", "qwen3-coder:480b-cloud")

CODE_EXTS = {".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".go", ".rs", ".rb", ".c", ".h",
             ".cpp", ".hpp", ".cs", ".php", ".css", ".scss", ".html", ".sql", ".sh", ".md",
             ".json", ".yaml", ".yml", ".toml"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "env", "dist", "build",
             ".next", "target", ".idea", ".mypy_cache", ".pytest_cache", "coverage", ".cache"}
MAX_FILE_BYTES = 60_000      # skip files larger than this (likely generated/data)
MAX_CHUNK_BYTES = 24_000     # cap concatenated text fed to one digest child
MAX_CHUNKS = 12              # cap total chunks (bounds cost)


def _digest_bytes_for_file(file_info: Dict[str, Any]) -> int:
    return min(int(file_info.get("size", 0) or 0), MAX_CHUNK_BYTES)


def collect_files(root: str) -> List[Dict[str, Any]]:
    """Walk the tree, skipping junk dirs, collecting in-scope code files under the size cap."""
    out: List[Dict[str, Any]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for fn in filenames:
            ext = os.path.splitext(fn)[1].lower()
            if ext not in CODE_EXTS:
                continue
            ap = os.path.join(dirpath, fn)
            try:
                size = os.path.getsize(ap)
            except OSError:
                continue
            if size == 0 or size > MAX_FILE_BYTES:
                continue
            out.append({"rel": os.path.relpath(ap, root), "abs": ap, "size": size})
    return sorted(out, key=lambda f: f["rel"])


def chunk_files(files: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Deterministic greedy packing: keep files in path order, fill a chunk up to
    MAX_CHUNK_BYTES of DIGESTED TEXT, then start a new one. Concepts emerge from
    directory grouping; any single larger file is clipped during digest so the
    actual model payload still respects the hard cap."""
    chunks: List[Dict[str, Any]] = []
    cur: List[Dict[str, Any]] = []
    cur_bytes = 0
    for f in files:
        digest_bytes = _digest_bytes_for_file(f)
        if cur and cur_bytes + digest_bytes > MAX_CHUNK_BYTES:
            chunks.append(_finish_chunk(cur))
            cur, cur_bytes = [], 0
        cur.append(f)
        cur_bytes += digest_bytes
    if cur:
        chunks.append(_finish_chunk(cur))
    return chunks


def _finish_chunk(files: List[Dict[str, Any]]) -> Dict[str, Any]:
    common = os.path.dirname(os.path.commonprefix([f["rel"] for f in files])) or "."
    label = common if len(files) > 1 else files[0]["rel"]
    return {
        "label": label,
        "files": [f["rel"] for f in files],
        "_files": files,
        "_digest_bytes": sum(_digest_bytes_for_file(f) for f in files),
    }


def _read(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError as exc:
        return f"<<could not read: {exc}>>"


def _clip_text_bytes(text: str, limit: int) -> str:
    if limit <= 0:
        return ""
    data = text.encode("utf-8", errors="replace")
    if len(data) <= limit:
        return text
    return data[:limit].decode("utf-8", errors="ignore")


def _default_chat(system: str, user: str, model: str = DIGEST_MODEL) -> str:
    import ollama  # noqa: PLC0415
    r = ollama.chat(model=model,
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                    think=False, options={"temperature": 0.0, "num_predict": 700})
    return r["message"]["content"] or ""


DIGEST_SYSTEM = """You are a code-comprehension assistant. Given a CHUNK of source files, write a SHORT digest of
ONLY what is actually in them: what this code does, its key responsibilities/concepts, and the most important
files / functions / classes. Be faithful and concise — do NOT speculate about code you cannot see. Return ONLY
JSON: {"digest": "<3-5 sentences>", "key_items": ["path-or-symbol — why it matters", "..."]}"""


def digest_chunk(chunk: Dict[str, Any], *, chat_fn: Optional[Callable] = None) -> Dict[str, Any]:
    chat_fn = chat_fn or _default_chat
    body_parts, used = [], 0
    for f in chunk.get("_files", []):
        remaining = MAX_CHUNK_BYTES - used
        if remaining <= 0:
            break
        text = _read(f["abs"])
        clipped = _clip_text_bytes(text, remaining)
        suffix = "\n<<truncated for digest>>" if clipped != text else ""
        body_parts.append(f"==== FILE: {f['rel']} ====\n{clipped}{suffix}")
        used += len(clipped.encode("utf-8", errors="replace"))
    user = "CHUNK FILES:\n\n" + "\n\n".join(body_parts) + "\n\nEmit the digest JSON now."
    import json
    raw = (chat_fn(DIGEST_SYSTEM, user, DIGEST_MODEL) or "").strip()
    if raw.startswith("```"):
        raw = "\n".join(ln for ln in raw.splitlines() if not ln.strip().startswith("```")).strip()
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        obj = {}
    return {
        "label": chunk["label"],
        "files": chunk["files"],
        "digest": str(obj.get("digest", "") or "(no digest produced)"),
        "key_items": [str(x) for x in (obj.get("key_items") or [])],
    }


def digest_chunks(chunks: List[Dict[str, Any]], *, chat_fn: Optional[Callable] = None,
                  max_chunks: int = MAX_CHUNKS) -> Dict[str, Any]:
    """Digest a caller-selected chunk list without re-walking the whole codebase."""
    digests = [digest_chunk(chunk, chat_fn=chat_fn) for chunk in chunks[:max_chunks]]
    return {
        "chunk_count": len(chunks),
        "digested": len(digests),
        "truncated": len(chunks) > max_chunks,
        "digests": digests,
    }


def digest_codebase(root: str, *, chat_fn: Optional[Callable] = None,
                    max_chunks: int = MAX_CHUNKS) -> Dict[str, Any]:
    """Chunk a codebase, digest each chunk (ephemeral children), assemble the result."""
    if not os.path.isdir(root):
        return {"error": f"not a directory: {root}", "digests": []}
    files = collect_files(root)
    chunks = chunk_files(files)
    out = digest_chunks(chunks, chat_fn=chat_fn, max_chunks=max_chunks)
    return {
        "root": root,
        "file_count": len(files),
        **out,
    }
