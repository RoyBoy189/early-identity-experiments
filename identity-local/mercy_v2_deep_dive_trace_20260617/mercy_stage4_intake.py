"""Parent-owned Stage 4 build intake and clarification gate."""

from __future__ import annotations

import os
import re
import uuid
from typing import Any, Dict, Iterable, List

from mercy_belief_lattice import (
    Belief,
    BeliefSource,
    BeliefStore,
    BeliefType,
    provenance_gate,
)
from mercy_build_contract import (
    infer_execution_obligations,
    is_supported_deliverable_filename,
    missing_contract_fields,
    partition_inputs_from_deliverables,
)
from mercy_gap_analysis import USER_PREFERENCE_KEYS
from mercy_parent_loop import clarification_prompts_from_brief
from mercy_stage4_acceptance import infer_filename_acceptance


# Preference predicates the provenance gate enforces. These fields are user
# choices — a value at LLM-default precedence (INFERRED) cannot satisfy them;
# they must be reached at USER_CORRECTION via clarification answers.
_PREFERENCE_FIELD_NAMES = ("interface_shape", "output_format", "review_step")

# Some preference fields are stored under different spec keys. Map for the
# value-lookup step inside _provenance_gate_for_intake.
_PREFERENCE_SPEC_ALIASES = {
    "output_format": "artifact_formats",
}


def _provenance_gate_for_intake(spec: Dict[str, Any]) -> List[str]:
    """Surface preference field names that lack USER_CORRECTION provenance.

    Returns spec-side field names (e.g. "interface_shape") whose dominating
    belief sits below USER_CORRECTION. Callers append these to the missing
    list so clarification fires even when LLM defaults filled the field.

    Only fires when knowledge_brief is non-empty — i.e., research has run.
    Goals that don't trigger research are explicit enough in their text to
    keep working under the existing "smart inference" path; once research
    has run, the values came from contract_hypothesis (LLM) and the user
    must confirm them.

    This is the Finding #1 fix: the load-bearing deterministic gate that
    cannot be skipped by the LLM emitting open_decisions=[].
    """
    knowledge_brief = dict(spec.get("knowledge_brief") or {})
    if not knowledge_brief:
        return []

    transcript = list(spec.get("clarification_transcript") or [])
    user_answered = {
        str(entry.get("id", "") or "").strip()
        for entry in transcript
        if str(entry.get("id", "") or "").strip()
    }

    store = BeliefStore()
    for field_name in _PREFERENCE_FIELD_NAMES:
        spec_key = _PREFERENCE_SPEC_ALIASES.get(field_name, field_name)
        raw = spec.get(field_name) or spec.get(spec_key)
        if isinstance(raw, list):
            value = ", ".join(str(v).strip() for v in raw if str(v).strip())
        else:
            value = str(raw or "").strip()
        if not value:
            # Empty values are caught by missing_contract_fields; nothing to add here.
            continue
        if field_name in user_answered:
            store.add(Belief(
                subject=field_name,
                predicate="is",
                object=value,
                source=BeliefSource.USER_CORRECTION,
                type=BeliefType.PREFERENCE,
                evidence_url="clarification_transcript",
            ))
        else:
            store.add(Belief(
                subject=field_name,
                predicate="is",
                object=value,
                source=BeliefSource.INFERRED,
                type=BeliefType.PREFERENCE,
                evidence_url="spec_default",
            ))

    required_predicates = [(name, "is") for name in _PREFERENCE_FIELD_NAMES]
    decisions = provenance_gate(store, required_predicates=required_predicates)
    # Only return decisions where the spec already has a value (recommended_default
    # present). Empty values are surfaced by missing_contract_fields upstream;
    # this gate's job is specifically to flag VALUES THAT EXIST BUT LACK USER PROVENANCE.
    return [d.subject for d in decisions if d.recommended_default is not None]

MAX_CLARIFICATION_ROUNDS = 2
# 8 (was 5): the Move 4 question mix (deliverables-confirm + substantive +
# workflow preferences) starved review_step at 5 — the final measurement
# dead-ended in underspecified_request with the budget exhausted at round 1.
MAX_CLARIFICATION_QUESTIONS = 8

_FILE_RE = re.compile(r"\b([\w./-]+\.[A-Za-z0-9]+)\b")


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _clean_list(items: Iterable[str]) -> List[str]:
    out: List[str] = []
    seen: set[str] = set()
    for item in items:
        text = str(item or "").strip()
        if text and text not in seen:
            seen.add(text)
            out.append(text)
    return out


def _is_repair_goal(goal: str, workdir: str) -> bool:
    lowered = goal.lower()
    repair_words = ("fix", "repair", "replace", "overwrite", "correct", "update", "refactor")
    if any(word in lowered for word in repair_words):
        return True
    return False


def _artifact_formats(text: str) -> List[str]:
    lowered = text.lower()
    formats: List[str] = []
    if "csv" in lowered:
        formats.append("csv")
    if "xlsx" in lowered or "excel" in lowered:
        formats.append("xlsx")
    if "spreadsheet" in lowered and not formats:
        formats.append("spreadsheet")
    if "json" in lowered:
        formats.append("json")
    if "html" in lowered:
        formats.append("html")
    return _clean_list(formats)


def _input_types(text: str) -> List[str]:
    lowered = text.lower()
    types: List[str] = []
    if any(token in lowered for token in ("photo", "image", "picture", "screenshot", "scan")):
        types.append("image")
    if any(token in lowered for token in ("pdf", "document")):
        types.append("document")
    if "file" in lowered:
        types.append("file")
    return _clean_list(types)


