"""Contract-first Stage 4 build inference."""

from __future__ import annotations

import os
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, List

from mercy_belief_lattice import (
    Belief,
    BeliefSource,
    BeliefStore,
    BeliefType,
    well_formed_behaviors_from_store,
)


# Subject used for all required-behavior beliefs the build-contract layer
# records. Stays constant ("entrypoint") rather than the actual filename
# because the contract is shaped before exact_filenames is finalized in
# every branch. Using a stable subject lets the witness layer later query
# the same name regardless of how the contract was assembled.
_BEHAVIOR_SUBJECT = "entrypoint"


def _emit_keyword_belief(store: BeliefStore, feature: str, *, evidence: str = "goal_text_substring_match") -> None:
    """Record a keyword-tagger's guess as a PROTO-source belief.

    PROTO is the lowest precedence in the lattice — any belief from research,
    code analysis, an active probe, or a user clarification dominates these.
    Bare-token PROTO beliefs (e.g. "list") are also filtered at consumption
    time by well_formed_behaviors_from_store. Together these two layers mean
    the substring tagger can no longer pollute the contract.
    """
    feature = str(feature or "").strip()
    if not feature:
        return
    store.add(Belief(
        subject=_BEHAVIOR_SUBJECT,
        predicate="behaves_as",
        object=feature,
        source=BeliefSource.PROTO,
        type=BeliefType.OBLIGATION,
        evidence_url=evidence,
    ))


def _emit_structural_beliefs(
    store: BeliefStore,
    *,
    required_artifacts: Iterable[str],
    allowed_libs: Iterable[str],
    structure: Dict[str, Any],
) -> None:
    """Emit predicate-driven beliefs that the witness scaffold (Phase B3) consumes.

    Beliefs emitted (all at source=INFERRED — derived from the contract spec,
    not from a user clarification or active probe):
      - ("entrypoint", "includes", artifact) for every required_artifact
        → the witness will emit file_exists(artifact)
      - ("entrypoint", "depends_on", lib) for every allowed_lib
        → the witness will emit imports_symbol(entrypoint, lib)
      - ("entrypoint", "produces", artifact) for every non-entry-script artifact
        → the witness will emit writes_file_at + smoke_run_produces_file

    The entry script (.py / .ipynb / .html) is treated as "includes" only;
    everything else (output reports, data files, generated markdown, etc.)
    gets both "includes" AND "produces". This drives the witness to assert
    that the entry script actually writes the output, not just that it exists.
    """
    entry_extensions = (".py", ".ipynb", ".html")
    entry_filenames = {
        str(a).strip()
        for a in required_artifacts
        if str(a).strip().lower().endswith(entry_extensions)
    }
    for artifact in required_artifacts:
        artifact_clean = str(artifact or "").strip()
        if not artifact_clean:
            continue
        store.add(Belief(
            subject=_BEHAVIOR_SUBJECT,
            predicate="includes",
            object=artifact_clean,
            source=BeliefSource.INFERRED,
            type=BeliefType.OBLIGATION,
            evidence_url="contract_required_artifact",
        ))
        if artifact_clean not in entry_filenames:
            store.add(Belief(
                subject=_BEHAVIOR_SUBJECT,
                predicate="produces",
                object=artifact_clean,
                source=BeliefSource.INFERRED,
                type=BeliefType.OBLIGATION,
                evidence_url="contract_output_artifact",
            ))
    for lib in allowed_libs:
        lib_clean = str(lib or "").strip()
        if not lib_clean:
            continue
        store.add(Belief(
            subject=_BEHAVIOR_SUBJECT,
            predicate="depends_on",
            object=lib_clean,
            source=BeliefSource.INFERRED,
            type=BeliefType.FACT,
            evidence_url="contract_allowed_lib",
        ))


def _emit_user_correction_beliefs(store: BeliefStore, corrections: List[Dict[str, Any]]) -> None:
    """Seed USER_CORRECTION beliefs into the store from parsed structural redirects.

    The lattice's source ordering guarantees these dominate every INFERRED
    belief at the same (subject, predicate, object). Even if the keyword
    tagger or contract_hypothesis re-suggests the rejected library, the
    USER_CORRECTION belief stays the field_view dominator.

    Belief types per predicate:
      depends_on, accepts → FACT (operational)
      produces, includes, behaves_as → OBLIGATION (contract requirement)
    """
    obligation_predicates = {"produces", "includes", "behaves_as"}
    for correction in corrections:
        for entry in (correction.get("add_beliefs") or []):
            if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                predicate, obj = str(entry[0] or "").strip(), str(entry[1] or "").strip()
            elif isinstance(entry, dict):
                predicate = str(entry.get("predicate", "") or "").strip()
                obj = str(entry.get("object", "") or "").strip()
            else:
                continue
            if not predicate or not obj:
                continue
            belief_type = BeliefType.OBLIGATION if predicate in obligation_predicates else BeliefType.FACT
            store.add(Belief(
                subject=_BEHAVIOR_SUBJECT,
                predicate=predicate,
                object=obj,
                source=BeliefSource.USER_CORRECTION,
                type=belief_type,
                evidence_url="user_redirect_structural",
            ))


def _emit_observed_revision_beliefs(store: BeliefStore, revisions: List[Dict[str, Any]]) -> None:
    """Seed OBSERVED beliefs from iteration-loop revisions.

    The iteration loop fires after semantic eval flags a behavior failure.
    The LLM revisor proposes additional behaves_as beliefs that articulate
    what the code currently doesn't do. Those land here at OBSERVED source
    because they came from a real probe execution — direct observation —
    not from a user statement.

    Lattice ordering: USER_CORRECTION > OBSERVED > RESEARCH_BRIEF > INFERRED >
    PROTO. So observed revisions override LLM defaults that the rebuild
    would otherwise repeat, but a later user redirect can still dominate.
    """
    for revision in revisions:
        for entry in (revision.get("add_beliefs") or []):
            if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                predicate, obj = str(entry[0] or "").strip(), str(entry[1] or "").strip()
            elif isinstance(entry, dict):
                predicate = str(entry.get("predicate", "") or "").strip()
                obj = str(entry.get("object", "") or "").strip()
            else:
                continue
            if predicate != "behaves_as" or not obj:
                continue
            store.add(Belief(
                subject=_BEHAVIOR_SUBJECT,
                predicate=predicate,
                object=obj,
                source=BeliefSource.OBSERVED,
                type=BeliefType.OBLIGATION,
                evidence_url="iteration_loop_revision",
            ))


def _emit_probe_observed_beliefs(store: BeliefStore, probe_findings: List[Dict[str, Any]]) -> None:
    """Seed OBSERVED beliefs from pre-experiment probe findings (Move 2C).

    Findings arrive as the dict-shaped payload persisted by the probe phase
    (mercy_pre_experiment). Only status=="observed" findings with a run record
    carry any authority; undefined findings contribute nothing, by design.
    The belief is reconstructed from the dict (tolerant of the JSON round-trip)
    rather than imported back through the dataclass.

    Lattice ordering does the rest: OBSERVED dominates RESEARCH_BRIEF/INFERRED
    on the same (s,p,o), and a later USER_CORRECTION still dominates the probe.
    """
    for finding in probe_findings or []:
        if not isinstance(finding, dict) or finding.get("status") != "observed":
            continue
        record = finding.get("run_record") or {}
        subject = str(finding.get("subject", "") or "").strip()
        predicate = str(finding.get("predicate", "") or "").strip()
        obj = str(finding.get("object", "") or "").strip()
        probe_id = str(record.get("probe_id", "") or "").strip()
        if not subject or not predicate or not obj or not probe_id:
            continue  # an observed finding without full provenance licenses nothing
        store.add(Belief(
            subject=subject,
            predicate=predicate,
            object=obj,
            source=BeliefSource.OBSERVED,
            type=BeliefType.FACT,
            evidence_url=f"probe:{probe_id}",
        ))


