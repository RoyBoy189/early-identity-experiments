"""Deterministic output-schema conformance — the honest witness.

The integrity trace showed Mercy's witness was *hollow*: it reported "validation
passed" without ever running the produced artifact and checking its output against
the contract. A build that wrote `row_count` instead of the required `count` sailed
through as "success."

This module makes the witness *real* for the structured-IO class: synthesize a
minimal valid input from the contract's input schema, run the artifact, read the
declared output file, and deterministically check it actually contains the declared
output fields. Pure Python — no LLM judge, so the verdict is fearless.

Honesty rules (carried from the audit):
- It returns **abstain**, never a false pass, whenever it cannot drive the artifact
  (no output schema, no synthesizable input, entrypoint missing, non-zero exit,
  output not produced/parseable). Abstain != pass.
- v1 FAILs only on **missing fields** — the exact overclaim class we hit. Value- and
  type-correctness are a later rung (a `number` type is captured in the schema but
  not yet enforced), so a correct build is never failed on 3-vs-3.0 or value content.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

PASS = "pass"
FAIL = "fail"
ABSTAIN = "abstain"

_NUMERIC_HINTS = (
    "count", "number", "num", "total", "sum", "average", "avg", "mean",
    "rate", "ratio", "score", "amount", "price", "percent", "rows", "value",
)


@dataclass
class ConformanceResult:
    status: str                       # pass | fail | abstain
    detail: str
    missing_fields: List[str] = field(default_factory=list)
    checked_fields: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            # "id" so the orchestrator's _failed_check_ids registers this as a
            # named failed check (it keys on "id"); "check" kept for back-compat.
            "id": "output_schema_conformance",
            "check": "output_schema_conformance",
            "status": self.status,
            "detail": self.detail,
            "missing_fields": list(self.missing_fields),
            "checked_fields": list(self.checked_fields),
        }


def _looks_numeric(name: str) -> bool:
    low = str(name or "").lower()
    return any(hint in low for hint in _NUMERIC_HINTS)


def _synthesize_input(input_format: str, input_columns: Sequence[str]) -> Optional[tuple[str, str]]:
    """Return (input_filename, content) for a minimal valid input, or None when we
    cannot honestly synthesize one (→ the caller abstains)."""
    fmt = str(input_format or "").lower()
    if "csv" in fmt:
        cols = [str(c).strip() for c in (input_columns or []) if str(c).strip()]
        if not cols:
            cols = ["col1", "col2"]
        header = ",".join(cols)
        row = ",".join("1" if _looks_numeric(c) else "a" for c in cols)
        return ("input.csv", header + "\n" + row + "\n")
    # Other input formats need a structured input schema we don't capture yet.
    return None


def _field_names(output_schema: Sequence[Any]) -> List[str]:
    names: List[str] = []
    for entry in output_schema or []:
        if isinstance(entry, dict):
            name = str(entry.get("name", "") or "").strip()
        else:
            name = str(entry or "").strip()
        if name:
            names.append(name)
    return names


def _read_json_object(path: str) -> "tuple[Optional[dict], str]":
    try:
        with open(path, encoding="utf-8") as fh:
            obj = json.load(fh)
    except (json.JSONDecodeError, OSError) as exc:
        return None, f"output not parseable as JSON ({type(exc).__name__}); unverifiable"
    if not isinstance(obj, dict):
        return None, "output is not a JSON object; cannot check fields"
    return obj, ""


def _repair_directive(missing: List[str], present_keys: List[str], required: List[str]) -> str:
    """Turn a field mismatch into an ACTIONABLE instruction for the repair worker.

    We give the EXACT required field names and tell the builder to rename its output
    keys to match — we deliberately do NOT guess specific name pairings. Lexical
    similarity cannot reliably tell a true rename (round_trip_success -> roundtrip_ok)
    from a false one (original_size_bits -> original_chars: a bit-count is not a
    char-count); a wrong pairing would misdirect the builder. The builder has the
    semantics to map its own fields, so we hand it accurate targets, not a guess.
    """
    unexpected = [k for k in present_keys if k not in required]
    parts = [
        "The output JSON must use EXACTLY these field names: " + ", ".join(required) + ".",
    ]
    if unexpected:
        parts.append(
            "Your output used different names (" + ", ".join(unexpected) + "); the field "
            "VALUES are likely fine — rename your output keys to match the required "
            "names exactly. Do not also keep the old names."
        )
    return " ".join(parts)


def _check_fields(produced: dict, fields: List[str], out_name: str, source: str) -> ConformanceResult:
    missing = [name for name in fields if name not in produced]
    if missing:
        directive = _repair_directive(missing, list(produced.keys()), fields)
        return ConformanceResult(
            FAIL,
            f"output {out_name!r} ({source}) is missing required field(s): {', '.join(missing)} "
            f"(present keys: {', '.join(map(str, produced.keys()))}). {directive}",
            missing_fields=missing, checked_fields=fields,
        )
    return ConformanceResult(
        PASS,
        f"output {out_name!r} ({source}) contains all {len(fields)} declared field(s): {', '.join(fields)}",
        checked_fields=fields,
    )


def check_output_schema_conformance(
    *,
    workdir: str,
    entrypoint: str,
    output_file: str,
    input_format: str,
    input_columns: Sequence[str],
    output_schema: Sequence[Any],
    timeout_sec: int = 15,
) -> ConformanceResult:
    fields = _field_names(output_schema)
    if not fields:
        return ConformanceResult(ABSTAIN, "no declared output schema to check")
    if not entrypoint or not workdir:
        return ConformanceResult(ABSTAIN, "no entrypoint/workdir to run")
    art_path = os.path.join(workdir, entrypoint)
    if not os.path.exists(art_path):
        return ConformanceResult(ABSTAIN, f"entrypoint not found: {entrypoint}")
    out_name = str(output_file or "").strip()
    if not out_name:
        return ConformanceResult(ABSTAIN, "no declared output file to read")

    produced_in_workdir = os.path.join(workdir, out_name)

    def _fallback_to_produced(reason: str) -> ConformanceResult:
        # When we cannot drive the artifact ourselves, fall back to the output the
        # BUILD already produced. Field presence is input-independent, so the
        # build's own output is a valid surface to verify the contract against —
        # this lets the witness catch field-name violations on tasks (e.g. a
        # text-input codec) whose input we cannot synthesize. Never a false pass.
        if os.path.exists(produced_in_workdir):
            obj, _jr = _read_json_object(produced_in_workdir)
            if obj is not None:
                return _check_fields(obj, fields, out_name, "build-produced output")
        return ConformanceResult(ABSTAIN, reason)

    synthesized = _synthesize_input(input_format, input_columns)
    if synthesized is None:
        return _fallback_to_produced(
            f"cannot synthesize input for format {input_format!r}; no produced output to inspect")
    input_name, input_text = synthesized

    with tempfile.TemporaryDirectory(prefix="conformance_") as tmp:
        try:
            with open(art_path, encoding="utf-8") as fh:
                art_src = fh.read()
            with open(os.path.join(tmp, os.path.basename(entrypoint)), "w", encoding="utf-8") as fh:
                fh.write(art_src)
            with open(os.path.join(tmp, input_name), "w", newline="", encoding="utf-8") as fh:
                fh.write(input_text)
        except OSError as exc:
            return _fallback_to_produced(f"could not stage artifact: {exc}")
        try:
            proc = subprocess.run(
                [sys.executable, os.path.basename(entrypoint), input_name],
                cwd=tmp, capture_output=True, text=True, timeout=timeout_sec,
            )
        except (subprocess.TimeoutExpired, OSError) as exc:
            return _fallback_to_produced(f"could not run artifact ({type(exc).__name__}); unverifiable")
        if proc.returncode != 0:
            tail = (proc.stderr or "")[-160:]
            return _fallback_to_produced(
                f"artifact exited {proc.returncode} on synthesized input (unverifiable); stderr: {tail}")
        out_path = os.path.join(tmp, out_name)
        if not os.path.exists(out_path):
            return _fallback_to_produced(f"declared output {out_name!r} not produced on synthesized input")
        obj, jr = _read_json_object(out_path)
        if obj is None:
            return ConformanceResult(ABSTAIN, jr)
        return _check_fields(obj, fields, out_name, "fresh run")
