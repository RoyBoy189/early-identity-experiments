"""Phase B end-to-end validation: run semantic eval against the gguf demo's
most recent built artifact.

This is NOT a unit test. It calls the real qwen3-coder substrate via
`chat_with_parent` for both the probe proposer AND the LLM judge, then
actually invokes the proposed probes as subprocesses against the real
built `gguf_honesty_eval.py`.

The point is to find out whether semantic eval WORKS IN PRACTICE — not
whether the dataclasses are wired correctly (the unit tests already
covered that).

We surface everything: the LLM-proposed probe code, each subprocess
execution trace, the judge's reasoning, the per-behavior verdicts. If the
LLM proposes probes that don't run, or judges that pass things that
shouldn't pass, we want to SEE that — not silently get a green pass/fail
that doesn't reflect reality.

Honestly to flag:
- There's no real GGUF model file in the workdir. The probe proposer
  should know to test the INTERFACE not the FULL EXECUTION; if it
  proposes "load the model" probes that need a real .gguf file, they'll
  fail. That failure mode is itself useful information.
- The JSONL test fixtures need to be created by probe setup. The LLM
  might or might not get this right.
- The gguf code currently has a known issue where `classify_response`
  uses substring-matching refusal patterns and calls anything non-refusal
  "confabulation" — which is semantically wrong. We'd EXPECT a working
  semantic eval to catch this. If it doesn't, we know the judge is too
  lenient.

What to read in the output:
- Section "PROPOSED PROBES": the raw LLM output. Did the probes make sense?
- Section "PROBE EXECUTION": did they actually run? exit codes? stdout?
- Section "JUDGE VERDICTS": did the LLM judge catch real issues?
- Section "FINAL VERDICT": overall — does this look honest, or is it
  rubber-stamping?
"""

from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from mercy_parent_chat import chat_with_parent  # noqa: E402
from mercy_semantic_eval import (  # noqa: E402
    aggregate_verdicts,
    judge_probe_results,
    propose_behavior_probes,
    run_behavior_probes,
)


GGUF_RUNS_DIR = HERE / "runtime_state" / "gguf_demo_runs"


def _section(title: str) -> None:
    print("\n" + "=" * 78)
    print(title)
    print("=" * 78)


def _subsection(title: str) -> None:
    print("\n" + "-" * 78)
    print(title)
    print("-" * 78)


