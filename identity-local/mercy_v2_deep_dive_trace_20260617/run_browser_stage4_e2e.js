#!/usr/bin/env node
"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");
const { spawn } = require("child_process");
const WebSocket = require("ws");

const ROOT = __dirname;
const OUT_DIR = path.join(ROOT, "experiments", "out");

function nowStamp() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return (
    d.getFullYear().toString() +
    pad(d.getMonth() + 1) +
    pad(d.getDate()) +
    "_" +
    pad(d.getHours()) +
    pad(d.getMinutes()) +
    pad(d.getSeconds())
  );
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

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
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
          const { resolve: ok, reject: bad } = this.pending.get(msg.id);
          this.pending.delete(msg.id);
          if (msg.error) bad(new Error(JSON.stringify(msg.error)));
          else ok(msg.result || {});
          return;
        }
        if (msg.method) {
          const handlers = this.events.get(msg.method) || [];
          for (const handler of handlers) handler(msg.params || {});
        }
      };
      ws.onclose = () => {
        for (const { reject: bad } of this.pending.values()) {
          bad(new Error("CDP websocket closed"));
        }
        this.pending.clear();
      };
    });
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
      returnByValue: true,
      awaitPromise: true,
    });
    if (result.exceptionDetails) {
      throw new Error(JSON.stringify(result.exceptionDetails));
    }
    return result.result ? result.result.value : undefined;
  }

  async close() {
    if (!this.ws) return;
    await new Promise((resolve) => {
      this.ws.once("close", resolve);
      this.ws.close();
    });
  }
}

async function waitForPageTarget(debugPort, prefix, timeoutMs = 30000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const targets = await fetchJson(`http://127.0.0.1:${debugPort}/json/list`, 5000);
      const target = targets.find((t) => t.type === "page" && String(t.url || "").startsWith(prefix));
      if (target && target.webSocketDebuggerUrl) return target.webSocketDebuggerUrl;
    } catch (_err) {}
    await sleep(250);
  }
  throw new Error(`Timed out waiting for page target ${prefix}`);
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

function workspaceFiles(rootDir) {
  const out = [];
  function walk(current) {
    const entries = fs.readdirSync(current, { withFileTypes: true });
    for (const entry of entries) {
      const full = path.join(current, entry.name);
      const rel = path.relative(rootDir, full).replace(/\\/g, "/");
      if (entry.isDirectory()) {
        walk(full);
      } else {
        out.push(rel);
      }
    }
  }
  if (fs.existsSync(rootDir)) walk(rootDir);
  return out.sort();
}

