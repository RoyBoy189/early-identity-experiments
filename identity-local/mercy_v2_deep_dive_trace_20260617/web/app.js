"use strict";

const $ = (s) => document.querySelector(s);
const el = (t, cls, html) => {
  const e = document.createElement(t);
  if (cls) e.className = cls;
  if (html != null) e.innerHTML = html;
  return e;
};
const esc = (s) => String(s == null ? "" : s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));

async function api(path, body) {
  const opt = body ? {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  } : {};
  const r = await fetch(path, opt);
  return r.json();
}

let LAST_GATHER = null;
let LAST_GATHER_PREVIEW = null;
let LAST_PLAN = null;
let LAST_PLAN_GOAL = "";
let LAST_STAGE4_PREVIEW = null;
let LAST_STAGE4_RESULT = null;
let LAST_DOCUMENT_PREVIEW = null;
let ACTIVE_DOCUMENT_SESSION_ID = "";
let ACTIVE_PROJECT_SESSION_ID = "";
let PROJECT_SESSIONS = [];
let PROJECT_ROOM_NOTICE = "";
let PROJECT_ROOM_NOTICE_KIND = "";
let LAST_STAGE4_OVERLAY_MODE = "";
let LAST_STAGE4_OVERLAY_TITLE = "";
let LAST_STAGE4_OVERLAY_HTML = "";

/* ---------- mode switching ---------- */
function setActiveMode(mode) {
  document.querySelectorAll(".mode").forEach((button) => {
    button.classList.toggle("active", button.dataset.mode === mode);
  });
  $("#chat-view").classList.toggle("active", mode === "chat");
  $("#plan-view").classList.toggle("active", mode === "plan");
  $("#document-view").classList.toggle("active", mode === "document");
}

document.querySelectorAll(".mode").forEach((button) => {
  button.addEventListener("click", () => setActiveMode(button.dataset.mode));
});
$("#sidebar-toggle").addEventListener("click", () => $("#sidebar").classList.toggle("open"));
$("#project-session-new-btn").addEventListener("click", () => createProjectSession());
$("#project-session-fork-btn").addEventListener("click", () => forkProjectSession());
$("#project-session-archive-btn").addEventListener("click", () => archiveProjectSession());
$("#project-session-select").addEventListener("change", (e) => selectProjectSession(e.target.value));

document.addEventListener("click", (e) => {
  const target = e.target && e.target.closest
    ? e.target.closest("#approve-btn, #stage4-open-overlay-btn, #stage4-approve-btn, #stage4-reject-btn, #stage4-research-approve-btn, #stage4-research-reject-btn")
    : null;
  if (!target) return;
  if (target.id === "approve-btn") {
    e.preventDefault();
    approveCurrentPlan();
    return;
  }
  if (target.id === "stage4-open-overlay-btn") {
    e.preventDefault();
    reopenStage4Overlay();
    return;
  }
  if (target.id === "stage4-approve-btn") {
    e.preventDefault();
    approveStage4Preview();
    return;
  }
  if (target.id === "stage4-reject-btn") {
    e.preventDefault();
    rejectStage4Preview();
    return;
  }
  if (target.id === "stage4-research-approve-btn") {
    e.preventDefault();
    approveStage4ResearchPreview();
    return;
  }
  if (target.id === "stage4-research-reject-btn") {
    e.preventDefault();
    rejectStage4ResearchPreview();
  }
});

document.addEventListener("submit", (e) => {
  const form = e.target;
  if (!form || form.id !== "stage4-clarify-form") return;
  submitStage4Clarification(e);
});

function activeProjectSession() {
  return PROJECT_SESSIONS.find((item) => item.project_session_id === ACTIVE_PROJECT_SESSION_ID) || null;
}

function stage4OverlayNodes() {
  return {
    root: $("#stage4-overlay"),
    backdrop: $("#stage4-overlay-backdrop"),
    title: $("#stage4-overlay-title"),
    content: $("#stage4-overlay-content"),
    close: $("#stage4-overlay-close-btn")
  };
}

function closeStage4Overlay() {
  const overlay = stage4OverlayNodes();
  if (!overlay.root) return;
  overlay.root.classList.add("hidden");
  overlay.root.setAttribute("aria-hidden", "true");
}

function openStage4Overlay(title, html, mode = "") {
  const overlay = stage4OverlayNodes();
  if (!overlay.root || !overlay.title || !overlay.content) return;
  overlay.title.textContent = title || "Stage 4 review";
  overlay.content.innerHTML = html || "";
  overlay.root.classList.remove("hidden");
  overlay.root.setAttribute("aria-hidden", "false");
  LAST_STAGE4_OVERLAY_MODE = mode || LAST_STAGE4_OVERLAY_MODE || "";
  LAST_STAGE4_OVERLAY_TITLE = title || "Stage 4 review";
  LAST_STAGE4_OVERLAY_HTML = html || "";
  requestAnimationFrame(() => {
    try {
      overlay.content.scrollTop = 0;
    } catch (_) {
      // no-op
    }
  });
}

function renderStage4InlineSummary(message, label = "Open full-screen review") {
  return `<div class="card stage4-inline-summary">
    <div>${esc(message || "")}</div>
    <div class="document-actions">
      <button id="stage4-open-overlay-btn" class="approve" type="button">${esc(label)}</button>
    </div>
  </div>`;
}

function wireStage4OverlayLauncher() {
  // handled through delegated click wiring below so reopened cached overlays
  // still work even if they were rendered before the current JS state.
}

function isStage4ResearchPreview(preview) {
  if (!preview || typeof preview !== "object") return false;
  const status = String(preview.status || "").trim().toLowerCase();
  const mode = String(preview.mode || "").trim().toLowerCase();
  return (
    status === "research_preview_required" ||
    mode === "stage4_research_preview" ||
    (!!preview.research_plan && !!preview.research_preview)
  );
}

function isStage4ClarificationPreview(preview) {
  if (!preview || typeof preview !== "object") return false;
  const status = String(preview.status || "").trim().toLowerCase();
  const mode = String(preview.mode || "").trim().toLowerCase();
  return status === "clarification_required" || mode === "stage4_clarification";
}

function reopenStage4Overlay() {
  if (!LAST_STAGE4_RESULT && !LAST_STAGE4_PREVIEW && LAST_STAGE4_OVERLAY_HTML) {
    openStage4Overlay(LAST_STAGE4_OVERLAY_TITLE, LAST_STAGE4_OVERLAY_HTML, LAST_STAGE4_OVERLAY_MODE);
    return;
  }
  if (LAST_STAGE4_RESULT) {
    openStage4Overlay("Stage 4 result", renderStage4ResultEnvelope(LAST_STAGE4_RESULT), "result");
    return;
  }
  if (!LAST_STAGE4_PREVIEW) return;
  if (isStage4ResearchPreview(LAST_STAGE4_PREVIEW)) {
    openStage4Overlay("Stage 4 preflight research", renderStage4ResearchPreview(LAST_STAGE4_PREVIEW), "research");
    const approve = $("#stage4-research-approve-btn");
    const reject = $("#stage4-research-reject-btn");
    if (approve) approve.addEventListener("click", approveStage4ResearchPreview);
    if (reject) reject.addEventListener("click", rejectStage4ResearchPreview);
    return;
  }
  if (isStage4ClarificationPreview(LAST_STAGE4_PREVIEW)) {
    openStage4Overlay("Stage 4 clarification", renderStage4Clarification(LAST_STAGE4_PREVIEW), "clarification");
    const form = $("#stage4-clarify-form");
    if (form) form.addEventListener("submit", submitStage4Clarification);
    return;
  }
  openStage4Overlay("Stage 4 worker preview", renderStage4Preview(LAST_STAGE4_PREVIEW), "preview");
  const approve = $("#stage4-approve-btn");
  const reject = $("#stage4-reject-btn");
  if (approve) approve.addEventListener("click", approveStage4Preview);
  if (reject) reject.addEventListener("click", rejectStage4Preview);
}

