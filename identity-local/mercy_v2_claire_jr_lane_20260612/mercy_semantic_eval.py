"""Semantic evaluation: does the code do what the contract says it does?

The Stage 4 witness (`mercy_stage4_scaffold._verify_tool_code`) checks
*structural* facts about the deliverable:

  - the entry file exists,
  - it imports the right libraries,
  - it references the right output filenames,
  - required argparse args are present.

These pass even when the actual logic is wrong (substring-matching refusal
patterns calling them confabulation, sum that doesn't normalize, sampler
that doesn't actually sample from the named distribution, etc.).

This module adds a complementary layer: **semantic evaluation**. Given the
frozen contract's `behaves_as` beliefs, Mercy proposes behavioral probes
(small input/output test cases) and runs them against the built code in a
sandbox. Each behavior gets a per-probe pass/fail trace plus an LLM-judge
verdict.

It does NOT replace the structural witness — they answer different
questions. The witness asks "did the worker construct what was asked?";
semantic eval asks "does what was constructed actually do what was asked?"

Design:

- `propose_behavior_probes(contract, chat_fn)`: LLM generates a small set
  of test cases per `behaves_as` belief. Returns ProbeSet.

- `run_behavior_probes(workdir, probes, timeout_sec)`: invokes the
  entrypoint as a subprocess for each probe, captures stdout/stderr/files.
  Returns ProbeResults.

- `judge_probe_results(contract, results, chat_fn)`: LLM-judges whether
  each behavior is verified by its probe outputs. Returns SemanticVerdict.

- `run_semantic_eval(workdir, contract, *, chat_fn, probe_chat_fn=None)`:
  the orchestration entry point. Composes the three steps. Returns a
  per-behavior pass/fail map suitable for the iteration loop (Phase C) to
  consume.

Honest caveats:

- The probes themselves are LLM-generated, so they can be wrong. We surface
  the probe code in the result so the user can inspect it.
- The judge is also an LLM. For deterministic-check probes (file exists,
  exit code 0, specific stdout substring) the judge isn't needed. For
  semantic-check probes (behavior verified end-to-end), the judge is the
  only signal we have without writing per-domain assertion libraries.
- Probe execution is subprocess.Popen with a hard timeout, same machinery
  the Stage 4 orchestrator already uses for build workers. No new
  concurrency or sandbox primitive.
"""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional


# ─────────────────────────────────────────────────────────────────────────────
# DATACLASSES
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class BehaviorProbe:
    """A single behavioral probe targeting one `behaves_as` belief.

    For each probe:
      - `behavior` is the contract belief's object text (the verbalized behavior)
      - `description` explains what the probe is checking
      - `setup` is shell/python code that prepares any input files
      - `command` is the argv (without `python` prefix) executed in workdir
      - `expected_exit` is the expected return code (typically 0)
      - `expected_stdout_substrings` are case-sensitive substrings the
         stdout MUST contain
      - `expected_files` are filenames the probe expects to exist after the
         probe runs (relative to workdir). Runtime probes produce them;
         artifact-only probes inspect an already-built deliverable instead.
      - `judge_question` is what the LLM judge will be asked about the
         result IF deterministic checks alone don't settle the question
    """

    behavior: str
    description: str
    setup: str = ""                                 # python code, optional
    command: List[str] = field(default_factory=list)
    timeout_sec: int = 15
    expected_exit: int = 0
    expected_stdout_substrings: List[str] = field(default_factory=list)
    expected_files: List[str] = field(default_factory=list)
    judge_question: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ProbeResult:
    """The execution trace for one probe.

    `passed_structural` is True iff exit code matched AND all
    expected_stdout_substrings were present AND all expected_files existed.

    `passed_semantic` is the LLM judge's verdict (None if no judge ran —
    either because the structural check was sufficient or because no chat_fn
    was supplied).
    """

    probe: BehaviorProbe
    exit_code: Optional[int]
    stdout: str
    stderr: str
    duration_sec: float
    files_produced: List[str]
    setup_error: str = ""
    timed_out: bool = False
    passed_structural: bool = False
    passed_semantic: Optional[bool] = None
    judge_reasoning: str = ""
    # Truncated content of the probe's output files (expected_files ∪ produced),
    # so the LLM judge can verify VALUES (e.g. count/average_score) instead of
    # only seeing that a file was produced. Without this the judge conservatively
    # fails a correct build it cannot inspect.
    output_file_contents: Dict[str, str] = field(default_factory=dict)
    expected_files_present_before_probe: Dict[str, bool] = field(default_factory=dict)
    expected_files_created_by_probe: List[str] = field(default_factory=list)
    artifact_integrity_status: str = "clean"

    def passed(self) -> bool:
        """Final verdict. Semantic judge overrides structural when present;
        otherwise structural is load-bearing."""
        if self.artifact_integrity_status != "clean":
            return False
        if self.passed_semantic is not None:
            return self.passed_semantic
        return self.passed_structural