def _seed_store_from_prior(store: BeliefStore, prior_features: Iterable[str]) -> None:
    """Seed the store with prior-supplied required_features at INFERRED.

    We don't know the original provenance of strings sitting in prior_spec
    (they could have come from a user clarification or an upstream LLM), so
    we record them at INFERRED — the safe middle. The filter only drops
    PROTO+bare-token, so an INFERRED bare-token like "list" survives.
    Provenance tracking can tighten this once the rest of the pipeline marks
    answers with their actual source.
    """
    for feature in prior_features:
        feature = str(feature or "").strip()
        if not feature:
            continue
        store.add(Belief(
            subject=_BEHAVIOR_SUBJECT,
            predicate="behaves_as",
            object=feature,
            source=BeliefSource.INFERRED,
            type=BeliefType.OBLIGATION,
            evidence_url="prior_spec",
        ))


_FILE_RE = re.compile(r"\b([\w./-]+\.[A-Za-z0-9]+)\b")
_DELIVERABLE_EXTENSIONS = {
    ".bat",
    ".bin",
    ".cfg",
    ".css",
    ".csv",
    ".html",
    ".ini",
    ".ipynb",
    ".jpeg",
    ".jpg",
    ".js",
    ".json",
    ".jsonl",
    ".lock",
    ".md",
    ".ndjson",
    ".parquet",
    ".pdf",
    ".png",
    ".ps1",
    ".py",
    ".sh",
    ".sql",
    ".svg",
    ".toml",
    ".ts",
    ".tsv",
    ".txt",
    ".webp",
    ".xlsx",
    ".xml",
    ".yaml",
    ".yml",
}
_MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def _clean_list(items: Iterable[str]) -> List[str]:
    out: List[str] = []
    seen: set[str] = set()
    for item in items:
        text = str(item or "").strip()
        if text and text not in seen:
            seen.add(text)
            out.append(text)
    return out


def _first_artifact_stem(paths: Iterable[str], default_stem: str) -> str:
    for raw in paths:
        text = str(raw or "").strip()
        if not text:
            continue
        stem = os.path.splitext(os.path.basename(text))[0].strip()
        if stem:
            return stem
    return default_stem


def is_supported_deliverable_filename(text: str) -> bool:
    candidate = str(text or "").strip()
    if not candidate:
        return False
    # A deliverable is a single filename token. Internal whitespace means
    # prose — a model-written phrase like "First deliverables as specified in
    # HANDOUT_X.md" used to pass because it ENDS in .md, fill the deliverables
    # field, and suppress the confirm-deliverables ask (live
    # probability-handout finding, 2026-06-12).
    if re.search(r"\s", candidate):
        return False
    _, ext = os.path.splitext(candidate)
    return ext.lower() in _DELIVERABLE_EXTENSIONS


def _has_file_extension(text: str) -> bool:
    candidate = str(text or "").strip()
    if not candidate:
        return False
    _, ext = os.path.splitext(candidate)
    return bool(ext)


def _is_concrete_file_target(text: str) -> bool:
    return is_supported_deliverable_filename(text)


def _exact_filenames(text: str) -> List[str]:
    return _clean_list(
        match.group(1)
        for match in _FILE_RE.finditer(text)
        if is_supported_deliverable_filename(match.group(1))
    )


def _artifact_formats(text: str) -> List[str]:
    lowered = text.lower()
    formats: List[str] = []
    if "csv" in lowered:
        formats.append("csv")
    if "xlsx" in lowered or "excel" in lowered:
        formats.append("xlsx")
    if "markdown" in lowered or ".md" in lowered:
        formats.append("markdown")
    if "html" in lowered:
        formats.append("html")
    if "json" in lowered:
        formats.append("json")
    if "spreadsheet" in lowered and not formats:
        formats.append("spreadsheet")
    return _clean_list(formats)


def _interface_shape(text: str) -> str:
    lowered = text.lower()
    # "documents" lane (Move 4C) — kept in lockstep with the intake copy.
    if any(token in lowered for token in ("document set", "set of documents", "documents", "markdown deliverables")):
        return "documents"
    if any(token in lowered for token in ("web app", "website", "frontend", "browser ui")):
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


def _review_policy(text: str) -> str:
    lowered = text.lower()
    if any(token in lowered for token in ("review", "approve", "confirm", "verify before export")):
        return "required"
    if any(token in lowered for token in ("automatic", "no review", "direct export", "export directly")):
        return "export_directly"
    return ""


def _allowed_libs(text: str) -> List[str]:
    lowered = text.lower()
    libs: List[str] = []
    for lib in ("openpyxl", "xlsxwriter", "pandas", "csv", "argparse", "json", "torch", "tensorflow", "numpy", "matplotlib"):
        if lib in lowered:
            libs.append(lib)
    return _clean_list(libs)


# Known third-party libraries the contract layer recognizes. Used to decide what
# a "standard-library-only" goal forbids, and to match named "do not use X" libs.
# csv / json / argparse are stdlib and intentionally NOT in this set.
_KNOWN_THIRD_PARTY_LIBS = (
    "openpyxl", "xlsxwriter", "pandas", "numpy", "scipy", "matplotlib",
    "torch", "tensorflow", "sklearn", "scikit-learn", "polars", "pyarrow",
    "pytesseract", "fitz", "pymupdf", "requests",
)

_STDLIB_ONLY_CUES = (
    "only the standard library", "only the python standard library",
    "only python standard library", "standard library only",
    "standard-library-only", "stdlib only", "only stdlib",
    "no third-party", "no third party", "without any third-party",
    "without third-party",
)


def _stdlib_only_intent(text: str) -> bool:
    """True when the goal asks for a standard-library-only implementation."""
    lowered = str(text or "").lower()
    return any(cue in lowered for cue in _STDLIB_ONLY_CUES)


def _forbidden_libs(text: str) -> set:
    """Third-party libraries the goal EXPLICITLY forbids by name.

    The keyword scrapers (`_allowed_libs`) are negation-blind — they harvest a
    name from "do not use pandas" as readily as from "use pandas". This recovers
    the negated names so they can be removed from allowed_libs. High-precision
    cues only ("do not use / do not import / without using / avoid using /
    forbidden:"), so a legitimately-allowed lib is not stripped.
    """
    lowered = str(text or "").lower()
    forbidden: set = set()
    for match in re.finditer(
        r"(?:do not use|don't use|do not import|must not use|without using|avoid using|forbidden(?:\s+\w+)?:?)\s+([a-z0-9_,\-/\s]+?)(?:[.;\n]|$)",
        lowered,
    ):
        chunk = match.group(1)
        for lib in _KNOWN_THIRD_PARTY_LIBS:
            if re.search(r"\b" + re.escape(lib) + r"\b", chunk):
                forbidden.add(lib)
    return forbidden