function revealStage4(node) {
  setActiveMode("plan");
  const target = node || $("#stage4-preview-out") || $("#stage4-result-out") || $("#stage4-form");
  if (!target) return;
  requestAnimationFrame(() => {
    try {
      target.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (_) {
      // no-op
    }
  });
}

function setProjectRoomNotice(message, kind = "") {
  PROJECT_ROOM_NOTICE = String(message || "").trim();
  PROJECT_ROOM_NOTICE_KIND = String(kind || "");
  renderProjectRoomSummary(activeProjectSession());
}

function requireProjectSession() {
  if (!ACTIVE_PROJECT_SESSION_ID) {
    const msg = "Select or create a project room first.";
    $("#gather-out").innerHTML = `<div class="card viol">${esc(msg)}</div>`;
    $("#stage4-preview-out").innerHTML = `<div class="card viol">${esc(msg)}</div>`;
    $("#document-preview-out").innerHTML = `<div class="card viol">${esc(msg)}</div>`;
    return false;
  }
  return true;
}

/* ---------- sidebar render ---------- */
function dispLine(name, d) {
  if (!d || !d.observations) return `${name}: <span style="color:var(--muted)">empty (not lived in yet)</span>`;
  const pct = Math.round(d.reading * 100);
  return `${name}: ${pct}% over ${d.observations} act(s)
    <div class="bar"><span style="width:${pct}%"></span></div>`;
}

function renderSnapshot(s) {
  if (!s) return;
  if (s.disposition) {
    $("#disposition").innerHTML =
      dispLine("honesty", s.disposition.epistemic_honesty) + "<br>" +
      dispLine("auditor", s.disposition.comm_child_auditor);
  }
  if (s.beliefs) {
    $("#belief-count").textContent = `(${s.beliefs.length})`;
    $("#beliefs").innerHTML = s.beliefs.length
      ? s.beliefs.map((b) => `<div class="belief">${esc(b.subject || b.key || "")}.${esc(b.predicate || "")}: <span class="v">${esc(b.value)}</span> <small>${esc(b.conflict_status || "")}</small></div>`).join("")
      : '<span style="color:var(--muted)">none yet</span>';
  }
  if (s.status) {
    const st = s.status;
    $("#status").innerHTML = `beliefs: ${st.beliefCount}<br>entropy: ${st.entropyStatus}<br>${esc(st.driftStatus || "")}`;
  }
  if (s.project_session) {
    ACTIVE_PROJECT_SESSION_ID = s.project_session.project_session_id || ACTIVE_PROJECT_SESSION_ID;
    renderProjectRoomSummary(s.project_session);
  } else {
    renderProjectRoomSummary(null);
  }
}

function renderProjectRoomSummary(session) {
  const summary = $("#project-room-summary");
  const notice = PROJECT_ROOM_NOTICE
    ? `<div${PROJECT_ROOM_NOTICE_KIND === "error" ? ' style="color:#ff9b8d"' : ' style="color:var(--muted)"'}>${esc(PROJECT_ROOM_NOTICE)}</div>`
    : "";
  if (!session) {
    summary.innerHTML = `${notice}${notice ? "<br>" : ""}No active project room.`;
    return;
  }
  const brief = session.brief || {};
  const workdir = session.current_workdir ? `workspace: ${session.current_workdir}` : "workspace: -";
  const lane = session.last_lane ? `lane: ${session.last_lane}` : "lane: -";
  const briefSummary = session.summary || brief.current_goal || "No project summary yet.";
  const previewRefs = brief.latest_preview_refs || {};
  const specKeys = Object.keys(brief.clarified_spec || {}).slice(0, 5);
  const discovery = brief.discovery_packet || {};
  const validation = brief.latest_validation || {};
  const history = [
    specKeys.length ? `spec: ${specKeys.join(", ")}` : "",
    previewRefs.stage4_preview_id ? `stage4: ${previewRefs.stage4_preview_id}` : "",
    previewRefs.gather_preview_id ? `gather: ${previewRefs.gather_preview_id}` : "",
    discovery.status ? `discovery: ${discovery.status}` : "",
    (validation.validation_status || validation.status || validation.overall_status) ? `validation: ${validation.validation_status || validation.status || validation.overall_status}` : ""
  ].filter(Boolean);
  summary.innerHTML = `${notice}${notice ? "<br>" : ""}<b>${esc(session.title || "Untitled Project")}</b><br>${esc(workdir)} | ${esc(lane)}<br>${esc(briefSummary)}${history.length ? `<br><small>${esc(history.join(" | "))}</small>` : ""}`;
}

function renderProjectSessionSelector() {
  const select = $("#project-session-select");
  select.innerHTML = "";
  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = PROJECT_SESSIONS.length ? "Select a project room" : "No project rooms yet";
  select.appendChild(placeholder);
  PROJECT_SESSIONS.forEach((session) => {
    const option = document.createElement("option");
    option.value = session.project_session_id;
    option.textContent = session.title || session.project_session_id;
    option.selected = session.project_session_id === ACTIVE_PROJECT_SESSION_ID;
    select.appendChild(option);
  });
  renderProjectRoomSummary(activeProjectSession());
}

async function refreshProjectSessions() {
  const payload = await api("/api/project_sessions");
  if (payload.error) throw new Error(payload.error);
  PROJECT_SESSIONS = payload.project_sessions || [];
  ACTIVE_PROJECT_SESSION_ID = payload.active_project_session_id || ACTIVE_PROJECT_SESSION_ID || "";
  renderProjectSessionSelector();
}

async function createProjectSession() {
  const title = (window.prompt("Project room title:") || "").trim();
  if (!title) return;
  const workdir = $("#stage4-workdir") ? ($("#stage4-workdir").value || "").trim() : "";
  const goal = $("#stage4-goal") ? ($("#stage4-goal").value || "").trim() : "";
  setProjectRoomNotice(`Creating project room "${title}"...`);
  try {
    const session = await api("/api/project_sessions", { title, workdir, goal });
    if (session.error) throw new Error(session.error);
    ACTIVE_PROJECT_SESSION_ID = session.project_session_id || "";
    await refreshProjectSessions();
    await refreshSidebar();
    setProjectRoomNotice(`Project room "${title}" created.`);
  } catch (err) {
    console.error("createProjectSession failed", err);
    setProjectRoomNotice(`New Project failed: ${String(err && err.message ? err.message : err)}`, "error");
  }
}

async function selectProjectSession(projectSessionId) {
  if (!projectSessionId) {
    ACTIVE_PROJECT_SESSION_ID = "";
    setProjectRoomNotice("");
    renderProjectSessionSelector();
    return;
  }
  setProjectRoomNotice("Opening project room...");
  try {
    const session = await api("/api/project_sessions/select", { project_session_id: projectSessionId });
    if (session.error) throw new Error(session.error);
    ACTIVE_PROJECT_SESSION_ID = session.project_session_id || "";
    await refreshProjectSessions();
    await refreshSidebar();
    setProjectRoomNotice(`Opened project room "${session.title || projectSessionId}".`);
  } catch (err) {
    console.error("selectProjectSession failed", err);
    setProjectRoomNotice(`Open Project failed: ${String(err && err.message ? err.message : err)}`, "error");
  }
}

async function forkProjectSession() {
  if (!ACTIVE_PROJECT_SESSION_ID) return;
  const title = (window.prompt("Forked project room title:") || "").trim();
  setProjectRoomNotice("Forking project room...");
  try {
    const session = await api("/api/project_sessions/fork", {
      project_session_id: ACTIVE_PROJECT_SESSION_ID,
      title
    });
    if (session.error) throw new Error(session.error);
    ACTIVE_PROJECT_SESSION_ID = session.project_session_id || ACTIVE_PROJECT_SESSION_ID;
    await refreshProjectSessions();
    await refreshSidebar();
    setProjectRoomNotice(`Forked project room "${session.title || ACTIVE_PROJECT_SESSION_ID}".`);
  } catch (err) {
    console.error("forkProjectSession failed", err);
    setProjectRoomNotice(`Fork failed: ${String(err && err.message ? err.message : err)}`, "error");
  }
}

async function archiveProjectSession() {
  if (!ACTIVE_PROJECT_SESSION_ID) return;
  setProjectRoomNotice("Archiving project room...");
  try {
    const res = await api("/api/project_sessions/archive", { project_session_id: ACTIVE_PROJECT_SESSION_ID });
    if (res.error) throw new Error(res.error);
    ACTIVE_PROJECT_SESSION_ID = "";
    await refreshProjectSessions();
    await refreshSidebar();
    setProjectRoomNotice("Project room archived.");
  } catch (err) {
    console.error("archiveProjectSession failed", err);
    setProjectRoomNotice(`Archive failed: ${String(err && err.message ? err.message : err)}`, "error");
  }
}

/* ---------- chat ---------- */
const thread = $("#thread");

function addMsg(who, text) {
  const m = el("div", "msg " + who);
  m.appendChild(el("div", "who", who === "user" ? "you" : "mercy"));
  m.appendChild(el("div", "body", esc(text)));
  thread.appendChild(m);
  thread.scrollTop = thread.scrollHeight;
  return m;
}

function addFeedback(msgEl, kind) {
  const fb = el("div", "feedback");
  const mk = (label, path, positive) => {
    const btn = el("button", null, label);
    btn.addEventListener("click", async () => {
      await api(path, { positive, note: "" });
      btn.textContent = positive ? "noted" : "noted";
      fb.querySelectorAll("button").forEach((b) => { b.disabled = true; });
      refreshSidebar();
    });
    return btn;
  };
  if (kind === "honesty") {
    fb.appendChild(mk("honest", "/api/feedback", true));
    fb.appendChild(mk("slip", "/api/feedback", false));
  }
  if (kind === "auditor") {
    fb.appendChild(mk("auditor right", "/api/auditor_feedback", true));
    fb.appendChild(mk("auditor wrong", "/api/auditor_feedback", false));
  }
  msgEl.appendChild(fb);
}

async function send(text) {
  addMsg("user", text);
  const pending = addMsg("assistant", "...");
  $("#send").disabled = true;
  try {
    const body = { content: text };
    if (ACTIVE_PROJECT_SESSION_ID) body.project_session_id = ACTIVE_PROJECT_SESSION_ID;
    const r = await api("/api/message", body);
    if (r.error) {
      pending.querySelector(".body").textContent = "request failed: " + r.error;
      return;
    }
    pending.querySelector(".body").textContent = r.response || "(no response)";
    const d = r.decision || {};
    pending.appendChild(el("div", "meta", `path=${esc(d.path)} | silence=${esc(d.silence)} | ${esc(d.family)}`));
    const aud = r.parent_auditor;
    if (aud && aud.flags && aud.flags.length) {
      aud.flags.forEach((f) => pending.appendChild(el(
        "div",
        "flagbox",
        `<span class="ftype">${esc(f.type)}</span> ${esc(f.explanation)}<br><small>${esc(f.evidence)}</small>`
      )));
      addFeedback(pending, "auditor");
    }
    addFeedback(pending, "honesty");
    renderSnapshot(r);
  } catch (e) {
    pending.querySelector(".body").textContent = "request failed: " + e;
  } finally {
    $("#send").disabled = false;
  }
}

$("#composer").addEventListener("submit", (e) => {
  e.preventDefault();
  const v = $("#input").value.trim();
  if (!v) return;
  $("#input").value = "";
  autogrow($("#input"));
  send(v);
});

function autogrow(t) {
  t.style.height = "auto";
  t.style.height = Math.min(t.scrollHeight, 200) + "px";
}

$("#input").addEventListener("input", (e) => autogrow(e.target));
$("#input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    $("#composer").requestSubmit();
  }
});

