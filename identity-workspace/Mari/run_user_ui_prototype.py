#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import mimetypes
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Mari.user_ui_service import (
    DEFAULT_UI_LOG_DIR,
    build_runtime_ready_payload,
    build_user_workflow_catalog,
    create_user_workflow,
    inspect_spreadsheet_attachment,
    preview_batch_records,
    suggest_workflow_mode,
    run_user_workflow,
)

STATIC_DIR = Path(__file__).resolve().with_name("user_ui_prototype")


def build_handler(*, log_dir: Path):
    class MariUserUiHandler(BaseHTTPRequestHandler):
        server_version = "MariUserUiPrototype/0.1"

        def _send_bytes(self, payload: bytes, content_type: str, status: int = 200) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)

        def _send_json(self, payload: dict, status: int = 200) -> None:
            self._send_bytes(json.dumps(payload, indent=2).encode("utf-8"), "application/json; charset=utf-8", status)

        def _serve_static(self, relative_path: str) -> None:
            safe_name = relative_path.lstrip("/") or "index.html"
            path = STATIC_DIR / safe_name
            if not path.exists() or not path.is_file():
                self._send_json({"error": f"Static asset not found: {safe_name}"}, status=404)
                return
            content_type, _ = mimetypes.guess_type(str(path))
            self._send_bytes(
                path.read_bytes(),
                content_type or "application/octet-stream",
                status=200,
            )

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                self._serve_static("index.html")
                return
            if parsed.path == "/styles.css":
                self._serve_static("styles.css")
                return
            if parsed.path == "/app.js":
                self._serve_static("app.js")
                return
            if parsed.path == "/api/workflows":
                payload = {
                    "workflows": build_user_workflow_catalog(),
                    **build_runtime_ready_payload(),
                }
                self._send_json(payload)
                return
            self._send_json({"error": f"Unknown path: {parsed.path}"}, status=404)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            try:
                content_length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(content_length).decode("utf-8") or "{}")
                if parsed.path == "/api/suggest-mode":
                    message = str(payload.get("message", "")).strip()
                    if not message:
                        self._send_json({"error": "message is required."}, status=400)
                        return
                    self._send_json(suggest_workflow_mode(message), status=200)
                    return
                if parsed.path == "/api/inspect-spreadsheet":
                    attachment = payload.get("attachment")
                    if not isinstance(attachment, dict):
                        self._send_json({"error": "attachment is required."}, status=400)
                        return
                    self._send_json(inspect_spreadsheet_attachment(attachment), status=200)
                    return
                if parsed.path == "/api/preview-batch-records":
                    workflow_id = str(payload.get("workflowId", "")).strip()
                    attachments = list(payload.get("attachments") or [])
                    if not workflow_id:
                        self._send_json({"error": "workflowId is required."}, status=400)
                        return
                    if not attachments:
                        self._send_json({"error": "attachments are required."}, status=400)
                        return
                    self._send_json(
                        preview_batch_records(
                            workflow_id=workflow_id,
                            attachments=attachments,
                            log_dir=log_dir,
                        ),
                        status=200,
                    )
                    return
                if parsed.path == "/api/run-workflow":
                    workflow_id = str(payload.get("workflowId", "")).strip()
                    if not workflow_id:
                        self._send_json({"error": "workflowId is required."}, status=400)
                        return
                    result = run_user_workflow(
                        workflow_id=workflow_id,
                        user_id=str(payload.get("userId", "")).strip(),
                        starter_message=str(payload.get("starterMessage", "")).strip(),
                        attachments=list(payload.get("attachments") or []),
                        log_dir=log_dir,
                    )
                    self._send_json(result, status=200)
                    return
                if parsed.path == "/api/create-workflow":
                    required_fields = ["name", "description", "outputLabel", "itemLabel", "styleInstructions"]
                    missing = [field for field in required_fields if not str(payload.get(field, "")).strip()]
                    if missing:
                        self._send_json({"error": f"Missing required fields: {', '.join(missing)}"}, status=400)
                        return
                    result = create_user_workflow(
                        name=str(payload.get("name", "")).strip(),
                        description=str(payload.get("description", "")).strip(),
                        output_label=str(payload.get("outputLabel", "")).strip(),
                        item_label=str(payload.get("itemLabel", "")).strip(),
                        style_instructions=str(payload.get("styleInstructions", "")).strip(),
                        required_sections=[str(item).strip() for item in (payload.get("requiredSections") or []) if str(item).strip()],
                        record_source_format=str(payload.get("recordSourceFormat", "auto")).strip() or "auto",
                        max_words=int(payload.get("maxWords", 180) or 180),
                        default_constraint_profile=str(payload.get("defaultConstraintProfile", "specific")).strip() or "specific",
                        stable_privacy=str(payload.get("stablePrivacy", "private")).strip() or "private",
                        tone_notes=str(payload.get("toneNotes", "")).strip(),
                    )
                    self._send_json(result, status=200)
                    return
                self._send_json({"error": f"Unknown path: {parsed.path}"}, status=404)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=400)
            except RuntimeError as exc:
                self._send_json({"error": str(exc)}, status=503)
            except Exception as exc:  # pragma: no cover - last-resort guard
                self._send_json({"error": f"Unexpected server error: {exc}"}, status=500)

        def log_message(self, format: str, *args) -> None:  # noqa: A003
            return

    return MariUserUiHandler


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Mari user UI prototype")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--log-dir", default=str(DEFAULT_UI_LOG_DIR))
    args = parser.parse_args()

    log_dir = Path(args.log_dir)
    if not log_dir.is_absolute():
        log_dir = Path(__file__).resolve().parents[1] / log_dir
    log_dir.mkdir(parents=True, exist_ok=True)

    handler = build_handler(log_dir=log_dir)
    server = ThreadingHTTPServer((args.host, args.port), handler)
    print(f"Mari user UI prototype running at http://{args.host}:{args.port}")
    print(f"Logs: {log_dir}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
