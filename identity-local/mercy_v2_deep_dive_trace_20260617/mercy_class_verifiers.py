"""Class verifier scaffolds for Stage 4 builds (slice 1b).

These are parent-owned, deterministic-where-possible checks that go BEYOND the
existing file-existence / substring-presence acceptance checks
(`mercy_stage4_acceptance`). The acceptance layer catches missing artifacts and
forbidden residue. The verifier layer catches "the artifact is there but the
WRONG SHAPE" — `eyecare_drift`, missing-required-feature, citation-less essay,
calculator with no buttons.

Each verifier returns a list of result dicts shaped like the existing
acceptance results so they can stream into the same UI verdict logic:
    {"id", "type", "status": "pass" | "fail" | "error", "error", ...}

v1 boundary (honest):
  - artifact_generator: structural inspection of the produced file
    (xlsx → openpyxl read; md → headings/citations; json → shape; csv → headers)
  - tool_or_cli: subprocess invocation of contract-frozen commands (covered by
    `derive_witness_commands` + `witness_command_violation`) — verifier here just
    checks --help mentions required features
  - web_app: STATIC only — required DOM ids/classes present in the HTML.
    Behavioral runner is deferred to v2 (would need Playwright/JS evaluator).
  - research_delivery: deliverable shape check (answer, evidence, limitations,
    final_deliverable non-empty AND evidence refs resolve to gathered sources)
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from typing import Any, Dict, List


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _result(check_id: str, status: str, *, error: str = "", **extra) -> Dict[str, Any]:
    out = {"id": check_id, "status": status, "error": error}
    out.update(extra)
    return out


def _safe_join(root: str, rel: str) -> str:
    full = os.path.abspath(os.path.join(root, rel))
    if os.path.commonpath([full, root]) != root:
        raise ValueError(f"path escapes workspace: {rel}")
    return full


def _read_text(workdir: str, rel: str) -> str | None:
    try:
        with open(_safe_join(workdir, rel), encoding="utf-8") as fh:
            return fh.read()
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------------------
# artifact_generator: structural inspection of the produced data artifact
# ---------------------------------------------------------------------------


def _verify_xlsx(workdir: str, rel: str, interface_shape: Dict[str, Any]) -> Dict[str, Any]:
    try:
        from openpyxl import load_workbook  # noqa: PLC0415
    except Exception as exc:  # noqa: BLE001
        return _result(f"xlsx_shape::{rel}", "error",
                       error=f"openpyxl unavailable: {exc}")
    full = _safe_join(workdir, rel)
    if not os.path.exists(full):
        return _result(f"xlsx_shape::{rel}", "fail", error=f"missing file {rel}")
    try:
        wb = load_workbook(full, read_only=True, data_only=False)
    except Exception as exc:  # noqa: BLE001
        return _result(f"xlsx_shape::{rel}", "fail",
                       error=f"workbook unreadable: {exc}")
    ws_name = str(interface_shape.get("worksheet_name", "") or "")
    if ws_name and ws_name not in wb.sheetnames:
        return _result(f"xlsx_shape::{rel}", "fail",
                       error=f"worksheet '{ws_name}' missing; sheets: {wb.sheetnames}")
    ws = wb[ws_name] if ws_name in wb.sheetnames else wb.active
    req_cols = [str(c) for c in (interface_shape.get("required_columns") or [])]
    req_rows = [str(r) for r in (interface_shape.get("required_row_labels") or [])]
    header = [str(c.value or "") for c in next(ws.iter_rows(min_row=1, max_row=1))] if ws.max_row else []
    missing_cols = [c for c in req_cols if c not in header]
    first_col_labels = [str(row[0].value or "") for row in ws.iter_rows(min_row=2, max_col=1)]
    missing_rows = [r for r in req_rows if r not in first_col_labels]
    if missing_cols or missing_rows:
        return _result(f"xlsx_shape::{rel}", "fail",
                       error=f"missing columns: {missing_cols}; missing row labels: {missing_rows}")
    return _result(f"xlsx_shape::{rel}", "pass",
                   columns=header[:20], row_labels=first_col_labels[:10])


def _verify_markdown(workdir: str, rel: str, interface_shape: Dict[str, Any]) -> Dict[str, Any]:
    body = _read_text(workdir, rel)
    if body is None:
        return _result(f"md_shape::{rel}", "fail", error=f"missing or unreadable {rel}")
    headings = re.findall(r"^#+\s+(.+)$", body, flags=re.M)
    min_words = int(interface_shape.get("min_word_count", 0) or 0)
    required_headings = [str(h).lower() for h in (interface_shape.get("required_headings") or [])]
    needs_bib = bool(interface_shape.get("requires_bibliography"))
    citations = re.findall(r"\[\d+\]|\(\w+,\s*\d{4}\)", body)
    word_count = len(re.findall(r"\b\w+\b", body))
    missing_headings = [h for h in required_headings if not any(h in hd.lower() for hd in headings)]
    fail = []
    if min_words and word_count < min_words:
        fail.append(f"word_count {word_count} < {min_words}")
    if missing_headings:
        fail.append(f"missing headings: {missing_headings}")
    if interface_shape.get("citation_style") == "inline" and len(citations) < 3:
        fail.append(f"too few inline citations ({len(citations)})")
    if needs_bib and not re.search(r"^#+\s*(bibliography|references)", body, flags=re.I | re.M):
        fail.append("bibliography section missing")
    status = "fail" if fail else "pass"
    return _result(f"md_shape::{rel}", status,
                   error="; ".join(fail), word_count=word_count, headings=headings[:10])


def _verify_csv(workdir: str, rel: str, interface_shape: Dict[str, Any]) -> Dict[str, Any]:
    import csv  # noqa: PLC0415
    full = _safe_join(workdir, rel)
    if not os.path.exists(full):
        return _result(f"csv_shape::{rel}", "fail", error=f"missing {rel}")
    try:
        with open(full, newline="", encoding="utf-8") as fh:
            reader = csv.reader(fh)
            header = next(reader, [])
    except Exception as exc:  # noqa: BLE001
        return _result(f"csv_shape::{rel}", "fail", error=f"csv unreadable: {exc}")
    req = [str(c) for c in (interface_shape.get("required_columns") or [])]
    missing = [c for c in req if c not in header]
    status = "fail" if missing else "pass"
    return _result(f"csv_shape::{rel}", status,
                   error=("missing columns: " + ", ".join(missing)) if missing else "",
                   columns=header[:30])


def _verify_jsonl(workdir: str, rel: str, interface_shape: Dict[str, Any]) -> Dict[str, Any]:
    """Documents lane (Move 4C): every non-empty line must parse as JSON; at
    least one row; optional row-count floor (e.g. the goal said '20 cases')."""
    body = _read_text(workdir, rel)
    if body is None:
        return _result(f"jsonl_shape::{rel}", "fail", error=f"missing or unreadable {rel}")
    rows = 0
    for index, line in enumerate(body.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            json.loads(line)
        except json.JSONDecodeError as exc:
            return _result(f"jsonl_shape::{rel}", "fail",
                           error=f"line {index} is not valid JSON: {exc}")
        rows += 1
    if rows == 0:
        return _result(f"jsonl_shape::{rel}", "fail", error="no JSON rows")
    min_rows = int(interface_shape.get("jsonl_min_rows", 0) or 0)
    if min_rows and rows < min_rows:
        return _result(f"jsonl_shape::{rel}", "fail",
                       error=f"only {rows} rows; the contract requires at least {min_rows}")
    return _result(f"jsonl_shape::{rel}", "pass", rows=rows)


def _verify_text(workdir: str, rel: str, interface_shape: Dict[str, Any]) -> Dict[str, Any]:
    body = _read_text(workdir, rel)
    if body is None:
        return _result(f"text_shape::{rel}", "fail", error=f"missing or unreadable {rel}")
    if not body.strip():
        return _result(f"text_shape::{rel}", "fail", error=f"{rel} is empty")
    return _result(f"text_shape::{rel}", "pass", chars=len(body.strip()))


def verify_artifact_generator(workdir: str, contract: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    interface = dict(contract.get("structure") or {})  # legacy field; reused
    interface.update(contract.get("interface_shape", {}) if isinstance(contract.get("interface_shape"), dict) else {})
    artifacts = [str(a) for a in (contract.get("deliverables") or contract.get("required_artifacts") or [])]
    for rel in artifacts:
        if rel.lower().endswith(".xlsx"):
            out.append(_verify_xlsx(workdir, rel, interface))
        elif rel.lower().endswith(".md"):
            out.append(_verify_markdown(workdir, rel, interface))
        elif rel.lower().endswith(".csv"):
            out.append(_verify_csv(workdir, rel, interface))
        elif rel.lower().endswith(".jsonl"):
            out.append(_verify_jsonl(workdir, rel, interface))
        elif rel.lower().endswith(".txt"):
            out.append(_verify_text(workdir, rel, interface))
        # .py producers are run by the parent's witness commands, not here
    # Track 2a: produced data must conform to the build's own produced schema
    # documents (enum membership). Conservative no-op when nothing extractable.
    from mercy_cross_artifact import check_cross_artifact_consistency  # noqa: PLC0415
    out.extend(check_cross_artifact_consistency(workdir, artifacts))
    return out


# ---------------------------------------------------------------------------
# tool_or_cli: parent-fixed feature exercises (commands derived from contract)
# ---------------------------------------------------------------------------


def verify_tool_or_cli(workdir: str, contract: Dict[str, Any], *, timeout_sec: float = 20.0
                      ) -> List[Dict[str, Any]]:
    """Run each contract-derived command and confirm it exits 0. The commands
    themselves are derived in `mercy_build_contract.derive_witness_commands` —
    here we just run them and report. (This is the same shape as the existing
    acceptance machinery; lives separately because it ACTUALLY EXECUTES code.)"""
    from mercy_build_contract import derive_witness_commands  # noqa: PLC0415
    out: List[Dict[str, Any]] = []
    cmds = derive_witness_commands(contract)
    for c in cmds:
        check_id = f"cli::{c.description or ' '.join(c.cmd)}"
        try:
            proc = subprocess.run(
                c.cmd, cwd=workdir, capture_output=True, text=True,
                timeout=timeout_sec, check=False,
            )
        except FileNotFoundError as exc:
            out.append(_result(check_id, "fail", error=f"command unavailable: {exc}"))
            continue
        except subprocess.TimeoutExpired:
            out.append(_result(check_id, "fail", error=f"timeout after {timeout_sec}s"))
            continue
        status = "pass" if proc.returncode == c.expect_exit else "fail"
        out.append(_result(check_id, status,
                           error=f"exit={proc.returncode} stderr={proc.stderr[:200]}" if status == "fail" else "",
                           stdout_head=proc.stdout[:200], returncode=proc.returncode))
    # Additionally, --help must mention each required_feature by name (string presence)
    entry = next(
        (
            a
            for a in (contract.get("deliverables") or contract.get("required_artifacts") or [])
            if str(a).endswith(".py")
        ),
        "",
    )
    if entry:
        body = _read_text(workdir, str(entry)) or ""
        feature_checks = {
            "dataset_loading": ("dataset", "dataloader"),
            "training_loop": ("epoch", "optimizer", "train"),
            "sampling": ("sample", "save_image", "grid"),
            "checkpointing": ("checkpoint", "state_dict", "torch.save"),
        }
        for feat in (contract.get("required_behaviors") or contract.get("required_features") or []):
            feat_str = str(feat)
            tokens = feature_checks.get(feat_str, tuple(token for token in feat_str.lower().replace("-", "_").split("_") if token))
            present = any(token.lower() in body.lower() for token in tokens)
            out.append(_result(
                f"software_mentions::{feat_str}",
                "pass" if present else "fail",
                error="" if present else f"entrypoint does not appear to implement '{feat_str}'",
            ))
    return out


# ---------------------------------------------------------------------------
# web_app: static structural verification only (v1 — behavioral runner deferred)
# ---------------------------------------------------------------------------


def verify_web_app(workdir: str, contract: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    artifacts = [str(a) for a in (contract.get("required_artifacts") or [])]
    html_files = [a for a in artifacts if a.lower().endswith(".html")]
    if not html_files:
        out.append(_result("web_html_present", "fail", error="no .html artifact declared"))
        return out
    for rel in html_files:
        body = _read_text(workdir, rel)
        if body is None:
            out.append(_result(f"web_html_readable::{rel}", "fail", error=f"missing or unreadable {rel}"))
            continue
        out.append(_result(f"web_html_readable::{rel}", "pass"))
        shape = contract.get("interface_shape") if isinstance(contract.get("interface_shape"), dict) else {}
        for dom_id in (shape.get("dom_ids") or []):
            present = bool(re.search(rf'id\s*=\s*["\']{re.escape(str(dom_id))}["\']', body))
            out.append(_result(f"dom_id::{dom_id}",
                               "pass" if present else "fail",
                               error="" if present else f"#{dom_id} not in {rel}"))
        for cls in (shape.get("dom_classes") or []):
            present = bool(re.search(rf'class\s*=\s*["\'][^"\']*\b{re.escape(str(cls))}\b[^"\']*["\']', body))
            out.append(_result(f"dom_class::{cls}",
                               "pass" if present else "fail",
                               error="" if present else f".{cls} not in {rel}"))
        for feat in (contract.get("required_features") or []):
            feat_str = str(feat).lower()
            # heuristic — required calculator features should appear as button labels or aria-label
            present = bool(re.search(rf'>\s*{re.escape(feat_str)}\s*<|aria-label\s*=\s*["\'][^"\']*{re.escape(feat_str)}[^"\']*["\']',
                                       body, flags=re.I))
            out.append(_result(f"web_feature_button::{feat}",
                               "pass" if present else "fail",
                               error="" if present else f"no visible '{feat}' control in {rel}"))
    return out


# ---------------------------------------------------------------------------
# research_delivery: structural check on the deliverable
# ---------------------------------------------------------------------------


def verify_research_delivery(deliverable: Dict[str, Any], *, gathered_source_urls: List[str] | None = None
                              ) -> List[Dict[str, Any]]:
    """Check the research_delivery shape: answer + strongest_evidence (resolving
    to real gather sources) + non-trivial limitations + final_deliverable."""
    out: List[Dict[str, Any]] = []
    answer = str(deliverable.get("answer") or "").strip()
    out.append(_result("research_answer_present",
                       "pass" if answer else "fail",
                       error="" if answer else "answer is empty"))
    final = str(deliverable.get("final_deliverable") or "").strip()
    out.append(_result("research_final_deliverable_present",
                       "pass" if final else "fail",
                       error="" if final else "final_deliverable is empty"))
    limitations = str(deliverable.get("limitations") or "").strip()
    nontriv = len(limitations) >= 30 and not limitations.lower().startswith("none")
    out.append(_result("research_limitations_nontrivial",
                       "pass" if nontriv else "fail",
                       error="" if nontriv else "limitations is too short / 'none'"))
    evidence = deliverable.get("strongest_evidence") or []
    sources = set(gathered_source_urls or [])
    if not evidence:
        out.append(_result("research_evidence_present", "fail", error="no strongest_evidence"))
    else:
        unresolved = []
        for e in evidence:
            ref = str(e) if isinstance(e, str) else str(e.get("url") or e.get("source") or "")
            if sources and ref and ref not in sources:
                unresolved.append(ref)
        status = "fail" if unresolved else "pass"
        out.append(_result("research_evidence_resolves",
                           status,
                           error=("unresolved evidence refs: " + ", ".join(unresolved[:3])) if unresolved else "",
                           evidence_count=len(evidence)))
    return out


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------


def run_class_verifier(
    workdir: str,
    contract: Dict[str, Any],
    *,
    deliverable: Dict[str, Any] | None = None,
    gathered_source_urls: List[str] | None = None,
) -> Dict[str, Any]:
    """Run the verifier scaffold for the contract's task_class. Returns
    {status, checks} mirroring the existing acceptance result shape."""
    cls = str(contract.get("task_class", "") or "")
    artifacts = [str(a) for a in (contract.get("deliverables") or contract.get("required_artifacts") or [])]
    if any(a.lower().endswith((".xlsx", ".csv", ".md")) for a in artifacts):
        checks = verify_artifact_generator(workdir, contract)
    elif any(a.lower().endswith(".html") for a in artifacts):
        checks = verify_web_app(workdir, contract)
    elif cls == "research_delivery":
        checks = verify_research_delivery(deliverable or {},
                                          gathered_source_urls=gathered_source_urls)
    else:
        checks = verify_tool_or_cli(workdir, contract)
    failed = [c for c in checks if c.get("status") != "pass"]
    return {"status": "fail" if failed else "pass", "checks": checks,
            "failed_count": len(failed), "total_count": len(checks)}
