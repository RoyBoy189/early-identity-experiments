#!/usr/bin/env python3
"""Local document OCR + document-QA child for Mercy v2."""

from __future__ import annotations

import io
import json
import os
import sys
from typing import Any, Dict, List, Sequence, Tuple

PDF_PAGE_CAP = 10
OCR_LOW_CONFIDENCE_THRESHOLD = 0.60
OCR_MODEL = os.environ.get("MERCY_V2_DOCUMENT_OCR_MODEL", "gemma4:31b-cloud")
DOC_QA_MODEL = os.environ.get("MERCY_V2_DOCUMENT_QA_MODEL", "gemma4:31b-cloud")

LAYOUT_HINT_PATTERNS = (
    "where", "top", "bottom", "left", "right", "header", "footer", "table",
    "column", "box", "signature", "stamp", "page", "section", "position",
)


def _load_pil_image(path: str):
    from PIL import Image, ImageOps  # noqa: PLC0415

    image = Image.open(path)
    image = ImageOps.exif_transpose(image)
    if image.mode not in {"RGB", "L"}:
        image = image.convert("RGB")
    return image


def _pdf_page_images(path: str, *, page_cap: int = PDF_PAGE_CAP) -> Tuple[List[Tuple[int, Any]], List[str], int]:
    import fitz  # noqa: PLC0415

    doc = fitz.open(path)
    total_pages = len(doc)
    warnings: List[str] = []
    if total_pages > page_cap:
        warnings.append(f"pdf_page_cap_exceeded:{total_pages}>{page_cap}")
    pages: List[Tuple[int, Any]] = []
    for index in range(min(total_pages, page_cap)):
        page = doc.load_page(index)
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
        from PIL import Image  # noqa: PLC0415

        image = Image.open(io.BytesIO(pix.tobytes("png")))
        pages.append((index + 1, image))
    doc.close()
    return pages, warnings, total_pages


def _ocr_image_tesseract(image, *, page_number: int) -> Tuple[str, List[Dict[str, Any]], float]:
    import pytesseract  # noqa: PLC0415

    data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
    texts: List[str] = []
    blocks: List[Dict[str, Any]] = []
    confidences: List[float] = []
    n = len(data.get("text", []))
    for idx in range(n):
        text = str(data.get("text", [""])[idx] or "").strip()
        conf_raw = str(data.get("conf", ["-1"])[idx] or "-1").strip()
        try:
            conf = float(conf_raw)
        except ValueError:
            conf = -1.0
        if not text:
            continue
        texts.append(text)
        if conf >= 0:
            confidences.append(conf / 100.0)
        block_id = f"p{page_number}:b{len(blocks) + 1}"
        blocks.append({
            "id": block_id,
            "page": page_number,
            "bbox": [
                int(data.get("left", [0])[idx] or 0),
                int(data.get("top", [0])[idx] or 0),
                int(data.get("width", [0])[idx] or 0),
                int(data.get("height", [0])[idx] or 0),
            ],
            "text": text,
            "confidence": round(max(conf, 0.0) / 100.0, 3),
        })
    mean_conf = sum(confidences) / len(confidences) if confidences else 0.0
    return " ".join(texts).strip(), blocks, mean_conf


def _ollama_vision_ocr(image_paths: Sequence[str]) -> Dict[str, Any]:
    try:
        import ollama  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover
        return {"text": "", "blocks": [], "warnings": [f"ollama_unavailable:{exc}"]}

    chunks: List[str] = []
    blocks: List[Dict[str, Any]] = []
    for index, image_path in enumerate(image_paths, start=1):
        reply = ollama.chat(
            model=OCR_MODEL,
            messages=[{
                "role": "user",
                "content": (
                    "Transcribe the visible document text faithfully. Return only the text. "
                    "Do not summarize."
                ),
                "images": [image_path],
            }],
            options={"temperature": 0.0, "num_predict": 2200},
        )
        text = str((reply["message"]["content"] or "")).strip()
        chunks.append(text)
        if text:
            blocks.append({
                "id": f"p{index}:vision",
                "page": index,
                "bbox": [],
                "text": text,
                "confidence": 0.5,
            })
    return {
        "text": "\n\n".join(chunk for chunk in chunks if chunk),
        "blocks": blocks,
        "warnings": [],
    }


def _layout_sensitive_question(question: str, blocks: Sequence[Dict[str, Any]], warnings: Sequence[str]) -> bool:
    q = (question or "").lower()
    if any(pattern in q for pattern in LAYOUT_HINT_PATTERNS):
        return True
    if not blocks:
        return True
    if any("low_confidence" in warning or "ocr_empty" in warning for warning in warnings):
        return True
    return False