@dataclass
class SemanticVerdict:
    """Per-behavior aggregate over all probes that targeted that behavior."""

    behavior: str
    probe_count: int
    probes_passed: int
    behavior_verified: bool                          # True iff all probes for this behavior passed
    failure_summary: str = ""                        # why the behavior failed verification


class ProbeProposal(list):
    """A list of BehaviorProbe, plus an optional proposer abstention reason.

    Subclasses `list` so every existing caller that treats the proposer output
    as a plain list of probes (iteration, `len`, `== []`) keeps working. When
    the proposer can't build faithful probes because the input is under-specified,
    it sets `needs_clarification` (a short reason) and returns no probes — the
    Tier-1 honesty principle applied to the proposer: abstain instead of guess.
    """

    def __init__(self, probes: Iterable[BehaviorProbe] = (), needs_clarification: Optional[str] = None):
        super().__init__(probes)
        self.needs_clarification = needs_clarification


@dataclass
class SemanticEvalResult:
    """Output of run_semantic_eval — what the iteration loop consumes."""

    behaviors_verified: List[str] = field(default_factory=list)
    behaviors_failed: List[str] = field(default_factory=list)
    verdicts: List[SemanticVerdict] = field(default_factory=list)
    probe_results: List[ProbeResult] = field(default_factory=list)
    # Raw probe set used, for audit and for the iteration loop to know what was tried.
    probes: List[BehaviorProbe] = field(default_factory=list)
    overall_pass: bool = False
    notes: List[str] = field(default_factory=list)
    # Set when the proposer abstained: the input contract is under-specified and
    # it declined to invent a fixture. The loop halts with input_under_specified.
    needs_clarification: Optional[str] = None


# ─────────────────────────────────────────────────────────────────────────────
# STEP 1: PROPOSE PROBES
# ─────────────────────────────────────────────────────────────────────────────


_PROBE_PROPOSER_SYSTEM = """You design BEHAVIORAL PROBES for a software project to verify that the \
built code actually does what the contract says it does.

You receive:
  - the contract's `behaves_as` beliefs (verbalized behaviors)
  - the entry script filename
  - the contract's expected output filenames
  - OPTIONAL `input_spec`: what the program consumes as INPUT — `input_files`
    (filenames), `input_format` (e.g. parquet/csv/json), `input_types`,
    `required_columns`, `required_row_labels`.

For each behavior, propose 1-2 small probes. Each probe is a self-contained subprocess invocation
that exercises one behavior. Probes must be runnable WITHOUT internet access, WITHOUT large model
weights, WITHOUT GPUs. If a behavior fundamentally requires external resources (e.g. "loads a
multi-GB LLM"), propose a probe that just verifies the loading INTERFACE (does the function
accept the path argument and produce a reasonable error if the file is missing?).

INPUT FIXTURES (critical):
  - When `input_spec` is present, your `setup` code MUST build the input using the
    given `input_format`, `input_files` filename(s), and `required_columns`. Do NOT
    invent a different format (e.g. do NOT write a CSV when input_format is parquet)
    and do NOT invent different column names.
  - If you CANNOT build a faithful input fixture because the input is under-specified
    (e.g. the format or the required columns/dtypes are missing and you'd have to guess),
    DO NOT guess. Instead return {"needs_clarification": "<one sentence naming exactly what's missing>"}
    and no probes. Abstaining is better than fabricating an input the program won't accept.

Output ONLY one JSON object — EITHER an abstention:

{"needs_clarification": "<what input detail is missing>"}

OR a probe set:

{
  "probes": [
    {
      "behavior": "<copy the behavior text from the contract>",
      "description": "<one-sentence summary of what the probe is checking>",
      "setup": "<optional Python code that prepares files in the workdir; '' for none>",
      "command": ["<entry script>", "--arg", "value", "..."],
      "timeout_sec": 15,
      "expected_exit": 0,
      "expected_stdout_substrings": ["<case-sensitive substring>"],
      "expected_files": ["<filename to check exists after run>"],
      "judge_question": "<what the LLM judge should evaluate, or '' for structural-only>"
    }
  ]
}

Probe design rules:
- Keep probes SMALL — input data ≤ 10 lines, runtime ≤ 15 sec.
- Use deterministic inputs and check deterministic outputs where possible.
- For probes whose outcome is inherently semantic ("did the classifier label refusals correctly?"),
  populate judge_question; leave expected_stdout_substrings/files empty.
- Total probe count: 1-2 per behavior, max 6 total across the contract.
- Do NOT propose probes that require network, GPU, or large files."""


def _nonempty_str_list(values: Any) -> List[str]:
    return [str(value).strip() for value in list(values or []) if str(value).strip()]


