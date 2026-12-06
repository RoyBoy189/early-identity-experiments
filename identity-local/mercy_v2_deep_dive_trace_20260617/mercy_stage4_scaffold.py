"""Parent-owned scaffold helpers for artifact-first Stage 4 builds."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List

from mercy_stage4_scheduler import build_task_plan_preview

SCAFFOLD_DIR = ".mercy_acceptance"
MANIFEST_REL = f"{SCAFFOLD_DIR}/workbook_manifest.json"
VERIFY_REL = f"{SCAFFOLD_DIR}/verify_workbook.py"
CONTRACT_MANIFEST_REL = f"{SCAFFOLD_DIR}/contract_manifest.json"
VERIFY_ESSAY_REL = f"{SCAFFOLD_DIR}/verify_markdown_essay.py"
VERIFY_TOOL_REL = f"{SCAFFOLD_DIR}/verify_cli_tool.py"
VERIFY_WEB_REL = f"{SCAFFOLD_DIR}/verify_web_app.py"
VERIFY_DOCS_REL = f"{SCAFFOLD_DIR}/verify_documents.py"

_WORKSHEET_NAME_RE = re.compile(r"worksheet\s+name\s*:\s*(.+)", flags=re.IGNORECASE)


def _clean_list(items: Iterable[str]) -> List[str]:
    out: List[str] = []
    seen: set[str] = set()
    for item in items:
        text = str(item or "").strip()
        if text and text not in seen:
            seen.add(text)
            out.append(text)
    return out


def _is_test_path(path: str) -> bool:
    lowered = path.replace("\\", "/").lower()
    name = os.path.basename(lowered)
    return name.startswith("test_") or "/tests/" in lowered or lowered.endswith("_test.py")


def _is_readme_path(path: str) -> bool:
    lowered = path.replace("\\", "/").lower()
    name = os.path.basename(lowered)
    return name in {"readme", "readme.md", "readme.txt"} or lowered.startswith("docs/")


def _extract_worksheet_name(goal: str) -> str:
    match = _WORKSHEET_NAME_RE.search(str(goal or ""))
    if not match:
        return ""
    return match.group(1).strip().splitlines()[0].strip()


def _extract_row_labels(goal: str) -> List[str]:
    labels: List[str] = []
    collecting = False
    for raw in str(goal or "").splitlines():
        line = raw.strip()
        lowered = line.lower()
        if not collecting and "row labels" in lowered:
            collecting = True
            continue
        if not collecting:
            continue
        if not line:
            if labels:
                break
            continue
        if lowered.startswith("requirements:"):
            break
        if line.startswith("- "):
            labels.append(line[2:].strip())
            continue
        if labels:
            break
    return _clean_list(labels)


def _first_filename(spec: Dict[str, Any], suffix: str) -> str:
    for path in list(spec.get("exact_filenames", []) or []):
        text = str(path or "").strip()
        if text.lower().endswith(suffix.lower()):
            return text
    return ""


def _artifact_execution_protocol(manifest_rel: str) -> str:
    return (
        "Execution protocol:\n"
        f"1. Read `{manifest_rel}` at runtime before constructing the artifact.\n"
        "2. Derive the contract obligations explicitly into variables or comments in the generated script.\n"
        "3. Generate the artifact draft in memory first.\n"
        "4. Measure the draft against the contract obligations before writing the final artifact.\n"
        "5. If any obligation is unmet, expand or fix the draft and measure again.\n"
        "6. Only then write the final artifact.\n"
        "7. If you still cannot satisfy the contract, stop with `SELF_FAILURE: <structured reason>` and do not write a noncompliant final artifact.\n\n"
    )


def _workbook_scaffold_config(goal: str, intake_spec: Dict[str, Any]) -> Dict[str, Any] | None:
    spec = dict(intake_spec or {})
    if str(spec.get("intent", "") or "") != "build":
        return None
    formats = {str(item).strip().lower() for item in list(spec.get("artifact_formats", []) or [])}
    if "xlsx" not in formats:
        return None
    workbook_name = _first_filename(spec, ".xlsx")
    builder_script = _first_filename(spec, ".py")
    worksheet_name = str(spec.get("worksheet_name", "") or _extract_worksheet_name(goal)).strip()
    row_labels = _clean_list(list(spec.get("required_row_labels", []) or []) + _extract_row_labels(goal))
    months = _clean_list(spec.get("required_columns", []) or [])
    if not workbook_name or not builder_script or not worksheet_name or not row_labels or not months:
        return None
    return {
        "type": "artifact_first_workbook",
        "workbook_name": workbook_name,
        "builder_script": builder_script,
        "worksheet_name": worksheet_name,
        "row_labels": row_labels,
        "months": months,
    }


def _execution_obligations(intake_spec: Dict[str, Any]) -> Dict[str, Any]:
    return dict(intake_spec.get("execution_obligations") or intake_spec.get("build_contract") or {})


def _witness_checks_for_tool(intake_spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Reconstruct the BeliefStore from the contract and emit predicate-driven
    witness checks. Returns JSON-friendly dicts for embedding in the manifest.

    Returns [] when no belief_store is present (e.g., legacy contracts before
    Phase B2 wired the emitter). The witness then falls back to the per-artifact
    existence/content sanity checks it always had.
    """
    from mercy_belief_lattice import (  # noqa: PLC0415
        BeliefStore,
        witness_checks_from_beliefs,
    )

    store_data = dict(_execution_obligations(intake_spec).get("belief_store") or {})
    if not store_data.get("beliefs"):
        return []
    store = BeliefStore.from_dict(store_data)
    checks = witness_checks_from_beliefs(store)
    return [check.as_dict() for check in checks]