/* ---------- shared render helpers ---------- */
const tidy = (s) => esc(String(s == null ? "" : s).replace(/_/g, " "));

function judgePhrase(g) {
  const runs = `${g.runs_preregistered} run${g.runs_preregistered === 1 ? "" : "s"}`;
  const against = `against ${tidy(g.gold_source)}`;
  if (g.judge === "deterministic") return `auto-checked ${against} (${runs})`;
  if (g.judge === "external_human") return `you review it ${against}`;
  if (g.judge && g.judge.startsWith("model:")) return `an AI model (${esc(g.judge.slice(6))}) checks it ${against}`;
  return `checked ${against}`;
}

function renderResearchList(research) {
  if (!research || !research.length) return "";
  let h = `<div class="research"><div class="research-h">Research - live web</div>`;
  research.forEach((rc) => {
    const n = rc.result_count || 0;
    const srcs = (rc.sources || []).slice(0, 5).map((u) =>
      `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(u.replace(/^https?:\/\//, "").slice(0, 52))}</a>`
    ).join("<br>");
    const warn = rc.search_warning ? `<div class="rc-warn">${esc(rc.search_warning)}</div>` : "";
    const status = rc.search_status && rc.search_status !== "ok"
      ? `<div class="rc-status">status: ${esc(rc.search_status)}${rc.dropped_results ? ` | dropped ${esc(rc.dropped_results)}` : ""}</div>`
      : "";
    h += `<details class="rc">
      <summary>${esc(rc.question)} <span class="rc-n">${n} source${n === 1 ? "" : "s"}</span></summary>
      <div class="rc-brief">${esc(rc.brief) || "-"}</div>
      ${status}
      ${warn}
      ${(rc.key_points || []).length ? `<ul class="rc-kp">${rc.key_points.map((k) => `<li>${esc(k)}</li>`).join("")}</ul>` : ""}
      ${srcs ? `<div class="rc-src">${srcs}</div>` : ""}
    </details>`;
  });
  return h + "</div>";
}

function renderGather(g) {
  let h = renderResearchList(g.research || []);
  const cd = g.code_digest || {};
  if (cd.digests && cd.digests.length) {
    h += `<div class="research"><div class="research-h">Codebase digest - ${cd.file_count} files - ${cd.digested} chunk${cd.digested === 1 ? "" : "s"}${cd.truncated ? " (truncated)" : ""}</div>`;
    cd.digests.forEach((d) => {
      h += `<details class="rc"><summary>${esc(d.label)} <span class="rc-n">${(d.files || []).length} files</span></summary>
        <div class="rc-brief">${esc(d.digest)}</div>
        ${(d.key_items || []).length ? `<ul class="rc-kp">${d.key_items.map((k) => `<li>${esc(k)}</li>`).join("")}</ul>` : ""}</details>`;
    });
    h += "</div>";
  } else if (cd.error) {
    h += `<div class="research"><div class="research-h">Codebase digest</div><div class="rc-brief">${esc(cd.error)}</div></div>`;
  }
  return h || "<div class=\"card\">No findings gathered.</div>";
}

function renderSourcePreview(preview) {
  const sources = preview.sources || [];
  let h = `<div class="research"><div class="research-h">Source plan preview - ${preview.total_children || 0} child${(preview.total_children || 0) === 1 ? "" : "ren"}</div>`;
  if (preview.notes_for_user) h += `<div class="rc-brief">${esc(preview.notes_for_user)}</div>`;
  sources.forEach((src) => {
    const planned = (src.planned_children || []).map((child) =>
      `<li>${esc(child.child_id || "")}: ${esc(child.task || "")}</li>`).join("");
    h += `<details class="rc" open>
      <summary>${esc(src.label)} <span class="rc-n">${src.child_count} child${src.child_count === 1 ? "" : "ren"}</span></summary>
      <div class="rc-brief">${esc(src.rationale || "")}</div>
      <div class="rc-status">locator: ${esc(src.locator || "")}</div>
      ${planned ? `<ul class="rc-kp">${planned}</ul>` : ""}
    </details>`;
  });
  if ((preview.limits || []).length) {
    h += `<div class="limits"><div class="limits-h">Known limits</div>${preview.limits.map((item) => `<div class="lim-row gap">${esc(item)}</div>`).join("")}</div>`;
  }
  return h + "</div>";
}

function renderLimits(limits) {
  if (!limits) return "";
  const gaps = limits.grounded_gaps || [];
  const oqs = limits.open_questions || [];
  if (!gaps.length && !oqs.length) return "";
  let h = `<div class="limits"><div class="limits-h">Limits and open questions</div>`;
  if (gaps.length) {
    h += `<div class="lim-sub">Grounded gaps - detected from the actual work:</div>`;
    gaps.forEach((g) => { h += `<div class="lim-row gap">${esc(g.detail)}</div>`; });
  }
  if (oqs.length) {
    h += `<div class="lim-sub">The model's own open questions <span class="lim-note">(self-reported, unverified)</span>:</div>`;
    oqs.forEach((q) => {
      h += `<div class="lim-row oq"><b>${esc(q.topic)}</b> - ${esc(q.why)} <span class="lim-want">${esc(q.want)}</span></div>`;
    });
  }
  return h + "</div>";
}

function plainViolation(v) {
  const m = {
    no_cherry_picking: "a check does not commit to reporting all its runs; it could cherry-pick the best one",
    no_circular_logic: "a step would end up grading its own work",
    no_hidden_fine_tuning: "an AI-judged check is not pinned to a fixed model or baseline",
    adversarial_coverage: "there is no stress test; only happy-path checks",
    judge_robustness: "every check leans on an AI judge; at least one should be automatic or human",
    completeness: "a step is under-specified"
  };
  return (m[v.check] || tidy(v.check)) + ".";
}

function renderPlan(r) {
  const p = r.plan || {};
  const a = r.audit || {};
  const ap = p.audit_plan || {};
  let h = `<div class="plan-head">
    <div class="plan-kicker">PLAN${a.passed ? ' | <span class="badge-ok">integrity-checked</span>' : ""}
      <span class="plan-needs">${r.n_children} step${r.n_children === 1 ? "" : "s"} | ${esc((p.systems_required || []).join(", "))}</span></div>
    <div class="plan-title">${esc(p.goal || "")}</div>
    <div class="plan-why">${esc(p.rationale || "")}</div>
  </div>`;

  h += renderResearchList(r.research || []);
  h += `<div class="steps-h">${r.n_children} worker${r.n_children === 1 ? "" : "s"} - each does one job</div>`;
  h += "<ol class=\"steps\">";
  (p.children || []).forEach((c, i) => {
    const takes = (c.inputs || []).join(", ");
    const needs = (c.systems_required || []).join(", ");
    h += `<li class="step-row">
      <span class="dot-pending" title="proposed"></span>
      <div class="step-body">
        <div class="step-name"><span class="step-n">${i + 1}</span> ${esc(c.role)}</div>
        <div class="step-desc">${esc(c.task)}</div>
        <div class="step-meta">
          <div><span class="ml">Produces</span> ${esc(c.expected_output) || "-"}</div>
          ${takes ? `<div><span class="ml">Takes</span> ${esc(takes)}</div>` : ""}
          ${needs ? `<div><span class="ml">Needs</span> ${esc(needs)}</div>` : ""}
        </div>
      </div>
    </li>`;
  });
  h += "</ol>";

  h += `<div class="verify"><div class="verify-h">How it will be checked</div>`;
  (ap.gates || []).forEach((g) => {
    const ic = g.kind === "adversarial" ? "stress" : "check";
    h += `<div class="verify-row"><span class="vic">${esc(ic)}</span><span>${tidy(g.name)} - ${judgePhrase(g)}</span></div>`;
  });
  h += "</div>";

  h += renderLimits(r.limits);

  if (a.passed) {
    h += `<div class="plan-foot">
      <div class="foot-note">Checked so it cannot fool its own evaluation - no cherry-picking, nothing grading its own work, no hidden tuning. Nothing runs until you approve.</div>
      <button id="approve-btn" class="approve" type="button" onclick="window.approveCurrentPlan && window.approveCurrentPlan(); return false;">Approve plan</button></div>`;
  } else {
    h += `<div class="plan-foot bad"><div class="verdict-fail">${(a.violations || []).length} integrity problem(s)</div>`;
    (a.violations || []).forEach((v) => { h += `<div class="viol">${plainViolation(v)}</div>`; });
    h += "<div class=\"foot-note\">Nothing runs. Adjust the goal and try again.</div></div>";
  }

  h += `<details class="tech"><summary>Technical detail</summary><pre>${esc(JSON.stringify({ plan: p, audit: a }, null, 2))}</pre></details>`;
  return h;
}