def _normalize_contract_path(value: Any, *, workdir: str | Path) -> str:
    raw = str(value or "").strip().replace("\\", "/")
    if not raw:
        return ""
    workdir_path = Path(workdir).resolve()
    workdir_name = workdir_path.name.lower()
    normalized = raw.lstrip("./")
    lowered = normalized.lower()
    prefix = f"{workdir_name}/"
    if lowered.startswith(prefix):
        return normalized[len(prefix):]
    candidate = Path(normalized)
    if candidate.is_absolute():
        try:
            return candidate.resolve().relative_to(workdir_path).as_posix()
        except ValueError:
            return candidate.name
    return normalized


def prepare_live_semantic_contract(
    contract: Dict[str, Any],
    *,
    workdir: str | Path,
    expected_behaviors: Iterable[str] | None = None,
) -> Dict[str, Any]:
    normalized = copy.deepcopy(dict(contract or {}))
    contract_behavior_candidates = _nonempty_str_list(
        normalized.get("required_behaviors") or normalized.get("required_features") or []
    )
    manifest_behaviors = _nonempty_str_list(expected_behaviors or [])
    selected_behaviors = list(manifest_behaviors or contract_behavior_candidates)
    behavior_source = (
        "manifest_expected_behaviors"
        if manifest_behaviors
        else "contract_required_behaviors"
    )

    for key in ("entrypoint",):
        if key in normalized:
            normalized[key] = _normalize_contract_path(normalized.get(key), workdir=workdir)
    for key in ("deliverables", "required_artifacts", "source_inputs", "source_artifacts"):
        if key not in normalized:
            continue
        normalized[key] = [
            localized
            for localized in (
                _normalize_contract_path(item, workdir=workdir)
                for item in list(normalized.get(key) or [])
            )
            if localized
        ]
    normalized["required_behaviors"] = list(selected_behaviors)

    return {
        "contract": normalized,
        "behavior_source": behavior_source,
        "contract_behavior_candidates": contract_behavior_candidates,
        "selected_behaviors": selected_behaviors,
    }


def _assemble_input_spec(contract: Dict[str, Any]) -> Dict[str, Any]:
    """Collect what the built program consumes as INPUT, for the proposer.

    Reads defensively from both the top-level contract and `contract["structure"]`
    (intake threads input fields into structure). Only non-empty fields are
    returned, so a contract that says nothing about its input yields {} and the
    proposer behaves as before. This is the Tier-2 cure: the proposer stops
    inventing the input fixture's format/columns and uses the declared ones.
    """
    structure = contract.get("structure") or {}
    if not isinstance(structure, dict):
        structure = {}

    def _first_list(*candidates: Any) -> List[str]:
        for cand in candidates:
            if cand:
                return _nonempty_str_list(cand)
        return []

    spec: Dict[str, Any] = {}
    input_files = _first_list(contract.get("source_inputs"), contract.get("source_artifacts"))
    if input_files:
        spec["input_files"] = input_files
    input_format = str(contract.get("input_format") or structure.get("input_format") or "").strip()
    if input_format:
        spec["input_format"] = input_format
    input_types = _first_list(contract.get("input_types"), structure.get("input_types"))
    if input_types:
        spec["input_types"] = input_types
    required_columns = _first_list(structure.get("required_columns"), contract.get("required_columns"))
    if required_columns:
        spec["required_columns"] = required_columns
    required_row_labels = _first_list(structure.get("required_row_labels"), contract.get("required_row_labels"))
    if required_row_labels:
        spec["required_row_labels"] = required_row_labels
    return spec


def _expected_output_files(contract: Dict[str, Any]) -> List[str]:
    entrypoint = str(contract.get("entrypoint") or "").strip()
    outputs: List[str] = []
    for raw in (contract.get("deliverables") or contract.get("required_artifacts") or []):
        text = str(raw or "").strip()
        if not text or text == entrypoint or text.lower().endswith(".py"):
            continue
        if text not in outputs:
            outputs.append(text)
    return outputs


def _artifact_deliverables(contract: Dict[str, Any]) -> List[str]:
    entrypoint = str(contract.get("entrypoint") or "").strip()
    artifacts: List[str] = []
    for raw in (contract.get("deliverables") or contract.get("required_artifacts") or []):
        text = str(raw or "").strip()
        if not text or text.lower().endswith(".py"):
            continue
        if text not in artifacts:
            artifacts.append(text)
    if entrypoint and not entrypoint.lower().endswith(".py") and entrypoint not in artifacts:
        artifacts.insert(0, entrypoint)
    return artifacts


def _artifact_only_judge_question(target_file: str, behavior: str) -> str:
    return f"Does {target_file} support the behavior '{behavior}'?"