def _input_format(text: str) -> str:
    """Detect the input file FORMAT a program consumes (parquet/csv/...).

    Distinct from `_artifact_formats`, which describes OUTPUT artifacts. The
    probe proposer needs this to build a faithful input fixture — the polars
    failure was a CSV fixture where the CLI wanted a Parquet. Returns the first
    matched format token, or "" when the goal doesn't name one.
    """
    lowered = text.lower()
    # Order matters: prefer the more specific extensions first.
    for token, fmt in (
        ("parquet", "parquet"),
        (".pq", "parquet"),
        ("jsonl", "jsonl"),
        ("ndjson", "jsonl"),
        ("tsv", "tsv"),
        ("xlsx", "xlsx"),
        ("excel", "xlsx"),
        ("spreadsheet", "xlsx"),
        ("csv", "csv"),
        ("json", "json"),
    ):
        if token in lowered:
            return fmt
    return ""


def _interface_shape(text: str) -> str:
    lowered = text.lower()
    # "documents" lane (Move 4C): a deliverable SET of documents/data files.
    # Deliberately not bare "document" — that collides with the input-type cue.
    if any(token in lowered for token in ("document set", "set of documents", "documents", "markdown deliverables")):
        return "documents"
    if any(token in lowered for token in ("web app", "website", "frontend", "browser ui", "server")):
        return "web_app"
    if any(token in lowered for token in ("notebook", "kaggle notebook", ".ipynb")):
        return "notebook"
    if any(token in lowered for token in ("cli", "command line")):
        return "cli"
    if "script" in lowered:
        return "script"
    if any(token in lowered for token in ("library", "module", "package", "api")):
        return "library"
    return ""


def _delivery_shape(text: str) -> str:
    lowered = text.lower()
    has_notebook = any(token in lowered for token in ("notebook", "kaggle notebook", ".ipynb"))
    has_script = "script" in lowered or "python project" in lowered or "python file" in lowered
    if has_notebook and has_script:
        return "both"
    if has_notebook:
        return "notebook"
    if has_script:
        return "script"
    return ""


def _output_artifacts(text: str) -> List[str]:
    lowered = text.lower()
    out: List[str] = []
    if any(token in lowered for token in ("weights", "checkpoint", "checkpoints", "model weights")):
        out.extend(["weights", "checkpoints"])
    if any(token in lowered for token in ("sample images", "sample png", "samples", "image grids")):
        out.extend(["sample_images"])
    if "readme" in lowered:
        out.append("readme")
    if "report" in lowered:
        out.append("report")
    if "notebook" in lowered:
        out.append("notebook")
    return _clean_list(out)


def _generation_scope(text: str) -> str:
    lowered = text.lower()
    if any(token in lowered for token in ("single-frame", "single frame", "still sprite", "single sprite")):
        return "single_frame"
    if any(token in lowered for token in ("not animation", "no animation", "not animated", "not sequence", "not a sequence")):
        return "single_frame"
    if any(token in lowered for token in ("animation", "animated", "movement", "sequence", "frame sequence")):
        return "animation"
    return ""


def _review_step(text: str) -> str:
    lowered = text.lower()
    if any(token in lowered for token in ("review", "approve", "confirm", "verify before export")):
        return "required"
    if any(token in lowered for token in ("automatic", "no review", "direct export")):
        return "none"
    return ""


def _normalize_review_answer(text: str) -> str:
    """Canonicalize on the build_contract vocabulary (required|export_directly) —
    that is what the contract gate reads; the intake's own none/required split
    drifted from it (Move 4B canonicalization)."""
    from mercy_build_contract import _review_policy  # noqa: PLC0415
    return _review_policy(str(text or ""))


# Bet B (Move 4): typed single-value fields never silently hold prose. A raw
# answer is stored ONLY when it normalizes crisply; otherwise it becomes a
# pending confirmation rendered as "You said '<raw>'. I read that as X —
# confirm or correct." The raw text always stays in the transcript.
_SINGLE_VALUE_NORMALIZERS = {
    "interface_shape": _interface_shape,
    "review_step": _normalize_review_answer,
}
# Canonical values pass through verbatim — the normalizers are keyword
# detectors and do not all recognize their own outputs ("required" contains no
# trigger token; "web_app" with the underscore misses the "web app" cue).
_FIELD_CANONICAL_VALUES = {
    "interface_shape": {"web_app", "notebook", "cli", "script", "library", "documents"},
    "review_step": {"required", "export_directly"},
}
_AFFIRMATIVE_RE = re.compile(
    r"^\s*(?:yes|yep|yeah|correct|confirm(?:ed)?|ok(?:ay)?|right|sure|sounds good|that'?s right)\b",
    re.IGNORECASE,
)


def _answer_fit(field_name: str, raw: str) -> "tuple[str, bool]":
    """(normalized, crisp). Crisp ⇔ the normalizer recognized the answer AND the
    answer is short enough (≤3 word tokens) to be an unambiguous value rather
    than prose containing a keyword."""
    normalizer = _SINGLE_VALUE_NORMALIZERS.get(field_name)
    if normalizer is None:
        return str(raw or ""), True
    raw_clean = str(raw or "").strip().strip(".").lower()
    if raw_clean in _FIELD_CANONICAL_VALUES.get(field_name, frozenset()):
        return raw_clean, True
    normalized = normalizer(str(raw or ""))
    crisp = bool(normalized) and len(re.findall(r"[A-Za-z0-9_'-]+", str(raw or ""))) <= 3
    return normalized, crisp