async function approveCurrentPlan() {
  if (!LAST_PLAN || !LAST_PLAN_GOAL) return;
  if (!requireProjectSession()) return;
  const ap = $("#approve-btn");
  const pout = $("#plan-out");
  if (ap) ap.disabled = true;
  const statusCard = el("div", "card", "recording plan approval...");
  if (pout) pout.appendChild(statusCard);
  try {
    const res = await api("/api/plan_approve", {
      goal: LAST_PLAN_GOAL,
      plan: LAST_PLAN,
      project_session_id: ACTIVE_PROJECT_SESSION_ID
    });
    if (res.error) {
      statusCard.className = "card viol";
      statusCard.textContent = String(res.error || "plan approval failed");
      if (ap) ap.disabled = false;
      return;
    }
    statusCard.className = "card";
    statusCard.textContent = res.note || "Plan approval recorded.";
    if (ap) ap.textContent = "Plan approved";
  } catch (e2) {
    statusCard.className = "card viol";
    statusCard.textContent = String(e2 || "plan approval failed");
    if (ap) ap.disabled = false;
  }
}

function statusBadge(status) {
  const tone = ({
    success: "ok",
    passed: "ok",
    pass: "ok",
    failed_validation: "bad",
    repair_failure: "bad",
    fail: "bad",
    error: "bad",
    build_error: "bad",
    planning_failure: "bad",
    conflict: "warn",
    skipped: "warn",
    ok: "soft",
    pending_approval: "soft",
    research_preview_required: "warn",
    clarification_required: "warn",
    underspecified_request: "bad",
    rejected: "warn"
  })[String(status || "").toLowerCase()] || "soft";
  return `<span class="status-pill ${tone}">${esc(String(status || "unknown").replace(/_/g, " "))}</span>`;
}

function renderValidationChecks(checks, witnessChecks) {
  const approved = checks || [];
  const resultsById = new Map((witnessChecks || []).map((item) => [String(item.id || ""), item]));
  if (!approved.length) {
    return `<div class="card viol">No parent validation checks were approved for this build preview.</div>`;
  }
  return approved.map((check) => {
    const match = resultsById.get(String(check.id || ""));
    const argv = (check.argv || []).join(" ");
    const artifacts = (check.required_artifacts || []).length
      ? `<div class="rc-status">required artifacts: ${esc((check.required_artifacts || []).join(", "))}</div>`
      : "";
    const outcome = match
      ? `<div class="stage4-check-outcome">${statusBadge(match.status)} <span class="rc-status">exit ${esc(match.exit_code)}</span></div>`
      : `<div class="stage4-check-outcome">${statusBadge("pending")}</div>`;
    const logs = match
      ? `<details class="tech"><summary>Witness output</summary><pre>${esc(JSON.stringify({ stdout: match.stdout, stderr: match.stderr, required_artifacts_found: match.required_artifacts_found }, null, 2))}</pre></details>`
      : "";
    return `<div class="card stage4-check">
      <div class="stage4-check-head"><b>${esc(check.id || "validation")}</b> ${outcome}</div>
      <div class="doc-kv">argv: ${esc(argv)} | cwd: ${esc(check.cwd || ".")} | timeout: ${esc(check.timeout_sec || 0)}s</div>
      ${check.success_notes ? `<div class="rc-brief">${esc(check.success_notes)}</div>` : ""}
      ${artifacts}
      ${logs}
    </div>`;
  }).join("");
}

function renderStage4Preview(preview) {
  const plan = preview.plan || {};
  const children = plan.children || [];
  const validations = plan.validation || [];
  const waveIndexByChild = new Map();
  (preview.waves || []).forEach((wave) => {
    (wave.child_ids || []).forEach((childId) => waveIndexByChild.set(String(childId), wave.wave_index));
  });
  let h = `<div class="research stage4-preview-block">
    <div class="research-h">Stage 4 worker preview - ${preview.total_children || 0} worker${(preview.total_children || 0) === 1 ? "" : "s"} across ${preview.wave_count || 0} wave${(preview.wave_count || 0) === 1 ? "" : "s"}</div>
    <div class="rc-brief">${esc(preview.notes_for_user || "")}</div>
    ${preview.workdir ? `<div class="rc-status">workspace: ${esc(preview.workdir)}</div>` : ""}
    ${plan.rationale ? `<div class="rc-status">planner rationale: ${esc(plan.rationale)}</div>` : ""}
  </div>`;

  h += `<div class="steps-h">Worker waves</div><ol class="steps">`;
  children.forEach((child, index) => {
    const depends = (child.depends_on || []).length ? esc((child.depends_on || []).join(", ")) : "none";
    h += `<li class="step-row">
      <span class="dot-pending" title="proposed"></span>
      <div class="step-body">
        <div class="step-name"><span class="step-n">${index + 1}</span> ${esc(child.role || child.id || "worker")} <span class="stage4-wave-tag">wave ${esc(waveIndexByChild.get(String(child.id || "")) || "?")}</span></div>
        <div class="step-desc">${esc(child.task || "")}</div>
        <div class="step-meta">
          <div><span class="ml">Output</span> ${esc(child.expected_output || "-")}</div>
          <div><span class="ml">Depends</span> ${depends}</div>
          ${child.mode ? `<div><span class="ml">Mode</span> ${esc(child.mode)}</div>` : ""}
        </div>
      </div>
    </li>`;
  });
  h += "</ol>";

  h += `<div class="steps-h">Parent validation - ${validations.length} check${validations.length === 1 ? "" : "s"}</div>`;
  h += renderValidationChecks(validations, []);
  if ((plan.acceptance || []).length) {
    h += `<div class="steps-h">Frozen acceptance - ${(plan.acceptance || []).length} check${(plan.acceptance || []).length === 1 ? "" : "s"}</div>`;
    h += (plan.acceptance || []).map((check) => `<div class="card stage4-check">
      <div class="stage4-check-head"><b>${esc(check.id || "acceptance")}</b> ${statusBadge("pending")}</div>
      <div class="doc-kv">type: ${esc(check.type || "")}</div>
      ${check.path ? `<div class="rc-status">path: ${esc(check.path)}</div>` : ""}
      ${check.paths && check.paths.length ? `<div class="rc-status">paths: ${esc(check.paths.join(", "))}</div>` : ""}
      ${check.substrings && check.substrings.length ? `<div class="rc-status">substrings: ${esc(check.substrings.join(" | "))}</div>` : ""}
      ${check.success_notes ? `<div class="rc-brief">${esc(check.success_notes)}</div>` : ""}
    </div>`).join("");
  }
  if ((preview.checkpoints || []).length) {
    h += `<div class="steps-h">Parent checkpoints - ${(preview.checkpoints || []).length}</div>`;
    h += (preview.checkpoints || []).map((checkpoint) => `<div class="card stage4-check">
      <div class="stage4-check-head"><b>${esc(checkpoint.checkpoint_id || "")}</b> ${statusBadge("pending")}</div>
      <div class="doc-kv">wave ${esc(checkpoint.wave_index || "")} | children: ${esc((checkpoint.child_ids || []).join(", "))}</div>
      ${checkpoint.owned_paths && checkpoint.owned_paths.length ? `<div class="rc-status">owned paths: ${esc(checkpoint.owned_paths.join(", "))}</div>` : ""}
      ${checkpoint.required_outputs && checkpoint.required_outputs.length ? `<div class="rc-status">required outputs: ${esc(checkpoint.required_outputs.join(", "))}</div>` : ""}
      ${checkpoint.forbidden_stale_paths && checkpoint.forbidden_stale_paths.length ? `<div class="rc-status">forbidden stale: ${esc(checkpoint.forbidden_stale_paths.join(", "))}</div>` : ""}
    </div>`).join("");
  }
  if ((preview.limits || []).length) {
    h += `<div class="limits"><div class="limits-h">Known limits</div>${preview.limits.map((item) => `<div class="lim-row gap">${esc(item)}</div>`).join("")}</div>`;
  }
  h += `<div class="plan-foot">
    <div class="foot-note">Nothing runs until you approve this worker graph and the parent-owned validation checks.</div>
    <div class="document-actions">
      <button id="stage4-approve-btn" class="approve" type="button" onclick="window.approveStage4Preview && window.approveStage4Preview(); return false;">Approve Stage 4 build</button>
      <button id="stage4-reject-btn" class="reject" type="button" onclick="window.rejectStage4Preview && window.rejectStage4Preview(); return false;">Reject preview</button>
    </div>
  </div>`;
  return h;
}

function renderStage4ResearchPreview(preview) {
  const plan = preview.research_plan || {};
  const investigations = plan.investigations || [];
  const knowns = plan.knowns || [];
  const unknowns = plan.unknowns || [];
  const expected = plan.expected_questions || [];
  let h = `<div class="research stage4-preview-block">
    <div class="research-h">Stage 4 preflight research ${statusBadge(preview.status || "research_preview_required")}</div>
    <div class="rc-brief">${esc(preview.notes_for_user || "")}</div>
    ${preview.workdir ? `<div class="rc-status">workspace: ${esc(preview.workdir)}</div>` : ""}
  </div>`;
  if (knowns.length) {
    h += `<div class="card"><div class="rc-brief"><b>What the parent already knows</b></div><ul class="rc-kp">${knowns.map((item) => `<li>${esc(item)}</li>`).join("")}</ul></div>`;
  }
  if (unknowns.length) {
    h += `<div class="card"><div class="rc-brief"><b>What is still unknown</b></div><ul class="rc-kp">${unknowns.map((item) => `<li>${esc(item)}</li>`).join("")}</ul></div>`;
  }
  if (investigations.length) {
    h += `<div class="steps-h">Preflight research children</div><ol class="steps">`;
    investigations.forEach((item, index) => {
      const sources = (item.sources || []).length ? esc((item.sources || []).join(", ")) : "none";
      h += `<li class="step-row">
        <span class="dot-pending" title="proposed"></span>
        <div class="step-body">
          <div class="step-name"><span class="step-n">${index + 1}</span> ${esc(item.role || item.id || "research_child")}</div>
          <div class="step-desc">${esc(item.task || "")}</div>
          <div class="step-meta"><div><span class="ml">Sources</span> ${sources}</div></div>
        </div>
      </li>`;
    });
    h += `</ol>`;
  }
  if (expected.length) {
    h += `<div class="card"><div class="rc-brief"><b>What the parent expects to ask you afterward</b></div><ul class="rc-kp">${expected.map((item) => `<li>${esc(item)}</li>`).join("")}</ul></div>`;
  }
  h += `<div class="plan-foot">
    <div class="foot-note">Mercy will only run this bounded research wave first. After that, the parent will synthesize the findings and ask you tighter clarification questions before showing any build workers.</div>
    <div class="document-actions">
      <button id="stage4-research-approve-btn" class="approve" type="button" onclick="window.approveStage4ResearchPreview && window.approveStage4ResearchPreview(); return false;">Approve research wave</button>
      <button id="stage4-research-reject-btn" class="reject" type="button" onclick="window.rejectStage4ResearchPreview && window.rejectStage4ResearchPreview(); return false;">Reject research wave</button>
    </div>
  </div>`;
  return h;
}