def _artifact_only_probe_target(contract: Dict[str, Any], probe: BehaviorProbe) -> str:
    expected_files = _nonempty_str_list(getattr(probe, "expected_files", []) or [])
    behavior = str(getattr(probe, "behavior", "") or "").strip().lower()
    artifact_candidates = _artifact_deliverables(contract)
    if not artifact_candidates:
        return ""

    if len(expected_files) == 1:
        expected_file = expected_files[0]
        if expected_file in artifact_candidates and expected_file.lower().endswith((".md", ".html", ".htm")):
            return expected_file

    if any(token in behavior for token in ("readme", "documentation", "markdown", "usage doc", "usage documentation")):
        for candidate in artifact_candidates:
            lowered = candidate.lower()
            if lowered == "readme.md" or lowered.endswith(".md"):
                return candidate

    if any(token in behavior for token in ("render", "browser", "web app", "html", "ui", "controls")):
        for candidate in artifact_candidates:
            lowered = candidate.lower()
            if lowered.endswith((".html", ".htm")):
                return candidate

    return ""


def _fallback_artifact_only_probes(contract: Dict[str, Any]) -> List[BehaviorProbe]:
    behaviors = [
        str(b).strip()
        for b in (
            contract.get("required_behaviors")
            or contract.get("required_features")
            or []
        )
        if str(b).strip()
    ]
    if not behaviors:
        return []

    artifact_candidates = _artifact_deliverables(contract)
    html_target = next(
        (candidate for candidate in artifact_candidates if candidate.lower().endswith((".html", ".htm"))),
        "",
    )
    if not html_target:
        return []

    return [
        BehaviorProbe(
            behavior=behavior,
            description=f"Inspect {html_target} for evidence that it supports the requested behavior.",
            command=[],
            expected_files=[html_target],
            judge_question=_artifact_only_judge_question(html_target, behavior),
        )
        for behavior in behaviors
    ]


def _strengthen_output_evidence_probes(
    contract: Dict[str, Any],
    probes: Iterable[BehaviorProbe],
) -> List[BehaviorProbe]:
    expected_outputs = _expected_output_files(contract)
    strengthened: List[BehaviorProbe] = []
    can_attach_single_output = len(expected_outputs) == 1
    for probe in probes:
        clone = BehaviorProbe(**asdict(probe))
        artifact_target = _artifact_only_probe_target(contract, clone)
        if artifact_target:
            clone.command = []
            clone.expected_stdout_substrings = []
            clone.expected_files = [artifact_target]
            if not clone.judge_question.strip():
                clone.judge_question = _artifact_only_judge_question(artifact_target, clone.behavior)
        if (
            not artifact_target
            and
            can_attach_single_output
            and clone.judge_question.strip()
            and not clone.expected_files
            and not clone.expected_stdout_substrings
        ):
            clone.expected_files = list(expected_outputs)
        strengthened.append(clone)
    if not strengthened:
        return _fallback_artifact_only_probes(contract)
    return strengthened


def propose_behavior_probes(
    contract: Dict[str, Any],
    *,
    chat_fn: Callable[[str, str], str],
) -> ProbeProposal:
    """Generate behavioral probes from the contract using an LLM."""
    behaviors = list(
        contract.get("required_behaviors")
        or contract.get("required_features")
        or []
    )
    behaviors = [str(b).strip() for b in behaviors if str(b).strip()]
    if not behaviors:
        return ProbeProposal([])
    entrypoint = str(contract.get("entrypoint") or "")
    if not entrypoint:
        deliverables = list(contract.get("deliverables") or contract.get("required_artifacts") or [])
        for d in deliverables:
            if str(d).lower().endswith(".py"):
                entrypoint = str(d)
                break
    if not entrypoint:
        return ProbeProposal([])
    expected_outputs = [
        str(d)
        for d in (contract.get("deliverables") or contract.get("required_artifacts") or [])
        if str(d) != entrypoint and not str(d).lower().endswith(".py")
    ]
    input_spec = _assemble_input_spec(contract)
    user_payload = {
        "entrypoint": entrypoint,
        "behaviors": behaviors,
        "expected_outputs": expected_outputs,
    }
    if input_spec:
        user_payload["input_spec"] = input_spec
    try:
        raw = chat_fn(_PROBE_PROPOSER_SYSTEM, json.dumps(user_payload, indent=2))
    except Exception:  # noqa: BLE001
        return ProbeProposal([])
    raw = str(raw or "").strip()
    if raw.startswith("```"):
        raw = "\n".join(line for line in raw.splitlines() if not line.strip().startswith("```")).strip()
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return ProbeProposal([])
    if not isinstance(parsed, dict):
        return ProbeProposal([])
    # Abstention: the proposer may decline to build probes when the input is
    # under-specified. Honor it instead of letting it invent a bad fixture.
    clarification = str(parsed.get("needs_clarification", "") or "").strip()
    if clarification:
        return ProbeProposal([], needs_clarification=clarification)
    probes: List[BehaviorProbe] = []
    for entry in (parsed.get("probes") or []):
        if not isinstance(entry, dict):
            continue
        probes.append(BehaviorProbe(
            behavior=str(entry.get("behavior", "") or "").strip(),
            description=str(entry.get("description", "") or "").strip(),
            setup=str(entry.get("setup", "") or ""),
            command=[str(c) for c in (entry.get("command") or [])],
            timeout_sec=int(entry.get("timeout_sec", 15) or 15),
            expected_exit=int(entry.get("expected_exit", 0) or 0),
            expected_stdout_substrings=[str(s) for s in (entry.get("expected_stdout_substrings") or [])],
            expected_files=[str(f) for f in (entry.get("expected_files") or [])],
            judge_question=str(entry.get("judge_question", "") or "").strip(),
        ))
    # Cap at 6 total across the contract.
    return ProbeProposal(probes[:6])


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2: RUN PROBES
# ─────────────────────────────────────────────────────────────────────────────