# Column-list extraction (Tier 2 input contract). A column spec is recognized
# only with a real cue — a prefix ("with/the following columns"), a connective
# ("columns are/named/of"), or a colon ("columns:") — so bare uses like "number
# of columns in the file" don't trigger. The clause-end cut + per-item filter
# stop trailing prose ("name, score and it should compute the average") from
# being captured as a bogus column.
_COLUMN_TRIGGER_RE = re.compile(
    r"(?:"
    r"(?:with|having|containing|input|the\s+following)\s+columns?\b\s*[:=\-]?"
    r"|columns?\b\s*(?:named|are|is|should\s+be|must\s+be|of)\s*[:=\-]?"
    r"|columns?\s*[:=]"
    r")\s*(.+)",
    flags=re.IGNORECASE,
)
# Boundaries that end a column list (a clause that is no longer column names).
_COLUMN_LIST_END_RE = re.compile(
    r"\.\s|;|\bwhich\b|\bthat\b|\bto\s+\w|\b(?:and|,)\s+(?:it|then|a|an|the\s+\w+\s+(?:should|must|will))\b",
    flags=re.IGNORECASE,
)
# A plausible column name: starts with a letter, short, identifier/space-ish.
_COLUMN_ITEM_RE = re.compile(r"^[A-Za-z][A-Za-z0-9 _\-]{0,40}$")
_COLUMN_STOPWORDS = {
    "it", "the", "a", "an", "this", "that", "then", "program", "report",
    "result", "results", "output", "input", "file", "data",
}


def _required_columns(text: str) -> List[str]:
    match = _COLUMN_TRIGGER_RE.search(text)
    if not match:
        return []
    tail = match.group(1).split("\n", 1)[0].strip()
    end = _COLUMN_LIST_END_RE.search(tail)
    if end:
        tail = tail[: end.start()]
    columns: List[str] = []
    for piece in re.split(r",|/|\band\b|&", tail):
        item = piece.strip(" .:-\t")
        if not item or len(item.split()) > 4:
            continue
        if not _COLUMN_ITEM_RE.match(item):
            continue
        if item.lower() in _COLUMN_STOPWORDS:
            continue
        columns.append(item)
    return _clean_list(columns[:12])


# Output schema (the honest witness): capture the declared output FIELD names the
# result must contain (e.g. "summary.json with fields count and average_score").
# Mirrors _required_columns (cue-required) but for output fields/keys. Names are
# the workhorse — they catch the count-vs-row_count overclaim. The "number" type
# is a conservative bonus that never distinguishes int vs float, so a correct
# build is never failed on 3 vs 3.0; when unsure we omit the type entirely.
_OUTPUT_FIELD_TRIGGER_RE = re.compile(
    r"(?:"
    r"(?:with|having|containing|including|the\s+following)\s+(?:fields?|keys?)\b\s*[:=\-]?"
    r"|(?:fields?|keys?)\b\s*(?:named|are|is|should\s+be|must\s+be|of|for)\s*[:=\-]?"
    r"|(?:fields?|keys?)\s*[:=]"
    r")\s*(.+)",
    flags=re.IGNORECASE,
)
_OUTPUT_NUMERIC_HINTS = (
    "count", "number", "num", "total", "sum", "average", "avg", "mean",
    "rate", "ratio", "score", "amount", "price", "percent", "rows",
)


def _infer_output_field_type(name: str) -> str:
    low = name.lower()
    if any(hint in low for hint in _OUTPUT_NUMERIC_HINTS):
        return "number"
    return ""


def _output_fields(text: str) -> List[Dict[str, str]]:
    match = _OUTPUT_FIELD_TRIGGER_RE.search(text)
    if not match:
        return []
    tail = match.group(1).split("\n", 1)[0].strip()
    end = _COLUMN_LIST_END_RE.search(tail)
    if end:
        tail = tail[: end.start()]
    fields: List[Dict[str, str]] = []
    seen = set()
    for piece in re.split(r",|/|\band\b|&", tail):
        item = piece.strip(" .:-\t")
        if not item or len(item.split()) > 4:
            continue
        if not _COLUMN_ITEM_RE.match(item):
            continue
        if item.lower() in _COLUMN_STOPWORDS:
            continue
        if item.lower() in seen:
            continue
        seen.add(item.lower())
        entry: Dict[str, str] = {"name": item}
        typ = _infer_output_field_type(item)
        if typ:
            entry["type"] = typ
        fields.append(entry)
        if len(fields) >= 12:
            break
    return fields


def _merge_output_schema(prior: List[Any], new: List[Dict[str, str]]) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    seen = set()
    for entry in list(prior) + list(new):
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name", "") or "").strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        clean: Dict[str, str] = {"name": name}
        typ = str(entry.get("type", "") or "").strip()
        if typ:
            clean["type"] = typ
        out.append(clean)
    return out[:12]


def _exact_filenames(text: str) -> List[str]:
    return _clean_list(
        match.group(1)
        for match in _FILE_RE.finditer(text)
        if is_supported_deliverable_filename(match.group(1))
    )


def _allowed_libs(text: str) -> List[str]:
    lowered = text.lower()
    libs: List[str] = []
    for lib in ("openpyxl", "xlsxwriter", "pandas", "csv", "pytesseract", "fitz", "pymupdf"):
        if lib in lowered:
            libs.append(lib)
    return _clean_list(libs)


def _worksheet_name(text: str) -> str:
    match = re.search(r"worksheet\s+name\s*:\s*(.+)", text, flags=re.IGNORECASE)
    if not match:
        return ""
    return match.group(1).strip().split("\n", 1)[0].strip()