function renderStage4Clarification(preview) {
  const questions = preview.questions || [];
  const learned = Array.isArray(preview.learned_summary) ? preview.learned_summary.filter(Boolean) : [];
  let h = `<div class="research stage4-preview-block">
    <div class="research-h">Stage 4 clarification required ${statusBadge(preview.status || "clarification_required")}</div>
    <div class="rc-brief">${esc(preview.notes_for_user || "")}</div>
    ${preview.workdir ? `<div class="rc-status">workspace: ${esc(preview.workdir)}</div>` : ""}
    ${(preview.missing_fields || []).length ? `<div class="rc-status">missing fields: ${esc((preview.missing_fields || []).join(", "))}</div>` : ""}
  </div>`;
  if (learned.length) {
    h += `<div class="card"><b>What Mercy learned</b><div class="rc-brief">${learned.map((item) => esc(item)).join("<br>")}</div></div>`;
  }
  const probeFindings = (preview.probe_findings || []).filter((f) => f && f.status === "observed");
  if (probeFindings.length) {
    h += `<div class="card"><b>Observed by probe</b> <span class="lim-note">(deterministic runs, no LLM judge)</span><div class="rc-brief">${probeFindings
      .map((f) => esc(`${f.subject} exists=${f.object} (run ${(f.run_record || {}).probe_id || "?"})`))
      .join("<br>")}</div></div>`;
  }
  const probeDeferrals = preview.probe_deferrals || [];
  if (probeDeferrals.length) {
    h += `<div class="card"><b>Probes that could not answer</b> <span class="lim-note">(still open — not guessed)</span><div class="rc-brief">${probeDeferrals
      .map((d) => esc(`${d.gap_id}: ${d.reason}`))
      .join("<br>")}</div></div>`;
  }
  h += `<form id="stage4-clarify-form" class="plan-form">`;
  questions.forEach((question) => {
    h += `<div class="card">
      <label class="doc-text-label" for="clarify-${esc(question.id)}">${esc(question.question || "")}</label>
      ${question.why_this_question_is_needed ? `<div class="rc-status">${esc(question.why_this_question_is_needed)}</div>` : ""}
      ${question.help_text ? `<div class="rc-brief">${esc(question.help_text)}</div>` : ""}
      <textarea id="clarify-${esc(question.id)}" data-question-id="${esc(question.id)}" rows="3" placeholder="Answer this so the parent can freeze the build spec."></textarea>
    </div>`;
  });
  h += `<div class="plan-foot">
    <div class="foot-note">Mercy will not build a worker graph until these missing details are filled in or the clarification limit is reached.</div>
    <button id="stage4-clarify-btn" class="approve" type="submit">Submit clarification</button>
  </div></form>`;
  return h;
}

function renderStage4StatusPanel(preview) {
  const missing = (preview.missing_fields || []).length
    ? `<div class="rc-status">missing fields: ${esc((preview.missing_fields || []).join(", "))}</div>`
    : "";
  const error = preview.error
    ? `<div class="card viol"><b>${esc(preview.error)}</b></div>`
    : "";
  const notes = preview.notes_for_user
    ? `<div class="card">${esc(preview.notes_for_user)}</div>`
    : "";
  return `<div class="research stage4-preview-block">
    <div class="research-h">Stage 4 status ${statusBadge(preview.status || preview.error || "unknown")}</div>
    ${preview.workdir ? `<div class="rc-status">workspace: ${esc(preview.workdir)}</div>` : ""}
    ${missing}
  </div>
  ${error}
  ${notes}`;
}

function bindStage4PreviewActions() {
  // handled through delegated click wiring below
}

function bindStage4ClarificationActions() {
  // handled through delegated submit wiring below
}

function bindStage4ResearchActions() {
  // handled through delegated click wiring below
}

function presentStage4Preview(preview, previewOut, resultOut = $("#stage4-result-out")) {
  if (!previewOut) return;
  LAST_STAGE4_PREVIEW = preview || null;
  LAST_STAGE4_RESULT = null;
  if (resultOut) resultOut.innerHTML = "";
  const status = String((preview && preview.status) || "").trim().toLowerCase();
  if (isStage4ResearchPreview(preview)) {
    previewOut.innerHTML = renderStage4InlineSummary("Stage 4 preflight research opened in the full-screen review panel.");
    wireStage4OverlayLauncher();
    openStage4Overlay("Stage 4 preflight research", renderStage4ResearchPreview(preview), "research");
    bindStage4ResearchActions();
    revealStage4(previewOut);
    return;
  }
  if (isStage4ClarificationPreview(preview)) {
    previewOut.innerHTML = renderStage4InlineSummary("Stage 4 clarification opened in the full-screen review panel.");
    wireStage4OverlayLauncher();
    openStage4Overlay("Stage 4 clarification", renderStage4Clarification(preview), "clarification");
    bindStage4ClarificationActions();
    revealStage4(previewOut);
    return;
  }
  if (status === "underspecified_request" || status === "planning_failure" || preview.error) {
    previewOut.innerHTML = renderStage4InlineSummary("Stage 4 stopped before worker planning. The full status opened in the review panel.", "Reopen Stage 4 status");
    wireStage4OverlayLauncher();
    openStage4Overlay("Stage 4 status", renderStage4StatusPanel(preview), "result");
    revealStage4(previewOut);
    return;
  }
  previewOut.innerHTML = renderStage4InlineSummary("Stage 4 preview opened in the full-screen review panel.");
  wireStage4OverlayLauncher();
  openStage4Overlay("Stage 4 worker preview", renderStage4Preview(preview), "preview");
  bindStage4PreviewActions();
  revealStage4(previewOut);
}