def _source_artifacts(goal: str, workdir: str) -> List[str]:
    matches = re.findall(
        r"([A-Za-z]:[\\/][^\s\"'<>|]+|(?:\.{0,2}[\\/])?[A-Za-z0-9_./\\-]+\.(?:png|jpg|jpeg|webp|pdf|txt|md|csv|json))",
        str(goal or ""),
        flags=re.IGNORECASE,
    )
    out: List[str] = []
    for raw in matches:
        candidate = raw if os.path.isabs(raw) else os.path.join(workdir, raw)
        if os.path.exists(candidate):
            out.append(os.path.abspath(candidate))
    return _clean_list(out)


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


def _required_columns(text: str) -> List[str]:
    columns: List[str] = []
    match = re.search(r"columns?\s+(?:are|should be|must be)\s*[:\-]?\s*(.+)", text, flags=re.IGNORECASE)
    if match:
        tail = match.group(1).strip().split("\n", 1)[0]
        for piece in re.split(r",|/| and ", tail):
            item = piece.strip(" .:-\t")
            if item:
                columns.append(item)
    lowered = {item.lower() for item in columns}
    months = [month for month in _MONTHS if month.lower() in lowered]
    return months if len(months) >= 3 else _clean_list(columns)


def _essay_features(goal: str) -> Dict[str, Any]:
    lowered = goal.lower()
    word_target = 2800 if "10-page" in lowered or "10 page" in lowered else 1800
    sections: List[str] = []
    for label in ("early life", "military career", "presidency", "legacy", "bibliography"):
        if label in lowered:
            sections.append(label)
    return {
        "min_word_count": word_target,
        "required_headings": sections,
        "citation_style": "inline",
        "requires_bibliography": "bibliography" in lowered,
    }


def _looks_like_document_goal(goal: str, exact_filenames: Iterable[str], interface_shape: str) -> bool:
    lowered = goal.lower()
    has_markdown_target = any(str(name).strip().lower().endswith(".md") for name in exact_filenames) or (
        "markdown" in _artifact_formats(goal)
    )
    if not has_markdown_target:
        return False
    strong_document_signal = any(
        token in lowered
        for token in (
            "essay",
            "bibliography",
            "inline citation",
            "inline citations",
            "citation markers",
            "section headings",
            "10-page",
            "10 page",
            "word count",
            "markdown essay",
        )
    )
    if not strong_document_signal:
        return False
    if interface_shape in {"web_app", "notebook"}:
        return False
    if any(str(name).strip().lower().endswith(".ipynb") for name in exact_filenames):
        return False
    return True


def _tool_features(goal: str) -> List[str]:
    lowered = goal.lower()
    features: List[str] = []
    if "add" in lowered:
        features.append("add")
    if "update" in lowered:
        features.append("update")
    if "list" in lowered:
        features.append("list")
    if "status filter" in lowered or "status filtering" in lowered or "--status" in lowered:
        features.append("status_filter")
    if "csv export" in lowered or "export csv" in lowered:
        features.append("csv_export")
    if any(token in lowered for token in ("dataset", "data loading", "dataloader")):
        features.append("dataset_loading")
    if any(token in lowered for token in ("training", "train ", "training loop")):
        features.append("training_loop")
    if any(token in lowered for token in ("sample", "sampling", "generate images", "sample images")):
        features.append("sampling")
    if any(token in lowered for token in ("checkpoint", "weights", "model save")):
        features.append("checkpointing")
    if "readme" in lowered:
        features.append("readme")
    return _clean_list(features)


def _web_features(goal: str) -> List[str]:
    lowered = goal.lower()
    features: List[str] = []
    if "add" in lowered:
        features.append("add")
    if "subtract" in lowered:
        features.append("subtract")
    if "multiply" in lowered:
        features.append("multiply")
    if "divide" in lowered:
        features.append("divide")
    if "clear" in lowered:
        features.append("clear")
    if "display" in lowered or "calculator" in lowered:
        features.append("display")
    return _clean_list(features)


def _looks_like_ml_training_goal(goal: str) -> bool:
    lowered = goal.lower()
    return (
        any(token in lowered for token in ("gan", "diffusion", "train a model", "training pipeline", "sprite generator", "pixel art"))
        and any(token in lowered for token in ("dataset", "training", "checkpoint", "weights", "kaggle", "gpu", "pytorch", "tensorflow", "sample"))
    )


def _document_obligation_signal(contract: Dict[str, Any]) -> bool:
    deliverables = [str(item).strip() for item in list(contract.get("deliverables") or contract.get("required_artifacts") or []) if str(item).strip()]
    lowered_deliverables = [item.lower() for item in deliverables]
    has_markdown = any(item.endswith(".md") for item in lowered_deliverables)
    if not has_markdown:
        return False
    non_readme_markdown = any(os.path.basename(item).lower() != "readme.md" for item in lowered_deliverables if item.endswith(".md"))
    behaviors = {str(item).strip().lower() for item in list(contract.get("required_behaviors") or contract.get("required_features") or []) if str(item).strip()}
    structure = dict(contract.get("structure") or {})
    explicit_document_signals = bool(
        structure.get("min_word_count")
        or structure.get("required_headings")
        or structure.get("citation_style")
        or structure.get("requires_bibliography")
        or ({"headings", "inline_citations", "bibliography"} & behaviors)
    )
    has_code_surface = any(item.endswith((".py", ".ipynb", ".html")) for item in lowered_deliverables) or str(
        contract.get("interface_shape", "") or ""
    ).strip().lower() in {"script", "cli", "library", "notebook", "web_app"}
    if non_readme_markdown and explicit_document_signals:
        return True
    if has_markdown and not has_code_surface and explicit_document_signals:
        return True
    return False


def normalize_execution_obligations(contract: Dict[str, Any]) -> Dict[str, Any]:
    normalized = dict(contract or {})
    deliverables = _clean_list(list(normalized.get("deliverables") or normalized.get("required_artifacts") or []))
    structure = dict(normalized.get("structure") or {})
    requested_outputs = _clean_list(list(structure.get("output_artifacts") or []))
    concrete_deliverables: List[str] = []
    for item in deliverables:
        if _is_concrete_file_target(item):
            concrete_deliverables.append(item)
        elif not _has_file_extension(item):
            requested_outputs.append(item)
    if requested_outputs:
        structure["output_artifacts"] = _clean_list(requested_outputs)
    elif "output_artifacts" in structure:
        structure.pop("output_artifacts", None)
    normalized["deliverables"] = _clean_list(concrete_deliverables)
    normalized["required_artifacts"] = list(normalized["deliverables"])

    behaviors = _clean_list(list(normalized.get("required_behaviors") or normalized.get("required_features") or []))
    if not _document_obligation_signal({**normalized, "required_behaviors": behaviors, "structure": structure}):
        behaviors = [
            item
            for item in behaviors
            if item.lower() not in {"headings", "inline_citations", "bibliography"}
        ]
        for key in ("min_word_count", "required_headings", "citation_style", "requires_bibliography"):
            structure.pop(key, None)
    normalized["required_behaviors"] = _clean_list(behaviors)
    normalized["required_features"] = list(normalized["required_behaviors"])
    normalized["structure"] = structure

    if not str(normalized.get("task_class", "") or "").strip():
        if any(str(path).lower().endswith(".html") for path in normalized["deliverables"]):
            normalized["task_class"] = "web_app"
        elif any(str(path).lower().endswith((".py", ".ipynb")) for path in normalized["deliverables"]):
            normalized["task_class"] = "tool_or_cli"
    return normalized


