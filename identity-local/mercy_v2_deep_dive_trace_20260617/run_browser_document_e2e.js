#!/usr/bin/env node
"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");
const { spawn } = require("child_process");

const ROOT = path.resolve(__dirname);
const OUT_DIR = path.join(ROOT, "experiments", "out");

function nowStamp() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}_${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}`;
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function browserPath() {
  const candidates = [
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
    "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
  ];
  for (const p of candidates) {
    if (fs.existsSync(p)) return p;
  }
  throw new Error("No Chrome/Edge browser binary found in standard locations");
}

async function waitForHttp(url, timeoutMs = 60000) {
  const deadline = Date.now() + timeoutMs;
  let last = "";
  while (Date.now() < deadline) {
    try {
      const res = await fetch(url);
      if (res.ok) return;
      last = "http " + res.status;
    } catch (err) {
      last = String(err);
    }
    await sleep(500);
  }
  throw new Error(`Timed out waiting for ${url}: ${last}`);
}

async function fetchJson(url, timeoutMs = 30000) {
  const deadline = Date.now() + timeoutMs;
  let last = "";
  while (Date.now() < deadline) {
    try {
      const res = await fetch(url);
      if (res.ok) return res.json();
      last = "http " + res.status;
    } catch (err) {
      last = String(err);
    }
    await sleep(250);
  }
  throw new Error(`Timed out fetching ${url}: ${last}`);
}

class CDPClient {
  constructor(wsUrl) {
    this.wsUrl = wsUrl;
    this.ws = null;
    this.nextId = 1;
    this.pending = new Map();
    this.events = new Map();
  }

  async connect() {
    await new Promise((resolve, reject) => {
      const ws = new WebSocket(this.wsUrl);
      this.ws = ws;
      ws.onopen = () => resolve();
      ws.onerror = (err) => reject(err);
      ws.onmessage = (evt) => {
        const msg = JSON.parse(evt.data);
        if (msg.id && this.pending.has(msg.id)) {
          const { resolve, reject } = this.pending.get(msg.id);
          this.pending.delete(msg.id);
          if (msg.error) reject(new Error(JSON.stringify(msg.error)));
          else resolve(msg.result || {});
          return;
        }
        if (msg.method) {
          const handlers = this.events.get(msg.method) || [];
          for (const handler of handlers) handler(msg.params || {});
        }
      };
      ws.onclose = () => {
        for (const { reject } of this.pending.values()) {
          reject(new Error("CDP websocket closed"));
        }
        this.pending.clear();
      };
    });
  }

  on(method, handler) {
    const handlers = this.events.get(method) || [];
    handlers.push(handler);
    this.events.set(method, handlers);
  }

  send(method, params = {}) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }

  async eval(expression) {
    const result = await this.send("Runtime.evaluate", {
      expression,
      awaitPromise: true,
      returnByValue: true,
    });
    return result.result ? result.result.value : undefined;
  }

  async close() {
    if (this.ws) this.ws.close();
  }
}

async function waitForPageTarget(debugPort, expectedPrefix, timeoutMs = 30000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const targets = await fetchJson(`http://127.0.0.1:${debugPort}/json/list`, 5000);
      const page = targets.find((t) => t.type === "page" && (t.url.startsWith(expectedPrefix) || t.url === "about:blank"));
      if (page && page.webSocketDebuggerUrl) return page.webSocketDebuggerUrl;
    } catch (_err) {
      // keep polling
    }
    await sleep(250);
  }
  throw new Error("Timed out waiting for page target");
}

async function waitForPredicate(client, predicateExpression, timeoutMs = 90000, intervalMs = 250) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const ok = await client.eval(`(() => Boolean(${predicateExpression}))()`);
    if (ok) return true;
    await sleep(intervalMs);
  }
  throw new Error(`Timed out waiting for predicate: ${predicateExpression}`);
}

function scriptLiteral(s) {
  return JSON.stringify(String(s));
}

