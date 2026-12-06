#!/usr/bin/env python3
"""Saved dogfood for the local document pipeline."""

from __future__ import annotations

import base64
import json
import os
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageDraw

import mercy_server
from mercy_bridge import MercyV2Bridge


HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "experiments" / "out"


def _ts() -> str:
    return time.strftime("%Y%m%d_%H%M%S")


def _png_payload() -> tuple[str, str]:
    tmp = Path(tempfile.mkdtemp(prefix="mercy_doc_dogfood_"))
    path = tmp / "invoice.png"
    image = Image.new("RGB", (900, 420), "white")
    draw = ImageDraw.Draw(image)
    draw.text((40, 50), "Invoice 42", fill="black")
    draw.text((40, 130), "Amount Due: $180", fill="black")
    draw.text((40, 210), "Due Friday", fill="black")
    image.save(path, format="PNG")
    payload = base64.b64encode(path.read_bytes()).decode("ascii")
    return str(path), payload


def _write_artifacts(stem: str, data: dict) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = OUT_DIR / f"{stem}.json"
    md_path = OUT_DIR / f"{stem}.md"
    json_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    image_case = data.get("image_doc_chat", {})
    gather_case = data.get("image_gather_preview", {})
    pdf_case = data.get("pdf_status", {})
    md = [
        "# Mercy v2 Document Dogfood",
        "",
        f"- Timestamp: `{data.get('timestamp', '')}`",
        f"- OCR image doc-chat status: `{image_case.get('status', '')}`",
        f"- OCR gather-preview status: `{gather_case.get('status', '')}`",
        f"- PDF status: `{pdf_case.get('status', '')}`",
        "",
        "## Image -> Doc Chat",
        "",
        f"- Preview status: `{image_case.get('preview_status', '')}`",
        f"- OCR engine: `{image_case.get('engine_used', '')}`",
        f"- Fallback used: `{image_case.get('fallback_used', False)}`",
        f"- OCR warnings: `{image_case.get('warnings', [])}`",
        f"- Answer: `{image_case.get('answer', '')}`",
        "",
        "## Image -> Gather Preview",
        "",
        f"- Preview mode: `{gather_case.get('mode', '')}`",
        f"- Source count: `{gather_case.get('source_count', 0)}`",
        f"- Document source present: `{gather_case.get('has_document_source', False)}`",
        "",
        "## PDF",
        "",
        f"- Status: `{pdf_case.get('status', '')}`",
        f"- Note: `{pdf_case.get('note', '')}`",
    ]
    md_path.write_text("\n".join(md), encoding="utf-8")


def main() -> int:
    saved_bridge = mercy_server.BRIDGE
    saved_previews = mercy_server.PENDING_PREVIEWS
    saved_sessions = mercy_server.DOCUMENT_SESSIONS
    saved_runner = mercy_server.DOCUMENT_CHILD_RUNNER
    work = Path(tempfile.mkdtemp(prefix="mercy_doc_dogfood_state_"))
    mercy_server.BRIDGE = MercyV2Bridge(user_id="document_dogfood", spine_path=str(work / "spine.json"))
    mercy_server.PENDING_PREVIEWS = {}
    mercy_server.DOCUMENT_SESSIONS = {}
    mercy_server.DOCUMENT_CHILD_RUNNER = None
    results: dict = {"timestamp": _ts()}
    try:
        image_path, payload = _png_payload()
        preview = mercy_server._document_preview_response(
            filename=os.path.basename(image_path),
            mime_type="image/png",
            content_base64=payload,
            route="doc_chat",
            prompt="What amount is due?",
        )
        approved = mercy_server._approve_document_preview(preview["preview_id"], approved=True)
        image_result = approved.get("chat_result", {})
        results["image_doc_chat"] = {
            "status": "ok" if approved.get("approved") else "error",
            "preview_status": preview.get("status", ""),
            "engine_used": preview.get("ocr_result", {}).get("engine_used", ""),
            "fallback_used": preview.get("ocr_result", {}).get("fallback_used", False),
            "warnings": list(preview.get("ocr_result", {}).get("warnings", [])),
            "answer": image_result.get("answer", image_result.get("error", "")),
        }
        if approved.get("document_session_id"):
            mercy_server._close_document_session_response(approved["document_session_id"])

        gather_preview_seed = mercy_server._document_preview_response(
            filename=os.path.basename(image_path),
            mime_type="image/png",
            content_base64=payload,
            route="gather",
            goal="Research what this invoice implies about payment timing.",
        )
        gather_approved = mercy_server._approve_document_preview(gather_preview_seed["preview_id"], approved=True)
        gather_preview = gather_approved.get("gather_preview", {})
        results["image_gather_preview"] = {
            "status": "ok" if gather_approved.get("approved") else "error",
            "mode": gather_preview.get("mode", ""),
            "source_count": len(gather_preview.get("sources", [])),
            "has_document_source": any(
                source.get("source_kind") == "document_text"
                for source in gather_preview.get("sources", [])
            ),
        }

        try:
            import fitz  # noqa: F401
        except Exception as exc:  # noqa: BLE001
            results["pdf_status"] = {
                "status": "blocked",
                "note": f"PyMuPDF unavailable: {type(exc).__name__}",
            }
        else:
            results["pdf_status"] = {
                "status": "not_run",
                "note": "PDF dependency is present, but no PDF dogfood case is authored in this runner yet.",
            }
    finally:
        for session in list(mercy_server.DOCUMENT_SESSIONS.values()):
            mercy_server.close_document_session(session)
        mercy_server.DOCUMENT_SESSIONS = saved_sessions
        mercy_server.PENDING_PREVIEWS = saved_previews
        mercy_server.DOCUMENT_CHILD_RUNNER = saved_runner
        mercy_server.BRIDGE = saved_bridge

    stem = f"mercy_v2_document_dogfood_{results['timestamp']}"
    _write_artifacts(stem, results)
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