def _essay_scaffold_config(intake_spec: Dict[str, Any]) -> Dict[str, Any] | None:
    contract = _execution_obligations(intake_spec)
    formats = {str(item).strip().lower() for item in list(contract.get("artifact_formats", []) or [])}
    if "markdown" not in formats:
        return None
    builder_script = _first_filename(intake_spec, ".py")
    essay_path = _first_filename(intake_spec, ".md")
    structure = dict(contract.get("structure") or {})
    behaviors = {str(item).strip().lower() for item in list(contract.get("required_behaviors") or contract.get("required_features") or [])}
    looks_like_document = bool(
        structure.get("min_word_count")
        or structure.get("required_headings")
        or {"headings", "inline_citations", "bibliography"} & behaviors
    )
    if not builder_script or not essay_path or not looks_like_document:
        return None
    return {
        "type": "document_obligations",
        "builder_script": builder_script,
        "artifact_path": essay_path,
        "required_headings": list(structure.get("required_headings") or []),
        "min_word_count": int(structure.get("min_word_count", 1800) or 1800),
        "requires_bibliography": bool(structure.get("requires_bibliography", True)),
    }


def _tool_scaffold_config(intake_spec: Dict[str, Any]) -> Dict[str, Any] | None:
    contract = _execution_obligations(intake_spec)
    artifacts = _clean_list(list(contract.get("deliverables") or contract.get("required_artifacts") or []))
    entrypoint = _first_filename(intake_spec, ".py")
    if not entrypoint:
        for artifact in artifacts:
            if artifact.lower().endswith(".py"):
                entrypoint = artifact
                break
    if not entrypoint:
        for artifact in artifacts:
            if artifact.lower().endswith(".ipynb"):
                entrypoint = artifact
                break
    if not entrypoint:
        return None
    structure = dict(contract.get("structure") or {})
    output_artifacts = [str(item).strip() for item in list(structure.get("output_artifacts", []) or []) if str(item).strip()]
    delivery_files = list(artifacts)
    return {
        "type": "software_obligations",
        "entrypoint": entrypoint,
        "required_features": list(contract.get("required_behaviors") or contract.get("required_features") or []),
        "required_artifacts": delivery_files or [entrypoint],
        "delivery_shape": str(structure.get("delivery_shape", "") or "").strip().lower(),
        "output_artifacts": output_artifacts,
        "generation_scope": str(structure.get("generation_scope", "") or "").strip().lower(),
        "allowed_libs": list(contract.get("allowed_libs") or []),
        "source_artifacts": list(contract.get("source_inputs") or contract.get("source_artifacts") or []),
        # Input contract (Tier 2b): same fields the proposer's _assemble_input_spec
        # reads, so builder and proposer are anchored to ONE declared input and
        # cannot drift (CLI reading one format while the fixture writes another).
        "input_format": str(structure.get("input_format", "") or "").strip(),
        "required_columns": list(structure.get("required_columns") or []),
        "input_types": list(structure.get("input_types") or []),
        # Library policy (so the builder is told the constraint, not just the
        # allowed list — the allowed list alone didn't stop the builder reaching
        # for pandas/numpy in the first integration run).
        "stdlib_only": bool(structure.get("stdlib_only")),
        "forbidden_libs": list(structure.get("forbidden_libs") or []),
        "anchored_pointers": list(contract.get("anchored_pointers") or []),
    }


def _web_app_scaffold_config(intake_spec: Dict[str, Any]) -> Dict[str, Any] | None:
    contract = _execution_obligations(intake_spec)
    html_path = _first_filename(intake_spec, ".html")
    if not html_path:
        return None
    return {
        "type": "html_obligations",
        "html_path": html_path,
        "required_features": list(contract.get("required_behaviors") or contract.get("required_features") or []),
    }


def _verify_workbook_code() -> str:
    return f"""
import json
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

manifest = json.loads(Path("{MANIFEST_REL}").read_text(encoding="utf-8"))
months = manifest["months"]
rows = manifest["row_labels"]
workbook_name = manifest["workbook_name"]
worksheet_name = manifest["worksheet_name"]

wb = load_workbook(workbook_name, data_only=False)
ws = wb[worksheet_name]

assert [ws.cell(row=1, column=i).value for i in range(2, 2 + len(months))] == months
actual_rows = [ws.cell(row=i, column=1).value for i in range(2, 2 + len(rows))]
assert actual_rows == rows

revenue_row = rows.index("Total Revenues") + 2
expense_row = rows.index("Total Expenses") + 2
net_row = rows.index("Net Income") + 2
revenue_start_row = 2
revenue_end_row = revenue_row - 1
expense_start_row = revenue_row + 1
expense_end_row = expense_row - 1
for col in range(2, 2 + len(months)):
    col_letter = get_column_letter(col)
    assert ws.cell(row=revenue_row, column=col).value == f"=SUM({{col_letter}}{{revenue_start_row}}:{{col_letter}}{{revenue_end_row}})"
    assert ws.cell(row=expense_row, column=col).value == f"=SUM({{col_letter}}{{expense_start_row}}:{{col_letter}}{{expense_end_row}})"
    assert ws.cell(row=net_row, column=col).value == f"={{col_letter}}{{revenue_row}}-{{col_letter}}{{expense_row}}"
print("ok")
""".strip() + "\n"