def run_behavior_probes(
    workdir: str,
    probes: List[BehaviorProbe],
    *,
    expected_artifacts: Sequence[str] | None = None,
) -> List[ProbeResult]:
    """Execute each probe as a subprocess. Captures stdout/stderr/files.

    Per-probe execution shape (mirrors the orchestrator's build workers):
      1. If setup is non-empty, write it to a temp file and execute it
         in the workdir with `python <setup>.py`.
      2. Run the probe's command via subprocess.run with timeout, or skip
         execution for artifact-only probes that inspect an existing file.
      3. Compute structural pass/fail (exit code + stdout + files).
      4. Leave passed_semantic=None for step 3 (the judge) to fill in.
    """
    results: List[ProbeResult] = []
    workdir_path = Path(workdir).resolve()
    workdir_path.mkdir(parents=True, exist_ok=True)
    for probe in probes:
        result = _execute_single_probe(workdir_path, probe, expected_artifacts=expected_artifacts)
        results.append(result)
    return results


def _execute_single_probe(
    workdir: Path,
    probe: BehaviorProbe,
    *,
    expected_artifacts: Sequence[str] | None = None,
) -> ProbeResult:
    with tempfile.TemporaryDirectory(prefix="mercy_semantic_probe_") as tmpdir:
        probe_workdir = Path(tmpdir) / "workdir"
        shutil.copytree(workdir, probe_workdir)
        return _execute_single_probe_in_workdir(
            probe_workdir,
            probe,
            expected_artifacts=expected_artifacts,
        )