def _required_row_labels(text: str) -> List[str]:
    labels: List[str] = []
    collecting = False
    for raw in str(text or "").splitlines():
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


def _apply_user_corrections_to_spec_fields(spec: Dict[str, Any], corrections: List[Dict[str, Any]]) -> None:
    """Mutate spec in place to honor structural user redirects.

    For each (predicate, object) in a correction's add_beliefs / remove_beliefs:
      depends_on  → spec.allowed_libs
      behaves_as  → spec.required_features
      produces / includes → spec.required_artifacts (ADD only)

    REMOVE is matched case-insensitively to be forgiving about library names
    like 'llama-cpp-python' vs 'Llama-cpp-python'. The lattice's source
    dominance handles the rest at belief-store level.
    """
    def _pair(entry):
        if isinstance(entry, (list, tuple)) and len(entry) >= 2:
            return str(entry[0] or "").strip(), str(entry[1] or "").strip()
        if isinstance(entry, dict):
            return str(entry.get("predicate", "") or "").strip(), str(entry.get("object", "") or "").strip()
        return "", ""

    for correction in corrections:
        for entry in (correction.get("add_beliefs") or []):
            predicate, obj = _pair(entry)
            if not predicate or not obj:
                continue
            if predicate == "depends_on":
                libs = list(spec.get("allowed_libs") or [])
                if obj not in libs:
                    libs.append(obj)
                spec["allowed_libs"] = libs
            elif predicate == "behaves_as":
                feats = list(spec.get("required_features") or [])
                if obj not in feats:
                    feats.append(obj)
                spec["required_features"] = feats
            elif predicate in ("produces", "includes"):
                arts = list(spec.get("required_artifacts") or [])
                if obj not in arts:
                    arts.append(obj)
                spec["required_artifacts"] = arts
                # Also reflect in exact_filenames so deliverable derivation picks it up.
                files = list(spec.get("exact_filenames") or [])
                if obj not in files:
                    files.append(obj)
                spec["exact_filenames"] = files

        for entry in (correction.get("remove_beliefs") or []):
            predicate, obj = _pair(entry)
            if not predicate or not obj:
                continue
            obj_low = obj.lower()
            if predicate == "depends_on":
                libs = [lib for lib in (spec.get("allowed_libs") or []) if str(lib).lower() != obj_low]
                spec["allowed_libs"] = libs
            elif predicate == "behaves_as":
                feats = [feat for feat in (spec.get("required_features") or []) if str(feat).lower() != obj_low]
                spec["required_features"] = feats