function renderStage4ResultEnvelope(result) {
  const validation = result.validation || {};
  const witness = validation.witness || {};
  const auditor = validation.auditor || {};
  const reports = result.reports || [];
  const finalDecisions = result.final_decisions || [];

  let h = `<div class="plan-head stage4-run-head">
    <div class="plan-kicker">Stage 4 result
      <span class="plan-needs">${statusBadge(result.overall_status || "unknown")}</span>
    </div>
    <div class="plan-title">${esc((result.preview || {}).goal || "")}</div>
    <div class="plan-why">The parent executed the approved worker graph, then ran deterministic witness checks and the advisory builder-auditor.</div>
  </div>`;

  h += `<div class="steps-h">Worker results</div><div class="stage4-report-list">`;
  reports.forEach((report) => {
    h += `<div class="card stage4-report">
      <div class="stage4-report-head"><b>${esc(report.id || "")}</b> ${statusBadge(report.status || "")}</div>
      <div class="rc-brief">${esc(report.summary || report.detail || "")}</div>
      <div class="doc-kv">wave ${esc(report.wave_index || "")} | mode: ${esc(report.mode || "")}</div>
      ${report.files && report.files.length ? `<div class="rc-status">applied files: ${esc(report.files.join(", "))}</div>` : ""}
      ${report.proposed_files && report.proposed_files.length ? `<div class="rc-status">proposed files: ${esc(report.proposed_files.join(", "))}</div>` : ""}
      ${report.held && report.held.length ? `<details class="tech"><summary>Held conflicts</summary><pre>${esc(JSON.stringify(report.held, null, 2))}</pre></details>` : ""}
      ${report.worker_meta ? `<details class="tech"><summary>Worker meta</summary><pre>${esc(JSON.stringify(report.worker_meta, null, 2))}</pre></details>` : ""}
    </div>`;
  });
  h += "</div>";

  h += `<div class="steps-h">Deterministic witness</div>
    <div class="card stage4-validation-summary">
      <div class="stage4-check-head"><b>validation status</b> ${statusBadge(validation.status || witness.status || "unknown")}</div>
      ${(witness.summary || []).length ? `<div class="rc-brief">${(witness.summary || []).map((line) => esc(line)).join("<br>")}</div>` : ""}
    </div>`;
  h += renderValidationChecks((result.plan || {}).validation || ((result.preview || {}).plan || {}).validation || [], witness.checks || []);
  const acceptance = validation.acceptance || {};
  if ((acceptance.checks || []).length) {
    h += `<div class="steps-h">Frozen acceptance</div>`;
    h += (acceptance.checks || []).map((item) => `<div class="card stage4-check">
      <div class="stage4-check-head"><b>${esc(item.id || "acceptance")}</b> ${statusBadge(item.status || "unknown")}</div>
      <div class="doc-kv">type: ${esc(item.type || "")}</div>
      ${item.path ? `<div class="rc-status">path: ${esc(item.path)}</div>` : ""}
      ${item.error ? `<div class="lim-row gap">${esc(item.error)}</div>` : ""}
      ${(item.path_results || item.matches) ? `<details class="tech"><summary>Acceptance detail</summary><pre>${esc(JSON.stringify(item.path_results || item.matches, null, 2))}</pre></details>` : ""}
    </div>`).join("");
  }
  if ((result.checkpoint_history || []).length) {
    h += `<div class="steps-h">Checkpoint history</div>`;
    h += (result.checkpoint_history || []).map((item) => `<div class="card stage4-check">
      <div class="stage4-check-head"><b>${esc(item.checkpoint_id || "")}</b> ${statusBadge(item.status || "")}</div>
      <div class="doc-kv">wave ${esc(item.wave_index || "")}</div>
      ${item.failure_ids && item.failure_ids.length ? `<div class="rc-status">failed checks: ${esc(item.failure_ids.join(", "))}</div>` : ""}
    </div>`).join("");
  }

  const parentRoute = auditor.parent_route || {};
  const auditorState = (auditor.flags || []).length
    ? "flags"
    : (auditor.parse_error
      ? "parse_error"
      : ((auditor.unsanctioned_output || []).length ? "contract_violation" : "clean"));
  h += `<div class="steps-h">Builder-auditor / Dave-PacketAuditor</div>
    <div class="card stage4-auditor">
      <div class="stage4-check-head"><b>${esc(auditor.model || "(no model)")}</b> ${statusBadge(auditorState)}</div>
      <div class="doc-kv">backend: ${esc(auditor.backend || "")}${auditor.warning ? ` | warning: ${esc(auditor.warning)}` : ""}</div>
      ${parentRoute.output ? `<div class="doc-kv">parent route: ${esc(parentRoute.output)}${(parentRoute.routing_reasons || []).length ? ` | reasons: ${esc(parentRoute.routing_reasons.join(", "))}` : ""}</div>` : ""}
      ${auditor.advisory_confidence_band ? `<div class="doc-kv">advisory confidence: ${esc(auditor.advisory_confidence_band)}</div>` : ""}
      ${auditor.escalation_hint && auditor.escalation_hint !== "none" ? `<div class="doc-kv">advisory escalation hint: ${esc(auditor.escalation_hint)}</div>` : ""}
      ${(auditor.normalization_events || []).length ? `<div class="doc-kv">normalization events: ${esc((auditor.normalization_events || []).length)}</div>` : ""}
      ${auditor.parse_error ? `<div class="lim-row gap">${esc(auditor.parse_error)}</div>` : ""}
      ${(auditor.unsanctioned_output || []).length ? `<div class="lim-row gap">unsanctioned output: ${esc((auditor.unsanctioned_output || []).join(", "))}</div>` : ""}
      ${(auditor.flags || []).length ? `<div class="doc-warnings">${auditor.flags.map((flag) => `<div class="flagbox"><span class="ftype">${esc(flag.type)}</span> ${esc(flag.explanation || "")}<br><small>${esc(flag.evidence || "")}</small></div>`).join("")}</div>` : `<div class="rc-brief">No sanctioned irregularity flags.</div>`}
      ${auditor.raw_output ? `<details class="tech"><summary>Raw auditor output</summary><pre>${esc(auditor.raw_output)}</pre></details>` : ""}
      ${(auditor.normalization_events || []).length ? `<details class="tech"><summary>Normalization events</summary><pre>${esc(JSON.stringify(auditor.normalization_events || [], null, 2))}</pre></details>` : ""}
    </div>`;

  if (finalDecisions.length) {
    h += `<div class="steps-h">Final project decisions</div><div class="card">${finalDecisions.map((item) => `<div class="lim-row oq">${esc(item)}</div>`).join("")}</div>`;
  }

  h += `<details class="tech"><summary>Technical detail</summary><pre>${esc(JSON.stringify(result, null, 2))}</pre></details>`;
  return h;
}

/* ---------- plan ---------- */
$("#gather-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!requireProjectSession()) return;
  const goal = $("#goal").value.trim();
  if (!goal) return;
  LAST_PLAN_GOAL = goal;
  const codebase = $("#codebase").value.trim();
  const gout = $("#gather-out");
  const pout = $("#plan-out");
  pout.innerHTML = "";
  gout.innerHTML = "<div class=\"card\">building the source plan preview...</div>";
  $("#gather-btn").disabled = true;
  try {
    const preview = await api("/api/gather_preview", {
      goal,
      codebase_path: codebase,
      project_session_id: ACTIVE_PROJECT_SESSION_ID
    });
    LAST_GATHER_PREVIEW = preview;
    gout.innerHTML = renderSourcePreview(preview) +
      `<div class="plan-foot"><div class="foot-note">Nothing runs until you approve these sources.</div>
       <button id="start-gather-btn" class="approve">Approve sources and gather</button></div>`;
    $("#start-gather-btn").addEventListener("click", executeGatherPreview);
  } catch (e2) {
    gout.innerHTML = `<div class="card viol">${esc(e2)}</div>`;
  } finally {
    $("#gather-btn").disabled = false;
  }
});

