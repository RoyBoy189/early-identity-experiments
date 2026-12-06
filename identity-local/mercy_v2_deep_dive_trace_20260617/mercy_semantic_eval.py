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

import json
import subprocess
import sys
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
      - `expected_files` are filenames the probe expects the entry to
         produce (relative to workdir)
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
    stdin: str = ""                                 # text piped to the program's stdin (for
    #                                                 stdin-reading programs); "" -> no stdin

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

    def passed(self) -> bool:
        """Final verdict. Semantic judge overrides structural when present;
        otherwise structural is load-bearing."""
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
  - OPTIONAL `allowed_libs`: the ONLY third-party libraries available in the run
    environment. Your setup fixture and the CLI run in the SAME environment.

For each behavior, propose 1-2 small probes. Each probe is a self-contained subprocess invocation
that exercises one behavior. Probes must be runnable WITHOUT internet access, WITHOUT large model
weights, WITHOUT GPUs. If a behavior fundamentally requires external resources (e.g. "loads a
multi-GB LLM"), propose a probe that just verifies the loading INTERFACE (does the function
accept the path argument and produce a reasonable error if the file is missing?).

ENVIRONMENT / LIBRARIES (critical):
  - Your `setup` code runs in the SAME environment as the CLI. Use ONLY the Python
    standard library (csv, json, sqlite3, datetime, etc.) PLUS any library named in
    `allowed_libs`. Do NOT import third-party packages (pandas, numpy, polars,
    pyarrow, …) to build a fixture unless they appear in `allowed_libs` — an
    unavailable import crashes the probe in setup and verifies nothing. To write a
    CSV, use the stdlib `csv` module, not pandas.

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
      "judge_question": "<what the LLM judge should evaluate, or '' for structural-only>",
      "stdin": "<text piped to the program's stdin; '' if the program does not read stdin>"
    }
  ]
}

STDIN PROGRAMS (critical): if the contract/goal says the program READS ITS INPUT FROM STDIN
(e.g. `json.load(sys.stdin)` / reads a JSON object from standard input), you MUST put that input
in the probe's `stdin` field — do NOT rely on a file fixture or argv to deliver it, and do NOT
leave stdin empty for such a program (an empty stdin makes `json.load(sys.stdin)` raise
JSONDecodeError and the probe verifies nothing). For a stdin program the `command` is typically
just ["<entry script>"] with the real input in `stdin`.

Probe design rules:
- Keep probes SMALL — input data ≤ 10 lines, runtime ≤ 15 sec.
- Use deterministic inputs and check deterministic outputs where possible.
- For probes whose outcome is inherently semantic ("did the classifier label refusals correctly?"),
  populate judge_question; leave expected_stdout_substrings/files empty.
- Total probe count: 1-2 per behavior, max 6 total across the contract.
- Do NOT propose probes that require network, GPU, or large files."""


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
                return [str(x) for x in cand if str(x).strip()]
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
    allowed_libs = [str(x).strip() for x in (contract.get("allowed_libs") or []) if str(x).strip()]
    user_payload = {
        "entrypoint": entrypoint,
        "behaviors": behaviors,
        "expected_outputs": expected_outputs,
    }
    if input_spec:
        user_payload["input_spec"] = input_spec
    if allowed_libs:
        user_payload["allowed_libs"] = allowed_libs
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
            stdin=str(entry.get("stdin", "") or ""),
        ))
    # Cap at 6 total across the contract.
    return ProbeProposal(probes[:6])


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2: RUN PROBES
# ─────────────────────────────────────────────────────────────────────────────


def run_behavior_probes(
    workdir: str,
    probes: List[BehaviorProbe],
) -> List[ProbeResult]:
    """Execute each probe as a subprocess. Captures stdout/stderr/files.

    Per-probe execution shape (mirrors the orchestrator's build workers):
      1. If setup is non-empty, write it to a temp file and execute it
         in the workdir with `python <setup>.py`.
      2. Run the probe's command via subprocess.run with timeout.
      3. Compute structural pass/fail (exit code + stdout + files).
      4. Leave passed_semantic=None for step 3 (the judge) to fill in.
    """
    results: List[ProbeResult] = []
    workdir_path = Path(workdir).resolve()
    workdir_path.mkdir(parents=True, exist_ok=True)
    for probe in probes:
        result = _execute_single_probe(workdir_path, probe)
        results.append(result)
    return results


def _execute_single_probe(workdir: Path, probe: BehaviorProbe) -> ProbeResult:
    """One probe. Run setup, run command, capture, score structurally."""
    # Clear this probe's expected OUTPUT files before snapshotting, so
    # files_produced (a new-files diff) genuinely measures what THIS run
    # produces. Probes execute in the build workdir, which can already contain
    # outputs the build worker wrote — without this, a correct CLI that
    # *re-writes* an existing output yields an empty diff and the LLM judge
    # wrongly concludes "no files were produced." expected_files are outputs by
    # contract (inputs are created by setup), so removing them is safe and is
    # what makes the probe actually test production.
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

    try:
        proc = subprocess.run(
            [sys.executable, *normalized_command],
            cwd=str(workdir),
            capture_output=True,
            text=True,
            timeout=probe.timeout_sec,
            input=(probe.stdin if probe.stdin else None),  # feed stdin-reading programs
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
    probes = propose_behavior_probes(contract, chat_fn=proposer_chat_fn)
    notes: List[str] = []
    clarification = getattr(probes, "needs_clarification", None)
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

    results = run_behavior_probes(workdir, probes)
    if judge_chat_fn is not None:
        judge_probe_results(results, chat_fn=judge_chat_fn)
    else:
        notes.append("No judge_chat_fn — only structural checks evaluated.")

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
    "propose_behavior_probes",
    "run_behavior_probes",
    "run_semantic_eval",
]