async function run() {
  const stamp = nowStamp();
  const port = 8775;
  const debugPort = 9227;
  const browserExe = browserPath();
  const serverEnv = {
    ...process.env,
    MERCY_V2_PORT: String(port),
    MERCY_V2_USER_ID: `browser_e2e_${stamp}`,
    MERCY_V2_SPINE_PATH: path.join(os.tmpdir(), `mercy_browser_e2e_${stamp}.json`),
    PYTHONIOENCODING: "utf-8",
  };
  const server = spawn("python", [path.join(ROOT, "mercy_server.py")], {
    cwd: path.dirname(ROOT),
    env: serverEnv,
    stdio: ["ignore", "pipe", "pipe"],
  });
  let serverStdout = "";
  let serverStderr = "";
  server.stdout.on("data", (buf) => { serverStdout += buf.toString("utf8"); });
  server.stderr.on("data", (buf) => { serverStderr += buf.toString("utf8"); });

  const browserUserDataDir = fs.mkdtempSync(path.join(os.tmpdir(), "mercy_browser_profile_"));
  const browser = spawn(browserExe, [
    "--headless=new",
    "--disable-gpu",
    "--no-first-run",
    "--no-default-browser-check",
    `--remote-debugging-port=${debugPort}`,
    `--user-data-dir=${browserUserDataDir}`,
    `http://127.0.0.1:${port}/`,
  ], {
    cwd: path.dirname(ROOT),
    stdio: ["ignore", "pipe", "pipe"],
  });
  let browserStdout = "";
  let browserStderr = "";
  browser.stdout.on("data", (buf) => { browserStdout += buf.toString("utf8"); });
  browser.stderr.on("data", (buf) => { browserStderr += buf.toString("utf8"); });

  const result = {
    timestamp: stamp,
    port,
    debugPort,
    browser: path.basename(browserExe),
  };

  let client = null;
  try {
    await waitForHttp(`http://127.0.0.1:${port}/`, 60000);
    const wsUrl = await waitForPageTarget(debugPort, `http://127.0.0.1:${port}/`, 30000);
    client = new CDPClient(wsUrl);
    await client.connect();
    await client.send("Page.enable");
    await client.send("Runtime.enable");
    await client.send("Page.navigate", { url: `http://127.0.0.1:${port}/` });
    await waitForPredicate(client, "document.readyState === 'complete'", 30000);

    const imageSetup = `
      (async () => {
        const mkFile = async () => {
          const canvas = document.createElement('canvas');
          canvas.width = 960;
          canvas.height = 420;
          const ctx = canvas.getContext('2d');
          ctx.fillStyle = 'white';
          ctx.fillRect(0, 0, canvas.width, canvas.height);
          ctx.fillStyle = 'black';
          ctx.font = '48px Arial';
          ctx.fillText('Invoice 42', 40, 80);
          ctx.font = '38px Arial';
          ctx.fillText('Amount Due: $180', 40, 170);
          ctx.fillText('Due Friday', 40, 250);
          const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/png'));
          return new File([blob], 'invoice.png', { type: 'image/png' });
        };
        document.querySelector('[data-mode="document"]').click();
        const input = document.querySelector('#document-file');
        const route = document.querySelector('#document-route');
        route.value = 'doc_chat';
        route.dispatchEvent(new Event('change', { bubbles: true }));
        document.querySelector('#document-prompt').value = 'What amount is due?';
        document.querySelector('#document-goal').value = '';
        const dt = new DataTransfer();
        dt.items.add(await mkFile());
        input.files = dt.files;
        document.querySelector('#document-form').requestSubmit();
        return true;
      })()
    `;
    await client.eval(imageSetup);
    await waitForPredicate(client, "!!document.querySelector('#document-approve-btn')", 120000);
    const previewText = await client.eval("document.querySelector('#document-preview-out').innerText");
    await client.eval("document.querySelector('#document-approve-btn').click(); true");
    await waitForPredicate(client, "document.querySelector('#document-result-out').innerText.includes('180') || document.querySelector('#document-result-out').innerText.includes('$180')", 120000);
    const docChatText = await client.eval("document.querySelector('#document-result-out').innerText");
    result.document_chat = {
      status: "ok",
      preview_excerpt: String(previewText || "").slice(0, 500),
      result_excerpt: String(docChatText || "").slice(0, 500),
    };

    if (await client.eval("!!document.querySelector('#document-close-btn')")) {
      await client.eval("document.querySelector('#document-close-btn').click(); true");
    }

    const gatherSetup = `
      (async () => {
        const mkFile = async () => {
          const canvas = document.createElement('canvas');
          canvas.width = 960;
          canvas.height = 420;
          const ctx = canvas.getContext('2d');
          ctx.fillStyle = 'white';
          ctx.fillRect(0, 0, canvas.width, canvas.height);
          ctx.fillStyle = 'black';
          ctx.font = '48px Arial';
          ctx.fillText('Invoice 42', 40, 80);
          ctx.font = '38px Arial';
          ctx.fillText('Amount Due: $180', 40, 170);
          ctx.fillText('Due Friday', 40, 250);
          const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/png'));
          return new File([blob], 'invoice.png', { type: 'image/png' });
        };
        document.querySelector('[data-mode="document"]').click();
        const input = document.querySelector('#document-file');
        const route = document.querySelector('#document-route');
        route.value = 'gather';
        route.dispatchEvent(new Event('change', { bubbles: true }));
        document.querySelector('#document-prompt').value = '';
        document.querySelector('#document-goal').value = 'Research what this invoice implies about payment timing.';
        const dt = new DataTransfer();
        dt.items.add(await mkFile());
        input.files = dt.files;
        document.querySelector('#document-form').requestSubmit();
        return true;
      })()
    `;
    await client.eval(gatherSetup);
    await waitForPredicate(client, "!!document.querySelector('#document-approve-btn')", 120000);
    await client.eval("document.querySelector('#document-approve-btn').click(); true");
    await waitForPredicate(client, "!!document.querySelector('#document-gather-btn')", 120000);
    const gatherPreviewText = await client.eval("document.querySelector('#document-result-out').innerText");
    await client.eval("document.querySelector('#document-gather-btn').click(); true");
    await waitForPredicate(client, "document.querySelector('#document-result-out').innerText.includes('Build plan from this') || document.querySelector('#document-result-out').innerText.includes('No findings gathered.') || document.querySelector('#document-result-out').innerText.includes('Research')", 180000);
    const gatherResultText = await client.eval("document.querySelector('#document-result-out').innerText");
    result.document_gather = {
      status: "ok",
      preview_excerpt: String(gatherPreviewText || "").slice(0, 600),
      result_excerpt: String(gatherResultText || "").slice(0, 600),
    };
  } catch (err) {
    result.error = String(err && err.stack ? err.stack : err);
  } finally {
    if (client) {
      try { await client.close(); } catch (_err) {}
    }
    browser.kill("SIGKILL");
    server.kill("SIGKILL");
  }

  result.server_stdout = serverStdout.slice(-4000);
  result.server_stderr = serverStderr.slice(-4000);
  result.browser_stdout = browserStdout.slice(-4000);
  result.browser_stderr = browserStderr.slice(-4000);

  fs.mkdirSync(OUT_DIR, { recursive: true });
  const stem = `mercy_v2_browser_document_e2e_${stamp}`;
  const jsonPath = path.join(OUT_DIR, `${stem}.json`);
  const mdPath = path.join(OUT_DIR, `${stem}.md`);
  fs.writeFileSync(jsonPath, JSON.stringify(result, null, 2), "utf8");

  const lines = [
    "# Mercy v2 Browser Document E2E",
    "",
    `- Timestamp: \`${stamp}\``,
    `- Browser: \`${result.browser}\``,
    `- Document Q&A: \`${result.document_chat ? result.document_chat.status : "error"}\``,
    `- Document Gather: \`${result.document_gather ? result.document_gather.status : "error"}\``,
  ];
  if (result.error) {
    lines.push("", "## Error", "", "```text", result.error, "```");
  } else {
    lines.push(
      "",
      "## Document Q&A",
      "",
      "```text",
      result.document_chat.result_excerpt || "",
      "```",
      "",
      "## Document Gather",
      "",
      "```text",
      result.document_gather.result_excerpt || "",
      "```",
    );
  }
  fs.writeFileSync(mdPath, lines.join("\n"), "utf8");
  console.log(JSON.stringify(result, null, 2));
  return result.error ? 1 : 0;
}

run().then((code) => process.exit(code)).catch((err) => {
  console.error(err);
  process.exit(1);
});