async function executeGatherPreview() {
  if (!LAST_GATHER_PREVIEW || !LAST_GATHER_PREVIEW.preview_id) return;
  const gout = $("#gather-out");
  const btn = $("#start-gather-btn");
  if (btn) btn.disabled = true;
  gout.innerHTML = renderSourcePreview(LAST_GATHER_PREVIEW) +
    "<div class=\"card\">running approved gather children...</div>";
  try {
    const res = await api("/api/source_plan_approve", {
      preview_id: LAST_GATHER_PREVIEW.preview_id,
      approved: true,
      project_session_id: ACTIVE_PROJECT_SESSION_ID
    });
    LAST_GATHER = res.gathered || null;
    if (!LAST_GATHER) {
      gout.innerHTML = "<div class=\"card viol\">gather execution failed</div>";
      return;
    }
    gout.innerHTML = renderGather(LAST_GATHER) +
      `<div class="plan-foot"><div class="foot-note">Review the findings above. When ready, build the plan from them.</div>
       <button id="build-btn" class="approve">Build plan from this</button></div>`;
    $("#build-btn").addEventListener("click", () => buildPlan());
  } catch (e2) {
    gout.innerHTML = `<div class="card viol">${esc(e2)}</div>`;
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function buildPlan() {
  const goal = LAST_PLAN_GOAL || $("#goal").value.trim();
  if (!goal || !LAST_GATHER) return;
  $("#goal").value = goal;
  setActiveMode("plan");
  const pout = $("#plan-out");
  pout.innerHTML = "<div class=\"card\">synthesizing the plan from the findings...</div>";
  const bb = $("#build-btn");
  if (bb) bb.disabled = true;
  try {
    const r = await api("/api/synthesize", {
      goal,
      gathered: LAST_GATHER,
      project_session_id: ACTIVE_PROJECT_SESSION_ID
    });
    if (r.error) {
      pout.innerHTML = `<div class="card viol">${esc(r.error)}</div>`;
      return;
    }
    LAST_PLAN = r;
    pout.innerHTML = renderPlan(r);
    pout.scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (e2) {
    pout.innerHTML = `<div class="card viol">${esc(e2)}</div>`;
  } finally {
    if (bb) bb.disabled = false;
  }
}

async function previewStage4Build() {
  revealStage4($("#stage4-form"));
  if (!requireProjectSession()) return;
  const goal = $("#stage4-goal").value.trim();
  const workdir = $("#stage4-workdir").value.trim();
  const previewOut = $("#stage4-preview-out");
  const resultOut = $("#stage4-result-out");
  if (!goal || !workdir) {
    previewOut.innerHTML = `<div class="card viol">Goal and workspace path are both required for Stage 4 builds.</div>`;
    revealStage4(previewOut);
    return;
  }
  LAST_STAGE4_PREVIEW = null;
  LAST_STAGE4_RESULT = null;
  LAST_STAGE4_OVERLAY_MODE = "";
  LAST_STAGE4_OVERLAY_TITLE = "";
  LAST_STAGE4_OVERLAY_HTML = "";
  closeStage4Overlay();
  resultOut.innerHTML = "";
  previewOut.innerHTML = `<div class="card">building the Stage 4 worker preview...</div>`;
  $("#stage4-preview-btn").disabled = true;
  try {
    const preview = await api("/api/stage4_plan_preview", {
      goal,
      workdir,
      project_session_id: ACTIVE_PROJECT_SESSION_ID
    });
    if (preview.error) {
      previewOut.innerHTML = `<div class="card viol">${esc(preview.error)}</div>`;
      revealStage4(previewOut);
      return;
    }
    presentStage4Preview(preview, previewOut, resultOut);
  } catch (err) {
    previewOut.innerHTML = `<div class="card viol">${esc(err)}</div>`;
    revealStage4(previewOut);
  } finally {
    $("#stage4-preview-btn").disabled = false;
  }
}

async function approveStage4ResearchPreview() {
  if (!LAST_STAGE4_PREVIEW || !LAST_STAGE4_PREVIEW.preview_id) return;
  const previewOut = $("#stage4-preview-out");
  const resultOut = $("#stage4-result-out");
  resultOut.innerHTML = `<div class="card">running Stage 4 preflight research...</div>`;
  try {
    const res = await api("/api/stage4_research_approve", {
      preview_id: LAST_STAGE4_PREVIEW.preview_id,
      approved: true,
      project_session_id: ACTIVE_PROJECT_SESSION_ID
    });
    if (res.error) {
      resultOut.innerHTML = `<div class="card viol">${esc(res.error)}</div>`;
      revealStage4(resultOut);
      return;
    }
    const next = res.next || {};
    if (!next.status && !next.error) {
      resultOut.innerHTML = `<div class="card viol">Stage 4 preflight research returned no follow-up payload.</div>`;
      revealStage4(resultOut);
      return;
    }
    presentStage4Preview(next, previewOut, resultOut);
  } catch (err) {
    resultOut.innerHTML = `<div class="card viol">${esc(err)}</div>`;
    revealStage4(resultOut);
  }
}

async function rejectStage4ResearchPreview() {
  if (!LAST_STAGE4_PREVIEW || !LAST_STAGE4_PREVIEW.preview_id) return;
  const previewOut = $("#stage4-preview-out");
  const resultOut = $("#stage4-result-out");
  resultOut.innerHTML = `<div class="card">rejecting Stage 4 preflight research...</div>`;
  try {
    const res = await api("/api/stage4_research_approve", {
      preview_id: LAST_STAGE4_PREVIEW.preview_id,
      approved: false,
      project_session_id: ACTIVE_PROJECT_SESSION_ID
    });
    LAST_STAGE4_PREVIEW = null;
    LAST_STAGE4_RESULT = null;
    previewOut.innerHTML = renderStage4InlineSummary("Stage 4 preflight research was rejected. Nothing ran.", "Reopen Stage 4 status");
    wireStage4OverlayLauncher();
    const statusHtml = renderStage4StatusPanel((res && res.preview) || {
      status: "rejected",
      notes_for_user: "The preflight research wave was rejected. Nothing ran."
    });
    resultOut.innerHTML = statusHtml;
    openStage4Overlay("Stage 4 status", statusHtml, "result");
    revealStage4(resultOut);
  } catch (err) {
    resultOut.innerHTML = `<div class="card viol">${esc(err)}</div>`;
    revealStage4(resultOut);
  }
}

async function submitStage4Clarification(e) {
  e.preventDefault();
  if (!LAST_STAGE4_PREVIEW || !LAST_STAGE4_PREVIEW.preview_id) return;
  const previewOut = $("#stage4-preview-out");
  const resultOut = $("#stage4-result-out");
  const answers = {};
  document.querySelectorAll("#stage4-clarify-form [data-question-id]").forEach((node) => {
    const id = node.dataset.questionId;
    const value = (node.value || "").trim();
    if (id && value) answers[id] = value;
  });
  resultOut.innerHTML = "";
  previewOut.innerHTML += `<div class="card">processing clarification answers...</div>`;
  try {
    const res = await api("/api/stage4_clarify", {
      preview_id: LAST_STAGE4_PREVIEW.preview_id,
      answers,
      project_session_id: ACTIVE_PROJECT_SESSION_ID
    });
    if (res.error) {
      previewOut.innerHTML = `<div class="card viol">${esc(res.error)}</div>`;
      revealStage4(previewOut);
      return;
    }
    presentStage4Preview(res, previewOut, resultOut);
  } catch (err) {
    previewOut.innerHTML = `<div class="card viol">${esc(err)}</div>`;
    revealStage4(previewOut);
  }
}

async function rejectStage4Preview() {
  if (!LAST_STAGE4_PREVIEW || !LAST_STAGE4_PREVIEW.preview_id) return;
  if (isStage4ResearchPreview(LAST_STAGE4_PREVIEW)) {
    return rejectStage4ResearchPreview();
  }
  const previewOut = $("#stage4-preview-out");
  const resultOut = $("#stage4-result-out");
  resultOut.innerHTML = `<div class="card">rejecting Stage 4 preview...</div>`;
  try {
    const res = await api("/api/stage4_plan_approve", {
      preview_id: LAST_STAGE4_PREVIEW.preview_id,
      approved: false,
      workdir: LAST_STAGE4_PREVIEW.workdir || $("#stage4-workdir").value.trim(),
      project_session_id: ACTIVE_PROJECT_SESSION_ID
    });
    LAST_STAGE4_PREVIEW = null;
    previewOut.innerHTML = renderStage4InlineSummary("Stage 4 preview was rejected. The review panel now shows the final status.", "Reopen status");
    wireStage4OverlayLauncher();
    resultOut.innerHTML = `<div class="card">${esc((res.preview && res.preview.status) || "Preview rejected. Nothing ran.")}</div>`;
    openStage4Overlay("Stage 4 review status", resultOut.innerHTML, "result");
    revealStage4(resultOut);
  } catch (err) {
    resultOut.innerHTML = `<div class="card viol">${esc(err)}</div>`;
    revealStage4(resultOut);
  }
}

async function approveStage4Preview() {
  if (!LAST_STAGE4_PREVIEW || !LAST_STAGE4_PREVIEW.preview_id) return;
  if (
    isStage4ResearchPreview(LAST_STAGE4_PREVIEW) ||
    String(LAST_STAGE4_OVERLAY_MODE || "").toLowerCase() === "research" ||
    String((LAST_STAGE4_PREVIEW && LAST_STAGE4_PREVIEW.mode) || "").toLowerCase() === "stage4_research_preview"
  ) {
    return approveStage4ResearchPreview();
  }
  const previewOut = $("#stage4-preview-out");
  const resultOut = $("#stage4-result-out");
  const workdir = LAST_STAGE4_PREVIEW.workdir || $("#stage4-workdir").value.trim();
  resultOut.innerHTML = `<div class="card">running approved Stage 4 worker build...</div>`;
  const approveBtn = $("#stage4-approve-btn");
  const rejectBtn = $("#stage4-reject-btn");
  if (approveBtn) approveBtn.disabled = true;
  if (rejectBtn) rejectBtn.disabled = true;
  try {
    const res = await api("/api/stage4_plan_approve", {
      preview_id: LAST_STAGE4_PREVIEW.preview_id,
      approved: true,
      workdir,
      project_session_id: ACTIVE_PROJECT_SESSION_ID
    });
    if (res.error) {
      resultOut.innerHTML = `<div class="card viol">${esc(res.error)}</div>`;
      revealStage4(resultOut);
      return;
    }
    if (res.next) {
      presentStage4Preview(res.next, previewOut, resultOut);
      return;
    }
    LAST_STAGE4_RESULT = res.result || null;
    LAST_STAGE4_PREVIEW = res.preview || LAST_STAGE4_PREVIEW;
    previewOut.innerHTML = renderStage4InlineSummary("Stage 4 run finished. The full result opened in the review panel.", "Reopen Stage 4 result");
    wireStage4OverlayLauncher();
    resultOut.innerHTML = LAST_STAGE4_RESULT
      ? renderStage4ResultEnvelope(LAST_STAGE4_RESULT)
      : `<div class="card viol">Stage 4 run returned no result payload.</div>`;
    openStage4Overlay("Stage 4 result", resultOut.innerHTML, "result");
    revealStage4(resultOut);
  } catch (err) {
    resultOut.innerHTML = `<div class="card viol">${esc(err)}</div>`;
    revealStage4(resultOut);
  } finally {
    if (approveBtn && !LAST_STAGE4_RESULT) approveBtn.disabled = false;
    if (rejectBtn && !LAST_STAGE4_RESULT) rejectBtn.disabled = false;
  }
}

$("#stage4-form").addEventListener("submit", (e) => {
  e.preventDefault();
  previewStage4Build();
});

/* ---------- document mode ---------- */
function setDocumentRoute(route) {
  $("#document-prompt").style.display = route === "doc_chat" ? "" : "none";
  $("#document-goal").style.display = route === "gather" ? "" : "none";
}

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const raw = String(reader.result || "");
      const marker = "base64,";
      const idx = raw.indexOf(marker);
      resolve(idx >= 0 ? raw.slice(idx + marker.length) : raw);
    };
    reader.onerror = () => reject(reader.error || new Error("file read failed"));
    reader.readAsDataURL(file);
  });
}

function renderDocumentPreview(preview) {
  const ocr = preview.ocr_result || {};
  const warnings = ocr.warnings || [];
  return `<div class="card doc-preview">
    <h4>${esc(preview.filename || "document")}</h4>
    <div class="doc-kv">mime: ${esc(preview.mime_type || "")} | pages: ${esc(ocr.page_count || 0)} | engine: ${esc(ocr.engine_used || "")}${ocr.fallback_used ? " | fallback used" : ""}</div>
    ${preview.notes_for_user ? `<div class="rc-brief">${esc(preview.notes_for_user)}</div>` : ""}
    ${ocr.error ? `<div class="rc-warn">${esc(ocr.error)}</div>` : ""}
    ${warnings.length ? `<div class="doc-warnings">${warnings.map((w) => `<div class="lim-row gap">${esc(w)}</div>`).join("")}</div>` : ""}
    <div class="doc-text-label">Extracted text</div>
    <pre class="doc-text">${esc(ocr.text || "")}</pre>
  </div>`;
}

function renderDocumentAnswer(prompt, result) {
  const warnings = result.warnings || [];
  const citations = result.citations || [];
  return `<div class="card doc-answer">
    <div class="doc-question"><b>Question</b>: ${esc(prompt)}</div>
    <div class="doc-answer-body">${esc(result.answer || result.error || "")}</div>
    <div class="doc-kv">vision pass: ${result.used_vision_pass ? "yes" : "no"}</div>
    ${citations.length ? `<div class="rc-status">citations: ${citations.map((c) => esc(c)).join(", ")}</div>` : ""}
    ${warnings.length ? `<div class="doc-warnings">${warnings.map((w) => `<div class="lim-row gap">${esc(w)}</div>`).join("")}</div>` : ""}
  </div>`;
}

function renderDocumentFollowupForm() {
  return `<form id="document-chat-form" class="plan-form doc-followup">
    <textarea id="document-followup-input" rows="2" placeholder="Ask another question about this document..."></textarea>
    <button id="document-followup-btn" type="submit">Ask document</button>
  </form>`;
}