def extract_stage4_spec(goal: str, workdir: str, *, prior_spec: Dict[str, Any] | None = None) -> Dict[str, Any]:
    prior_spec = dict(prior_spec or {})
    goal = str(goal or "").strip()
    spec: Dict[str, Any] = {
        "intent": "repair" if _is_repair_goal(goal, workdir) else "build",
        "input_types": _clean_list(list(prior_spec.get("input_types", [])) + _input_types(goal)),
        "input_format": str(prior_spec.get("input_format", "") or _input_format(goal)),
        "artifact_formats": _clean_list(list(prior_spec.get("artifact_formats", [])) + _artifact_formats(goal)),
        "interface_shape": str(prior_spec.get("interface_shape", "") or _interface_shape(goal)),
        "review_step": str(prior_spec.get("review_step", "") or _review_step(goal)),
        "required_columns": _clean_list(list(prior_spec.get("required_columns", [])) + _required_columns(goal)),
        "required_row_labels": _clean_list(list(prior_spec.get("required_row_labels", [])) + _required_row_labels(goal)),
        "output_schema": _merge_output_schema(list(prior_spec.get("output_schema", [])), _output_fields(goal)),
        "exact_filenames": _clean_list(
            item
            for item in list(prior_spec.get("exact_filenames", [])) + _exact_filenames(goal)
            if is_supported_deliverable_filename(item)
        ),
        "allowed_libs": _clean_list(list(prior_spec.get("allowed_libs", [])) + _allowed_libs(goal)),
        "worksheet_name": str(prior_spec.get("worksheet_name", "") or _worksheet_name(goal)),
        "delivery_shape": str(prior_spec.get("delivery_shape", "") or _delivery_shape(goal)),
        "output_artifacts": _clean_list(list(prior_spec.get("output_artifacts", [])) + _output_artifacts(goal)),
        "generation_scope": str(prior_spec.get("generation_scope", "") or _generation_scope(goal)),
        "clarification_transcript": list(prior_spec.get("clarification_transcript", [])),
        # Model-proposed deliverables (Bet A): carried across rounds so the
        # confirm-or-correct ask can show them; never enter the contract
        # without the user's answer.
        "proposed_deliverables": _clean_list(list(prior_spec.get("proposed_deliverables", []))),
        # Bet B: unconfirmed interpretations of prose answers, carried across
        # rounds; cleared below once their field holds a value.
        "pending_confirmations": [
            p for p in list(prior_spec.get("pending_confirmations", []) or []) if isinstance(p, dict)
        ],
    }
    # Input partition (Bet A): a filename that is actually an INPUT (exists in
    # the workdir, declared a source, or referenced in an input clause) must
    # never count as a deliverable — the held-out run promoted the input
    # handout to sole deliverable and died in planning_failure.
    spec["exact_filenames"], input_artifacts = partition_inputs_from_deliverables(
        spec["exact_filenames"], workdir=workdir, goal=goal,
        source_inputs=list(prior_spec.get("source_artifacts", []) or []),
        intent=spec["intent"],
    )
    spec["input_artifacts"] = input_artifacts
    if spec["artifact_formats"] and "spreadsheet" in spec["artifact_formats"] and len(spec["artifact_formats"]) > 1:
        spec["artifact_formats"] = [fmt for fmt in spec["artifact_formats"] if fmt != "spreadsheet"]

    # Structural redirect handling: apply user_corrections to spec fields
    # before building the contract. This ensures USER_CORRECTION beliefs from
    # parsed redirects override INFERRED defaults at every level — spec
    # fields (allowed_libs etc.) AND the belief store inside infer_build_contract.
    user_corrections = list(prior_spec.get("user_corrections") or [])
    if user_corrections:
        _apply_user_corrections_to_spec_fields(spec, user_corrections)

    contract_prior = dict(prior_spec.get("execution_obligations") or prior_spec.get("build_contract") or {})
    # Carry user_corrections through so infer_build_contract can seed
    # USER_CORRECTION beliefs into the belief store with proper provenance.
    if user_corrections:
        contract_prior["user_corrections"] = user_corrections
    # Same for observed_revisions from the iteration loop (Phase C). These
    # become OBSERVED beliefs — dominate INFERRED, dominated by USER_CORRECTION.
    observed_revisions = list(prior_spec.get("observed_revisions") or [])
    if observed_revisions:
        contract_prior["observed_revisions"] = observed_revisions
    # Carry anchored_pointers (line-precision repair guidance from the
    # auditor's code-review pass). The build_contract attaches them to the
    # contract; the Stage 4 scaffold renders them into the builder's task.
    anchored_pointers = list(prior_spec.get("anchored_pointers") or [])
    if anchored_pointers:
        contract_prior["anchored_pointers"] = anchored_pointers
    if spec.get("artifact_formats"):
        contract_prior["artifact_formats"] = list(spec.get("artifact_formats", []))
    if spec.get("interface_shape"):
        contract_prior["interface_shape"] = str(spec.get("interface_shape", ""))
    if spec.get("allowed_libs"):
        contract_prior["allowed_libs"] = list(spec.get("allowed_libs", []))
    if spec.get("exact_filenames"):
        contract_prior["required_artifacts"] = list(spec.get("exact_filenames", []))
    if spec.get("review_step"):
        contract_prior["review_policy"] = str(spec.get("review_step", ""))
    contract_prior.setdefault("structure", {})
    for key in ("delivery_shape", "output_artifacts", "generation_scope"):
        if spec.get(key):
            contract_prior["structure"][key] = spec.get(key)
    # Input schema (Tier 2): carry the input format/types/columns the program
    # consumes into structure so the probe proposer can build a faithful input
    # fixture instead of inventing one. structure seeds from prior in
    # infer_build_contract, so these survive onto the contract.
    for key in ("input_format", "input_types", "required_columns", "required_row_labels"):
        if spec.get(key):
            contract_prior["structure"][key] = spec.get(key)
    # Output schema (the honest witness): carry the declared output fields so the
    # conformance witness can run the artifact and check its output really has
    # them — not just trust "validation passed".
    if spec.get("output_schema"):
        contract_prior["structure"]["output_schema"] = list(spec.get("output_schema"))
    obligations = infer_execution_obligations(goal, workdir, prior=contract_prior)
    spec["execution_obligations"] = obligations
    spec["build_contract"] = obligations
    spec["task_class"] = str(obligations.get("task_class", "") or spec.get("task_class", ""))
    spec["required_artifacts"] = list(obligations.get("deliverables", []) or obligations.get("required_artifacts", []))
    spec["required_features"] = list(obligations.get("required_behaviors", []) or obligations.get("required_features", []))
    spec["source_artifacts"] = list(obligations.get("source_inputs", []) or obligations.get("source_artifacts", []))
    # Re-partition after obligations: infer_execution_obligations re-derives
    # filenames from the goal, so the input can re-enter required_artifacts here.
    spec["required_artifacts"], late_inputs = partition_inputs_from_deliverables(
        spec["required_artifacts"], workdir=workdir, goal=goal,
        source_inputs=spec["source_artifacts"], intent=spec["intent"],
    )
    spec["input_artifacts"] = _clean_list(list(spec.get("input_artifacts", [])) + late_inputs)
    spec["source_artifacts"] = _clean_list(list(spec["source_artifacts"]) + spec["input_artifacts"])
    # Write the partition back into the obligations dict itself —
    # missing_critical_fields and the contract gate read THAT, not the spec view.
    obligations["deliverables"] = list(spec["required_artifacts"])
    obligations["required_artifacts"] = list(spec["required_artifacts"])
    obligations["source_inputs"] = _clean_list(
        list(obligations.get("source_inputs", []) or []) + spec["input_artifacts"])
    spec["review_policy"] = str(obligations.get("review_policy", "") or spec["review_step"])
    # classify_research_profile abstains ("") on truly ambiguous goals.
    # Fall back to artifact_reproduction explicitly so the fallback is visible here.
    spec["research_profile"] = str(prior_spec.get("research_profile", "") or "")
    if obligations.get("artifact_formats"):
        spec["artifact_formats"] = list(obligations.get("artifact_formats", []))
    if obligations.get("interface_shape"):
        spec["interface_shape"] = str(obligations.get("interface_shape", "") or spec["interface_shape"])
    if obligations.get("allowed_libs"):
        spec["allowed_libs"] = _clean_list(list(spec.get("allowed_libs", [])) + list(obligations.get("allowed_libs", [])))
    structure = dict(obligations.get("structure") or {})
    if structure.get("worksheet_name") and not spec["worksheet_name"]:
        spec["worksheet_name"] = str(structure.get("worksheet_name", "") or "")
    if structure.get("required_row_labels") and not spec["required_row_labels"]:
        spec["required_row_labels"] = _clean_list(structure.get("required_row_labels", []))
    if structure.get("required_columns") and not spec["required_columns"]:
        spec["required_columns"] = _clean_list(structure.get("required_columns", []))
    if structure.get("output_schema") and not spec.get("output_schema"):
        spec["output_schema"] = _merge_output_schema(list(structure.get("output_schema", [])), [])
    if spec["required_artifacts"]:
        spec["exact_filenames"] = _clean_list(
            item
            for item in list(spec.get("exact_filenames", [])) + list(spec["required_artifacts"])
            if is_supported_deliverable_filename(item)
        )
    # Bet B: a pending confirmation is resolved only when its field holds the
    # value the user's answer would have produced. Any-value clearing let an
    # INFERRED value silently win over the user's unconfirmed answer (live
    # probability-handout finding, 2026-06-12: inferred "script" cleared the
    # user's pending "documents" and the contract gate refused on entry_script).
    def _pending_resolved(entry: Dict[str, Any]) -> bool:
        field = str(entry.get("field", "") or "")
        value = str(spec.get(field, "") or "").strip()
        interpretation = str(entry.get("interpretation", "") or "").strip()
        return bool(value) and value == interpretation

    spec["pending_confirmations"] = [
        p for p in spec["pending_confirmations"] if not _pending_resolved(p)
    ]
    return spec