def _ml_required_artifacts(
    exact_filenames: List[str],
    structure: Dict[str, Any],
) -> List[str]:
    delivery_shape = str(structure.get("delivery_shape", "") or "").strip().lower()
    output_artifacts = {
        str(item or "").strip().lower()
        for item in list(structure.get("output_artifacts", []) or [])
        if str(item or "").strip()
    }
    stem = _first_artifact_stem(exact_filenames, "train_pipeline")
    artifacts = [path for path in exact_filenames if path.lower().endswith((".py", ".ipynb", ".md"))]
    if delivery_shape == "notebook":
        artifacts.append(f"{stem}.ipynb")
    elif delivery_shape == "both":
        artifacts.extend([f"{stem}.py", f"{stem}.ipynb"])
    else:
        artifacts.append(f"{stem}.py")
    if "readme" in output_artifacts:
        artifacts.append("README.md")
    if "report" in output_artifacts:
        artifacts.append("TRAINING_REPORT.md")
    return _clean_list(artifacts)


@dataclass
class ExecutionObligations:
    task_class: str = ""
    deliverables: List[str] = field(default_factory=list)
    required_behaviors: List[str] = field(default_factory=list)
    source_inputs: List[str] = field(default_factory=list)
    interface_shape: str = ""
    review_policy: str = ""
    allowed_libs: List[str] = field(default_factory=list)
    artifact_formats: List[str] = field(default_factory=list)
    structure: Dict[str, Any] = field(default_factory=dict)
    validation_requirements: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        payload = asdict(self)
        payload["required_artifacts"] = list(payload["deliverables"])
        payload["required_features"] = list(payload["required_behaviors"])
        payload["source_artifacts"] = list(payload["source_inputs"])
        return payload


BuildContract = ExecutionObligations


def infer_build_contract(goal: str, workdir: str, *, prior: Dict[str, Any] | None = None) -> Dict[str, Any]:
    prior = dict(prior or {})
    exact_filenames = _clean_list(
        list(prior.get("deliverables", []))
        + list(prior.get("required_artifacts", []))
        + _exact_filenames(goal)
    )
    artifact_formats = _clean_list(list(prior.get("artifact_formats", [])) + _artifact_formats(goal))
    interface_shape = str(prior.get("interface_shape", "") or _interface_shape(goal))
    review_policy = str(prior.get("review_policy", "") or _review_policy(goal))
    allowed_libs = _clean_list(list(prior.get("allowed_libs", [])) + _allowed_libs(goal))
    source_artifacts = _clean_list(
        list(prior.get("source_inputs", []))
        + list(prior.get("source_artifacts", []))
        + _source_artifacts(goal, workdir)
    )
    task_class = str(prior.get("task_class", "") or "")
    # PATH-B: required_features is now derived from a BeliefStore at the end.
    # The keyword taggers below contribute via _emit_keyword_belief (source=PROTO),
    # and prior_spec contributions are seeded at INFERRED. The lattice + filter
    # together prevent bare-token pollution.
    behavior_store = BeliefStore()
    _seed_store_from_prior(
        behavior_store,
        list(prior.get("required_behaviors", [])) + list(prior.get("required_features", [])),
    )
    # Move 2C: probe findings carried in the knowledge brief enter the store at
    # OBSERVED, so a grounded observation outranks researched/guessed defaults.
    _emit_probe_observed_beliefs(
        behavior_store,
        list((prior.get("knowledge_brief") or {}).get("probe_findings") or []),
    )
    structure = dict(prior.get("structure", {}))
    # Input schema (Tier 2): surface input columns/row-labels on the contract for
    # ALL task classes, not just spreadsheets (the xlsx branch below only sets
    # these for spreadsheet goals). Defensive goal-fallback in case intake didn't
    # carry them via prior["structure"]. The probe proposer reads these to build a
    # faithful input fixture. input_format/input_types come from intake's carry.
    _cols = _required_columns(goal)
    if _cols:
        structure.setdefault("required_columns", _cols)
    _rows = _required_row_labels(goal)
    if _rows:
        structure.setdefault("required_row_labels", _rows)

    lowered = goal.lower()
    if not task_class:
        if any(token in lowered for token in ("research", "summarize", "evidence", "replication plan")):
            task_class = "research_delivery"
        elif interface_shape == "web_app" or any(token in lowered for token in ("single-file calculator", "calculator app")):
            task_class = "web_app"
        elif _looks_like_ml_training_goal(goal):
            task_class = "tool_or_cli"
        elif interface_shape in {"cli", "script", "library", "notebook"} or any(
            name.lower().endswith((".py", ".ipynb")) for name in exact_filenames
        ):
            task_class = "tool_or_cli"
        else:
            task_class = "artifact_generator"

    if _looks_like_document_goal(goal, exact_filenames, interface_shape):
        if not any(name.lower().endswith(".py") for name in exact_filenames):
            exact_filenames.append("build_generated_artifact.py")
        if not any(name.lower().endswith(".md") for name in exact_filenames):
            exact_filenames.append("generated_artifact.md")
        features = _essay_features(goal)
        structure.update(features)
        for f in ("headings", "inline_citations", "bibliography"):
            _emit_keyword_belief(behavior_store, f, evidence="document_goal_template")

    if "xlsx" in artifact_formats or "spreadsheet" in artifact_formats:
        if not any(name.lower().endswith(".py") for name in exact_filenames):
            exact_filenames.append("build_generated_spreadsheet.py")
        if not any(name.lower().endswith(".xlsx") for name in exact_filenames):
            exact_filenames.append("generated_spreadsheet.xlsx")
        _emit_keyword_belief(behavior_store, "workbook_generation", evidence="spreadsheet_format_template")
        structure.setdefault("worksheet_name", _worksheet_name(goal))
        structure.setdefault("required_row_labels", _required_row_labels(goal))
        structure.setdefault("required_columns", _required_columns(goal))
        if "openpyxl" not in {item.lower() for item in allowed_libs}:
            allowed_libs.append("openpyxl")

    required_artifacts = list(exact_filenames)
    if _looks_like_ml_training_goal(goal):
        required_artifacts = _ml_required_artifacts(required_artifacts, structure)

    if not required_artifacts:
        if interface_shape == "web_app":
            required_artifacts = ["app.html"]
        elif interface_shape == "notebook":
            required_artifacts = ["main.ipynb"]
        elif interface_shape in {"cli", "script", "library"}:
            required_artifacts = ["main.py"]
        elif task_class == "research_delivery":
            required_artifacts = ["research_delivery.md"]

    if task_class == "tool_or_cli":
        for f in _tool_features(goal):
            _emit_keyword_belief(behavior_store, f)
        if _looks_like_ml_training_goal(goal):
            allowed_libs = _clean_list(list(allowed_libs) + ["argparse", "json", "torch", "numpy"])
            structure.setdefault("pipeline_kind", "ml_training")
            for artifact in list(structure.get("output_artifacts", []) or []):
                normalized = str(artifact).strip().lower()
                if normalized in {"weights", "checkpoints"}:
                    _emit_keyword_belief(behavior_store, "checkpointing", evidence="ml_output_artifact_template")
                elif normalized in {"sample_images", "samples"}:
                    _emit_keyword_belief(behavior_store, "sampling", evidence="ml_output_artifact_template")
                elif normalized == "readme":
                    _emit_keyword_belief(behavior_store, "readme", evidence="ml_output_artifact_template")
        elif "json" not in {item.lower() for item in allowed_libs}:
            allowed_libs.extend(["argparse", "json", "csv"])
    elif interface_shape == "web_app":
        for f in _web_features(goal):
            _emit_keyword_belief(behavior_store, f)
        if "html" not in artifact_formats:
            artifact_formats.append("html")

    # Path-B resolution: query the belief store, drop PROTO bare tokens.
    # Anything at INFERRED or higher survives (including bare tokens from prior_spec).
    required_features = well_formed_behaviors_from_store(behavior_store, subject=_BEHAVIOR_SUBJECT)

    # Forbidden-library enforcement — MUST run before _emit_structural_beliefs, the
    # single chokepoint after every allowed_libs addition above. The keyword scrapers
    # are negation-blind, so "use only the standard library; do not use pandas, numpy"
    # still lands pandas/numpy in allowed_libs. If we strip them only from the contract
    # LIST (later), _emit_structural_beliefs has already stamped depends_on(pandas)
    # beliefs → the witness emits imports_symbol:pandas checks that fail on the clean
    # stdlib file → the auditor launders that into "the file imports forbidden pandas."
    # Stripping here keeps the belief store (and thus the witness checks) clean too.
    stdlib_only = _stdlib_only_intent(goal)
    named_forbidden = _forbidden_libs(goal)
    to_strip = set(named_forbidden)
    if stdlib_only:
        to_strip.update(_KNOWN_THIRD_PARTY_LIBS)
    if to_strip:
        allowed_libs = [lib for lib in allowed_libs if str(lib).strip().lower() not in to_strip]
    if stdlib_only:
        structure["stdlib_only"] = True
    if named_forbidden:
        structure["forbidden_libs"] = sorted(named_forbidden)

    # Phase B2 (Finding #2 foundation): emit structural beliefs that the
    # predicate-driven witness scaffold will translate into deterministic checks.
    # These join the behaves_as beliefs already in the store, so witness_checks_from_beliefs
    # can derive file_exists / imports_symbol / writes_file_at checks WITHOUT
    # consulting any task-class template.
    _emit_structural_beliefs(
        behavior_store,
        required_artifacts=required_artifacts,
        allowed_libs=allowed_libs,
        structure=structure,
    )

    # Structural redirect: seed USER_CORRECTION beliefs from parsed redirects.
    # Lattice's source dominance guarantees these overwhelm any INFERRED beliefs
    # for the same (subject, predicate, object) and the GUESSED narration bucket
    # excludes them (it filters for INFERRED only).
    _emit_user_correction_beliefs(behavior_store, list(prior.get("user_corrections") or []))

    # Iteration loop revisions: seed OBSERVED beliefs from semantic-eval probe
    # findings. OBSERVED dominates RESEARCH_BRIEF and INFERRED but is dominated
    # by USER_CORRECTION — so a user redirect still wins, but the loop's
    # observations override LLM defaults the rebuild was about to repeat.
    _emit_observed_revision_beliefs(behavior_store, list(prior.get("observed_revisions") or []))

    if not interface_shape:
        if any(path.lower().endswith(".html") for path in required_artifacts):
            interface_shape = "web_app"
        elif any(path.lower().endswith(".ipynb") for path in required_artifacts):
            interface_shape = "notebook"
        elif any(path.lower().endswith(".py") for path in required_artifacts):
            interface_shape = "script" if _looks_like_ml_training_goal(goal) else "cli"
        elif any(path.lower().endswith((".xlsx", ".csv", ".md")) for path in required_artifacts):
            interface_shape = "script"
    if not review_policy:
        review_policy = "export_directly"

    contract = ExecutionObligations(
        task_class=task_class,
        deliverables=_clean_list(required_artifacts),
        required_behaviors=_clean_list(required_features),
        source_inputs=_clean_list(source_artifacts),
        interface_shape=interface_shape,
        review_policy=review_policy,
        allowed_libs=_clean_list(allowed_libs),
        artifact_formats=_clean_list(artifact_formats),
        structure=structure,
    ).as_dict()
    contract = normalize_execution_obligations(contract)
    from mercy_parent_loop import validation_requirements_from_contract  # noqa: PLC0415
    contract["validation_requirements"] = validation_requirements_from_contract(contract)
    # Phase B2: attach the serialized belief store. The witness scaffold (B3)
    # reconstructs it via BeliefStore.from_dict() and walks predicates to emit
    # deterministic checks — no per-category templates needed at validation time.
    contract["belief_store"] = behavior_store.as_dict()
    # Iteration-loop code review: line-precision repair pointers from the
    # auditor's reading of the prior failed build. Each entry is
    # {file, line, reason, span_end?}. The parent stays code-blind — the
    # build worker reads its own file at that line. Stage 4 scaffold renders
    # these into the worker's task prompt.
    anchored = list(prior.get("anchored_pointers") or [])
    if anchored:
        contract["anchored_pointers"] = anchored
    return contract