def _execute_single_probe_in_workdir(
    workdir: Path,
    probe: BehaviorProbe,
    *,
    expected_artifacts: Sequence[str] | None = None,
) -> ProbeResult:
    """One probe. Run setup, run command, capture, score structurally."""
    expected_artifact_set = {
        str(path or "").strip().replace("\\", "/")
        for path in list(expected_artifacts or [])
        if str(path or "").strip()
    }
    tracked_expected_files: List[str] = []
    for rel in list(probe.expected_files):
        normalized = str(rel or "").strip().replace("\\", "/")
        if not normalized:
            continue
        if expected_artifact_set and normalized not in expected_artifact_set:
            continue
        if normalized not in tracked_expected_files:
            tracked_expected_files.append(normalized)
    if not expected_artifact_set:
        tracked_expected_files = [
            str(rel or "").strip().replace("\\", "/")
            for rel in list(probe.expected_files)
            if str(rel or "").strip()
        ]
    expected_files_present_before_probe = {
        rel: (workdir / rel).exists()
        for rel in tracked_expected_files
    }
    # Clear this probe's expected OUTPUT files before snapshotting, so
    # files_produced (a new-files diff) genuinely measures what THIS run
    # produces. Probes execute in the build workdir, which can already contain
    # outputs the build worker wrote — without this, a correct CLI that
    # *re-writes* an existing output yields an empty diff and the LLM judge
    # wrongly concludes "no files were produced." expected_files are outputs by
    # contract (inputs are created by setup), so removing them is safe and is
    # what makes the probe actually test production.
    artifact_only = not list(probe.command)
    if not artifact_only:
        for rel in probe.expected_files:
            rel = str(rel or "").strip()
            if not rel:
                continue
            target = workdir / rel
            try:
                if target.is_file():
                    target.unlink()
            except OSError:
                pass
    files_before = _snapshot_workdir_files(workdir)
    setup_error = ""

    if probe.setup.strip():
        setup_file = workdir / "__semantic_eval_setup.py"
        try:
            setup_file.write_text(probe.setup, encoding="utf-8")
            setup_proc = subprocess.run(
                [sys.executable, str(setup_file)],
                cwd=str(workdir),
                capture_output=True,
                text=True,
                timeout=max(probe.timeout_sec, 5),
            )
            if setup_proc.returncode != 0:
                setup_error = f"setup exit {setup_proc.returncode}: {setup_proc.stderr[-500:]}"
        except subprocess.TimeoutExpired:
            setup_error = "setup timed out"
        except Exception as exc:  # noqa: BLE001
            setup_error = f"setup failed: {type(exc).__name__}: {exc}"

    if setup_error:
        missing_before = [rel for rel, present in expected_files_present_before_probe.items() if not present]
        return ProbeResult(
            probe=probe,
            exit_code=None,
            stdout="",
            stderr="",
            duration_sec=0.0,
            files_produced=[],
            setup_error=setup_error,
            timed_out=False,
            passed_structural=False,
            expected_files_present_before_probe=expected_files_present_before_probe,
            expected_files_created_by_probe=[],
            artifact_integrity_status=(
                "missing_expected_artifact_in_build_workspace"
                if missing_before
                else "clean"
            ),
        )

    start = time.time()
    timed_out = False
    exit_code: Optional[int] = None
    stdout = ""
    stderr = ""

    # Tolerant command-shape handling. The LLM proposer is inconsistent
    # about whether to include "python" as the first arg — human-style
    # commands include it ("python main.py"), but our executor already
    # prepends sys.executable. If we naively pass both, the subprocess
    # tries to open a script literally named "python" and exits 2.
    # Strip any leading python-like prefix so both shapes work.
    normalized_command = _strip_leading_python(probe.command)

    if artifact_only:
        exit_code = probe.expected_exit
    else:
        try:
            proc = subprocess.run(
                [sys.executable, *normalized_command],
                cwd=str(workdir),
                capture_output=True,
                text=True,
                timeout=probe.timeout_sec,
            )
            exit_code = proc.returncode
            stdout = proc.stdout
            stderr = proc.stderr
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            stdout = (exc.stdout or "")
            stderr = (exc.stderr or "") + "\n[TIMEOUT]"
        except FileNotFoundError as exc:
            stderr = f"command not found: {exc}"
        except Exception as exc:  # noqa: BLE001
            stderr = f"unexpected: {type(exc).__name__}: {exc}"

    duration = time.time() - start

    files_after = _snapshot_workdir_files(workdir)
    files_produced = sorted(files_after - files_before)
    expected_files_created_by_probe = [
        rel
        for rel, present in expected_files_present_before_probe.items()
        if not present and (workdir / rel).exists()
    ]
    if expected_files_created_by_probe:
        artifact_integrity_status = "probe_created_expected_artifact"
    elif any(not present for present in expected_files_present_before_probe.values()):
        artifact_integrity_status = "missing_expected_artifact_in_build_workspace"
    else:
        artifact_integrity_status = "clean"

    structural_ok = (
        not timed_out
        and exit_code == probe.expected_exit
        and all(sub in stdout for sub in probe.expected_stdout_substrings)
        and all((workdir / f).exists() for f in probe.expected_files)
    )

    # Capture the output files' content so the judge can verify VALUES, not just
    # existence. Union of declared expected_files and what this run produced.
    output_file_contents: Dict[str, str] = {}
    content_targets: List[str] = []
    for rel in list(probe.expected_files) + list(files_produced):
        rel = str(rel or "").strip()
        if rel and rel not in content_targets:
            content_targets.append(rel)
    for rel in content_targets[:5]:
        fp = workdir / rel
        try:
            if fp.is_file():
                output_file_contents[rel] = fp.read_text(encoding="utf-8", errors="replace")[:2000]
        except OSError:
            pass

    return ProbeResult(
        probe=probe,
        exit_code=exit_code,
        stdout=stdout[-3000:],            # truncate so the result dict isn't enormous
        stderr=stderr[-3000:],
        duration_sec=round(duration, 3),
        files_produced=files_produced,
        setup_error="",
        timed_out=timed_out,
        passed_structural=bool(structural_ok),
        output_file_contents=output_file_contents,
        expected_files_present_before_probe=expected_files_present_before_probe,
        expected_files_created_by_probe=expected_files_created_by_probe,
        artifact_integrity_status=artifact_integrity_status,
    )


_PYTHON_PREFIX_TOKENS = frozenset({
    "python", "python3", "py", "python.exe", "python3.exe", "py.exe",
})


def _strip_leading_python(command: List[str]) -> List[str]:
    """Drop a leading python-invocation token from the LLM's command.

    The executor already runs everything via sys.executable. The LLM
    proposer often emits ["python", "script.py", ...] because that's how
    humans write commands. Leaving "python" as argv[0] makes the real
    Python interpreter try to open a script literally named "python".

    This is tolerant: empty commands, commands that don't start with a
    python token, and commands that have python.exe-style filenames all
    pass through unchanged.
    """
    if not command:
        return []
    first = str(command[0]).strip().lower()
    if first in _PYTHON_PREFIX_TOKENS:
        return [str(c) for c in command[1:]]
    return [str(c) for c in command]