def merge_clarification_answers(spec: Dict[str, Any], answers: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(spec)
    transcript = list(merged.get("clarification_transcript", []))

    def _answer(name: str) -> str:
        return str(answers.get(name, "") or "").strip()

    mapping = {
        "input_type": "input_types",
        "output_format": "artifact_formats",
        "required_columns": "required_columns",
        "interface_shape": "interface_shape",
        "review_step": "review_step",
        "hard_constraints": "allowed_libs",
        "delivery_shape": "delivery_shape",
        "output_artifacts": "output_artifacts",
        "generation_scope": "generation_scope",
        # Bet A: the user's confirmed deliverables list — previously this
        # answer was silently DROPPED (no mapping entry). This is the
        # user-authority entry point for the propose-and-confirm flow.
        "required_artifacts": "required_artifacts",
    }

    for answer_id, field_name in mapping.items():
        text = _answer(answer_id)
        if not text:
            continue
        transcript.append({"id": answer_id, "answer": text})
        if field_name in {"input_types", "artifact_formats", "required_columns", "allowed_libs", "output_artifacts", "required_artifacts"}:
            additions = [piece.strip(" .:-\t") for piece in re.split(r",|/| and ", text) if piece.strip(" .:-\t")]
            if field_name == "required_artifacts":
                # Token-extract filenames from the whole answer instead of
                # filtering comma-split pieces: a corrective prose answer like
                # "... not markdown. Use: research_brief.md, ..." yields a
                # piece that ENDS in .md and used to enter the typed list as
                # prose (live probability-handout finding, 2026-06-12).
                additions = _exact_filenames(text)
                merged["exact_filenames"] = _clean_list(list(merged.get("exact_filenames", [])) + additions)
            merged[field_name] = _clean_list(list(merged.get(field_name, [])) + additions)
        elif field_name in _SINGLE_VALUE_NORMALIZERS:
            pending = [p for p in list(merged.get("pending_confirmations", []) or []) if isinstance(p, dict)]
            existing = next((p for p in pending if p.get("field") == field_name), None)
            if existing and str(existing.get("interpretation", "") or "") and _AFFIRMATIVE_RE.match(text):
                # The user confirmed the interpretation — store it at user authority.
                merged[field_name] = str(existing["interpretation"])
                pending = [p for p in pending if p.get("field") != field_name]
            else:
                normalized, crisp = _answer_fit(field_name, text)
                if crisp:
                    merged[field_name] = normalized
                    pending = [p for p in pending if p.get("field") != field_name]
                else:
                    # Prose never lands in the typed field: hold the
                    # interpretation for a confirm-or-correct round instead.
                    pending = [p for p in pending if p.get("field") != field_name]
                    pending.append({"field": field_name, "raw": text, "interpretation": normalized})
            merged["pending_confirmations"] = pending
        else:
            merged[field_name] = text
        if answer_id == "hard_constraints":
            merged["exact_filenames"] = _clean_list(list(merged.get("exact_filenames", [])) + _exact_filenames(text))
    # Answers outside the mapping must never silently vanish (the drop-class
    # bug hit three id families before this guard). substantive:: answers are
    # user-authored requirements — they join required_features; everything
    # else at least lands in the transcript, visibly.
    for answer_id, value in (answers or {}).items():
        answer_id = str(answer_id or "")
        text = str(value or "").strip()
        if not text or answer_id in mapping:
            continue
        transcript.append({"id": answer_id, "answer": text})
        if answer_id.startswith("substantive::"):
            merged["required_features"] = _clean_list(
                list(merged.get("required_features", [])) + [text])
    merged["clarification_transcript"] = transcript
    # Observe-only seam audit (clarify->merge): which answer ids reached only
    # the catch-all transcript and drove NO typed contract field — the
    # silent-drop class. Changes nothing; logged off the hot path under live
    # use only (skipped under pytest; the detector is unit-tested directly).
    if not os.environ.get("PYTEST_CURRENT_TEST"):
        try:
            import mercy_seam_audit as _msa  # noqa: PLC0415
            arrived, consumed = clarify_seam_sets(answers, mapping)
            _msa.observe_seam("clarify_to_merge", arrived_inputs=arrived, consumed_inputs=consumed)
        except Exception:  # noqa: BLE001 — observe-only must never break merge
            pass
    return merged


def clarify_seam_sets(answers: Dict[str, Any], mapping: Dict[str, str]) -> "tuple[list, list]":
    """Pure helper for the clarify->merge seam audit. `arrived` = every answer
    id submitted; `consumed` = ids that reached a TYPED destination (a known
    mapping field, or a substantive:: requirement). The difference is the
    silent-drop class: answer ids that influenced no typed contract field and
    only landed in the catch-all transcript."""
    arrived = [str(k) for k in (answers or {}) if str(k or "").strip()]
    consumed = [
        str(k) for k in arrived
        if k in (mapping or {}) or str(k).startswith("substantive::")
    ]
    return arrived, consumed


def missing_critical_fields(spec: Dict[str, Any]) -> List[str]:
    if str(spec.get("intent", "") or "") == "repair":
        return []
    missing: List[str] = []
    for field_name in missing_contract_fields(spec.get("execution_obligations") or spec.get("build_contract") or {}):
        if field_name == "review_policy":
            missing.append("review_step")
            continue
        missing.append(field_name)
    knowledge_brief = dict(spec.get("knowledge_brief") or {})
    field_aliases = {
        "output_format": "artifact_formats",
        "input_type": "input_types",
        "review_step": "review_step",
        "required_artifacts": "required_artifacts",
        "required_features": "required_features",
        "source_artifacts": "source_artifacts",
    }
    answered_ids = {
        str(entry.get("id", "") or "").strip()
        for entry in list(spec.get("clarification_transcript") or [])
        if str(entry.get("id", "") or "").strip()
    }
    for decision in list(knowledge_brief.get("open_decisions") or []):
        field_name = str(decision.get("decision_key", "") or "").strip()
        if not field_name:
            continue
        if field_name.startswith("substantive::") and field_name in answered_ids:
            # Answered substantive questions stop re-asking (the answer joined
            # required_features at merge time).
            continue
        if (
            decision.get("resolved_by_probe")
            and field_name not in _PREFERENCE_FIELD_NAMES
            and field_name not in USER_PREFERENCE_KEYS
        ):
            # Move 2C: an OBSERVED probe finding licenses skipping the ask for
            # OPERATIONAL fields only. Preferences always go to the user, and a
            # decision_key mismatch fails safe: we ask anyway.
            continue
        alias = field_aliases.get(field_name, f"{field_name}s")
        current_value = spec.get(field_name, spec.get(alias, ""))
        if isinstance(current_value, list):
            satisfied = bool(current_value)
        else:
            satisfied = bool(str(current_value or "").strip())
        if not satisfied:
            missing.append(field_name)

    # Finding #1: provenance gate. After research, preference fields that were
    # filled by LLM defaults (INFERRED) but not user-confirmed (USER_CORRECTION)
    # are surfaced for clarification even though they have values. This is the
    # load-bearing structural check that cannot be skipped by LLM emitting
    # open_decisions=[].
    for field_name in _provenance_gate_for_intake(spec):
        if field_name not in missing:
            missing.append(field_name)
    # A pending confirmation forces its confirm-or-correct round even when the
    # field holds a value: an INFERRED value never outranks the user's
    # unconfirmed answer. Prepended so the question budget cannot starve it
    # (live probability-handout finding, 2026-06-12).
    pending_fields = _clean_list(
        str((entry or {}).get("field", "") or "").strip()
        for entry in list(spec.get("pending_confirmations") or [])
        if isinstance(entry, dict)
    )
    if pending_fields:
        missing = pending_fields + [f for f in missing if f not in pending_fields]
    return _clean_list(missing)


def crisp_preferences_to_record(spec: Dict[str, Any], answers: Dict[str, Any]) -> Dict[str, str]:
    """A3 (2026-06-13): which preference answers from THIS round landed as a
    canonical value and so are worth remembering across runs. A field is
    recorded only when it was answered this round AND the merged spec holds a
    canonical value for it (prose answers go pending and never land canonically,
    so they are not recorded)."""
    out: Dict[str, str] = {}
    for field_name in _SINGLE_VALUE_NORMALIZERS:
        if field_name not in (answers or {}):
            continue
        value = str(spec.get(field_name, "") or "").strip()
        if value in _FIELD_CANONICAL_VALUES.get(field_name, frozenset()):
            out[field_name] = value
    return out


def _apply_global_preference_default(
    entry: Dict[str, Any], field_name: str, global_preferences: Dict[str, Any] | None,
) -> None:
    """A3: prefill a preference question from a stored global preference as
    confirm-or-correct — never silently applied. Skipped if a stronger default
    (pending interpretation, proposal) is already present."""
    if not global_preferences or field_name not in _SINGLE_VALUE_NORMALIZERS:
        return
    if entry.get("recommended_default"):
        return
    stored = str((global_preferences or {}).get(field_name, "") or "").strip()
    if stored not in _FIELD_CANONICAL_VALUES.get(field_name, frozenset()):
        return
    entry["recommended_default"] = stored
    entry["question"] = (
        f"{entry['question']} (Last time you chose '{stored}' — confirm or correct.)"
    )


def build_clarification_questions(
    spec: Dict[str, Any],
    missing_fields: List[str],
    *,
    remaining_budget: int,
    global_preferences: Dict[str, Any] | None = None,
) -> List[Dict[str, Any]]:
    prompts = {
        "input_type": "What kinds of source inputs must this software accept? For example: photo, image, PDF, document file, or text prompt.",
        "output_format": "What exact export/output format do you want? For example: CSV, XLSX, or both.",
        "required_columns": "What exact output structure must exist in the result? For example: required columns, row labels, sections, or fields.",
        "required_artifacts": "What concrete deliverables should Mercy produce first? For example: exact filenames, notebook, script, README, report, or exported artifact files.",
        "required_features": "What core behaviors must the deliverable support before you would consider it done?",
        "interface_shape": "What should Mercy build: a CLI tool, a plain script, a web app, a reusable module/library, or a set of documents (markdown/data files)?",
        "review_step": "Should the software include a review/approval step before final export, or should it export directly?",
        "task_class": "Should this be treated as an artifact generator, a CLI/tool, a web app, or a research delivery task?",
        "source_artifacts": "Which existing local files, datasets, or source artifacts should Mercy treat as authoritative inputs?",
    }
    questions: List[Dict[str, Any]] = []
    for field_name in missing_fields[: max(0, remaining_budget)]:
        entry = {
            "id": field_name,
            "field": field_name,
            "question": prompts[field_name],
            "current_value": spec.get(field_name, spec.get(f"{field_name}s", "")),
        }
        if field_name == "required_artifacts":
            proposal = _clean_list(list(spec.get("proposed_deliverables", []) or []))
            if proposal:
                # Bet A: capability proposes, the user confirms — the proposal
                # is shown but only the ANSWER enters the contract.
                entry["recommended_default"] = proposal
                entry["question"] += (
                    " Mercy plans to produce: " + ", ".join(proposal) + " - confirm or correct."
                )
        _apply_global_preference_default(entry, field_name, global_preferences)
        pending = next(
            (p for p in list(spec.get("pending_confirmations", []) or [])
             if isinstance(p, dict) and p.get("field") == field_name),
            None,
        )
        if pending:
            # Bet B: render the interpretation for confirm-or-correct instead
            # of repeating the menu — the junior-researcher follow-up.
            raw = str(pending.get("raw", "") or "")
            interpretation = str(pending.get("interpretation", "") or "")
            if interpretation:
                entry["question"] = (
                    f"You said: '{raw}'. I read that as {field_name}={interpretation} - "
                    "confirm or correct."
                )
                entry["recommended_default"] = interpretation
            else:
                entry["question"] = (
                    f"You said: '{raw}', which I could not map to a {field_name.replace('_', ' ')} "
                    f"value. {entry['question']}"
                )
        questions.append(entry)
    return questions


def build_stage4_intake_state(
    goal: str,
    workdir: str,
    *,
    prior_state: Dict[str, Any] | None = None,
    answers: Dict[str, Any] | None = None,
    global_preferences: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    prior_state = dict(prior_state or {})
    prior_spec = dict(prior_state.get("spec") or {})
    spec = extract_stage4_spec(goal, workdir, prior_spec=prior_spec)
    if prior_state.get("knowledge_brief"):
        spec["knowledge_brief"] = dict(prior_state.get("knowledge_brief") or {})
    if answers:
        spec = merge_clarification_answers(spec, answers)
        spec = extract_stage4_spec(goal, workdir, prior_spec=spec)
        if prior_state.get("knowledge_brief"):
            spec["knowledge_brief"] = dict(prior_state.get("knowledge_brief") or {})

    round_index = int(prior_state.get("clarification_round", 0) or 0)
    asked_count = int(prior_state.get("question_count", 0) or 0)
    missing = missing_critical_fields(spec)
    if missing:
        if answers:
            round_index += 1
        remaining_budget = MAX_CLARIFICATION_QUESTIONS - asked_count
        knowledge_brief = dict(prior_state.get("knowledge_brief") or {})
        if knowledge_brief:
            questions = clarification_prompts_from_brief(
                spec,
                knowledge_brief=knowledge_brief,
                missing_fields=missing,
                global_preferences=global_preferences,
            )[: max(0, remaining_budget)]
        else:
            questions = build_clarification_questions(
                spec, missing, remaining_budget=remaining_budget,
                global_preferences=global_preferences)
        asked_count += len(questions)
        if round_index >= MAX_CLARIFICATION_ROUNDS or not questions:
            return {
                "status": "underspecified_request",
                "mode": "stage4_clarification",
                "goal": goal,
                "workdir": workdir,
                "spec": spec,
                "missing_fields": missing,
                "clarification_round": round_index,
                "question_count": asked_count,
                "error": "underspecified_request",
                "notes_for_user": "The parent still lacks critical build details after the clarification limit, so Stage 4 planning is blocked.",
            }
        return {
            "preview_id": str(prior_state.get("preview_id", "") or _new_id("stage4clarify")),
            "mode": "stage4_clarification",
            "status": "clarification_required",
            "goal": goal,
            "workdir": workdir,
            "approval_required": False,
            "spec": spec,
            "missing_fields": missing,
            "questions": questions,
            "clarification_round": round_index,
            "question_count": asked_count,
            "notes_for_user": "The parent needs a tighter project spec before it can safely plan Stage 4 workers.",
        }
    return {
        "status": "complete",
        "mode": "stage4_clarification",
        "goal": goal,
        "workdir": workdir,
        "spec": spec,
        "acceptance": infer_filename_acceptance(spec.get("required_artifacts", []) or spec.get("exact_filenames", [])),
    }