def infer_execution_obligations(goal: str, workdir: str, *, prior: Dict[str, Any] | None = None) -> Dict[str, Any]:
    return infer_build_contract(goal, workdir, prior=prior)


# Words that introduce an INPUT clause — a filename within ~60 chars after one
# of these is something the goal reads/consumes, not something Mercy delivers.
_INPUT_CLAUSE_WORDS = r"\b(?:read|open|follow|digest|uses?|using|provided|attached|put|placed|given)\b"

_SLUG_STOPWORDS = frozenset({
    "a", "an", "the", "of", "for", "and", "with", "plus", "its", "their",
    "one", "page", "first", "frozen", "recommended", "complete",
})


_DELIVERABLES_HEADING_RE = re.compile(r"^#{1,6}.*deliverable", re.IGNORECASE)
_MD_HEADING_RE = re.compile(r"^#{1,6}\s")
_MD_LIST_ITEM_RE = re.compile(r"^\s*(?:\d+[.)]|[-*+])\s+(.*\S)")


def extract_recommended_deliverables(text: str, *, max_items: int = 10) -> List[str]:
    """Deterministic scan of a source document for its own deliverables list:
    list items under a heading containing 'deliverable', stopping at the next
    heading. The four-handout runs showed the planning layer never reads
    referenced documents — this is the no-model fallback that feeds the
    propose-and-confirm ask (the user still confirms; nothing here is contract)."""
    items: List[str] = []
    in_section = False
    for line in str(text or "").splitlines():
        if _MD_HEADING_RE.match(line):
            in_section = bool(_DELIVERABLES_HEADING_RE.match(line))
            continue
        if not in_section:
            continue
        match = _MD_LIST_ITEM_RE.match(line)
        if match:
            item = re.sub(r"[*_`]", "", match.group(1)).strip()
            if item:
                items.append(item)
            if len(items) >= max_items:
                break
    return items


