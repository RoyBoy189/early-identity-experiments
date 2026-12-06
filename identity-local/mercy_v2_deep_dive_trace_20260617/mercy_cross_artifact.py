"""Cross-artifact consistency verifier (Track 2a, 2026-06-12).

Deterministic, verdict-layer check that a build's produced DATA artifacts
(jsonl/csv) conform to the enum vocabularies declared in the build's own
produced SCHEMA documents (markdown code blocks). Born from Roy's depth audit
of the physics handout run: the produced schema's integrator enum excluded
`explicit_euler` while the produced pilot matrix used it — a contradiction a
human caught cold and nothing deterministic checked.

Guardrails (SILENCE_PACKET_GUARDRAILS discipline):
- derived-only: enums come exclusively from the produced documents; nothing
  is invented. No recognizable enums -> NO checks emitted (a no-op, never a
  guess).
- low-authority: results are advisory check rows in the existing acceptance
  shape; this module writes nothing and licenses nothing by itself.
- undefined stays real: prose-shaped values (whitespace/punctuation) are
  SKIPPED, not failed — a value that does not look like an enum literal is
  outside this check's competence.
- auditable: every failure carries the file, field, offending value, the
  declared enum, and the schema doc it came from.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
from typing import Any, Dict, List

# `"field": "a|b|c"` inside a fenced code block — the house schema style.
_ENUM_LINE_RE = re.compile(r'"(?P<field>[A-Za-z_][A-Za-z0-9_]*)"\s*:\s*"(?P<body>[^"]+)"')
_FENCE_RE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)
_ENUM_TOKEN_RE = re.compile(r"^[a-z0-9_]+$")
# Definition-list schema style (found in the first live documents build):
#   ### `field`
#   - **Allowed Values**: `a`, `b`, `c`
_HEADING_FIELD_RE = re.compile(r"^#{2,5}\s*`?(?P<field>[A-Za-z_][A-Za-z0-9_]*)`?\s*$")
_ALLOWED_VALUES_RE = re.compile(
    r"^\s*[-*]?\s*\*{0,2}allowed values\*{0,2}\s*:?\s*(?P<body>.+)$", re.IGNORECASE)
_BACKTICK_TOKEN_RE = re.compile(r"`([^`]+)`")
# Inline bullet definition (third live format):
#   - `field`: ... Allowed values: `a`, `b`, `c`.
_INLINE_ALLOWED_RE = re.compile(
    r"^\s*[-*]\s*`(?P<field>[A-Za-z_][A-Za-z0-9_]*)`.*?(?:allowed values|one of)\s*:?\s*(?P<body>.+)$",
    re.IGNORECASE)


def _result(check_id: str, status: str, *, error: str = "", **extra: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {"id": check_id, "status": status, "error": error}
    out.update(extra)
    return out


def extract_enum_fields(markdown_text: str) -> Dict[str, List[str]]:
    """Field -> declared enum values. Two recognized declaration styles, both
    conservative (an enum needs >=2 parts and every part must be a bare
    lowercase token — anything else is not treated as an enum):

    1. `"field": "a|b|c"` lines inside fenced code blocks (the house style);
    2. a `### field` heading followed by an `Allowed Values: \\`a\\`, \\`b\\``
       definition line (the style the first live documents build produced).
    """
    text = str(markdown_text or "")
    enums: Dict[str, List[str]] = {}

    def _add(field: str, parts: List[str]) -> None:
        if len(parts) < 2 or not all(_ENUM_TOKEN_RE.match(p) for p in parts):
            return
        existing = enums.get(field)
        if existing is None:
            enums[field] = parts
        else:
            # Same field declared twice: keep the union so a value legal
            # under either declaration never false-fails.
            enums[field] = existing + [p for p in parts if p not in existing]

    for block in _FENCE_RE.findall(text):
        for match in _ENUM_LINE_RE.finditer(block):
            body = match.group("body")
            if "|" in body:
                _add(match.group("field"), [p.strip() for p in body.split("|")])

    current_field = ""
    for line in text.splitlines():
        heading = _HEADING_FIELD_RE.match(line.strip())
        if heading:
            current_field = heading.group("field")
            continue
        inline = _INLINE_ALLOWED_RE.match(line)
        if inline:
            _add(inline.group("field"), _BACKTICK_TOKEN_RE.findall(inline.group("body")))
            continue
        allowed = _ALLOWED_VALUES_RE.match(line)
        if allowed and current_field:
            _add(current_field, _BACKTICK_TOKEN_RE.findall(allowed.group("body")))
    return enums


def _is_checkable_value(value: Any) -> bool:
    """Only bare-token string values are inside this check's competence.
    Numbers, booleans, null, and prose-shaped strings are skipped (undefined
    stays real — they do not look like enum literals)."""
    if not isinstance(value, str):
        return False
    text = value.strip()
    return bool(text) and bool(re.match(r"^[A-Za-z0-9_.-]+$", text))


def _read_text(workdir: str, rel: str) -> str | None:
    full = os.path.abspath(os.path.join(workdir, rel))
    if os.path.commonpath([full, os.path.abspath(workdir)]) != os.path.abspath(workdir):
        return None
    try:
        with open(full, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return None


def _check_jsonl(rel: str, body: str, enums: Dict[str, List[str]], source_doc: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    violations: Dict[str, List[str]] = {}
    for index, line in enumerate(body.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue  # jsonl well-formedness is the documents verifier's job
        if not isinstance(row, dict):
            continue
        for field, allowed in enums.items():
            if field not in row or not _is_checkable_value(row[field]):
                continue
            value = str(row[field]).strip()
            if value not in allowed:
                violations.setdefault(field, []).append(f"line {index}: {value!r}")
    for field, allowed in enums.items():
        if field in violations:
            out.append(_result(
                f"cross_artifact::{rel}::{field}", "fail",
                error=(f"values not in the enum declared by {source_doc} "
                       f"({'|'.join(allowed)}): " + "; ".join(violations[field][:5])),
                declared_enum=allowed, source_doc=source_doc,
                violation_count=len(violations[field])))
    if not out and any(
        isinstance(row, dict) and field in row
        for field in enums
        for row in _iter_jsonl_rows(body)
    ):
        checked = [f for f in enums if any(
            isinstance(row, dict) and f in row for row in _iter_jsonl_rows(body))]
        out.append(_result(
            f"cross_artifact::{rel}", "pass",
            checked_fields=checked, source_doc=source_doc))
    return out


def _iter_jsonl_rows(body: str):
    for line in body.splitlines():
        if not line.strip():
            continue
        try:
            yield json.loads(line)
        except json.JSONDecodeError:
            continue


def _check_csv(rel: str, body: str, enums: Dict[str, List[str]], source_doc: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    try:
        reader = csv.DictReader(io.StringIO(body))
        rows = list(reader)
    except csv.Error:
        return out
    header = [h.strip() for h in (reader.fieldnames or [])]
    checked: List[str] = []
    for field, allowed in enums.items():
        if field not in header:
            continue
        bad: List[str] = []
        for index, row in enumerate(rows, start=2):
            raw = row.get(field)
            if raw is None or not _is_checkable_value(raw):
                continue
            value = str(raw).strip()
            if value not in allowed:
                bad.append(f"row {index}: {value!r}")
        if bad:
            out.append(_result(
                f"cross_artifact::{rel}::{field}", "fail",
                error=(f"values not in the enum declared by {source_doc} "
                       f"({'|'.join(allowed)}): " + "; ".join(bad[:5])),
                declared_enum=allowed, source_doc=source_doc,
                violation_count=len(bad)))
        else:
            checked.append(field)
    if checked and not any(c["status"] == "fail" for c in out):
        out.append(_result(
            f"cross_artifact::{rel}", "pass",
            checked_fields=checked, source_doc=source_doc))
    return out


def check_cross_artifact_consistency(workdir: str, deliverables: List[str]) -> List[Dict[str, Any]]:
    """Verify every produced jsonl/csv deliverable against the enum
    vocabularies of the produced .md deliverables. Emits NOTHING when no
    schema enums are recognizable (conservative no-op)."""
    docs = [d for d in deliverables if str(d).lower().endswith(".md")]
    data = [d for d in deliverables if str(d).lower().endswith((".jsonl", ".csv"))]
    if not docs or not data:
        return []
    enums: Dict[str, List[str]] = {}
    enum_sources: Dict[str, str] = {}
    for rel in docs:
        body = _read_text(workdir, str(rel))
        if body is None:
            continue
        for field, allowed in extract_enum_fields(body).items():
            if field in enums:
                enums[field] = enums[field] + [p for p in allowed if p not in enums[field]]
            else:
                enums[field] = allowed
                enum_sources[field] = str(rel)
    if not enums:
        return []
    out: List[Dict[str, Any]] = []
    for rel in data:
        body = _read_text(workdir, str(rel))
        if body is None:
            continue  # file existence is the documents verifier's job
        source_doc = ", ".join(sorted(set(enum_sources.values())))
        if str(rel).lower().endswith(".jsonl"):
            out.extend(_check_jsonl(str(rel), body, enums, source_doc))
        else:
            out.extend(_check_csv(str(rel), body, enums, source_doc))
    return out