def write_workbook_scaffold(workdir: str, config: Dict[str, Any]) -> Dict[str, Any]:
    root = Path(workdir)
    scaffold_dir = root / SCAFFOLD_DIR
    scaffold_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "workbook_name": str(config["workbook_name"]),
        "worksheet_name": str(config["worksheet_name"]),
        "months": list(config["months"]),
        "row_labels": list(config["row_labels"]),
    }
    (scaffold_dir / "workbook_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (scaffold_dir / "verify_workbook.py").write_text(_verify_workbook_code(), encoding="utf-8")
    return {
        "manifest_path": MANIFEST_REL,
        "verify_path": VERIFY_REL,
    }


def _write_contract_manifest(workdir: str, payload: Dict[str, Any]) -> str:
    root = Path(workdir)
    scaffold_dir = root / SCAFFOLD_DIR
    scaffold_dir.mkdir(parents=True, exist_ok=True)
    (scaffold_dir / "contract_manifest.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return CONTRACT_MANIFEST_REL


def _verify_essay_code() -> str:
    return f"""
import json
import re
from pathlib import Path

manifest = json.loads(Path("{CONTRACT_MANIFEST_REL}").read_text(encoding="utf-8"))
essay_path = Path(manifest["artifact_path"])
body = essay_path.read_text(encoding="utf-8")
word_count = len(re.findall(r"\\b\\w+\\b", body))
assert word_count >= int(manifest["min_word_count"])
headings = [line.strip().lower() for line in body.splitlines() if line.strip().startswith("#")]
required = [item.lower() for item in manifest.get("required_headings", [])]
for heading in required:
    assert any(heading in line for line in headings), heading
assert re.search(r"\\([^\\n\\)]*\\d{{4}}[^\\)]*\\)", body), "inline citation missing"
if manifest.get("requires_bibliography"):
    assert "bibliography" in body.lower()
print("ok")
""".strip() + "\n"


def _verify_tool_code() -> str:
    """Belief-driven witness body (Phase B3, Finding #2 fix).

    Reads predicate-driven checks pre-computed from the contract's BeliefStore
    and embedded in the manifest as `witness_checks`. Dispatches each check by
    its `check_kind` — no per-category feature_checks dict, no substring
    tokenization of verbalized behaviors, no category templates.

    Backward compat: if the manifest is missing `witness_checks` (older paths),
    only the per-artifact file-existence + content sanity checks fire. The old
    keyword feature_checks dict is intentionally gone — it was the substring
    matcher that broke for "Load GGUF via llama-cpp-python".
    """
    return f"""
import ast
import json
import re
from pathlib import Path

manifest = json.loads(Path("{CONTRACT_MANIFEST_REL}").read_text(encoding="utf-8"))
entrypoint = str(manifest.get("entrypoint", "") or "")
root = Path(".")

# Read entry text once, used by predicate-driven checks below.
entry_text = ""
if entrypoint and (root / entrypoint).exists():
    entry_text = (root / entrypoint).read_text(encoding="utf-8")
entry_text_lower = entry_text.lower()


def _import_name_candidates(name):
    \"\"\"Heuristic pip-package-name -> Python-import-name(s).

    Examples:
      'llama-cpp-python' -> ['llama_cpp_python', 'llama_cpp', 'llama']
      'scikit-learn'     -> ['scikit_learn', 'scikit']
      'json'             -> ['json']

    Returns candidates from most specific to least specific so the witness
    matches the longest plausible import name when present.
    \"\"\"
    norm = name.strip().lower().replace("-", "_")
    parts = [p for p in norm.split("_") if p]
    if not parts:
        return []
    return ["_".join(parts[:n]) for n in range(len(parts), 0, -1)]


def _check_imports_symbol(expected):
    if not entry_text:
        return False
    for cand in _import_name_candidates(expected):
        # Match 'import X', 'import X.', 'from X import', 'from X.sub import'.
        pattern = r"(?:^|\\n)\\s*(?:import|from)\\s+" + re.escape(cand) + r"(?:\\.[A-Za-z_]\\w*)*(?:\\s+|\\s+import\\s+|$)"
        if re.search(pattern, entry_text):
            return True
    return False


def _check_writes_file_at(expected):
    if not entry_text:
        return False
    # The entry code must reference the output path as a literal string.
    return expected and expected in entry_text


def _check_has_argparse_arg(expected):
    if not entry_text:
        return False
    name = expected.strip()
    return (
        f"--{{name}}" in entry_text
        or f"\\"{{name}}\\"" in entry_text
        or f"'{{name}}'" in entry_text
    )


def _check_ast_contains_function(expected):
    if not entry_text:
        return False
    try:
        tree = ast.parse(entry_text)
    except SyntaxError:
        return False
    fn_names = {{
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }}
    # `expected` may be a signature; take the function name (before "(").
    name = expected.split("(")[0].strip().split(".")[-1]
    return bool(name) and name in fn_names


failures = []
for check in list(manifest.get("witness_checks") or []):
    kind = str(check.get("check_kind", "") or "")
    expected = str(check.get("expected", "") or "")
    description = str(check.get("description", "") or kind)
    if kind == "file_exists":
        if not (root / expected).exists():
            failures.append((kind, expected, description))
    elif kind == "imports_symbol":
        if not _check_imports_symbol(expected):
            failures.append((kind, expected, description))
    elif kind == "writes_file_at":
        if not _check_writes_file_at(expected):
            failures.append((kind, expected, description))
    elif kind == "has_argparse_arg":
        if not _check_has_argparse_arg(expected):
            failures.append((kind, expected, description))
    elif kind == "ast_contains_function":
        if not _check_ast_contains_function(expected):
            failures.append((kind, expected, description))
    elif kind in ("smoke_run_produces_file", "llm_judge_behavior"):
        # smoke_run requires actually executing the entrypoint; out of scope
        # for the static witness. llm_judge_behavior is advisory by spec and
        # never load-bearing on its own. Both are intentionally skipped here.
        continue

if failures:
    raise AssertionError(
        "witness failed: "
        + "; ".join(f"{{kind}}:{{expected}}" for kind, expected, _ in failures)
    )

# Per-artifact content sanity for richer file types. Path-level existence is
# already covered by `file_exists` checks above, but markdown / notebook files
# also need a minimum-content sanity check so a zero-byte file doesn't pass.
for rel in list(manifest.get("required_artifacts", []) or []):
    rel = str(rel or "").strip()
    if not rel:
        continue
    path = root / rel
    if not path.exists():
        continue
    if rel.lower().endswith(".ipynb"):
        notebook_text = path.read_text(encoding="utf-8").lower()
        assert "\\"cells\\"" in notebook_text or "\\"nbformat\\"" in notebook_text, rel
    if rel.lower().endswith(".md"):
        markdown_text = path.read_text(encoding="utf-8").lower()
        assert len(markdown_text.strip()) > 20, rel
print("ok")
""".strip() + "\n"


def _verify_web_code() -> str:
    return f"""
import json
import re
from pathlib import Path

manifest = json.loads(Path("{CONTRACT_MANIFEST_REL}").read_text(encoding="utf-8"))
html_path = Path(manifest["html_path"])
body = html_path.read_text(encoding="utf-8")
lowered = body.lower()
assert "<script" in lowered
assert "display" in lowered
for label in manifest.get("required_button_labels", []):
    assert label in body, label
for token in manifest.get("required_logic_tokens", []):
    assert token.lower() in lowered, token
assert re.search(r'''id\\s*=\\s*["']display["']''', body, flags=re.IGNORECASE) or re.search(r'''class\\s*=\\s*["'][^"']*\\bdisplay\\b[^"']*["']''', body, flags=re.IGNORECASE)
print("ok")
""".strip() + "\n"


def _documents_scaffold_config(intake_spec: Dict[str, Any]) -> Dict[str, Any] | None:
    """Documents lane (Move 4C): a deliverable SET of documents/data files
    (interface_shape == documents, >=1 non-.py deliverable)."""
    spec = dict(intake_spec or {})
    obligations = dict(spec.get("execution_obligations") or spec.get("build_contract") or {})
    interface_shape = str(
        obligations.get("interface_shape") or spec.get("interface_shape") or ""
    ).strip().lower()
    if interface_shape != "documents":
        return None
    deliverables = _clean_list(
        list(obligations.get("deliverables") or obligations.get("required_artifacts") or []))
    if not [path for path in deliverables if not path.lower().endswith(".py")]:
        return None
    structure = dict(obligations.get("structure") or {})
    return {
        "type": "document_set_obligations",
        "artifact_paths": deliverables,
        "jsonl_min_rows": int(structure.get("jsonl_min_rows", 0) or 0),
    }


def _verify_documents_code() -> str:
    """Stdlib-only per-deliverable document verifier. `--only <path>` checks a
    single deliverable (the scheduler attaches one check per file to the wave
    that owns it); no argv checks everything in the manifest."""
    return f'''"""Parent-owned document-set verifier (deterministic, stdlib-only)."""
import argparse
import json
import sys

MANIFEST = "{CONTRACT_MANIFEST_REL}"


def _fail(msg):
    print("FAIL: " + msg)
    sys.exit(1)


def _check(path, min_rows):
    try:
        with open(path, encoding="utf-8") as fh:
            body = fh.read()
    except OSError:
        _fail("missing or unreadable: " + path)
    lowered = path.lower()
    if lowered.endswith(".md"):
        if len(body.strip()) <= 20:
            _fail(path + " has no real content")
    elif lowered.endswith(".jsonl"):
        rows = 0
        for index, line in enumerate(body.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                json.loads(line)
            except Exception as exc:
                _fail(path + " line " + str(index) + " is not valid JSON: " + str(exc))
            rows += 1
        if rows == 0:
            _fail(path + " has no JSON rows")
        if min_rows and rows < min_rows:
            _fail(path + " has " + str(rows) + " rows; contract requires >= " + str(min_rows))
    elif lowered.endswith(".csv"):
        first = next((l for l in body.splitlines() if l.strip()), "")
        if not first:
            _fail(path + " has no header row")
    else:
        if not body.strip():
            _fail(path + " is empty")
    print("PASS: " + path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    with open(MANIFEST, encoding="utf-8") as fh:
        manifest = json.load(fh)
    min_rows = int(manifest.get("jsonl_min_rows", 0) or 0)
    targets = [args.only] if args.only else list(manifest.get("artifact_paths") or [])
    if not targets:
        _fail("no targets declared")
    for target in targets:
        _check(target, min_rows)


if __name__ == "__main__":
    main()
'''


def write_contract_scaffold(workdir: str, config: Dict[str, Any]) -> Dict[str, Any]:
    manifest = dict(config.get("manifest") or {})
    manifest_path = _write_contract_manifest(workdir, manifest)
    root = Path(workdir) / SCAFFOLD_DIR
    verify_name = str(config.get("verify_rel", "") or "")
    verify_body = str(config.get("verify_body", "") or "")
    (Path(workdir) / verify_name).write_text(verify_body, encoding="utf-8")
    return {
        "manifest_path": manifest_path,
        "verify_path": verify_name,
    }


def _filter_required_paths(paths: Iterable[str], *, allow_readme: bool = False) -> List[str]:
    kept: List[str] = []
    for raw in paths:
        path = str(raw or "").strip()
        if not path:
            continue
        if _is_test_path(path):
            continue
        if _is_readme_path(path) and not allow_readme:
            continue
        kept.append(path)
    return _clean_list(kept)


def _filter_acceptance(plan: Dict[str, Any]) -> List[Dict[str, Any]]:
    kept: List[Dict[str, Any]] = []
    for check in list(plan.get("acceptance") or []):
        check_copy = dict(check)
        check_type = str(check_copy.get("type", "") or "")
        if check_type in {"required_files_exist", "forbidden_paths_absent"}:
            paths = _filter_required_paths(
                list(check_copy.get("paths", []) or []),
                allow_readme=bool(check_copy.get("allow_readme_paths")),
            )
            if not paths:
                continue
            check_copy["paths"] = paths
        kept.append(check_copy)
    return kept


def _keep_artifact_children(plan: Dict[str, Any], builder_script: str) -> Dict[str, Any]:
    candidates: List[Dict[str, Any]] = []
    for child in list(plan.get("children") or []):
        role = str(child.get("role", "") or "").lower()
        owned_paths = [str(path) for path in list(child.get("owned_paths", []) or []) if str(path).strip()]
        if role in {"test_writer", "readme_writer"}:
            continue
        if owned_paths and all(_is_test_path(path) or _is_readme_path(path) for path in owned_paths):
            continue
        candidates.append(dict(child))
    selected: List[Dict[str, Any]] = []
    builder_matches = [
        dict(child)
        for child in candidates
        if builder_script in [str(path) for path in list(child.get("owned_paths", []) or [])]
        or builder_script in [str(path) for path in list(child.get("required_outputs", []) or [])]
        or builder_script in str(child.get("expected_output", "") or "")
        or builder_script in str(child.get("task", "") or "")
    ]
    if builder_matches:
        chosen = dict(builder_matches[0])
        chosen["depends_on"] = []
        chosen["owned_paths"] = [builder_script]
        chosen["required_outputs"] = [builder_script]
        selected = [chosen]
    elif candidates:
        chosen = dict(candidates[0])
        chosen["depends_on"] = []
        chosen["owned_paths"] = [builder_script]
        chosen["required_outputs"] = [builder_script]
        chosen["forbidden_stale_paths"] = _clean_list(list(chosen.get("forbidden_stale_paths", []) or []))
        selected = [chosen]
    updated = dict(plan)
    updated["children"] = selected
    return updated


def _artifact_builder_task(config: Dict[str, Any]) -> str:
    row_block = "\n".join(f"- {label}" for label in list(config.get("row_labels", []) or []))
    month_block = ", ".join(list(config.get("months", []) or []))
    return (
        f"Write the single builder script `{config['builder_script']}`.\n\n"
        "This is an artifact-construction task only.\n"
        "The parent has already extracted the worksheet structure and frozen it in "
        f"`{MANIFEST_REL}` and `{VERIFY_REL}`.\n"
        "Do not perform OCR, image parsing, PDF parsing, or document inspection inside the generated script.\n"
        "Do not import OCR/image libraries such as `pytesseract`, `PIL`, `fitz`, or `pymupdf`.\n"
        f"{_artifact_execution_protocol(MANIFEST_REL)}"
        f"Required workbook: `{config['workbook_name']}`\n"
        f"Worksheet name: `{config['worksheet_name']}`\n"
        f"Month headers: {month_block}\n"
        "Row labels in exact order:\n"
        f"{row_block}\n\n"
        "Use `openpyxl` only for spreadsheet creation. Do not create tests, README files, helpers, or unrelated files."
    )


def _essay_builder_task(config: Dict[str, Any]) -> str:
    headings = "\n".join(f"- {item}" for item in list(config.get("required_headings", []) or [])) or "- use clear Markdown section headings"
    return (
        f"Write the single builder script `{config['builder_script']}`.\n\n"
        "This is an artifact-construction task only.\n"
        f"The parent has frozen the deliverable contract in `{CONTRACT_MANIFEST_REL}` and `{VERIFY_ESSAY_REL}`.\n"
        f"{_artifact_execution_protocol(CONTRACT_MANIFEST_REL)}"
        f"Running the script must create `{config['artifact_path']}`.\n"
        f"Minimum word count: {config['min_word_count']}\n"
        "Required headings:\n"
        f"{headings}\n"
        "Use Markdown headings, include inline citation markers, and include a bibliography section.\n"
        "The generated script must use the manifest as the authority for `artifact_path`, `required_headings`, and `min_word_count`.\n"
        "The generated script must compute the final essay word count from the actual Markdown body and ensure it meets or exceeds `min_word_count` before finishing.\n"
        "If the first draft is too short, expand the body with more substantive content before writing the final artifact.\n"
        "Do not create tests, README files, helpers, or unrelated files."
    )


def _render_anchored_pointers(config: Dict[str, Any]) -> str:
    """Render line-precision repair pointers for the builder's task prompt.

    Pointers come from the auditor's code-review pass after a prior iteration
    failed semantic eval. The parent never reads the file contents — only the
    (file, line, reason) tuple is passed to the builder, which opens the file
    itself, reads the cited region (and a few lines around it — the cited line
    may be slightly off; treat nearby lines as inside the issue's scope), and
    applies MINIMAL TARGETED edits.

    The framing is explicitly in-place edit, not rewrite: the prior workdir's
    source files have been carried forward, and the builder is told to
    preserve every existing function/class/import not directly cited. This
    keeps the diff between iterations small enough that regressions
    introduced by complete-rewrite mode (e.g. a working field dropped while
    fixing an unrelated bug) become rare.

    Returns empty string when no pointers are present (first iteration, or
    nothing actionable was found from the prior iteration).
    """
    pointers = list(config.get("anchored_pointers") or [])
    if not pointers:
        return ""
    lines = []
    for ptr in pointers:
        if not isinstance(ptr, dict):
            continue
        file_path = str(ptr.get("file", "") or "").strip()
        try:
            line_num = int(ptr.get("line", 0))
        except (TypeError, ValueError):
            continue
        reason = str(ptr.get("reason", "") or "").strip()
        if not file_path or not reason or line_num <= 0:
            continue
        span_end = ptr.get("span_end")
        span_part = f"-{int(span_end)}" if isinstance(span_end, int) and span_end >= line_num else ""
        lines.append(f"- {file_path}:{line_num}{span_part} — {reason}")
    if not lines:
        return ""
    return (
        "\n=== ITERATION BUILD — IN-PLACE EDIT MODE ===\n"
        "A prior build attempt is already present in this workdir. DO NOT "
        "start from scratch. The auditor identified these specific lines as "
        "the failure root cause. For each pointer:\n"
        "  1. Open the cited file from the workdir.\n"
        "  2. Read the cited line(s) AND a few lines around them — the cited "
        "line may be slightly off; treat the surrounding region as the issue scope.\n"
        "  3. Apply the MINIMAL EDIT that addresses the cited problem.\n"
        "  4. PRESERVE every existing function, class, import, and field that "
        "isn't directly named by a pointer. Do not refactor unrelated code, do not "
        "rename working identifiers, do not 'clean up' code style.\n\n"
        "Pointers (file:line — what's wrong):\n" + "\n".join(lines) + "\n"
    )


def _render_input_contract(config: Dict[str, Any]) -> str:
    """Render the declared input contract for the builder prompt (Tier 2b).

    Mirrors the input_spec the proposer reads (format / columns / types from
    contract["structure"]) so the CLI and the eval fixture target the SAME input
    and can't drift. Returns "" when the contract declares no input — the block
    stays inert for input-less builds and is never fabricated from nothing.
    """
    input_format = str(config.get("input_format", "") or "").strip()
    required_columns = [str(c).strip() for c in (config.get("required_columns") or []) if str(c).strip()]
    input_types = [str(t).strip() for t in (config.get("input_types") or []) if str(t).strip()]
    lines: List[str] = []
    if input_format:
        lines.append(f"- format: {input_format}")
    if required_columns:
        lines.append(f"- required columns: {', '.join(required_columns)}")
    if input_types:
        lines.append(f"- input types: {', '.join(input_types)}")
    if not lines:
        return ""
    return (
        "Input contract (read the input using EXACTLY this — do not assume a "
        "different file format or different columns):\n"
        + "\n".join(lines)
        + "\n"
    )


def _render_library_policy(config: Dict[str, Any]) -> str:
    """State the library constraint explicitly to the builder.

    The "Allowed implementation libraries" list alone did not stop the builder
    reaching for pandas/numpy in the first integration run. When the goal is
    standard-library-only (or names forbidden libs), say so as a hard constraint.
    Returns "" when there is no policy to state.
    """
    if config.get("stdlib_only"):
        return (
            "Library policy: use ONLY the Python standard library. Do NOT import "
            "any third-party package (e.g. pandas, numpy, polars) — a third-party "
            "import is a hard failure.\n"
        )
    forbidden = [str(x).strip() for x in (config.get("forbidden_libs") or []) if str(x).strip()]
    if forbidden:
        return f"Forbidden libraries (do NOT import): {', '.join(forbidden)}\n"
    return ""


def _tool_builder_task(config: Dict[str, Any]) -> str:
    features = "\n".join(f"- {item}" for item in list(config.get("required_features", []) or [])) or "- implement the requested behaviors"
    outputs = "\n".join(f"- {item}" for item in list(config.get("required_artifacts", []) or [])) or f"- {config['entrypoint']}"
    requested = "\n".join(f"- {item}" for item in list(config.get("output_artifacts", []) or [])) or "- requested software deliverables"
    allowed = "\n".join(f"- {item}" for item in list(config.get("allowed_libs", []) or [])) or "- standard library"
    sources = "\n".join(f"- {item}" for item in list(config.get("source_artifacts", []) or [])) or "- none provided"
    delivery_shape = str(config.get("delivery_shape", "") or "").strip().lower() or "script"
    generation_scope = str(config.get("generation_scope", "") or "").strip().lower()
    anchored_block = _render_anchored_pointers(config)
    input_contract_block = _render_input_contract(config)
    library_policy_block = _render_library_policy(config)
    return (
        f"Write the software deliverables rooted at `{config['entrypoint']}`.\n\n"
        "The parent has frozen the execution obligations in "
        f"`{CONTRACT_MANIFEST_REL}` and `{VERIFY_TOOL_REL}`.\n"
        "Required behaviors:\n"
        f"{features}\n"
        f"Software surface: {delivery_shape}\n"
        + (f"Execution scope: {generation_scope}\n" if generation_scope else "")
        + "Requested deliverable artifacts:\n"
        f"{requested}\n"
        "Required output files:\n"
        f"{outputs}\n"
        "Authoritative source inputs:\n"
        f"{sources}\n"
        + input_contract_block
        + "Allowed implementation libraries:\n"
        f"{allowed}\n"
        + library_policy_block
        + anchored_block
        + "Use the manifest as the authority for what must be produced. Do not create tests, README files unless required, helpers, or unrelated files."
    )


def _web_builder_task(config: Dict[str, Any]) -> str:
    features = "\n".join(f"- {item}" for item in list(config.get("required_features", []) or [])) or "- display\n- add\n- subtract\n- multiply\n- divide\n- clear"
    return (
        f"Write the complete single-file web app in `{config['html_path']}` only.\n\n"
        "The parent has frozen the UI contract in "
        f"`{CONTRACT_MANIFEST_REL}` and `{VERIFY_WEB_REL}`.\n"
        "Required features:\n"
        f"{features}\n"
        "The HTML file must contain inline HTML, CSS, and JavaScript, a visible display element, "
        "buttons for the required operations, and clear/reset behavior.\n"
        "Do not create tests, README files, helpers, or unrelated files."
    )


def apply_parent_owned_scaffold(
    preview: Dict[str, Any],
    *,
    workdir: str,
    intake_spec: Dict[str, Any] | None = None,
    max_parallel: int = 2,
) -> Dict[str, Any]:
    spec = dict(intake_spec or {})
    goal = str(preview.get("goal", "") or "")

    # Documents lane (Move 4C) — checked FIRST, and handled standalone: this
    # branch must NOT funnel into the shared single-builder tail below, which
    # squashes plan children to one (it would undo Move 4D's multi-child
    # decomposition for multi-document goals).
    docs_config = _documents_scaffold_config(spec)
    if docs_config:
        deliverables = list(docs_config["artifact_paths"])
        write_contract_scaffold(
            workdir,
            {
                "manifest": {
                    "type": docs_config["type"],
                    "artifact_paths": deliverables,
                    "jsonl_min_rows": int(docs_config.get("jsonl_min_rows", 0) or 0),
                    "belief_store": dict(_execution_obligations(spec).get("belief_store") or {}),
                },
                "verify_rel": VERIFY_DOCS_REL,
                "verify_body": _verify_documents_code(),
            },
        )
        updated = dict(preview)
        plan = dict(updated.get("plan") or {})
        children = [dict(child) for child in list(plan.get("children") or [])]
        for child in children:
            child["forbidden_stale_paths"] = _clean_list(
                list(child.get("forbidden_stale_paths", []) or []) + ["test_template.py"])
        plan["children"] = children
        # One deterministic check PER deliverable, each carrying its own
        # required_artifacts ref so the scheduler attaches it to the wave that
        # owns that file (load-bearing for multi-child plans).
        plan["validation"] = [
            {
                "id": f"verify_document::{path}",
                "argv": ["python", VERIFY_DOCS_REL, "--only", path],
                "cwd": ".",
                "timeout_sec": 30,
                "required_artifacts": [path],
            }
            for path in deliverables
        ]
        acceptance = _filter_acceptance(plan)
        acceptance.append({
            "id": "required_artifact_files",
            "type": "required_files_exist",
            "paths": _clean_list(deliverables + [CONTRACT_MANIFEST_REL, VERIFY_DOCS_REL]),
            "allow_readme_paths": [p for p in deliverables if _is_readme_path(p)],
        })
        plan["acceptance"] = acceptance
        updated["plan"] = plan
        updated["parent_owned_scaffold"] = {
            "enabled": True,
            "type": docs_config["type"],
            "paths": [CONTRACT_MANIFEST_REL, VERIFY_DOCS_REL],
            "artifact_paths": deliverables,
            "artifact_path": deliverables[0] if deliverables else "",
        }
        refreshed = build_task_plan_preview(goal, plan, max_parallel=max_parallel)
        updated["total_children"] = refreshed["total_children"]
        updated["validation_count"] = refreshed["validation_count"]
        updated["acceptance_count"] = refreshed["acceptance_count"]
        updated["wave_count"] = refreshed["wave_count"]
        updated["checkpoints"] = refreshed["checkpoints"]
        updated["waves"] = refreshed["waves"]
        updated["notes_for_user"] = (
            refreshed["notes_for_user"]
            + " This run uses a parent-owned document-set scaffold under .mercy_acceptance/; "
            "every deliverable gets its own deterministic verification check."
        )
        return updated

    config = _workbook_scaffold_config(goal, spec)
    scaffold_files: Dict[str, Any] = {}
    builder_path = ""
    validation_checks: List[Dict[str, Any]] = []
    extra_acceptance: List[Dict[str, Any]] = []
    child_role = "artifact_builder"
    child_task = ""
    child_expected_output = ""
    scaffold_meta: Dict[str, Any] = {}

    if config:
        scaffold_files = write_workbook_scaffold(workdir, config)
        builder_path = str(config["builder_script"])
        child_task = _artifact_builder_task(config)
        child_expected_output = f"{config['builder_script']} creates {config['workbook_name']} from the parent-owned manifest"
        validation_checks = [
            {
                "id": "script_execution",
                "argv": ["python", str(config["builder_script"])],
                "cwd": ".",
                "timeout_sec": 30,
                "required_artifacts": [str(config["workbook_name"])],
            },
            {
                "id": "verify_workbook_shape",
                "argv": ["python", VERIFY_REL],
                "cwd": ".",
                "timeout_sec": 30,
                "required_artifacts": [str(config["workbook_name"])],
            },
        ]
        extra_acceptance = [
            {
                "id": "required_artifact_files",
                "type": "required_files_exist",
                "paths": [builder_path, str(config["workbook_name"]), MANIFEST_REL, VERIFY_REL],
            },
            {
                "id": "builder_uses_parent_scaffold",
                "type": "file_contains",
                "path": builder_path,
                "substrings": ["openpyxl", MANIFEST_REL, "workbook_name", "worksheet_name", "months", "rows"],
            },
            {
                "id": "builder_not_runtime_ocr",
                "type": "file_not_contains",
                "path": builder_path,
                "substrings": ["pytesseract", "from PIL", "import PIL", "Image.open", "fitz", "pymupdf", "ocr_document"],
            },
        ]
        scaffold_meta = {
            "enabled": True,
            "type": config["type"],
            "paths": [MANIFEST_REL, VERIFY_REL],
            "builder_script": builder_path,
            "artifact_path": str(config["workbook_name"]),
        }
    else:
        config = _essay_scaffold_config(spec)
        if config:
            scaffold_files = write_contract_scaffold(
                workdir,
                {
                    "manifest": {
                        "type": config["type"],
                        "artifact_path": str(config["artifact_path"]),
                        "required_headings": list(config.get("required_headings", [])),
                        "min_word_count": int(config["min_word_count"]),
                        "requires_bibliography": bool(config["requires_bibliography"]),
                        # Phase B2: attach the serialized belief store so the
                        # belief-driven witness (B3) can reconstruct it and
                        # emit predicate-driven checks at validation time.
                        "belief_store": dict(_execution_obligations(spec).get("belief_store") or {}),
                    },
                    "verify_rel": VERIFY_ESSAY_REL,
                    "verify_body": _verify_essay_code(),
                },
            )
            builder_path = str(config["builder_script"])
            child_task = _essay_builder_task(config)
            child_expected_output = f"{builder_path} creates {config['artifact_path']} with the parent-owned essay contract"
            validation_checks = [
                {
                    "id": "run_artifact_builder",
                    "argv": ["python", builder_path],
                    "cwd": ".",
                    "timeout_sec": 30,
                    "required_artifacts": [str(config["artifact_path"])],
                },
                {
                    "id": "verify_markdown_essay",
                    "argv": ["python", VERIFY_ESSAY_REL],
                    "cwd": ".",
                    "timeout_sec": 30,
                    "required_artifacts": [str(config["artifact_path"])],
                },
            ]
            extra_acceptance = [
                {
                    "id": "required_artifact_files",
                    "type": "required_files_exist",
                    "paths": [builder_path, str(config["artifact_path"]), CONTRACT_MANIFEST_REL, VERIFY_ESSAY_REL],
                },
                {
                    "id": "builder_uses_parent_contract",
                    "type": "file_contains",
                    "path": builder_path,
                    # Keep this static check focused on runtime contract loading and
                    # min-word-count obedience. Heading compliance and the actual
                    # output filename/path are already verified by the parent-owned
                    # essay verifier plus required-files acceptance, so requiring
                    # exact source literals like `required_headings` or a hard-coded
                    # artifact filename is too brittle and can create false negatives
                    # after a correct build that reads those values from the manifest.
                    "substrings": [CONTRACT_MANIFEST_REL, "min_word_count"],
                },
            ]
            scaffold_meta = {
                "enabled": True,
                "type": config["type"],
                "paths": [CONTRACT_MANIFEST_REL, VERIFY_ESSAY_REL],
                "builder_script": builder_path,
                "artifact_path": str(config["artifact_path"]),
            }
        else:
            config = _tool_scaffold_config(spec)
            if config:
                scaffold_files = write_contract_scaffold(
                    workdir,
                    {
                        "manifest": {
                            "type": config["type"],
                            "entrypoint": str(config["entrypoint"]),
                            "required_features": list(config.get("required_features", [])),
                            "required_artifacts": list(config.get("required_artifacts", [])),
                            "source_artifacts": list(config.get("source_artifacts", [])),
                            "allowed_libs": list(config.get("allowed_libs", [])),
                            "delivery_shape": str(config.get("delivery_shape", "") or ""),
                            "output_artifacts": list(config.get("output_artifacts", [])),
                            "generation_scope": str(config.get("generation_scope", "") or ""),
                            # Phase B2: serialized belief store (for diagnostics / future
                            # tooling). The actual validation checks are pre-computed below
                            # so the witness script stays stdlib-only at runtime.
                            "belief_store": dict(_execution_obligations(spec).get("belief_store") or {}),
                            # Phase B3 (Finding #2): predicate-driven checks. Pre-computed at
                            # scaffold time by walking the BeliefStore through
                            # witness_checks_from_beliefs(); the witness script just dispatches
                            # by check_kind. Replaces the per-category feature_checks dict.
                            "witness_checks": _witness_checks_for_tool(spec),
                        },
                        "verify_rel": VERIFY_TOOL_REL,
                        "verify_body": _verify_tool_code(),
                    },
                )
                builder_path = str(config["entrypoint"])
                tool_outputs = _clean_list(list(config.get("required_artifacts", []) or [builder_path]))
                child_role = "tool_builder"
                child_task = _tool_builder_task(config)
                child_expected_output = f"{builder_path} implements the parent-owned execution obligations"
                validation_checks = [
                    {
                        "id": "verify_software_obligations",
                        "argv": ["python", VERIFY_TOOL_REL],
                        "cwd": ".",
                        "timeout_sec": 30,
                        "required_artifacts": tool_outputs,
                    }
                ]
                extra_acceptance = [
                    {
                        "id": "required_artifact_files",
                        "type": "required_files_exist",
                        "paths": tool_outputs + [CONTRACT_MANIFEST_REL, VERIFY_TOOL_REL],
                        "allow_readme_paths": "README.md" in tool_outputs,
                    }
                ]
                scaffold_meta = {
                    "enabled": True,
                    "type": config["type"],
                    "paths": [CONTRACT_MANIFEST_REL, VERIFY_TOOL_REL],
                    "builder_script": builder_path,
                    "artifact_path": builder_path,
                    "artifact_paths": tool_outputs,
                }
            else:
                config = _web_app_scaffold_config(spec)
                if config:
                    # Keep static logic verification aligned with the visible UI contract.
                    # Operation presence is checked through required button labels; literal
                    # words like "add" or "multiply" should not be mandatory when the UI
                    # correctly uses symbolic controls such as +, -, *, and /.
                    logic_tokens = ["display", "clear"]
                    button_labels = []
                    for token in list(config.get("required_features", [])):
                        if token == "add":
                            button_labels.append("+")
                        elif token == "subtract":
                            button_labels.append("-")
                        elif token == "multiply":
                            button_labels.append("*")
                        elif token == "divide":
                            button_labels.append("/")
                        elif token == "clear":
                            button_labels.append("Clear")
                    scaffold_files = write_contract_scaffold(
                        workdir,
                        {
                            "manifest": {
                                "type": config["type"],
                                "html_path": str(config["html_path"]),
                                "required_button_labels": button_labels,
                                "required_logic_tokens": logic_tokens,
                                # Phase B2: attach the serialized belief store for
                                # the belief-driven witness (B3) to consume.
                                "belief_store": dict(_execution_obligations(spec).get("belief_store") or {}),
                            },
                            "verify_rel": VERIFY_WEB_REL,
                            "verify_body": _verify_web_code(),
                        },
                    )
                    builder_path = str(config["html_path"])
                    child_role = "web_builder"
                    child_task = _web_builder_task(config)
                    child_expected_output = f"{builder_path} implements the parent-owned web app contract"
                    validation_checks = [
                        {
                            "id": "verify_web_app_contract",
                            "argv": ["python", VERIFY_WEB_REL],
                            "cwd": ".",
                            "timeout_sec": 30,
                            "required_artifacts": [builder_path],
                        }
                    ]
                    extra_acceptance = [
                        {
                            "id": "required_artifact_files",
                            "type": "required_files_exist",
                            "paths": [builder_path, CONTRACT_MANIFEST_REL, VERIFY_WEB_REL],
                        }
                    ]
                    scaffold_meta = {
                        "enabled": True,
                        "type": config["type"],
                        "paths": [CONTRACT_MANIFEST_REL, VERIFY_WEB_REL],
                        "builder_script": builder_path,
                        "artifact_path": builder_path,
                    }

    if not scaffold_meta:
        return preview

    updated = dict(preview)
    plan = _keep_artifact_children(dict(updated.get("plan") or {}), builder_path)
    if list(plan.get("children") or []):
        builder = dict(plan["children"][0])
    else:
        builder = {"id": "implementation", "depends_on": []}
    owned_paths = _clean_list(list(scaffold_meta.get("artifact_paths", []) or [builder_path]))
    builder["id"] = child_role
    builder["role"] = child_role
    builder["task"] = child_task
    builder["expected_output"] = child_expected_output
    builder["owned_paths"] = owned_paths
    builder["required_outputs"] = owned_paths
    forbidden_stale = ["test_template.py", "financial_statement.xlsx", "parsed_financial_data.json", "spreadsheet_structure.json"]
    if "README.md" not in {path.strip() for path in owned_paths}:
        forbidden_stale.append("README.md")
    builder["forbidden_stale_paths"] = _clean_list(
        list(builder.get("forbidden_stale_paths", []) or []) + forbidden_stale
    )
    plan["children"] = [builder]
    acceptance = _filter_acceptance(plan)
    acceptance.extend(extra_acceptance)
    plan["acceptance"] = acceptance
    plan["validation"] = validation_checks
    updated["plan"] = plan
    updated["parent_owned_scaffold"] = scaffold_meta
    refreshed = build_task_plan_preview(str(updated.get("goal", "") or ""), plan, max_parallel=max_parallel)
    updated["total_children"] = refreshed["total_children"]
    updated["validation_count"] = refreshed["validation_count"]
    updated["acceptance_count"] = refreshed["acceptance_count"]
    updated["wave_count"] = refreshed["wave_count"]
    updated["checkpoints"] = refreshed["checkpoints"]
    updated["waves"] = refreshed["waves"]
    updated["notes_for_user"] = (
        refreshed["notes_for_user"]
        + " This run uses a parent-owned artifact scaffold under .mercy_acceptance/; child-authored tests/docs are suppressed."
    )
    return updated
