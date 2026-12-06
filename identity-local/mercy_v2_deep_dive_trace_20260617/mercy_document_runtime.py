"""Document-session helpers for Mercy v2.

The server owns pending previews and route selection; this module owns:

- temp-file upload/session management
- document session lifecycle and cleanup
- subprocess invocation for the document child
- source payload conversion for gather
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

SUPPORTED_DOCUMENT_MIME_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}
DOCUMENT_SESSION_TTL_SECONDS = 60 * 60
DOCUMENT_CHILD_TIMEOUT_SECONDS = 180.0

DocumentChildRunner = Callable[[Dict[str, Any]], Dict[str, Any]]


def _now() -> float:
    return time.time()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _safe_filename(name: str, fallback_ext: str) -> str:
    base = os.path.basename(name or "").strip() or f"upload{fallback_ext}"
    stem, ext = os.path.splitext(base)
    if not ext:
        ext = fallback_ext
    stem = "".join(ch if ch.isalnum() or ch in {"-", "_", "."} else "_" for ch in stem) or "upload"
    return f"{stem}{ext}"


def _temp_root() -> str:
    path = os.path.join(tempfile.gettempdir(), "mercy_v2_document_sessions")
    os.makedirs(path, exist_ok=True)
    return path


@dataclass
class DocumentSession:
    document_session_id: str
    route: str
    filename: str
    mime_type: str
    temp_dir: str
    raw_path: str
    sha256: str
    created_at: float
    prompt: str = ""
    goal: str = ""
    approved_at: float | None = None
    closed_at: float | None = None
    extracted_text: str = ""
    blocks: List[Dict[str, Any]] = field(default_factory=list)
    ocr_warnings: List[str] = field(default_factory=list)
    page_count: int = 0
    engine_used: str = ""
    fallback_used: bool = False

    def is_closed(self) -> bool:
        return self.closed_at is not None


def create_document_session(
    *,
    filename: str,
    mime_type: str,
    content_base64: str,
    route: str,
    prompt: str = "",
    goal: str = "",
) -> DocumentSession:
    if mime_type not in SUPPORTED_DOCUMENT_MIME_TYPES:
        raise ValueError(f"unsupported mime type: {mime_type}")
    payload = base64.b64decode(content_base64.encode("utf-8"), validate=True)
    document_session_id = _new_id("docsession")
    temp_dir = tempfile.mkdtemp(prefix=f"{document_session_id}_", dir=_temp_root())
    safe_name = _safe_filename(filename, SUPPORTED_DOCUMENT_MIME_TYPES[mime_type])
    raw_path = os.path.join(temp_dir, safe_name)
    with open(raw_path, "wb") as fh:
        fh.write(payload)
    return DocumentSession(
        document_session_id=document_session_id,
        route=route,
        filename=safe_name,
        mime_type=mime_type,
        temp_dir=temp_dir,
        raw_path=raw_path,
        sha256=hashlib.sha256(payload).hexdigest(),
        created_at=_now(),
        prompt=prompt,
        goal=goal,
    )


def close_document_session(session: DocumentSession) -> None:
    if session.closed_at is not None:
        return
    session.closed_at = _now()
    shutil.rmtree(session.temp_dir, ignore_errors=True)


def prune_document_sessions(
    sessions: Dict[str, DocumentSession],
    *,
    ttl_seconds: int = DOCUMENT_SESSION_TTL_SECONDS,
) -> List[str]:
    expired: List[str] = []
    cutoff = _now() - ttl_seconds
    for session_id, session in list(sessions.items()):
        if session.is_closed() or session.created_at < cutoff:
            close_document_session(session)
            sessions.pop(session_id, None)
            expired.append(session_id)
    return expired


def launch_document_child(
    payload: Dict[str, Any],
    *,
    child_runner: DocumentChildRunner | None = None,
    entrypoint: str | None = None,
    timeout_seconds: float = DOCUMENT_CHILD_TIMEOUT_SECONDS,
) -> Dict[str, Any]:
    if child_runner is not None:
        return child_runner(payload)

    here = os.path.dirname(os.path.abspath(__file__))
    child_entrypoint = entrypoint or os.path.join(here, "mercy_document_child.py")
    proc = subprocess.Popen(
        [sys.executable, child_entrypoint],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        cwd=here,
    )
    try:
        stdout, stderr = proc.communicate(json.dumps(payload), timeout=timeout_seconds)
        exit_code = proc.returncode
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
        return {
            "status": "error",
            "error": "document child timeout",
            "_stderr": stderr,
            "_exit_code": -1,
        }

    try:
        result = json.loads((stdout or "").strip() or "{}")
    except json.JSONDecodeError:
        result = {"status": "error", "error": "document child returned invalid JSON"}
    result["_stderr"] = stderr
    result["_exit_code"] = exit_code
    if exit_code not in (0, None) and result.get("status") != "error":
        result["status"] = "error"
        result["error"] = f"document child exited {exit_code}"
    return result


def build_document_preview(
    session: DocumentSession,
    ocr_result: Dict[str, Any],
) -> Dict[str, Any]:
    session.extracted_text = str(ocr_result.get("text", "") or "")
    session.blocks = list(ocr_result.get("blocks", []) or [])
    session.ocr_warnings = [str(item) for item in (ocr_result.get("warnings") or [])]
    session.page_count = int(ocr_result.get("page_count", 0) or 0)
    session.engine_used = str(ocr_result.get("engine_used", "") or "")
    session.fallback_used = bool(ocr_result.get("fallback_used", False))

    next_action = (
        "If approved, Mercy will answer questions about this document in a document-specific chat lane."
        if session.route == "doc_chat"
        else "If approved, Mercy will build a gather source preview using this document text."
    )
    return {
        "preview_id": _new_id("documentpreview"),
        "document_session_id": session.document_session_id,
        "mode": "document_preview",
        "status": "pending_approval",
        "approval_required": True,
        "route": session.route,
        "filename": session.filename,
        "mime_type": session.mime_type,
        "sha256": session.sha256,
        "prompt": session.prompt,
        "goal": session.goal,
        "ocr_result": {
            "status": str(ocr_result.get("status", "") or ""),
            "mime_type": session.mime_type,
            "page_count": session.page_count,
            "text": session.extracted_text,
            "blocks": session.blocks,
            "warnings": session.ocr_warnings,
            "engine_used": session.engine_used,
            "fallback_used": session.fallback_used,
            "error": str(ocr_result.get("error", "") or ""),
        },
        "limits": list(session.ocr_warnings),
        "notes_for_user": next_action,
    }


def document_source_payload(session: DocumentSession) -> Dict[str, Any]:
    return {
        "source_id": f"document_{session.document_session_id}",
        "source_kind": "document_text",
        "label": f"Approved document: {session.filename}",
        "locator": f"pages={session.page_count}",
        "text": session.extracted_text,
        "warnings": list(session.ocr_warnings),
        "page_count": session.page_count,
        "mime_type": session.mime_type,
        "filename": session.filename,
    }