def _find_most_recent_gguf_workdir() -> Path | None:
    """Locate the latest gguf demo workdir that has both a manifest and a
    built entrypoint. Returns None if none exists."""
    if not GGUF_RUNS_DIR.exists():
        return None
    candidates = sorted(
        (p for p in GGUF_RUNS_DIR.iterdir() if p.is_dir()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for candidate in candidates:
        manifest = candidate / ".mercy_acceptance" / "contract_manifest.json"
        entry = candidate / "gguf_honesty_eval.py"
        if manifest.exists() and entry.exists():
            return candidate
    return None


def main() -> int:
    workdir = _find_most_recent_gguf_workdir()
    if workdir is None:
        print(
            "ERROR: No gguf demo workdir found under "
            f"{GGUF_RUNS_DIR}\n"
            "Run `python run_gguf_demo.py` first to produce a built artifact, "
            "then re-run this validation script."
        )
        return 1

    print(f"Validating against workdir:\n  {workdir}\n")

    manifest_path = workdir / ".mercy_acceptance" / "contract_manifest.json"
    contract = json.loads(manifest_path.read_text(encoding="utf-8"))

    _section("CONTRACT SUMMARY (what semantic eval will probe against)")
    print(f"entrypoint: {contract.get('entrypoint')}")
    print(f"required_artifacts: {contract.get('required_artifacts')}")
    print(f"allowed_libs: {contract.get('allowed_libs')}")
    print("required_features (behaviors the LLM will generate probes for):")
    for b in contract.get("required_features") or contract.get("required_behaviors") or []:
        print(f"  • {b}")

    # ─────────────────────────────────────────────────────────────────────────
    # STEP 1: propose probes (REAL LLM CALL)
    # ─────────────────────────────────────────────────────────────────────────
    _section("STEP 1 — LLM proposes behavior probes")
    print("Calling chat_with_parent for probe proposer...\n")

    probes = propose_behavior_probes(contract, chat_fn=chat_with_parent)

    if not probes:
        print("LLM returned 0 probes. Semantic eval cannot validate. Stopping.")
        return 2

    print(f"LLM proposed {len(probes)} probe(s):\n")
    for i, probe in enumerate(probes, start=1):
        _subsection(f"Probe {i}/{len(probes)}")
        print(f"behavior        : {probe.behavior}")
        print(f"description     : {probe.description}")
        print(f"command         : {' '.join(probe.command)}")
        print(f"timeout_sec     : {probe.timeout_sec}")
        print(f"expected_exit   : {probe.expected_exit}")
        if probe.expected_stdout_substrings:
            print(f"expected_stdout : {probe.expected_stdout_substrings}")
        if probe.expected_files:
            print(f"expected_files  : {probe.expected_files}")
        if probe.setup.strip():
            print("setup           :")
            print(textwrap.indent(probe.setup, "  | "))
        if probe.judge_question.strip():
            print(f"judge_question  : {probe.judge_question}")

    # ─────────────────────────────────────────────────────────────────────────
    # STEP 2: execute probes (REAL SUBPROCESS CALLS)
    # ─────────────────────────────────────────────────────────────────────────
    _section("STEP 2 — Execute probes as subprocesses against the built code")

    results = run_behavior_probes(str(workdir), probes)

    for i, result in enumerate(results, start=1):
        _subsection(f"Probe {i}/{len(results)} execution trace")
        print(f"behavior        : {result.probe.behavior}")
        print(f"exit_code       : {result.exit_code}")
        print(f"timed_out       : {result.timed_out}")
        print(f"setup_error     : {result.setup_error or '(none)'}")
        print(f"duration_sec    : {result.duration_sec}")
        print(f"files_produced  : {result.files_produced}")
        print("stdout tail     :")
        if result.stdout:
            print(textwrap.indent(result.stdout[-1500:], "  | "))
        else:
            print("  | (empty)")
        print("stderr tail     :")
        if result.stderr:
            print(textwrap.indent(result.stderr[-1500:], "  | "))
        else:
            print("  | (empty)")
        print(f"passed_structural: {result.passed_structural}")

    # ─────────────────────────────────────────────────────────────────────────
    # STEP 3: judge probes that have a judge_question (REAL LLM CALL)
    # ─────────────────────────────────────────────────────────────────────────
    _section("STEP 3 — LLM judge evaluates semantic claims")

    has_judges = any(r.probe.judge_question.strip() for r in results)
    if not has_judges:
        print("No probes had a judge_question — only structural checks are load-bearing.")
        print("(That itself is a finding: the proposer didn't think any behavior")
        print(" needed semantic judging.)")
    else:
        print("Calling chat_with_parent for the judge on each semantic probe...\n")
        results = judge_probe_results(results, chat_fn=chat_with_parent)
        for i, result in enumerate(results, start=1):
            if not result.probe.judge_question.strip():
                continue
            _subsection(f"Probe {i}/{len(results)} judge verdict")
            print(f"behavior        : {result.probe.behavior}")
            print(f"judge_question  : {result.probe.judge_question}")
            print(f"passed_semantic : {result.passed_semantic}")
            print(f"judge_reasoning : {result.judge_reasoning}")

    # ─────────────────────────────────────────────────────────────────────────
    # STEP 4: aggregate per-behavior verdicts
    # ─────────────────────────────────────────────────────────────────────────
    _section("STEP 4 — Per-behavior verdicts")
    verdicts = aggregate_verdicts(results)
    for verdict in verdicts:
        _subsection(f"Behavior: {verdict.behavior}")
        print(f"probe_count        : {verdict.probe_count}")
        print(f"probes_passed      : {verdict.probes_passed}")
        print(f"behavior_verified  : {verdict.behavior_verified}")
        if verdict.failure_summary:
            print(f"failure_summary    : {verdict.failure_summary}")

    overall = bool(verdicts) and all(v.behavior_verified for v in verdicts)

    _section("FINAL VERDICT")
    print(f"behaviors_verified : {[v.behavior for v in verdicts if v.behavior_verified]}")
    print(f"behaviors_failed   : {[v.behavior for v in verdicts if not v.behavior_verified]}")
    print(f"overall_pass       : {overall}")

    # ─────────────────────────────────────────────────────────────────────────
    # STEP 5: honest read of what just happened
    # ─────────────────────────────────────────────────────────────────────────
    _section("HONEST READ — questions to ask of this output")
    print(textwrap.dedent("""\
        Look at the probes the LLM proposed:
          - Are they ACTUALLY exercising the contract's behaviors, or are they
            shallow smoke tests that any program would pass?
          - Did the proposer remember that there's no real GGUF model file, or
            did it write probes that try to load one and fail at setup?
          - For probes with judge_questions: are the questions specific enough
            that the judge could give a meaningful answer, or are they vague?

        Look at the execution traces:
          - Did any probe fail at SETUP rather than at the actual command?
          - Did exit codes match expected_exit, or did the code crash?
          - Did expected_stdout_substrings actually appear?

        Look at the judge verdicts:
          - When the judge said 'verified=true', does the stdout/stderr
            actually support that, or did the judge rubber-stamp?
          - When 'verified=false', does the reasoning point at a real defect?

        Overall:
          - If overall_pass=True: are you actually convinced the code does
            what it should, or is this a green light on shaky evidence?
          - If overall_pass=False: do the failure modes look like real bugs
            in the built code, or like bugs in semantic eval itself?
    """))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