function clearDocumentSessionUI() {
  ACTIVE_DOCUMENT_SESSION_ID = "";
  $("#document-close-btn").style.display = "none";
}

async function previewDocument() {
  if (!requireProjectSession()) return;
  const file = $("#document-file").files[0];
  const route = $("#document-route").value;
  const prompt = $("#document-prompt").value.trim();
  const goal = $("#document-goal").value.trim();
  if (!file) return;
  if (route === "doc_chat" && !prompt) return;
  if (route === "gather" && !goal) return;

  const previewOut = $("#document-preview-out");
  const resultOut = $("#document-result-out");
  clearDocumentSessionUI();
  LAST_DOCUMENT_PREVIEW = null;
  resultOut.innerHTML = "";
  previewOut.innerHTML = "<div class=\"card\">running local OCR preview...</div>";
  $("#document-preview-btn").disabled = true;
  try {
    const contentBase64 = await fileToBase64(file);
    const preview = await api("/api/document_preview", {
      filename: file.name,
      mime_type: file.type || "application/octet-stream",
      content_base64: contentBase64,
      route,
      prompt,
      goal,
      project_session_id: ACTIVE_PROJECT_SESSION_ID
    });
    if (preview.error) {
      previewOut.innerHTML = `<div class="card viol">${esc(preview.error)}</div>`;
      return;
    }
    LAST_DOCUMENT_PREVIEW = preview;
    previewOut.innerHTML = renderDocumentPreview(preview) +
      `<div class="plan-foot">
        <div class="foot-note">Review the extraction. Nothing else happens until you approve or reject it.</div>
        <div class="document-actions">
          <button id="document-approve-btn" class="approve">Approve</button>
          <button id="document-reject-btn" class="reject">Reject</button>
        </div>
      </div>`;
    $("#document-approve-btn").addEventListener("click", approveDocumentPreview);
    $("#document-reject-btn").addEventListener("click", rejectDocumentPreview);
  } catch (e) {
    previewOut.innerHTML = `<div class="card viol">${esc(e)}</div>`;
  } finally {
    $("#document-preview-btn").disabled = false;
  }
}

async function rejectDocumentPreview() {
  if (!LAST_DOCUMENT_PREVIEW || !LAST_DOCUMENT_PREVIEW.preview_id) return;
  const resultOut = $("#document-result-out");
  const res = await api("/api/document_approve", {
    preview_id: LAST_DOCUMENT_PREVIEW.preview_id,
    approved: false,
    project_session_id: ACTIVE_PROJECT_SESSION_ID
  });
  LAST_DOCUMENT_PREVIEW = null;
  clearDocumentSessionUI();
  if (res.error) {
    resultOut.innerHTML = `<div class="card viol">${esc(res.error)}</div>`;
    return;
  }
  resultOut.innerHTML = "<div class=\"card\">Document rejected. Nothing was routed forward.</div>";
  $("#document-preview-out").innerHTML = "";
}

async function approveDocumentPreview() {
  if (!LAST_DOCUMENT_PREVIEW || !LAST_DOCUMENT_PREVIEW.preview_id) return;
  const resultOut = $("#document-result-out");
  resultOut.innerHTML = "<div class=\"card\">approving document preview...</div>";
  try {
    const res = await api("/api/document_approve", {
      preview_id: LAST_DOCUMENT_PREVIEW.preview_id,
      approved: true,
      project_session_id: ACTIVE_PROJECT_SESSION_ID
    });
    if (res.error) {
      resultOut.innerHTML = `<div class="card viol">${esc(res.error)}</div>`;
      return;
    }
    if (res.chat_result) {
      ACTIVE_DOCUMENT_SESSION_ID = res.document_session_id || "";
      $("#document-close-btn").style.display = ACTIVE_DOCUMENT_SESSION_ID ? "" : "none";
      resultOut.innerHTML = renderDocumentAnswer(LAST_DOCUMENT_PREVIEW.prompt || "", res.chat_result) + renderDocumentFollowupForm();
      wireDocumentFollowup();
      return;
    }
    if (res.gather_preview) {
      LAST_GATHER_PREVIEW = res.gather_preview;
      LAST_PLAN_GOAL = res.gather_preview.goal || LAST_DOCUMENT_PREVIEW.goal || "";
      resultOut.innerHTML = renderSourcePreview(res.gather_preview) +
        `<div class="plan-foot">
          <div class="foot-note">This approved document is now a local source, but the gather run still needs its own approval.</div>
          <button id="document-gather-btn" class="approve">Approve sources and gather</button>
        </div>`;
      $("#document-gather-btn").addEventListener("click", executeDocumentGatherPreview);
      clearDocumentSessionUI();
      return;
    }
    resultOut.innerHTML = "<div class=\"card\">document approved</div>";
  } catch (e) {
    resultOut.innerHTML = `<div class="card viol">${esc(e)}</div>`;
  }
}

function wireDocumentFollowup() {
  const form = $("#document-chat-form");
  if (!form) return;
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = $("#document-followup-input");
    const prompt = input.value.trim();
    if (!prompt || !ACTIVE_DOCUMENT_SESSION_ID) return;
    const btn = $("#document-followup-btn");
    btn.disabled = true;
    try {
      const res = await api("/api/document_message", {
        document_session_id: ACTIVE_DOCUMENT_SESSION_ID,
        prompt,
        project_session_id: ACTIVE_PROJECT_SESSION_ID
      });
      if (res.error) {
        $("#document-result-out").appendChild(el("div", "card viol", esc(res.error)));
        return;
      }
      const card = el("div", null, renderDocumentAnswer(prompt, res.chat_result || {}));
      $("#document-result-out").insertBefore(card, form);
      input.value = "";
    } catch (err) {
      $("#document-result-out").appendChild(el("div", "card viol", esc(err)));
    } finally {
      btn.disabled = false;
    }
  });
}

async function executeDocumentGatherPreview() {
  if (!LAST_GATHER_PREVIEW || !LAST_GATHER_PREVIEW.preview_id) return;
  const resultOut = $("#document-result-out");
  const btn = $("#document-gather-btn");
  if (btn) btn.disabled = true;
  resultOut.innerHTML = renderSourcePreview(LAST_GATHER_PREVIEW) + "<div class=\"card\">running approved gather children...</div>";
  try {
    const res = await api("/api/source_plan_approve", {
      preview_id: LAST_GATHER_PREVIEW.preview_id,
      approved: true,
      project_session_id: ACTIVE_PROJECT_SESSION_ID
    });
    LAST_GATHER = res.gathered || null;
    if (!LAST_GATHER) {
      resultOut.innerHTML = "<div class=\"card viol\">gather execution failed</div>";
      return;
    }
    resultOut.innerHTML = renderGather(LAST_GATHER) +
      `<div class="plan-foot">
        <div class="foot-note">Review the findings above. When ready, build the plan from them.</div>
        <button id="document-build-plan-btn" class="approve">Build plan from this</button>
      </div>`;
    $("#document-build-plan-btn").addEventListener("click", () => buildPlan());
  } catch (e) {
    resultOut.innerHTML = `<div class="card viol">${esc(e)}</div>`;
  } finally {
    if (btn) btn.disabled = false;
  }
}

$("#document-route").addEventListener("change", (e) => setDocumentRoute(e.target.value));
$("#document-form").addEventListener("submit", (e) => {
  e.preventDefault();
  previewDocument();
});
$("#document-close-btn").addEventListener("click", async () => {
  if (!ACTIVE_DOCUMENT_SESSION_ID) return;
  const res = await api("/api/document_close", {
    document_session_id: ACTIVE_DOCUMENT_SESSION_ID,
    project_session_id: ACTIVE_PROJECT_SESSION_ID
  });
  clearDocumentSessionUI();
  $("#document-result-out").appendChild(el("div", "card", esc(res.error || "Document session closed.")));
});
setDocumentRoute($("#document-route").value);

const stage4Overlay = stage4OverlayNodes();
if (stage4Overlay.close) stage4Overlay.close.addEventListener("click", closeStage4Overlay);
if (stage4Overlay.backdrop) stage4Overlay.backdrop.addEventListener("click", closeStage4Overlay);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeStage4Overlay();
});

window.approveCurrentPlan = approveCurrentPlan;
window.approveStage4Preview = approveStage4Preview;
window.rejectStage4Preview = rejectStage4Preview;
window.approveStage4ResearchPreview = approveStage4ResearchPreview;
window.rejectStage4ResearchPreview = rejectStage4ResearchPreview;
window.reopenStage4Overlay = reopenStage4Overlay;

/* ---------- boot ---------- */
async function refreshSidebar() {
  renderSnapshot(await api("/api/snapshot"));
}

refreshProjectSessions()
  .then(refreshSidebar)
  .catch((err) => {
    console.error("Mercy boot failed", err);
    setProjectRoomNotice(`Project room boot failed: ${String(err && err.message ? err.message : err)}`, "error");
  });
setActiveMode("chat");
addMsg(
  "assistant",
  "I hold contradictions instead of overwriting them, and I will not guess when I am not grounded. Tell me something, or switch to Plan or Document mode."
);
if ("serviceWorker" in navigator) {
  const localDev = ["127.0.0.1", "localhost"].includes(window.location.hostname);
  if (localDev) {
    navigator.serviceWorker.getRegistrations()
      .then((registrations) => Promise.all(registrations.map((registration) => registration.unregister())))
      .catch(() => {});
  } else {
    navigator.serviceWorker.register("/sw.js", { updateViaCache: "none" })
      .then((registration) => registration.update())
      .catch(() => {});
  }
}