def _ollama_text_qa(question: str, approved_text: str, blocks: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    try:
        import ollama  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover
        return {"answer": "", "citations": [], "warnings": [f"ollama_unavailable:{exc}"]}

    block_lines = "\n".join(
        f"{block.get('id', '')}: {block.get('text', '')}"
        for block in blocks[:160]
    )
    prompt = (
        "Answer the question using only the approved OCR text and OCR blocks below. "
        "If the answer is not grounded in the text, say so plainly. "
        "Return JSON only with keys answer, citations, warnings.\n\n"
        f"QUESTION:\n{question}\n\n"
        f"APPROVED OCR TEXT:\n{approved_text[:12000]}\n\n"
        f"OCR BLOCKS:\n{block_lines[:12000]}"
    )
    reply = ollama.chat(
        model=DOC_QA_MODEL,
        messages=[{"role": "user", "content": prompt}],
        options={"temperature": 0.1, "num_predict": 1200},
    )
    raw = str(reply["message"]["content"] or "").strip()
    if raw.startswith("```"):
        raw = "\n".join(ln for ln in raw.splitlines() if not ln.strip().startswith("```")).strip()
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        return {"answer": raw, "citations": [], "warnings": ["qa_non_json_output"]}
    return {
        "answer": str(obj.get("answer", "") or ""),
        "citations": [str(item) for item in (obj.get("citations") or [])],
        "warnings": [str(item) for item in (obj.get("warnings") or [])],
    }


def _ollama_vision_qa(question: str, raw_path: str, mime_type: str) -> Dict[str, Any]:
    try:
        import ollama  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover
        return {"answer": "", "citations": [], "warnings": [f"ollama_unavailable:{exc}"]}

    image_paths: List[str]
    temp_paths: List[str] = []
    if mime_type == "application/pdf":
        try:
            pages, warnings, _ = _pdf_page_images(raw_path)
        except Exception as exc:  # noqa: BLE001
            return {
                "answer": "",
                "citations": [],
                "warnings": [f"vision_pdf_unavailable:{type(exc).__name__}"],
            }
        image_paths = []
        for page_number, image in pages:
            path = os.path.join(os.path.dirname(raw_path), f"qa_page_{page_number}.png")
            image.save(path, format="PNG")
            temp_paths.append(path)
            image_paths.append(path)
    else:
        image_paths = [raw_path]
        warnings = []

    reply = ollama.chat(
        model=DOC_QA_MODEL,
        messages=[{
            "role": "user",
            "content": (
                "Answer the question using only what is visible in the attached document image(s). "
                "If not visible, say so plainly. Return JSON only with keys answer, citations, warnings."
                f"\n\nQUESTION:\n{question}"
            ),
            "images": image_paths,
        }],
        options={"temperature": 0.1, "num_predict": 1200},
    )
    raw = str(reply["message"]["content"] or "").strip()
    for path in temp_paths:
        try:
            os.remove(path)
        except OSError:
            pass
    if raw.startswith("```"):
        raw = "\n".join(ln for ln in raw.splitlines() if not ln.strip().startswith("```")).strip()
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        return {"answer": raw, "citations": [], "warnings": ["vision_qa_non_json_output", *warnings]}
    out_warnings = [str(item) for item in (obj.get("warnings") or [])]
    out_warnings.extend(warnings)
    return {
        "answer": str(obj.get("answer", "") or ""),
        "citations": [str(item) for item in (obj.get("citations") or [])],
        "warnings": out_warnings,
    }


def ocr_document(raw_path: str, mime_type: str) -> Dict[str, Any]:
    warnings: List[str] = []
    pages: List[Tuple[int, Any]] = []
    total_pages = 1

    try:
        if mime_type == "application/pdf":
            pages, pdf_warnings, total_pages = _pdf_page_images(raw_path)
            warnings.extend(pdf_warnings)
        else:
            pages = [(1, _load_pil_image(raw_path))]
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"primary_loader_failed:{type(exc).__name__}")
        pages = []

    page_texts: List[str] = []
    all_blocks: List[Dict[str, Any]] = []
    confidences: List[float] = []
    engine_used = "tesseract"
    fallback_used = False

    if pages:
        try:
            for page_number, image in pages:
                text, blocks, conf = _ocr_image_tesseract(image, page_number=page_number)
                if text:
                    page_texts.append(text)
                all_blocks.extend(blocks)
                confidences.append(conf)
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"tesseract_failed:{type(exc).__name__}")
            page_texts = []
            all_blocks = []
            confidences = []
    else:
        warnings.append("ocr_empty")

    approved_text = "\n\n".join(chunk for chunk in page_texts if chunk).strip()
    mean_conf = sum(confidences) / len(confidences) if confidences else 0.0
    if mean_conf and mean_conf < OCR_LOW_CONFIDENCE_THRESHOLD:
        warnings.append(f"ocr_low_confidence:{mean_conf:.3f}")
    if not approved_text:
        warnings.append("ocr_empty")

    if not approved_text or mean_conf < OCR_LOW_CONFIDENCE_THRESHOLD:
        fallback: Dict[str, Any]
        if mime_type == "application/pdf":
            temp_paths: List[str] = []
            try:
                page_images, pdf_warnings, _ = _pdf_page_images(raw_path)
                warnings.extend(pdf_warnings)
                for page_number, image in page_images:
                    temp_path = os.path.join(os.path.dirname(raw_path), f"ocr_page_{page_number}.png")
                    image.save(temp_path, format="PNG")
                    temp_paths.append(temp_path)
                fallback = _ollama_vision_ocr(temp_paths)
            except Exception as exc:  # noqa: BLE001
                fallback = {
                    "text": "",
                    "blocks": [],
                    "warnings": [f"pdf_fallback_unavailable:{type(exc).__name__}"],
                }
            finally:
                for temp_path in temp_paths:
                    try:
                        os.remove(temp_path)
                    except OSError:
                        pass
        else:
            fallback = _ollama_vision_ocr([raw_path])
        warnings.extend(str(item) for item in (fallback.get("warnings") or []))
        if fallback.get("text"):
            approved_text = str(fallback.get("text", "") or "").strip()
            all_blocks = list(fallback.get("blocks") or all_blocks)
            fallback_used = True
            if not page_texts:
                engine_used = "ollama_vision"
            else:
                engine_used = "tesseract+ollama_vision"

    return {
        "status": "ok" if approved_text else "error",
        "mime_type": mime_type,
        "page_count": total_pages,
        "text": approved_text,
        "blocks": all_blocks,
        "warnings": sorted(set(warnings)),
        "engine_used": engine_used,
        "fallback_used": fallback_used,
        "error": "" if approved_text else "no OCR text extracted",
    }


