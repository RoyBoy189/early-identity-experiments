#!/usr/bin/env python
"""Real browser E2E for the Stage 4 validation preview/result UI."""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import websockets


ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "experiments" / "out"


def now_stamp() -> str:
    return time.strftime("%Y%m%d_%H%M%S")


def browser_path() -> str:
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    raise RuntimeError("No Chrome/Edge browser binary found in standard locations")


def http_text(url: str, timeout: float = 10.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "mercy-stage4-e2e"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read().decode("utf-8")


def wait_for_http(url: str, timeout_s: float = 60.0) -> None:
    deadline = time.time() + timeout_s
    last = ""
    while time.time() < deadline:
        try:
            http_text(url, timeout=5.0)
            return
        except Exception as exc:  # noqa: BLE001
            last = str(exc)
        time.sleep(0.5)
    raise RuntimeError(f"Timed out waiting for {url}: {last}")


def fetch_json(url: str, timeout_s: float = 30.0) -> Any:
    deadline = time.time() + timeout_s
    last = ""
    while time.time() < deadline:
        try:
            return json.loads(http_text(url, timeout=5.0))
        except Exception as exc:  # noqa: BLE001
            last = str(exc)
        time.sleep(0.25)
    raise RuntimeError(f"Timed out fetching {url}: {last}")


def wait_for_page_target(debug_port: int, prefix: str, timeout_s: float = 30.0) -> str:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            targets = fetch_json(f"http://127.0.0.1:{debug_port}/json/list", timeout_s=5.0)
            for target in targets:
                if target.get("type") == "page" and str(target.get("url", "")).startswith(prefix):
                    ws_url = target.get("webSocketDebuggerUrl")
                    if ws_url:
                        return str(ws_url)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for page target {prefix}")


@dataclass
class CDPClient:
    ws_url: str
    websocket: Any | None = None
    next_id: int = 1
    pending: dict[int, asyncio.Future[Any]] = field(default_factory=dict)
    reader_task: asyncio.Task[Any] | None = None

    async def connect(self) -> None:
        self.websocket = await websockets.connect(self.ws_url, max_size=50_000_000)
        self.reader_task = asyncio.create_task(self._reader())

    async def _reader(self) -> None:
        assert self.websocket is not None
        async for raw in self.websocket:
            msg = json.loads(raw)
            if "id" in msg:
                future = self.pending.pop(int(msg["id"]), None)
                if future and not future.done():
                    if "error" in msg:
                        future.set_exception(RuntimeError(json.dumps(msg["error"])))
                    else:
                        future.set_result(msg.get("result", {}))

    async def send(self, method: str, params: dict[str, Any] | None = None) -> Any:
        if self.websocket is None:
            raise RuntimeError("CDP websocket is not connected")
        msg_id = self.next_id
        self.next_id += 1
        loop = asyncio.get_running_loop()
        future: asyncio.Future[Any] = loop.create_future()
        self.pending[msg_id] = future
        await self.websocket.send(json.dumps({"id": msg_id, "method": method, "params": params or {}}))
        return await future

    async def eval(self, expression: str) -> Any:
        result = await self.send(
            "Runtime.evaluate",
            {
                "expression": expression,
                "returnByValue": True,
                "awaitPromise": True,
            },
        )
        if "exceptionDetails" in result:
            raise RuntimeError(json.dumps(result["exceptionDetails"]))
        value = result.get("result", {})
        return value.get("value")

    async def close(self) -> None:
        if self.websocket is not None:
            await self.websocket.close()
        if self.reader_task is not None:
            try:
                await self.reader_task
            except Exception:  # noqa: BLE001
                pass


async def wait_for_predicate(
    client: CDPClient,
    predicate_expression: str,
    timeout_s: float = 90.0,
    interval_s: float = 0.25,
) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        ok = await client.eval(f"(() => Boolean({predicate_expression}))()")
        if ok:
            return
        await asyncio.sleep(interval_s)
    raise RuntimeError(f"Timed out waiting for predicate: {predicate_expression}")


def workspace_files(root_dir: Path) -> list[str]:
    if not root_dir.exists():
        return []
    out: list[str] = []
    for path in root_dir.rglob("*"):
        if path.is_file():
            out.append(path.relative_to(root_dir).as_posix())
    return sorted(out)


def _fallback_visible_field(text: str, label: str) -> str:
    lines = [line.strip() for line in text.splitlines()]
    for index, line in enumerate(lines):
        if line.upper() == label.upper() and index + 1 < len(lines):
            return lines[index + 1].strip()
    return ""


async def run() -> int:
    stamp = now_stamp()
    port = 8776
    debug_port = 9228
    workdir = ROOT / "runtime_state" / "browser_stage4_e2e" / stamp
    workdir.mkdir(parents=True, exist_ok=True)
    spine_path = Path(tempfile.gettempdir()) / f"mercy_stage4_browser_{stamp}.json"

    env = os.environ.copy()
    env.update(
        {
            "MERCY_V2_PORT": str(port),
            "MERCY_V2_USER_ID": f"browser_stage4_{stamp}",
            "MERCY_V2_SPINE_PATH": str(spine_path),
            "MERCY_V2_STAGE4_AUDITOR_BACKEND": "ollama",
            "MERCY_V2_STAGE4_AUDITOR_MODEL": "glm-4.6:cloud",
            "MERCY_V2_STAGE4_AUDITOR_FALLBACK_MODEL": "gemma4:31b-cloud",
            "PYTHONIOENCODING": "utf-8",
        }
    )

    server = subprocess.Popen(
        ["python", str(ROOT / "mercy_server.py")],
        cwd=str(ROOT.parent),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )

    browser_profile = Path(tempfile.mkdtemp(prefix="mercy_stage4_browser_profile_"))
    browser = subprocess.Popen(
        [
            browser_path(),
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            f"--remote-debugging-port={debug_port}",
            f"--user-data-dir={browser_profile}",
            f"http://127.0.0.1:{port}/",
        ],
        cwd=str(ROOT.parent),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )

    goal = (
        "Create a tiny Python module math_utils.py with add(a, b) and subtract(a, b). "
        "Add test_math_utils.py using unittest and a short README. "
        "Include a parent validation check that runs python -m unittest discover -p test_*.py."
    )
    result: dict[str, Any] = {
        "timestamp": stamp,
        "port": port,
        "debug_port": debug_port,
        "browser": Path(browser.args[0]).name if browser.args else "",
        "auditor_model_requested": "glm-4.6:cloud",
        "workdir": str(workdir),
        "goal": goal,
    }

    client: CDPClient | None = None
    try:
        wait_for_http(f"http://127.0.0.1:{port}/", timeout_s=60.0)
        ws_url = wait_for_page_target(debug_port, f"http://127.0.0.1:{port}/", timeout_s=30.0)
        client = CDPClient(ws_url)
        await client.connect()
        await client.send("Page.enable")
        await client.send("Runtime.enable")
        await client.send("Page.navigate", {"url": f"http://127.0.0.1:{port}/"})
        await wait_for_predicate(client, "document.readyState === 'complete'", timeout_s=30.0)

        setup = f"""
        (() => {{
          document.querySelector('[data-mode="plan"]').click();
          document.querySelector('#stage4-goal').value = {json.dumps(goal)};
          document.querySelector('#stage4-workdir').value = {json.dumps(str(workdir))};
          document.querySelector('#stage4-form').requestSubmit();
          return true;
        }})()
        """
        await client.eval(setup)
        await wait_for_predicate(client, "!!document.querySelector('#stage4-approve-btn')", timeout_s=240.0)
        await wait_for_predicate(
            client,
            "document.querySelector('#stage4-preview-out').innerText.length > 40",
            timeout_s=120.0,
        )
        preview_text = await client.eval("document.querySelector('#stage4-preview-out').innerText")
        result["preview_excerpt"] = str(preview_text or "")[:2000]

        await client.eval("document.querySelector('#stage4-approve-btn').click(); true")
        await wait_for_predicate(
            client,
            """(() => {
              const text = (document.querySelector('#stage4-result-out')?.innerText || '').trim();
              return text.length > 0 && !text.startsWith('running approved Stage 4 worker build...');
            })()""",
            timeout_s=300.0,
        )
        result_text = await client.eval("document.querySelector('#stage4-result-out').innerText")
        result["result_excerpt"] = str(result_text or "")[:5000]
        normalized_excerpt = result["result_excerpt"].upper()
        if "DETERMINISTIC WITNESS" not in normalized_excerpt or "BUILDER-AUDITOR" not in normalized_excerpt:
            raise RuntimeError(f"Stage 4 browser result did not render the expected validation sections. Result text was:\n{result['result_excerpt']}")
        raw_result_json = await client.eval(
            """
            (() => {
              const details = Array.from(document.querySelectorAll('#stage4-result-out details.tech'));
              const target = details.find((item) => {
                const summary = item.querySelector('summary');
                return summary && summary.innerText.trim() === 'Technical detail';
              });
              const pre = target ? target.querySelector('pre') : null;
              return pre ? pre.innerText : '';
            })()
            """
        )
        if raw_result_json:
            result["result_payload"] = json.loads(str(raw_result_json))
        result["workspace_files"] = workspace_files(workdir)
        payload = result.get("result_payload", {})
        validation = payload.get("validation", {})
        auditor = validation.get("auditor", {})
        visible_text = str(result.get("result_excerpt", ""))
        result["stage4_status"] = payload.get("overall_status", "") or _fallback_visible_field(visible_text, "Stage 4 result").lower()
        result["validation_status"] = validation.get("status", "") or _fallback_visible_field(visible_text, "validation status").lower()
        result["auditor_model"] = auditor.get("model", "") or _fallback_visible_field(visible_text, "BUILDER-AUDITOR")
        backend_match = re.search(r"backend:\s*([^\n]+)", visible_text, flags=re.IGNORECASE)
        result["auditor_backend"] = auditor.get("backend", "") or (backend_match.group(1).strip() if backend_match else "")
        result["success"] = True
    except Exception as exc:  # noqa: BLE001
        result["error"] = str(exc)
        result["workspace_files"] = workspace_files(workdir)
    finally:
        if client is not None:
            await client.close()
        browser.kill()
        server.kill()
        try:
            _, server_err = server.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            server.kill()
            _, server_err = server.communicate()
        try:
            _, browser_err = browser.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            browser.kill()
            _, browser_err = browser.communicate()
        result["server_stderr"] = server_err[-6000:]
        result["browser_stderr"] = browser_err[-4000:]
        shutil.rmtree(browser_profile, ignore_errors=True)
        try:
            spine_path.unlink(missing_ok=True)
        except Exception:  # noqa: BLE001
            pass

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = f"mercy_v2_browser_stage4_e2e_{stamp}"
    json_path = OUT_DIR / f"{stem}.json"
    md_path = OUT_DIR / f"{stem}.md"
    json_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

    lines = [
        "# Mercy v2 Browser Stage 4 E2E",
        "",
        f"- Timestamp: `{stamp}`",
        f"- Browser: `{result.get('browser', '')}`",
        f"- Requested auditor: `{result.get('auditor_model_requested', '')}`",
        f"- Actual auditor: `{result.get('auditor_model', '(unknown)')}`",
        f"- Overall status: `{result.get('stage4_status', 'error')}`",
        f"- Validation status: `{result.get('validation_status', 'error')}`",
        f"- Workspace: `{workdir}`",
    ]
    if result.get("error"):
        lines.extend(["", "## Error", "", "```text", str(result["error"]), "```"])
    else:
        lines.extend(
            [
                "",
                "## Preview",
                "",
                "```text",
                str(result.get("preview_excerpt", "")),
                "```",
                "",
                "## Result",
                "",
                "```text",
                str(result.get("result_excerpt", "")),
                "```",
                "",
                "## Workspace Files",
                "",
            ]
        )
        for file in result.get("workspace_files", []):
            lines.append(f"- `{file}`")
    md_path.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if not result.get("error") else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