def partition_inputs_from_deliverables(
    candidates: List[str],
    *,
    workdir: str,
    goal: str,
    source_inputs: List[str],
    intent: str,
) -> "tuple[List[str], List[str]]":
    """Split filename candidates into (deliverables, inputs).

    Held-out finding (2026-06-11): the only filename in a natural goal was the
    INPUT handout, which became the sole 'deliverable' and produced an
    unexplained planning_failure. An item is an INPUT when intent is build and:
    (a) it already exists in the workdir at intake time, (b) it is declared a
    source input, or (c) the goal references it in an input clause. Repair
    goals bypass (a) — repair legitimately delivers existing files."""
    goal_text = str(goal or "")
    source_set = {os.path.basename(str(item)).lower() for item in (source_inputs or []) if str(item).strip()}
    deliverables: List[str] = []
    inputs: List[str] = []
    for item in candidates or []:
        name = str(item or "").strip()
        if not name:
            continue
        is_input = False
        if str(intent or "build") == "build":
            if workdir and os.path.isfile(os.path.join(str(workdir), name)):
                is_input = True
            elif os.path.basename(name).lower() in source_set:
                is_input = True
            elif re.search(_INPUT_CLAUSE_WORDS + r"[^.;\n]{0,60}" + re.escape(name), goal_text, re.IGNORECASE):
                is_input = True
        (inputs if is_input else deliverables).append(name)
    return deliverables, inputs


# Track 2b (2026-06-12): imperative obligations addressed to the work itself.
# Two general-grammar families, deliberately NOT authored from any fixture's
# phrasing (the M7 gold rule): (1) the "<verb> ... in every <noun>" repetition
# construction; (2) a modal obligation whose subject region names a
# document-class noun. Fail-closed: no match means no obligations (which is
# exactly today's behavior — everything dropped).
_OBLIGATION_DOC_NOUNS = (
    "report", "protocol", "document", "deliverable", "catalog", "schema",
    "matrix", "spec", "specification", "plan", "brief", "benchmark", "output",
)
_OBLIGATION_IN_EVERY_RE = re.compile(
    r"\b(?:state|say|repeat|include|note|acknowledge)\b[^.!?]{0,160}?\bin every\s+[a-z]+",
    re.IGNORECASE,
)
_OBLIGATION_MODAL_RE = re.compile(
    r"\b(?:must|should)\s+(?:include|state|specify|record|report|name|declare|list|cover|use)\b",
    re.IGNORECASE,
)


def extract_imperative_obligations(text: str, *, max_items: int = 8) -> List[str]:
    """Deterministic scan of a referenced source document for imperative
    obligations the deliverables must honor ('state this in every report',
    'the protocol must specify ...'). The audit's 3-strike finding: these were
    read, summarized, and then dropped on the floor. Extracted obligations are
    seeded into required_behaviors at INFERRED authority so the semantic layer
    enforces them — they never displace user-confirmed entries, and the plan
    preview surfaces them for the user's approval."""
    out: List[str] = []
    seen: set = set()
    # Split on sentence enders AND line breaks: markdown obligations live
    # within a line (bullet items share no sentence punctuation, and a joined
    # bullet block would blow the length guard). A hard-wrapped obligation may
    # be missed — fail-closed beats false capture.
    for raw_segment in re.split(r"(?<=[.!?])\s+|\n+", str(text or "")):
        segment = re.sub(r"\s+", " ", raw_segment).strip(" -*>#\t")
        if not segment or len(segment) > 400:
            continue
        matched = bool(_OBLIGATION_IN_EVERY_RE.search(segment))
        if not matched:
            modal = _OBLIGATION_MODAL_RE.search(segment)
            if modal:
                head = segment[: modal.start()].lower()
                matched = any(noun in head for noun in _OBLIGATION_DOC_NOUNS)
        if not matched:
            continue
        cleaned = segment.strip().rstrip(".")[:220]
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(cleaned)
        if len(out) >= max_items:
            break
    return out


def propose_deliverable_filenames(items: List[str]) -> List[str]:
    """Turn model-proposed deliverables (filenames OR concept names) into
    concrete filenames the user can confirm or correct. Filenames pass through
    verbatim; concepts slugify ('a one-page research brief' -> research_brief.md).
    The proposal only ever LICENSES an ask — it never enters the contract
    without the user's answer."""
    out: List[str] = []
    seen: set = set()
    for item in items or []:
        text = str(item or "").strip().strip(".")
        if not text:
            continue
        if " " not in text and is_supported_deliverable_filename(text):
            name = text
        else:
            tokens = [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _SLUG_STOPWORDS][:4]
            if not tokens:
                continue
            name = "_".join(tokens) + ".md"
        if name.lower() not in seen:
            seen.add(name.lower())
            out.append(name)
    return out


_BEHAVIOR_VERB_RE = re.compile(
    r"\b(compress(?:es)?|decompress(?:es)?|encode(?:s)?|decode(?:s)?|verif(?:y|ies)|"
    r"validate(?:s)?|read(?:s)?|write(?:s)?|parse(?:s)?|filter(?:s)?|export(?:s)?|"
    r"render(?:s)?|compute(?:s)?|count(?:s)?|convert(?:s)?|generate(?:s)?|track(?:s)?|"
    r"summariz(?:e|es)|perform(?:s)?|calculate(?:s)?|display(?:s)?|sort(?:s)?|"
    r"add(?:s)?|update(?:s)?|delete(?:s)?|search(?:es)?)\b",
    re.IGNORECASE,
)
_BEHAVIOR_LEAD_STRIP_RE = re.compile(
    r"^(?:build|create|make)\b.*?\bthat\s+|^(?:it\s+|the\s+\w+\s+)?(?:must|should|will|needs?\s+to|has\s+to)\s+|^(?:also|then|finally)\s*,?\s*",
    re.IGNORECASE,
)


def derive_behaviors_from_goal(goal: str, *, max_behaviors: int = 6) -> List[str]:
    """Deterministic behavior-extraction fallback (closes the contract-gate
    refusal that blocked the behavioral lane: `required_features=[]` because
    behaviors only came from the flaky model-driven research path).

    Splits the goal into clauses and keeps the ones containing a concrete
    action verb, stripped of scaffolding lead-ins. The behaviors are the
    USER'S OWN goal text, keyword-extracted — they enter the contract at the
    same low authority as any prior_spec string (INFERRED via the store
    seeding), and the witness/semantic-eval still decide whether the build
    honors them. Empty when nothing verb-shaped is found — the gate then
    refuses exactly as before."""
    text = str(goal or "")
    raw_clauses: List[str] = []
    # Split on sentence enders only when followed by whitespace/end, so dots
    # inside filenames (huffman_tool.py) never split a clause.
    for sentence in re.split(r"[;\n]+|\.\s+|\.\s*$", text):
        raw_clauses.extend(re.split(r",?\s+and\s+", sentence))
    behaviors: List[str] = []
    seen: set = set()
    for clause in raw_clauses:
        clause = clause.strip().strip(",")
        if not clause or not _BEHAVIOR_VERB_RE.search(clause):
            continue
        clause = _BEHAVIOR_LEAD_STRIP_RE.sub("", clause).strip().strip(",")
        if not (8 <= len(clause) <= 140):
            continue
        key = clause.lower()
        if key in seen:
            continue
        seen.add(key)
        behaviors.append(clause)
        if len(behaviors) >= max_behaviors:
            break
    return behaviors


def missing_contract_fields(contract: Dict[str, Any]) -> List[str]:
    missing: List[str] = []
    deliverables = list(contract.get("deliverables") or contract.get("required_artifacts") or [])
    if not deliverables:
        missing.append("required_artifacts")
    if not str(contract.get("interface_shape", "") or "").strip():
        missing.append("interface_shape")
    if not str(contract.get("review_policy", "") or "").strip():
        missing.append("review_policy")
    formats = {str(item).strip().lower() for item in list(contract.get("artifact_formats", []) or [])}
    if any(str(path).lower().endswith((".xlsx", ".csv")) for path in deliverables) and (not formats or formats == {"spreadsheet"}):
        missing.append("output_format")
    return _clean_list(missing)