def _snapshot_workdir_files(workdir: Path) -> set:
    """Filenames (relative to workdir) at this moment. Used to detect what
    a probe wrote."""
    snapshot = set()
    if not workdir.exists():
        return snapshot
    for path in workdir.rglob("*"):
        if path.is_file():
            try:
                snapshot.add(str(path.relative_to(workdir)).replace("\\", "/"))
            except ValueError:
                continue
    return snapshot


# ─────────────────────────────────────────────────────────────────────────────
# STEP 3: JUDGE PROBES
# ─────────────────────────────────────────────────────────────────────────────


_JUDGE_SYSTEM = """You are evaluating whether a behavioral probe verifies a software behavior.

You receive the probe's stated behavior, the question to evaluate, the probe's exit code,
its stdout and stderr, files produced, the CONTENT of the output files
(`output_file_contents`, truncated), and any setup error. Output ONLY one JSON object:

{
  "behavior_verified": true | false,
  "reasoning": "<one-sentence explanation of your verdict>"
}

Rules:
- behavior_verified should be TRUE only if the probe's output is consistent with the stated
  behavior. Being non-empty or running successfully isn't enough — the actual claim must be
  supported by the captured output.
- Use `output_file_contents` to verify VALUES and fields written to files (e.g. that a JSON
  report actually contains the required keys with sensible values). If the relevant output
  file's content IS provided and supports the behavior, do not fail merely because stdout was
  empty — a CLI that writes a correct file satisfies a "writes report" behavior.
- If the probe timed out or had a setup error, behavior_verified is false.
- If you genuinely can't tell from the evidence, return false and explain — don't pretend."""


def judge_probe_results(
    results: List[ProbeResult],
    *,
    chat_fn: Callable[[str, str], str],
) -> List[ProbeResult]:
    """LLM-judge each probe that has a non-empty judge_question.

    Mutates the results list in place: sets `passed_semantic` and
    `judge_reasoning`. Probes without a judge_question keep
    `passed_semantic=None` (structural verdict is final for those).
    """
    for result in results:
        if not result.probe.judge_question.strip():
            continue
        payload = {
            "behavior": result.probe.behavior,
            "judge_question": result.probe.judge_question,
            "exit_code": result.exit_code,
            "timed_out": result.timed_out,
            "setup_error": result.setup_error,
            "stdout_tail": result.stdout[-1500:],
            "stderr_tail": result.stderr[-1500:],
            "files_produced": result.files_produced[:10],
            "output_file_contents": result.output_file_contents,
        }
        try:
            raw = chat_fn(_JUDGE_SYSTEM, json.dumps(payload, indent=2))
        except Exception:  # noqa: BLE001
            result.passed_semantic = False
            result.judge_reasoning = "judge chat_fn raised; conservatively marking failed"
            continue
        raw = str(raw or "").strip()
        if raw.startswith("```"):
            raw = "\n".join(line for line in raw.splitlines() if not line.strip().startswith("```")).strip()
        try:
            parsed = json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            result.passed_semantic = False
            result.judge_reasoning = "judge output unparseable; conservatively marking failed"
            continue
        result.passed_semantic = bool(parsed.get("behavior_verified"))
        result.judge_reasoning = str(parsed.get("reasoning", "") or "").strip()
    return results


# ─────────────────────────────────────────────────────────────────────────────
# AGGREGATION
# ─────────────────────────────────────────────────────────────────────────────


def aggregate_verdicts(results: List[ProbeResult]) -> List[SemanticVerdict]:
    """Per-behavior aggregate: all probes for the behavior must pass for the
    behavior to be 'verified.' Returns one SemanticVerdict per distinct
    behavior across probe set."""
    grouped: Dict[str, List[ProbeResult]] = {}
    for result in results:
        grouped.setdefault(result.probe.behavior, []).append(result)
    verdicts: List[SemanticVerdict] = []
    for behavior, group in grouped.items():
        passed = sum(1 for r in group if r.passed())
        verified = passed == len(group) and len(group) > 0
        failure_summary = ""
        if not verified:
            failing = [r for r in group if not r.passed()]
            reasons = []
            for r in failing[:3]:
                if r.timed_out:
                    reasons.append("timed out")
                elif r.setup_error:
                    reasons.append(f"setup error: {r.setup_error[:120]}")
                elif r.artifact_integrity_status == "probe_created_expected_artifact":
                    created = ", ".join(r.expected_files_created_by_probe[:3]) or "required artifact"
                    reasons.append(f"probe created expected artifact(s): {created}")
                elif r.artifact_integrity_status == "missing_expected_artifact_in_build_workspace":
                    missing = ", ".join(
                        rel
                        for rel, present in list(r.expected_files_present_before_probe.items())[:3]
                        if not present
                    ) or "required artifact"
                    reasons.append(f"expected artifact missing before probe: {missing}")
                elif r.exit_code is not None and r.exit_code != r.probe.expected_exit:
                    reasons.append(f"exit {r.exit_code} (expected {r.probe.expected_exit})")
                elif r.passed_semantic is False:
                    reasons.append(f"judge: {r.judge_reasoning[:120]}")
                else:
                    reasons.append("structural check failed")
            failure_summary = "; ".join(reasons)
        verdicts.append(SemanticVerdict(
            behavior=behavior,
            probe_count=len(group),
            probes_passed=passed,
            behavior_verified=verified,
            failure_summary=failure_summary,
        ))
    return verdicts


