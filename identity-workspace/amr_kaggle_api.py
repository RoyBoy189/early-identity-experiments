"""Minimal Kaggle REST API client using the CLI's OAuth access token.

The kaggle CLI (2.2.x) flakes on auth for some subcommands; this module
bypasses it for read operations by borrowing its OAuth token and calling
the public v1 REST API directly. Push stays with the CLI (works reliably).

    from amr_kaggle_api import kernel_status, kernel_output
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API_BASE = "https://www.kaggle.com/api/v1"
OWNER = "roypowell"


_TOKEN_CACHE: dict[str, str] = {}


def access_token() -> str:
    if _TOKEN_CACHE:
        return _TOKEN_CACHE["tok"]
    import time

    for _ in range(4):
        try:
            out = subprocess.run(
                [sys.executable, "-m", "kaggle", "auth", "print-access-token"],
                capture_output=True, text=True, check=True, timeout=60,
            )
            tok = out.stdout.strip()
            if len(tok) > 30:
                _TOKEN_CACHE["tok"] = tok
                return tok
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            pass
        time.sleep(1.0)
    raise RuntimeError("could not obtain a Kaggle OAuth access token")


def api_get(path: str, **query: str) -> dict:
    url = f"{API_BASE}{path}"
    if query:
        url += "?" + urllib.parse.urlencode(query)
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {access_token()}"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read())


def kernel_status(slug: str) -> str:
    """slug: 'amr-env-probe' (owner roypowell assumed)."""
    data = api_get("/kernels/status", user_name=OWNER, kernel_slug=slug)
    return str(data.get("status", "UNKNOWN"))


def _fetch_content(req: urllib.request.Request) -> bytes:
    with urllib.request.urlopen(req, timeout=180) as resp:
        return resp.read()


def kernel_output(slug: str, dest_dir: str | Path) -> list[Path]:
    """Download a kernel's session output (files + log) into dest_dir."""
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    page_token = ""
    log_lines: list[str] = []
    while True:
        params = {"user_name": OWNER, "kernel_slug": slug}
        if page_token:
            params["page_token"] = page_token
        data = api_get("/kernels/output", **params)
        for f in data.get("files", []) or []:
            name = f.get("fileName") or f.get("file_name") or "unnamed"
            path = dest / name
            path.parent.mkdir(parents=True, exist_ok=True)
            content = f.get("content")
            if content is not None:
                path.write_bytes(base64.b64decode(content))
            else:
                url = f.get("url") or f.get("urlNullable")
                if not url:
                    continue
                try:
                    req = urllib.request.Request(
                        url, headers={"Authorization": f"Bearer {access_token()}"}
                    )
                    path.write_bytes(_fetch_content(req))
                except urllib.error.HTTPError as exc:
                    print(f"  download failed for {name}: {exc.code}", flush=True)
                    continue
            written.append(path)
        log = data.get("log")
        if log:
            log_lines.append(str(log))
        page_token = data.get("nextPageToken") or data.get("next_page_token") or ""
        if not page_token:
            break
    if log_lines:
        log_path = dest / f"{slug}.log"
        log_path.write_text("\n".join(log_lines), encoding="utf-8")
        written.append(log_path)
    return written


def wait_for_completion(slug: str, poll_s: float = 30.0, timeout_s: float = 900.0) -> str:
    import time

    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        status = kernel_status(slug)
        print(f"  {slug}: {status}", flush=True)
        upper = status.upper()
        if "COMPLETE" in upper or "ERROR" in upper or "CANCEL" in upper:
            return status
        time.sleep(poll_s)
    return "TIMEOUT"