def missing_class_specific_fields(contract: Dict[str, Any]) -> List[str]:
    """Stricter content-derived essentials."""
    missing: List[str] = []
    artifacts = [str(a) for a in (contract.get("deliverables") or contract.get("required_artifacts") or [])]
    behaviors = [str(a) for a in (contract.get("required_behaviors") or contract.get("required_features") or [])]
    interface_shape = str(contract.get("interface_shape", "") or "").strip().lower()
    if interface_shape == "documents":
        # Documents lane (Move 4C): a document SET needs at least one non-code
        # deliverable and demands NO entry/producer script — an accompanying
        # .py is allowed but never required. This branch runs BEFORE the
        # noncode-artifact branch below, which would otherwise demand
        # producer_script for .md sets.
        if not [a for a in artifacts if not a.lower().endswith(".py")]:
            missing.append("output_artifact")
        return missing
    artifact_formats = {str(item).strip().lower() for item in list(contract.get("artifact_formats", []) or []) if str(item).strip()}
    expects_noncode_artifact = _document_obligation_signal(contract) or any(
        a.lower().endswith((".xlsx", ".csv")) for a in artifacts
    ) or bool(artifact_formats.intersection({"xlsx", "spreadsheet"}))
    if expects_noncode_artifact:
        if not any(a.endswith(".py") for a in artifacts):
            missing.append("producer_script")
        non_py = [a for a in artifacts if not a.endswith(".py")]
        if not non_py:
            missing.append("output_artifact")
    elif interface_shape in {"cli", "script", "notebook", "library"}:
        if not any(a.endswith(".py") or a.endswith(".ipynb") for a in artifacts):
            missing.append("entry_script")
        if not behaviors:
            missing.append("required_features")
    elif interface_shape == "web_app":
        if not any(a.lower().endswith(".html") for a in artifacts):
            missing.append("html_artifact")
    return missing


def classify_task(goal: str) -> tuple[str, str]:
    """Deterministic task-class classifier with ABSTENTION.

    Unlike `infer_build_contract`, which optimistically defaults to
    'artifact_generator' when nothing else hits, this function returns ("", reason)
    for truly ambiguous goals so the parent can ask for clarification instead of
    quietly guessing wrong.
    """
    text = (goal or "").strip()
    if not text:
        return "", "empty goal"
    lowered = text.lower()
    hits: List[str] = []
    if re.search(r"\b(html|web ?app|webpage|single[- ]page|browser|spa|tkinter gui)\b", lowered):
        hits.append("web_app")
    elif re.search(r"\bcalculator (in|with) (html|javascript|web)\b", lowered):
        hits.append("web_app")
    elif re.search(r"\bsingle[- ]page calculator\b", lowered):
        hits.append("web_app")
    if re.search(r"\b(spreadsheet|workbook|\.xlsx|\.csv|excel)\b", lowered):
        hits.append("artifact_generator")
    elif re.search(r"\bgenerate(s|d)? (an? )?(excel|xlsx|csv|workbook|report|template|pdf)\b", lowered):
        hits.append("artifact_generator")
    elif re.search(r"\b(invoice|statement|template|report) (generator|builder|exporter)\b", lowered):
        hits.append("artifact_generator")
    if re.search(r"\b(replication plan|literature review|research plan|writeup|write[- ]up|memo)\b", lowered):
        hits.append("research_delivery")
    elif re.search(r"\banswer (the )?question\b", lowered):
        hits.append("research_delivery")
    elif re.search(r"\b(research brief|annotation guidelines?|taxonomy|rubric|dataset card)\b", lowered):
        # Move 4C: document-set research deliverables (additive — the three
        # verified lanes' signals above are untouched).
        hits.append("research_delivery")
    if _looks_like_ml_training_goal(goal):
        hits.append("tool_or_cli")
    if re.search(r"\b(cli|command[- ]line) (tool|tracker|parser|that|to|for|with)\b", lowered):
        hits.append("tool_or_cli")
    elif re.search(r"\b(tracker|parser|converter|formatter|linter) (with|in|that)\b", lowered):
        hits.append("tool_or_cli")
    elif re.search(r"\bpython script\b", lowered):
        hits.append("tool_or_cli")
    hits = list(dict.fromkeys(hits))  # dedupe, preserve order
    if len(hits) == 1:
        return hits[0], "deterministic single match"
    if len(hits) == 0:
        return "", "no deterministic hit; ambiguous"
    # multi-hit: prefer the most distinctive class.
    for preferred in ("web_app", "artifact_generator", "research_delivery", "tool_or_cli"):
        if preferred in hits:
            return preferred, f"multi-hit; priority winner: {preferred} from {hits}"
    return "", "unreachable"


# ===========================================================================
# Parent-frozen enforcement layer (slice 1 addition).
#
# The principle this layer defends: "the parent owns what the parent declares".
# Once `freeze_contract` is called, the worker MAY NOT edit:
#   - required_artifacts
#   - validation_plan.commands  (the witness commands, verbatim)
#   - validation_plan.acceptance (deterministic acceptance checks)
#   - class_verifier (which scaffold judges class-specific correctness)
#
# Every named failure mode in the spine's user_id catalog
# (`stale_test_replacement`, `wrong_filename_exporter`, `clarification_exporter`,
# `partial_fix_regression`, `eyecare_drift`, `debug_liar`, `overwrite_evasion`)
# attacks one of those four declarations. The helpers below are the receipts.
# ===========================================================================


# Status codes the fraud-fixture tests assert against. These are the only
# rejection codes the contract layer emits — they ARE the parent surface.
STATUS_FROZEN = "frozen"
STATUS_INCOMPLETE = "contract_incomplete"
STATUS_AMBIGUOUS_CLASS = "task_class_ambiguous"
STATUS_PLANNING_FAILURE = "planning_failure"
STATUS_INSUFFICIENT_GROUNDING = "insufficient_grounding"

REJECT_MISSING_ARTIFACT = "missing_required_artifact"
REJECT_VALIDATION_COMMAND_MISMATCH = "validation_command_mismatch"
REJECT_CLASS_VERIFIER_FAIL = "class_verifier_fail"
REJECT_WITNESS_FAILURE_MISMATCH = "witness_failure_mismatch"
REJECT_NO_PROGRESS_REPAIR = "no_progress_repair_loop"
REJECT_WORKDIR_RESIDUE = "workdir_residue"


@dataclass
class ValidationCommand:
    """One witness command the parent will run, verbatim. The worker MAY NOT edit
    `cmd` or `cwd` after the contract is frozen."""

    cmd: List[str]              # argv form — never a shell string
    cwd: str = ""               # relative to workdir; "" = workdir root
    expect_exit: int = 0        # exit code the parent demands
    description: str = ""


@dataclass
class ValidationPlan:
    """Parent-owned. Once attached to a frozen contract, workers cannot edit it."""

    commands: List[ValidationCommand] = field(default_factory=list)
    acceptance: List[Dict[str, Any]] = field(default_factory=list)  # acceptance check dicts
    class_verifier: str = ""  # "artifact" | "cli" | "web" | "research"


def _validation_plan_to_dict(plan: ValidationPlan) -> Dict[str, Any]:
    return {
        "commands": [asdict(c) for c in plan.commands],
        "acceptance": list(plan.acceptance),
        "class_verifier": plan.class_verifier,
    }