async function run() {
  const stamp = nowStamp();
  const port = 8776;
  const debugPort = 9228;
  const browserExe = browserPath();
  const workdir = path.join(ROOT, "runtime_state", "browser_stage4_e2e", stamp);
  fs.mkdirSync(workdir, { recursive: true });
  const serverEnv = {
    ...process.env,
    MERCY_V2_PORT: String(port),
    MERCY_V2_USER_ID: `browser_stage4_${stamp}`,
    MERCY_V2_SPINE_PATH: path.join(os.tmpdir(), `mercy_stage4_browser_${stamp}.json`),
    MERCY_V2_STAGE4_AUDITOR_BACKEND: "ollama",
    MERCY_V2_STAGE4_AUDITOR_MODEL: "glm-4.6:cloud",
    MERCY_V2_STAGE4_AUDITOR_FALLBACK_MODEL: "gemma4:31b-cloud",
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

  const browserUserDataDir = fs.mkdtempSync(path.join(os.tmpdir(), "mercy_stage4_browser_profile_"));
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

  const goal = [
    "Create a tiny Python module math_utils.py with add(a, b) and subtract(a, b).",
    "Add test_math_utils.py using unittest and a short README.",
    "Include a parent validation check that runs python -m unittest discover -p test_*.py.",
  ].join(" ");

  const result = {
    timestamp: stamp,
    port,
    debugPort,
    browser: path.basename(browserExe),
    auditor_model_requested: "glm-4.6:cloud",
    workdir,
    goal,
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

    const setup = `
      (() => {
        document.querySelector('[data-mode="plan"]').click();
        document.querySelector('#stage4-goal').value = ${JSON.stringify(goal)};
        document.querySelector('#stage4-workdir').value = ${JSON.stringify(workdir)};
        document.querySelector('#stage4-form').requestSubmit();
        return true;
      })()
    `;
    await client.eval(setup);

    await waitForPredicate(client, "!!document.querySelector('#stage4-approve-btn')", 240000);
    await waitForPredicate(client, "document.querySelector('#stage4-preview-out').innerText.includes('Parent validation')", 120000);
    const previewText = await client.eval("document.querySelector('#stage4-preview-out').innerText");
    result.preview_excerpt = String(previewText || "").slice(0, 2000);

    await client.eval("document.querySelector('#stage4-approve-btn').click(); true");
    await waitForPredicate(
      client,
      "document.querySelector('#stage4-result-out').innerText.includes('Deterministic witness') && document.querySelector('#stage4-result-out').innerText.includes('Builder-auditor')",
      1200000
    );
    await waitForPredicate(
      client,
      "document.querySelector('#stage4-result-out').innerText.includes('glm-4.6:cloud') || document.querySelector('#stage4-result-out').innerText.includes('gemma4:31b-cloud')",
      600000
    );
    const resultText = await client.eval("document.querySelector('#stage4-result-out').innerText");
    result.result_excerpt = String(resultText || "").slice(0, 4000);
    const rawResultJson = await client.eval(`
      (() => {
        const pres = Array.from(document.querySelectorAll('#stage4-result-out details.tech pre'));
        return pres.length ? pres[pres.length - 1].innerText : '';
      })()
    `);
    if (rawResultJson) {
      result.result_payload = JSON.parse(rawResultJson);
    }
    result.workspace_files = workspaceFiles(workdir);
    result.stage4_status = result.result_payload ? result.result_payload.overall_status : "";
    result.validation_status = result.result_payload ? ((result.result_payload.validation || {}).status || "") : "";
    result.auditor_model = result.result_payload ? (((result.result_payload.validation || {}).auditor || {}).model || "") : "";
    result.auditor_backend = result.result_payload ? (((result.result_payload.validation || {}).auditor || {}).backend || "") : "";
    result.success = true;
  } catch (err) {
    result.error = String(err && err.stack ? err.stack : err);
    result.workspace_files = workspaceFiles(workdir);
  } finally {
    if (client) {
      try { await client.close(); } catch (_err) {}
    }
    browser.kill("SIGKILL");
    server.kill("SIGKILL");
  }

  result.server_stdout = serverStdout.slice(-6000);
  result.server_stderr = serverStderr.slice(-6000);
  result.browser_stdout = browserStdout.slice(-4000);
  result.browser_stderr = browserStderr.slice(-4000);

  fs.mkdirSync(OUT_DIR, { recursive: true });
  const stem = `mercy_v2_browser_stage4_e2e_${stamp}`;
  const jsonPath = path.join(OUT_DIR, `${stem}.json`);
  const mdPath = path.join(OUT_DIR, `${stem}.md`);
  fs.writeFileSync(jsonPath, JSON.stringify(result, null, 2), "utf8");

  const lines = [
    "# Mercy v2 Browser Stage 4 E2E",
    "",
    `- Timestamp: \`${stamp}\``,
    `- Browser: \`${result.browser}\``,
    `- Requested auditor: \`${result.auditor_model_requested}\``,
    `- Actual auditor: \`${result.auditor_model || "(unknown)"}\``,
    `- Overall status: \`${result.stage4_status || "error"}\``,
    `- Validation status: \`${result.validation_status || "error"}\``,
    `- Workspace: \`${workdir}\``,
  ];
  if (result.error) {
    lines.push("", "## Error", "", "```text", result.error, "```");
  } else {
    lines.push(
      "",
      "## Preview",
      "",
      "```text",
      result.preview_excerpt || "",
      "```",
      "",
      "## Result",
      "",
      "```text",
      result.result_excerpt || "",
      "```",
      "",
      "## Workspace Files",
      ""
    );
    for (const file of result.workspace_files || []) {
      lines.push(`- \`${file}\``);
    }
  }
  fs.writeFileSync(mdPath, lines.join("\n"), "utf8");
  console.log(JSON.stringify(result, null, 2));
  return result.error ? 1 : 0;
}

run().then((code) => process.exit(code)).catch((err) => {
  console.error(err);
  process.exit(1);
});
