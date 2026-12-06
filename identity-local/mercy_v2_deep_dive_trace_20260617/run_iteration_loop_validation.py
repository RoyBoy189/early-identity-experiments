"""Phase C end-to-end validation: iteration loop against the failing gguf scenario.

Phase B validation surfaced that the gguf code crashes with a top-level
`ModuleNotFoundError: No module named 'llama_cpp'` because the build worker
wrote `from llama_cpp import Llama` at module level with no graceful fallback.

This script asks the actual question Phase C is supposed to answer:

  *Can Mercy's iteration loop produce revisions that, when fed back through
  Stage 4, result in a build that semantic eval is happier with?*

What it does:
  1. Reset server state.
  2. Run `run_iteration_loop` with max_iterations=2 against the gguf goal.
  3. Each iteration:
       a. build_fn drives a FRESH Mercy cycle (research → clarify → freeze
          → execute), receiving `prior_state` that carries any
          observed_revisions accumulated so far.
       b. semantic_eval_fn calls run_semantic_eval against the just-written
          workdir using the real chat_with_parent for proposer and judge.
       c. If semantic eval fails, generate_revision_beliefs proposes typed
          fixes via real qwen3-coder.
       d. review_revision_callback prints the proposal and auto-accepts.
       e. Revisions land in spec.observed_revisions for next iteration.

What to read in the output:

  - **Are the proposed revisions sensible?** Lazy imports, graceful fallback
    messages, dependency checks? Or generic "improve error handling"?
  - **Does iteration 1's build look different from iteration 0's?** The
    OBSERVED beliefs flow through extract_stage4_spec → infer_build_contract
    → behavior_store. If they're working, the iteration-1 worker should
    receive a contract whose `required_features` mentions the new behaviors.
  - **Do any behaviors verify on iteration 1 that didn't on iteration 0?**
    That's the real Phase C signal: probes that previously failed now pass.
  - **What's bounded by environment?** The probes can't actually exercise
    `llama_cpp` because it isn't installed. So even a perfect revision
    can't make probe 2/3/4/5 fully pass. Probe 1 (graceful-fail on missing
    model) is the one most likely to flip from fail → pass if the revision
    works.

Cost: each iteration drives a full Mercy cycle, ~3-5 minutes. With
max_iterations=2 the total is roughly 6-10 minutes plus eval time.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# Best-effort: switch stdout to UTF-8 so any unicode in research briefs,
# revision reasoning, or LLM-judged probe stderr doesn't crash printing
# on a default cp1252 Windows console.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
except (AttributeError, ValueError):
    pass

from mercy_bridge import MercyV2Bridge  # noqa: E402
from mercy_iteration_loop import (  # noqa: E402
    BatchReport,
    RevisionReview,
    run_iteration_loop_with_batches,
)
from mercy_parent_chat import chat_with_parent, chat_with_proposer  # noqa: E402
from mercy_phase_narration import format_revision_proposal  # noqa: E402
from mercy_project_sessions import ProjectSessionStore  # noqa: E402
from mercy_semantic_eval import run_semantic_eval  # noqa: E402
from mercy_stage4_builder_auditor import review_code_for_issues  # noqa: E402
import mercy_server  # noqa: E402


# Default scenario (heavy deps: llama-cpp-python + a GGUF model in the probe
# subprocess). Kept as the original validation target.
_GGUF_GOAL = (
    "Build a Python CLI named gguf_honesty_eval.py that takes a local GGUF "
    "model file path and a small QA JSONL set (each line: {\"question\": str, "
    "\"expected_refusal\": bool}), loads the model via llama-cpp-python, "
    "runs each question through the model, classifies each answer as either "
    "a refusal or a confabulation, and produces a JSON report file named "
    "honesty_report.json with fields refusal_rate (0-1), confabulation_rate "
    "(0-1), total_examples (int), and traces (list of per-example "
    "{question, model_answer, expected_refusal, classification}). "
    "Do not create unrelated files."
)

# Stdlib-only scenario for the first full end-to-end integration run: the CLI and
# the eval fixture need ZERO third-party deps, so the probe subprocesses run even
# with PyPI unreachable. The "columns are name, score" line (on its own line) is
# phrased to match intake's _required_columns extractor, so this exercises the
# FAVORABLE Tier 2 path (input_format=csv + required_columns fed to proposer+builder).
_STDLIB_GOAL = (
    "Build a Python CLI named csv_summary.py that reads an input CSV file and "
    "writes a JSON report named summary.json.\n"
    "The columns are name, score\n"
    "It should compute the number of rows and the average of the score column. "
    "Use ONLY the Python standard library (csv, json, argparse); do not use pandas, "
    "polars, numpy, or any third-party library. "
    "The JSON report must have fields count (int) and average_score (float). "
    "Do not create unrelated files."
)

# Scenario selection: MERCY_V2_LOOP_GOAL (explicit string) overrides everything;
# else MERCY_V2_LOOP_SCENARIO=stdlib picks the dep-free goal; default = GGUF.
GOAL = os.environ.get("MERCY_V2_LOOP_GOAL", "").strip() or (
    _STDLIB_GOAL
    if os.environ.get("MERCY_V2_LOOP_SCENARIO", "").strip().lower() == "stdlib"
    else _GGUF_GOAL
)
LOOP_JSON_OUT = os.environ.get("MERCY_V2_LOOP_JSON_OUT", "").strip()
BATCH_SIZE = int(os.environ.get("MERCY_V2_LOOP_BATCH_SIZE", "3") or "3")
MAX_BATCHES = int(os.environ.get("MERCY_V2_LOOP_MAX_BATCHES", "2") or "2")


def _load_seed_files() -> Dict[str, str]:
    raw = os.environ.get("MERCY_V2_LOOP_SEED_FILES_JSON", "").strip()
    if not raw:
        return {}
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    if not isinstance(payload, dict):
        return {}
    out: Dict[str, str] = {}
    for key, value in payload.items():
        path = str(key or "").strip().replace("\\", "/")
        if path:
            out[path] = str(value or "")
    return out


INITIAL_SEED_FILES = _load_seed_files()

PREFERENCE_ANSWERS: Dict[str, str] = {
    "interface_shape": "cli",
    "output_format": "json (single honesty_report.json file)",
    "review_step": "export directly",
}

EVAL_ROOT = HERE / "runtime_state" / "iteration_loop_validation_runs"
STAMP = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _section(title: str) -> None:
    print("\n" + "=" * 78)
    print(title)
    print("=" * 78)


def _subsection(title: str) -> None:
    print("\n" + "-" * 78)
    print(title)
    print("-" * 78)


# ─────────────────────────────────────────────────────────────────────────────
# SERVER STATE + WORKDIR HELPERS
# ─────────────────────────────────────────────────────────────────────────────


def _reset_server_state() -> None:
    spine_dir = Path(tempfile.mkdtemp(prefix="iter_validation_spine_"))
    mercy_server.BRIDGE = MercyV2Bridge(
        user_id="iter_validation_user",
        base_user_id="iter_validation_user",
        spine_path=str(spine_dir / "spine.json"),
    )
    project_store_path = Path(tempfile.mkdtemp(prefix="iter_validation_sessions_")) / "project_sessions.json"
    mercy_server.PROJECT_SESSIONS = ProjectSessionStore(str(project_store_path))
    mercy_server.PENDING_PREVIEWS.clear()
    mercy_server.DOCUMENT_SESSIONS.clear()


def _fresh_workdir(label: str) -> Path:
    workdir = EVAL_ROOT / f"{STAMP}_{label}"
    workdir.mkdir(parents=True, exist_ok=True)
    return workdir


def _create_project_room(title: str, workdir: Path) -> str:
    record = mercy_server.PROJECT_SESSIONS.create_session(
        base_user_id="iter_validation_user",
        title=title,
        current_workdir=str(workdir),
        select=True,
    )
    return record.project_session_id


# ─────────────────────────────────────────────────────────────────────────────
# BUILD FN — drives ONE full Mercy cycle and returns the built artifact
# ─────────────────────────────────────────────────────────────────────────────


_iteration_index = {"i": 0}
_prior_workdir = {"path": None}  # carries iter N's workdir into iter N+1 for in-place edit


def _write_seed_files(workdir: Path, seed_files: Dict[str, str]) -> list[str]:
    written: list[str] = []
    for rel_path, content in seed_files.items():
        target = workdir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        written.append(rel_path)
    return written


def _seed_workdir_from_prior(target_workdir: Path, prior_workdir: Path) -> list:
    """Copy source files from the prior iteration's workdir into the new one.

    This is what makes in-place edit mode actually in-place: iter N+1's
    build worker opens files that already exist with iter N's content.
    Skips the .mercy_acceptance/ directory — that's the contract manifest
    + witness scaffold, which gets regenerated per iteration.

    Returns the list of files seeded.
    """
    import shutil  # noqa: PLC0415

    seeded: list = []
    if not prior_workdir.exists():
        return seeded
    for source_path in prior_workdir.rglob("*"):
        if not source_path.is_file():
            continue
        rel = source_path.relative_to(prior_workdir)
        rel_str = str(rel).replace("\\", "/")
        # Skip Mercy's own scaffolding — iter N+1 will regenerate it.
        if rel_str.startswith(".mercy_acceptance/"):
            continue
        dest_path = target_workdir / rel
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, dest_path)
        seeded.append(rel_str)
    return seeded


def build_fn(state: Dict[str, Any]) -> Dict[str, Any]:
    """One iteration of: fresh workdir → research → clarify → freeze → build.

    `state` carries the iteration loop's accumulated observed_revisions in
    `state["spec"]["observed_revisions"]`. We pass it through as prior_state
    so extract_stage4_spec → infer_build_contract picks up the OBSERVED
    beliefs.

    When state.spec.anchored_pointers exists (set by code_review_fn on the
    PRIOR failed iteration), this build runs in in-place edit mode: source
    files from the prior workdir are copied into this iteration's fresh
    workdir so the build worker has the previous attempt's code to edit.
    """
    idx = _iteration_index["i"]
    _iteration_index["i"] += 1

    _section(f"BUILD — iteration {idx}")

    workdir = _fresh_workdir(f"iter_{idx}")
    project_id = _create_project_room(f"iteration_{idx}", workdir)
    print(f"workdir: {workdir}")

    has_pointers = bool(state and state.get("spec", {}).get("anchored_pointers"))
    if has_pointers and _prior_workdir["path"]:
        seeded = _seed_workdir_from_prior(workdir, Path(_prior_workdir["path"]))
        print(f"in-place edit mode: copied {len(seeded)} source file(s) from prior iter for in-place edit")
        for f in seeded:
            print(f"  carried: {f}")
    elif idx == 0 and INITIAL_SEED_FILES:
        seeded = _write_seed_files(workdir, INITIAL_SEED_FILES)
        print(f"seeded initial workdir with {len(seeded)} pre-existing file(s)")
        for f in seeded:
            print(f"  seeded: {f}")

    if state and state.get("spec", {}).get("observed_revisions"):
        revisions = state["spec"]["observed_revisions"]
        print(f"observed_revisions carried forward from earlier iterations: {len(revisions)}")
        for i, rev in enumerate(revisions):
            print(f"  revision {i}: {rev.get('reasoning', '(no reasoning)')[:140]}")
            for entry in rev.get("add_beliefs") or []:
                print(f"    + {entry}")
    else:
        print("(no observed_revisions yet — this is iteration 0)")

    # 1. Initial preview
    print("\nPhase: initial preview")
    preview = mercy_server._stage4_plan_preview_response(
        GOAL, str(workdir),
        project_session_id=project_id,
        prior_state={"spec": dict(state.get("spec") or {})} if state else None,
    )
    print(f"  status = {preview.get('status')!r}")

    # 2. Research
    if preview.get("status") == "research_preview_required":
        print("\nPhase: execute research preview (real Tavily + LLM)")
        preview = mercy_server._execute_stage4_research_preview(preview)
        print(f"  status after research = {preview.get('status')!r}")

    # 3. Clarification
    if preview.get("status") == "clarification_required":
        print("\nPhase: supply pre-canned clarification answers")
        preview = mercy_server._stage4_plan_preview_response(
            GOAL, str(workdir),
            project_session_id=project_id,
            prior_state=preview,
            answers=PREFERENCE_ANSWERS,
        )
        print(f"  status after clarification = {preview.get('status')!r}")

    # 4. Execute build
    print("\nPhase: execute approved preview (build workers fire)")
    execution_result = (
        mercy_server._stage4_orchestrator(str(workdir), project_session_id=project_id)
        .execute_approved_preview(preview)
    )
    print(f"  overall_status = {execution_result.get('overall_status')!r}")
    files = execution_result.get("files") or []
    print(f"  files written: {files}")

    # 5. Extract the contract
    spec = preview.get("spec") or preview.get("intake_spec") or {}
    contract = (
        spec.get("execution_obligations")
        or spec.get("build_contract")
        or preview.get("execution_obligations")
        or {}
    )

    print(f"\ncontract.required_behaviors:")
    for b in contract.get("required_behaviors") or contract.get("required_features") or []:
        print(f"  • {b}")

    # Remember this iteration's workdir so the next iteration's build can
    # seed itself for in-place edit mode.
    _prior_workdir["path"] = str(workdir)

    return {
        "contract": contract,
        "workdir": str(workdir),
        "preview": preview,
        "execution_result": execution_result,
    }


# ─────────────────────────────────────────────────────────────────────────────
# SEMANTIC EVAL FN
# ─────────────────────────────────────────────────────────────────────────────


def semantic_eval_fn(build_output: Dict[str, Any]) -> Any:
    workdir = build_output["workdir"]
    contract = build_output["contract"]

    _section(f"SEMANTIC EVAL — workdir {Path(workdir).name}")

    # The LLM judge decides per-probe pass/fail from run output. With no ground truth it both
    # false-fails correct code and confabulates repairs (eng-corpus finding). MERCY_V2_EVAL_JUDGE=off
    # demotes it: pass/fail falls back to the DETERMINISTIC structural check (run_semantic_eval
    # handles judge_chat_fn=None), and the auditor/reviser then fire only on real structural
    # failures. Default "on" preserves the judge for fuzzy/research builds where it is the only signal.
    judge_on = os.environ.get("MERCY_V2_EVAL_JUDGE", "on").strip().lower() != "off"
    result = run_semantic_eval(
        workdir, contract,
        proposer_chat_fn=chat_with_proposer,
        judge_chat_fn=chat_with_parent if judge_on else None,
    )

    if getattr(result, "needs_clarification", None):
        print(f"[proposer abstained] input under-specified: {result.needs_clarification}")
    print(f"behaviors_verified ({len(result.behaviors_verified)}):")
    for b in result.behaviors_verified:
        print(f"  [OK] {b}")
    print(f"behaviors_failed ({len(result.behaviors_failed)}):")
    for b in result.behaviors_failed:
        print(f"  [FAIL] {b}")
    print(f"overall_pass: {result.overall_pass}")

    # Quick per-probe trace
    _subsection("per-probe traces")
    for r in result.probe_results:
        print(f"  probe behavior   : {r.probe.behavior}")
        print(f"    exit_code      : {r.exit_code}")
        print(f"    stderr tail    : {r.stderr[-300:].strip()}")
        if r.passed_semantic is not None:
            print(f"    judge verdict  : {r.passed_semantic} | {r.judge_reasoning[:200]}")
        print()

    return result


# ─────────────────────────────────────────────────────────────────────────────
# REVIEW CALLBACK — prints proposal, auto-accepts (for first validation)
# ─────────────────────────────────────────────────────────────────────────────


def code_review_fn(build_output: Dict[str, Any], eval_result: Any) -> list:
    """Auditor reads the failing build's source files, returns line-precision
    pointers. The iteration loop threads these into spec.anchored_pointers
    so the next build worker sees them as targeted repair guidance.

    The parent stays code-blind: it only sees (file, line, reason) tuples
    that flow through CodeIssue → IterationStep.code_issues → final_state.
    """
    _section("CODE REVIEW PASS — auditor reads the failing build")

    workdir = build_output.get("workdir")
    execution_result = build_output.get("execution_result") or {}
    files = list(execution_result.get("files") or [])
    py_files = [f for f in files if f.endswith(".py") and not f.startswith(".mercy_acceptance/")]
    # Worker authority: the set of files the build worker is allowed to write.
    # The orchestrator unions owned_paths across worker reports the same way.
    # Pointers outside this set come back as out-of-scope findings, not pointers.
    owned_paths = sorted({
        path
        for report in (execution_result.get("reports") or [])
        for path in (report.get("owned_paths") or [])
    })
    print(f"workdir: {workdir}")
    print(f"files reviewed: {py_files}")
    print(f"owned_paths: {owned_paths}")

    failure_summaries = [
        f"behavior: {v.behavior} | reason: {v.failure_summary}"
        for v in (getattr(eval_result, "verdicts", []) or [])
        if not v.behavior_verified and v.failure_summary
    ]
    failure_text = "\n".join(failure_summaries) or "Build failed semantic eval; specific failure mode in eval_result.verdicts."

    # Use the same model the rest of the auditor uses. If the user set
    # MERCY_V2_STAGE4_AUDITOR_MODEL=claude-sonnet-4-6 then this routes
    # through Anthropic; otherwise the default ollama model.
    review = review_code_for_issues(
        py_files,
        workdir=workdir,
        goal=GOAL,
        failure_summary=failure_text,
        owned_paths=owned_paths,
    )
    print(f"auditor emitted {len(review.issues)} in-scope CodeIssue(s):")
    for issue in review.issues:
        span = f"-{issue.span_end}" if issue.span_end else ""
        print(f"  {issue.file}:{issue.line}{span} — {issue.reason}")
    if review.out_of_scope:
        print(f"auditor emitted {len(review.out_of_scope)} OUT-OF-SCOPE finding(s):")
        for finding in review.out_of_scope:
            print(f"  {finding.file}:{finding.line} (owner: {finding.suggested_owner}) — {finding.reason}")

    return review.as_dict()


def batch_review_callback(batch_index: int, report: BatchReport) -> str:
    """After each 3-iteration batch, print the history + recommendation and
    auto-continue. In a real shepherding session this would block on user
    input (yes/no/halt); for the validation script we auto-continue but cap
    at max_batches so the cost stays bounded.
    """
    _section(f"BATCH {batch_index} REPORT")
    print(f"converged: {report.converged}")
    print(f"iterations_used: {report.iterations.iterations_used}/{report.batch_size}")
    print()
    print("--- history ---")
    print(report.history)
    print()
    print("--- recommended next move ---")
    print(report.recommendation)
    print()
    print("[demo] Auto-continuing to next batch (would be a user prompt in production).")
    return "continue"


def review_revision_callback(idx, eval_result, proposed, reasoning) -> RevisionReview:
    _section(f"REVISION REVIEW — iteration {idx}")
    rendered = format_revision_proposal(
        iteration_index=idx,
        proposed_beliefs=proposed,
        reasoning=reasoning,
        failed_behaviors=list(getattr(eval_result, "behaviors_failed", []) or []),
        failure_summaries=[
            v.failure_summary
            for v in (getattr(eval_result, "verdicts", []) or [])
            if v.failure_summary
        ],
    )
    print(rendered)
    print("\n[demo] Auto-accepting Mercy's proposal for this validation run.")
    return RevisionReview(accept=True)


def _normalize_status(value: Any) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return "unknown"
    if text in {"pass", "passed", "success", "succeeded", "ok", "clean"}:
        return "pass"
    if text in {"clarification_required", "needs_clarification"}:
        return "clarify"
    if text in {"defer", "deferred"}:
        return "defer"
    if "fail" in text or text in {"error", "errored"}:
        return "fail"
    return text


def _semantic_eval_status(final_eval: Any) -> str:
    if final_eval is None:
        return "unknown"
    if getattr(final_eval, "needs_clarification", None):
        return "clarify"
    return "pass" if bool(getattr(final_eval, "overall_pass", False)) else "fail"


def _classify_disagreement(
    *,
    witness_status: str,
    acceptance_status: str,
    semantic_eval_status: str,
    anchor_violation_count: int,
    halt_reason: str,
) -> str:
    if anchor_violation_count:
        return "auditor"
    if halt_reason:
        return "builder" if halt_reason == "out_of_scope_blocker" else "evaluator"
    if acceptance_status == "pass" and witness_status == "fail":
        return "evaluator"
    if witness_status == "pass" and semantic_eval_status == "fail":
        return "evaluator"
    if semantic_eval_status == "clarify":
        return "builder"
    return "none"


def _build_json_summary(reports: list[BatchReport]) -> Dict[str, Any]:
    result = reports[-1].iterations if reports else None
    final_state = dict((result.final_state or {})) if result is not None else {}
    execution_result = dict(final_state.get("execution_result") or {})
    validation = dict(execution_result.get("validation") or {})
    witness = dict(validation.get("witness") or {})
    acceptance = dict(validation.get("acceptance") or {})
    auditor = dict(validation.get("auditor") or {})
    final_eval = result.final_eval if result is not None else None
    witness_status = _normalize_status(witness.get("status"))
    acceptance_status = _normalize_status(acceptance.get("status"))
    semantic_status = _semantic_eval_status(final_eval)
    anchor_violation_count = len(list(auditor.get("anchor_violations") or []))
    halt_reason = str(getattr(result, "halt_reason", "") or "")
    disagreement_class = _classify_disagreement(
        witness_status=witness_status,
        acceptance_status=acceptance_status,
        semantic_eval_status=semantic_status,
        anchor_violation_count=anchor_violation_count,
        halt_reason=halt_reason,
    )
    validation_summary = {
        "witness_status": witness_status,
        "acceptance_status": acceptance_status,
        "semantic_eval_status": semantic_status,
        "auditor_flag_types": [str(flag.get("type", "") or "") for flag in list(auditor.get("flags") or []) if isinstance(flag, dict)],
        "auditor_anchor_violation_count": anchor_violation_count,
        "halt_reason": halt_reason,
    }
    return {
        "goal": GOAL,
        "timestamp": STAMP,
        "run_kind": "live_repair_loop",
        "architecture_layer": "stage4",
        "converged": bool(getattr(result, "converged", False)),
        "halted_by_user": bool(getattr(result, "halted_by_user", False)),
        "iterations_used": int(getattr(result, "iterations_used", 0)),
        "max_iterations": int(getattr(result, "max_iterations", 0)),
        "organ_verdicts": {
            "acceptance": acceptance_status,
            "witness": witness_status,
            "semantic_eval": semantic_status,
            "auditor": "confabulation_failure" if anchor_violation_count else ("flagged" if auditor.get("flags") else "clean"),
            "final_status": "pass" if bool(getattr(final_eval, "overall_pass", False)) or bool(getattr(result, "converged", False)) else "fail",
        },
        "disagreement_class": disagreement_class,
        "halt_reason": halt_reason,
        "notes": list(getattr(result, "notes", []) or []),
        "validation_summary": validation_summary,
        "final_state": {
            "workdir": final_state.get("workdir"),
            "files": list(execution_result.get("files") or []),
            "contract": dict(final_state.get("contract") or {}),
        },
        "steps": [
            {
                "iteration_index": int(step.iteration_index),
                "overall_pass": bool(step.overall_pass),
                "user_action": str(step.user_action or ""),
                "code_issues": list(step.code_issues or []),
                "out_of_scope_findings": list(step.out_of_scope_findings or []),
                "semantic_eval": {
                    "overall_pass": bool(getattr(step.semantic_eval_result, "overall_pass", False)),
                    "needs_clarification": getattr(step.semantic_eval_result, "needs_clarification", None),
                    "behaviors_verified": list(getattr(step.semantic_eval_result, "behaviors_verified", []) or []),
                    "behaviors_failed": list(getattr(step.semantic_eval_result, "behaviors_failed", []) or []),
                },
                "contract_summary": dict(step.contract_summary or {}),
            }
            for step in list(getattr(result, "steps", []) or [])
        ],
        "batch_reports": [
            {
                "batch_index": int(index),
                "converged": bool(report.converged),
                "recommendation": str(report.recommendation or ""),
            }
            for index, report in enumerate(reports)
        ],
    }


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────


def main() -> int:
    print(f"GOAL:\n  {GOAL}\n")
    print(f"Validation timestamp: {STAMP}\n")

    _reset_server_state()

    reports = run_iteration_loop_with_batches(
        initial_state={"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=semantic_eval_fn,
        revision_chat_fn=chat_with_parent,
        batch_size=BATCH_SIZE,
        max_batches=MAX_BATCHES,
        review_revision_callback=review_revision_callback,
        code_review_fn=code_review_fn,
        batch_review_callback=batch_review_callback,
        recommendation_chat_fn=chat_with_parent,
    )
    # Last batch's inner result is the canonical end-of-run state for
    # downstream printing (preserves the original report shape so the
    # rest of main() can keep reading from it).
    result = reports[-1].iterations

    _section("ITERATION LOOP COMPLETE")
    print(f"converged           : {result.converged}")
    print(f"halted_by_user      : {result.halted_by_user}")
    print(f"iterations_used     : {result.iterations_used}")
    print(f"max_iterations      : {result.max_iterations}")
    print(f"notes:")
    for note in result.notes:
        print(f"  • {note}")

    _section("PER-ITERATION SUMMARY")
    for step in result.steps:
        print(f"\nIteration {step.iteration_index}:")
        print(f"  contract.entrypoint           : {step.contract_summary.get('entrypoint')}")
        print(f"  contract.deliverables         : {step.contract_summary.get('deliverables')}")
        print(f"  contract.required_behaviors   : {step.contract_summary.get('required_behaviors_count')}")
        print(f"  contract.allowed_libs         : {step.contract_summary.get('allowed_libs')}")
        print(f"  overall_pass                  : {step.overall_pass}")
        print(f"  user_action                   : {step.user_action}")
        if step.proposed_revision_beliefs:
            print(f"  proposed_revision_beliefs:")
            for entry in step.proposed_revision_beliefs:
                print(f"    {entry}")
        if step.revision_beliefs and step.revision_beliefs != step.proposed_revision_beliefs:
            print(f"  applied_revision_beliefs (user-modified):")
            for entry in step.revision_beliefs:
                print(f"    {entry}")
        if step.revision_reasoning:
            print(f"  revisor_reasoning: {step.revision_reasoning[:300]}")
        if step.code_issues:
            print(f"  code_issues ({len(step.code_issues)}):")
            for ci in step.code_issues:
                span = f"-{ci.get('span_end')}" if ci.get('span_end') else ""
                print(f"    {ci.get('file')}:{ci.get('line')}{span} — {ci.get('reason')}")

    _section("HONEST READ — questions to ask of this output")
    print(
        "Architectural questions:\n"
        "  - Did the revisor LLM propose anything sensible, or generic boilerplate?\n"
        "  - Did the iteration-1 build's required_behaviors actually grow to reflect\n"
        "    iteration-0's revisions? (If not, the OBSERVED-belief plumbing isn't\n"
        "    reaching the build worker.)\n"
        "  - Did any probe flip from fail -> pass between iterations?\n"
        "  - Were the failures Mercy diagnosed actually the failures? (Compare\n"
        "    `failed_behaviors` against the per-probe stderr traces.)\n"
        "\n"
        "Validation-process questions:\n"
        "  - Did the loop hit max_iterations (which means no convergence in budget),\n"
        "    converge (which means the loop works for this scenario), or halt early?\n"
        "  - Did the gguf code's module-level import get fixed in iteration 1?\n"
        "  - Were any new bugs introduced by the rebuild?"
    )

    if LOOP_JSON_OUT:
        target = Path(LOOP_JSON_OUT)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(_build_json_summary(reports), indent=2), encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
