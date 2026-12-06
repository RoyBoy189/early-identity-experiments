"""Document runtime - local OCR/session guarantees."""

import base64
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_document_child as mdc  # noqa: E402
import mercy_document_runtime as mdr  # noqa: E402


def _fake_upload() -> str:
    return base64.b64encode(b"fake image bytes").decode("ascii")


def test_create_and_prune_document_session_cleans_temp_dir():
    sessions = {}
    session = mdr.create_document_session(
        filename="scan.png",
        mime_type="image/png",
        content_base64=_fake_upload(),
        route="doc_chat",
        prompt="What does it say?",
    )
    sessions[session.document_session_id] = session
    assert os.path.exists(session.raw_path)
    session.created_at = 0.0
    expired = mdr.prune_document_sessions(sessions, ttl_seconds=1)
    assert expired == [session.document_session_id]
    assert session.document_session_id not in sessions
    assert not os.path.exists(session.temp_dir)


def test_launch_document_child_handles_invalid_json(tmp_path):
    child = tmp_path / "bad_child.py"
    child.write_text("print('not-json')\n", encoding="utf-8")
    result = mdr.launch_document_child({"mode": "ocr"}, entrypoint=str(child), timeout_seconds=5.0)
    assert result["status"] == "error"
    assert "invalid JSON" in result["error"]


def test_ocr_document_falls_back_when_tesseract_returns_empty(monkeypatch, tmp_path):
    raw_path = tmp_path / "scan.png"
    raw_path.write_bytes(b"fake")

    monkeypatch.setattr(mdc, "_load_pil_image", lambda path: object())
    monkeypatch.setattr(mdc, "_ocr_image_tesseract", lambda image, page_number: ("", [], 0.0))
    monkeypatch.setattr(
        mdc,
        "_ollama_vision_ocr",
        lambda paths: {
            "text": "Fallback OCR text",
            "blocks": [{"id": "p1:vision", "page": 1, "text": "Fallback OCR text", "bbox": [], "confidence": 0.5}],
            "warnings": ["vision_fallback"],
        },
    )

    result = mdc.ocr_document(str(raw_path), "image/png")
    assert result["status"] == "ok"
    assert result["text"] == "Fallback OCR text"
    assert result["fallback_used"] is True
    assert result["engine_used"] == "ollama_vision"
    assert "ocr_empty" in result["warnings"]


def test_ocr_document_records_pdf_page_cap_warning(monkeypatch, tmp_path):
    raw_path = tmp_path / "notes.pdf"
    raw_path.write_bytes(b"%PDF")

    monkeypatch.setattr(
        mdc,
        "_pdf_page_images",
        lambda path: ([(1, object())], ["pdf_page_cap_exceeded:12>10"], 12),
    )
    monkeypatch.setattr(
        mdc,
        "_ocr_image_tesseract",
        lambda image, page_number: ("PDF text", [{"id": "p1:b1", "page": 1, "text": "PDF text", "bbox": [], "confidence": 0.9}], 0.9),
    )

    result = mdc.ocr_document(str(raw_path), "application/pdf")
    assert result["status"] == "ok"
    assert result["page_count"] == 12
    assert "pdf_page_cap_exceeded:12>10" in result["warnings"]


def test_ocr_document_pdf_fallback_unavailable_degrades_to_error(monkeypatch, tmp_path):
    raw_path = tmp_path / "notes.pdf"
    raw_path.write_bytes(b"%PDF")

    def _broken_pdf_loader(path):
        raise ImportError("fitz missing")

    monkeypatch.setattr(mdc, "_pdf_page_images", _broken_pdf_loader)

    result = mdc.ocr_document(str(raw_path), "application/pdf")
    assert result["status"] == "error"
    assert any("primary_loader_failed:ImportError" == warning for warning in result["warnings"])
    assert any(str(warning).startswith("pdf_fallback_unavailable:") for warning in result["warnings"])


def test_document_qa_prefers_text_for_plain_questions(monkeypatch):
    monkeypatch.setattr(
        mdc,
        "_ollama_text_qa",
        lambda question, approved_text, blocks: {
            "answer": "It is an invoice.",
            "citations": ["p1:b1"],
            "warnings": [],
        },
    )
    monkeypatch.setattr(
        mdc,
        "_ollama_vision_qa",
        lambda question, raw_path, mime_type: {
            "answer": "vision",
            "citations": [],
            "warnings": [],
        },
    )

    result = mdc.document_qa(
        raw_path="scan.png",
        mime_type="image/png",
        approved_text="Invoice",
        blocks=[{"id": "p1:b1", "page": 1, "text": "Invoice"}],
        question="What kind of document is this?",
        ocr_warnings=[],
    )
    assert result["status"] == "ok"
    assert result["answer"] == "It is an invoice."
    assert result["used_vision_pass"] is False


def test_document_qa_uses_vision_for_layout_sensitive_questions(monkeypatch):
    monkeypatch.setattr(
        mdc,
        "_ollama_text_qa",
        lambda question, approved_text, blocks: {
            "answer": "text",
            "citations": [],
            "warnings": [],
        },
    )
    monkeypatch.setattr(
        mdc,
        "_ollama_vision_qa",
        lambda question, raw_path, mime_type: {
            "answer": "Top right says Approved",
            "citations": ["p1:vision"],
            "warnings": [],
        },
    )

    result = mdc.document_qa(
        raw_path="scan.png",
        mime_type="image/png",
        approved_text="Approved",
        blocks=[{"id": "p1:b1", "page": 1, "text": "Approved"}],
        question="What is written in the top right?",
        ocr_warnings=[],
    )
    assert result["status"] == "ok"
    assert result["answer"] == "Top right says Approved"
    assert result["used_vision_pass"] is True


def test_document_qa_falls_back_to_text_when_pdf_vision_is_unavailable(monkeypatch):
    monkeypatch.setattr(
        mdc,
        "_ollama_text_qa",
        lambda question, approved_text, blocks: {
            "answer": "Fallback text answer",
            "citations": ["p1:b1"],
            "warnings": [],
        },
    )
    monkeypatch.setattr(
        mdc,
        "_ollama_vision_qa",
        lambda question, raw_path, mime_type: {
            "answer": "",
            "citations": [],
            "warnings": ["vision_pdf_unavailable:ImportError"],
        },
    )

    result = mdc.document_qa(
        raw_path="notes.pdf",
        mime_type="application/pdf",
        approved_text="Fallback text answer",
        blocks=[{"id": "p1:b1", "page": 1, "text": "Fallback text answer"}],
        question="What is written in the top right?",
        ocr_warnings=[],
    )
    assert result["status"] == "ok"
    assert result["answer"] == "Fallback text answer"
    assert result["used_vision_pass"] is True
    assert "vision_qa_fell_back_to_text" in result["warnings"]