def document_qa(
    *,
    raw_path: str,
    mime_type: str,
    approved_text: str,
    blocks: Sequence[Dict[str, Any]],
    question: str,
    ocr_warnings: Sequence[str],
) -> Dict[str, Any]:
    used_vision = _layout_sensitive_question(question, blocks, ocr_warnings)
    if used_vision:
        qa = _ollama_vision_qa(question, raw_path, mime_type)
        if not qa.get("answer") and approved_text.strip():
            text_qa = _ollama_text_qa(question, approved_text, blocks)
            warnings = [str(item) for item in (qa.get("warnings") or [])]
            warnings.append("vision_qa_fell_back_to_text")
            text_qa["warnings"] = warnings + [str(item) for item in (text_qa.get("warnings") or [])]
            qa = text_qa
    else:
        qa = _ollama_text_qa(question, approved_text, blocks)
    return {
        "status": "ok" if qa.get("answer") else "error",
        "answer": str(qa.get("answer", "") or ""),
        "citations": [str(item) for item in (qa.get("citations") or [])],
        "warnings": [str(item) for item in (qa.get("warnings") or [])],
        "used_vision_pass": used_vision,
        "error": "" if qa.get("answer") else "no document answer produced",
    }


def run_request(payload: Dict[str, Any]) -> Dict[str, Any]:
    mode = str(payload.get("mode", payload.get("op", "")) or "").strip().lower()
    if mode == "ocr":
        return ocr_document(str(payload.get("raw_path", "") or ""), str(payload.get("mime_type", "") or ""))
    if mode == "doc_qa":
        return document_qa(
            raw_path=str(payload.get("raw_path", "") or ""),
            mime_type=str(payload.get("mime_type", "") or ""),
            approved_text=str(payload.get("approved_text", "") or ""),
            blocks=list(payload.get("blocks") or []),
            question=str(payload.get("question", "") or ""),
            ocr_warnings=[str(item) for item in (payload.get("ocr_warnings") or [])],
        )
    return {"status": "error", "error": f"unsupported document mode: {mode}"}


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError as exc:
        print(json.dumps({"status": "error", "error": f"invalid JSON input: {exc}"}))
        return 1
    try:
        result = run_request(payload)
    except Exception as exc:  # noqa: BLE001
        result = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
    print(json.dumps(result))
    return 0 if result.get("status") != "error" else 1


if __name__ == "__main__":
    raise SystemExit(main())