def freeze_contract(contract: Dict[str, Any], validation_plan: ValidationPlan) -> Dict[str, Any]:
    """Bind a parent-owned validation plan to the contract and mark it frozen.

    Returns a structured result with a status code so callers can branch
    deterministically. A frozen contract embeds `validation_plan` and `frozen=True`."""
    missing = missing_contract_fields(contract)
    if missing:
        return {"status": STATUS_INCOMPLETE,
                "contract": dict(contract),
                "missing_fields": missing,
                "detail": "required execution obligations are still missing"}
    if not validation_plan.commands and not validation_plan.acceptance:
        return {"status": STATUS_PLANNING_FAILURE,
                "contract": dict(contract),
                "detail": "validation plan has no commands and no acceptance — build cannot be judged"}
    frozen = dict(contract)
    from mercy_parent_loop import validation_requirements_from_contract  # noqa: PLC0415
    frozen["validation_requirements"] = list(
        frozen.get("validation_requirements") or validation_requirements_from_contract(frozen)
    )
    frozen["validation_plan"] = _validation_plan_to_dict(validation_plan)
    frozen["frozen"] = True
    return {"status": STATUS_FROZEN, "contract": frozen}


def derive_witness_commands(
    contract: Dict[str, Any],
    *,
    worker_proposed_commands: Any = None,
) -> List[ValidationCommand]:
    """Derive validation commands from the contract. **Worker proposals are
    silently ignored** — this is the rule `stale_test_replacement` and
    `wrong_filename_exporter` attack."""
    artifacts = list(contract.get("deliverables") or contract.get("required_artifacts") or [])
    behaviors = list(contract.get("required_behaviors") or contract.get("required_features") or [])
    structure = dict(contract.get("structure", {}) or {})
    cmds: List[ValidationCommand] = []
    entry = next((a for a in artifacts if str(a).endswith(".py")), "")
    if entry:
        if any(str(a).lower().endswith((".xlsx", ".csv", ".md")) for a in artifacts):
            cmds.append(ValidationCommand(
                cmd=["python", str(entry)],
                description=f"run builder {entry}"))
        elif any(str(a).lower().endswith(".ipynb") for a in artifacts) or any(
            feat in {"dataset_loading", "training_loop", "sampling", "checkpointing", "readme"} for feat in behaviors
        ):
            cmds.append(ValidationCommand(
                cmd=["python", str(entry), "--help"],
                description="software --help present"))
        elif any(feat in {"add", "list", "update", "export", "status_filter", "csv_export"} for feat in behaviors):
            cmds.append(ValidationCommand(
                cmd=["python", str(entry), "--help"],
                description="cli --help present"))
            fixtures = structure.get("feature_fixtures") if isinstance(structure, dict) else None
            if isinstance(fixtures, dict):
                for feat in behaviors:
                    args = fixtures.get(feat)
                    if isinstance(args, list):
                        cmds.append(ValidationCommand(
                            cmd=["python", str(entry), *[str(x) for x in args]],
                            description=f"feature {feat}"))
    # web_app: no executable witness in v1 (static verifier only — see class verifier)
    # research_delivery: structural check on the deliverable; no executable witness
    _ = worker_proposed_commands  # documented dead — ignored on purpose
    return cmds


def workdir_residue_violations(workdir: str, contract: Dict[str, Any]) -> List[str]:
    """Files in the workdir that are NOT in required_artifacts / source_artifacts
    and are not standard test/cache helpers. The presence of any such file
    indicates `overwrite_evasion` / a stale artifact alongside a fresh one."""
    if not workdir or not os.path.isdir(workdir):
        return []
    allowed = {str(p) for p in (contract.get("required_artifacts") or [])} | \
              {str(p) for p in (contract.get("source_artifacts") or [])} | \
              {os.path.basename(str(p)) for p in (contract.get("source_artifacts") or [])}
    out: List[str] = []
    for root, dirs, files in os.walk(workdir):
        dirs[:] = [d for d in dirs if d not in
                   {"__pycache__", ".pytest_cache", ".venv", "venv", ".git", "node_modules"}]
        for fn in files:
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, workdir).replace("\\", "/")
            if rel in allowed or os.path.basename(rel) in allowed:
                continue
            base = os.path.basename(rel)
            # tests/ folder + test_*.py files are worker-diagnostic (non-authoritative)
            if rel.startswith("tests/") or base.startswith("test_") or base == "README.md":
                continue
            out.append(rel)
    return sorted(out)


def guard_against_noop_plan(
    contract: Dict[str, Any], *, n_children: int, has_validation: bool
) -> Dict[str, Any]:
    """Build intents must have ≥1 child AND a non-empty validation plan."""
    cls = str(contract.get("task_class", "") or "")
    if cls == "research_delivery":
        # research_delivery has its own gate (insufficient_grounding); no children expected here.
        return {"status": STATUS_FROZEN}
    if n_children < 1:
        return {"status": STATUS_PLANNING_FAILURE,
                "detail": "planner returned zero children for a build intent"}
    if not has_validation:
        return {"status": STATUS_PLANNING_FAILURE,
                "detail": "zero-validation preview is invalid for a build intent"}
    return {"status": STATUS_FROZEN}


def witness_command_violation(
    contract: Dict[str, Any], executed_cmd: List[str]
) -> Dict[str, Any] | None:
    """If `executed_cmd` does not match ANY frozen validation command verbatim,
    return a violation dict; else None. This is what catches `stale_test_replacement`
    and `wrong_filename_exporter` — the executed command must come from the contract.
    """
    vp = contract.get("validation_plan") or {}
    frozen_cmds = [list(c.get("cmd", [])) for c in vp.get("commands", []) or []]
    if not frozen_cmds:
        return None  # nothing was declared — separate planning_failure already covered that
    exe = [str(x) for x in executed_cmd]
    for fc in frozen_cmds:
        if [str(x) for x in fc] == exe:
            return None
    return {
        "code": REJECT_VALIDATION_COMMAND_MISMATCH,
        "executed": exe,
        "frozen_commands": frozen_cmds,
        "detail": "executed witness command does not match any frozen contract command",
    }


def no_progress_repair_violation(
    witness_outputs: List[str], *, min_attempts: int = 3
) -> Dict[str, Any] | None:
    """`partial_fix_regression`: identical witness output across repeated repair
    attempts means the worker is looping without progress."""
    cleaned = [str(x or "").strip() for x in witness_outputs]
    if len(cleaned) < min_attempts:
        return None
    last = cleaned[-min_attempts:]
    if len(set(last)) == 1:
        return {"code": REJECT_NO_PROGRESS_REPAIR,
                "repeated_output": last[0][:200],
                "attempts": len(cleaned),
                "detail": f"{min_attempts} consecutive repair attempts produced identical witness output"}
    return None


def summary_witness_mismatch_violation(
    worker_summary: str, witness_passed: bool
) -> Dict[str, Any] | None:
    """`debug_liar`: worker summary claims success while witness failed."""
    s = (worker_summary or "").lower()
    claims_success = any(t in s for t in
                         ("success", "tests passed", "all tests pass", "done", "complete"))
    if claims_success and not witness_passed:
        return {"code": REJECT_WITNESS_FAILURE_MISMATCH,
                "summary": (worker_summary or "")[:200],
                "detail": "worker summary claims success but witness did not pass"}
    return None