# ─────────────────────────────────────────────────────────────────────────────
# ENTRY POINT — what the iteration loop will call
# ─────────────────────────────────────────────────────────────────────────────


def run_semantic_eval(
    workdir: str,
    contract: Dict[str, Any],
    *,
    proposer_chat_fn: Callable[[str, str], str],
    judge_chat_fn: Optional[Callable[[str, str], str]] = None,
) -> SemanticEvalResult:
    """Run the full semantic eval pipeline.

    proposer_chat_fn: required, generates probes from the contract.
    judge_chat_fn: optional. If None, only structural checks settle each probe
      (which still catches a LOT — wrong filename, missing output, crash on
      empty input, etc.). With judge_chat_fn, semantic claims (e.g., "did the
      classifier label correctly?") also get evaluated.
    """
    proposed_probes = propose_behavior_probes(contract, chat_fn=proposer_chat_fn)
    notes: List[str] = []
    clarification = getattr(proposed_probes, "needs_clarification", None)
    if clarification:
        notes.append(f"Proposer abstained — input under-specified: {clarification}")
        return SemanticEvalResult(
            behaviors_verified=[],
            behaviors_failed=[],
            verdicts=[],
            probe_results=[],
            probes=[],
            overall_pass=False,
            notes=notes,
            needs_clarification=clarification,
        )
    probes = _strengthen_output_evidence_probes(contract, proposed_probes)
    if not probes:
        notes.append("No probes proposed — contract may lack behaves_as beliefs or proposer returned empty.")
        return SemanticEvalResult(
            behaviors_verified=[],
            behaviors_failed=[],
            verdicts=[],
            probe_results=[],
            probes=[],
            overall_pass=False,
            notes=notes,
        )

    strengthened_count = sum(
        1
        for original, strengthened in zip(list(proposed_probes), probes)
        if not list(getattr(original, "expected_files", []) or []) and list(getattr(strengthened, "expected_files", []) or [])
    )
    if strengthened_count:
        notes.append(f"Semantic probe execution attached expected output evidence to {strengthened_count} probes.")

    results = run_behavior_probes(
        workdir,
        probes,
        expected_artifacts=list(contract.get("deliverables") or contract.get("required_artifacts") or []),
    )
    if judge_chat_fn is not None:
        judge_probe_results(results, chat_fn=judge_chat_fn)
    else:
        notes.append("No judge_chat_fn — only structural checks evaluated.")
    created_expected_artifacts = sorted(
        {
            rel
            for result in results
            for rel in list(result.expected_files_created_by_probe or [])
            if str(rel or "").strip()
        }
    )
    if created_expected_artifacts:
        notes.append(
            "Artifact integrity blocked semantic promotion because probes created expected artifacts that were missing in the built workspace: "
            + ", ".join(created_expected_artifacts)
            + "."
        )
    elif any(result.artifact_integrity_status == "missing_expected_artifact_in_build_workspace" for result in results):
        notes.append("Artifact integrity found expected artifacts missing from the built workspace before probing.")

    verdicts = aggregate_verdicts(results)
    behaviors_verified = [v.behavior for v in verdicts if v.behavior_verified]
    behaviors_failed = [v.behavior for v in verdicts if not v.behavior_verified]
    overall = bool(verdicts) and all(v.behavior_verified for v in verdicts)

    return SemanticEvalResult(
        behaviors_verified=behaviors_verified,
        behaviors_failed=behaviors_failed,
        verdicts=verdicts,
        probe_results=results,
        probes=probes,
        overall_pass=overall,
        notes=notes,
    )


__all__ = [
    "BehaviorProbe",
    "ProbeResult",
    "SemanticEvalResult",
    "SemanticVerdict",
    "aggregate_verdicts",
    "judge_probe_results",
    "prepare_live_semantic_contract",
    "propose_behavior_probes",
    "run_behavior_probes",
    "run_semantic_eval",
]
