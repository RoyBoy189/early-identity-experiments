"""End-to-end batch loop validation against a brand-new scenario.

Mirrors run_iteration_loop_validation.py but targets a Polars time-series
anomaly-detection CLI rather than the gguf honesty eval. Picked because:

- Polars rolling-window-per-group API has gone through multiple shapes
  (`group_by_rolling`, `rolling`, `pl.col().rolling_*().over()`); I would
  guess the wrong one on a one-shot.
- Multiple probe-able behaviors (anomaly detection correctness, skipped
  sensor handling, both Parquet and JSON outputs) give the semantic eval
  real signal.
- Edge cases not visible from the goal alone (first N-1 observations get
  NaN z-scores, sort-before-rolling, YAML parsing, integer vs float
  schema).
- Self-contained — no external services or model files needed.

Runs the batch loop (max_batches=2, batch_size=3). Each batch surfaces
a history + concrete next-step recommendation between batches.
"""

from __future__ import annotations

import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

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


GOAL = (
    "Build a Python CLI named polars_anomaly_cli.py that takes a path to a "
    "Parquet input file (columns: `ts` (datetime), `sensor_id` (str), `value` "
    "(float)) and a YAML config file specifying `window_size` (int, in "
    "samples), `z_threshold` (float), and `min_observations_per_sensor` "
    "(int). For each sensor_id, sort by ts and compute a rolling z-score of "
    "`value` over `window_size` (rolling mean and rolling std per sensor). "
    "Flag observations where the absolute z-score exceeds `z_threshold` as "
    "anomalies. Skip any sensor that has fewer than "
    "`min_observations_per_sensor` rows. Write flagged anomalies to "
    "`anomalies.parquet` (preserving original columns plus a `z_score` float "
    "column and an `is_anomaly` bool column). Write a per-sensor summary "
    "JSON `summary.json` mapping each sensor_id to "
    "{\"total_rows\": int, \"anomaly_count\": int, \"skipped\": bool}. "
    "Use Polars (>=0.20). Do not create unrelated files."
)

PREFERENCE_ANSWERS: Dict[str, str] = {
    "interface_shape": "cli",
    "output_format": "parquet + json (anomalies.parquet, summary.json)",
    "review_step": "export directly",
}

EVAL_ROOT = HERE / "runtime_state" / "polars_anomaly_validation_runs"
STAMP = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _section(title: str) -> None:
    print("\n" + "=" * 78)
    print(title)
    print("=" * 78)


def _subsection(title: str) -> None:
    print("\n" + "-" * 78)
    print(title)
    print("-" * 78)


def _reset_server_state() -> None:
    spine_dir = Path(tempfile.mkdtemp(prefix="polars_validation_spine_"))
    mercy_server.BRIDGE = MercyV2Bridge(
        user_id="polars_validation_user",
        base_user_id="polars_validation_user",
        spine_path=str(spine_dir / "spine.json"),
    )
    project_store_path = Path(tempfile.mkdtemp(prefix="polars_validation_sessions_")) / "project_sessions.json"
    mercy_server.PROJECT_SESSIONS = ProjectSessionStore(str(project_store_path))
    mercy_server.PENDING_PREVIEWS.clear()
    mercy_server.DOCUMENT_SESSIONS.clear()


def _fresh_workdir(label: str) -> Path:
    workdir = EVAL_ROOT / f"{STAMP}_{label}"
    workdir.mkdir(parents=True, exist_ok=True)
    return workdir


def _create_project_room(title: str, workdir: Path) -> str:
    record = mercy_server.PROJECT_SESSIONS.create_session(
        base_user_id="polars_validation_user",
        title=title,
        current_workdir=str(workdir),
        select=True,
    )
    return record.project_session_id


_iteration_index = {"i": 0}
_prior_workdir = {"path": None}


def _seed_workdir_from_prior(target_workdir: Path, prior_workdir: Path) -> list:
    """Copy source files from prior iteration's workdir for in-place edit mode."""
    import shutil  # noqa: PLC0415

    seeded: list = []
    if not prior_workdir.exists():
        return seeded
    for source_path in prior_workdir.rglob("*"):
        if not source_path.is_file():
            continue
        rel = source_path.relative_to(prior_workdir)
        rel_str = str(rel).replace("\\", "/")
        if rel_str.startswith(".mercy_acceptance/"):
            continue
        dest_path = target_workdir / rel
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, dest_path)
        seeded.append(rel_str)
    return seeded


def build_fn(state: Dict[str, Any]) -> Dict[str, Any]:
    idx = _iteration_index["i"]
    _iteration_index["i"] += 1

    _section(f"BUILD — iteration {idx}")
    workdir = _fresh_workdir(f"iter_{idx}")
    project_id = _create_project_room(f"polars_iter_{idx}", workdir)
    print(f"workdir: {workdir}")

    has_pointers = bool(state and state.get("spec", {}).get("anchored_pointers"))
    if has_pointers and _prior_workdir["path"]:
        seeded = _seed_workdir_from_prior(workdir, Path(_prior_workdir["path"]))
        print(f"in-place edit mode: copied {len(seeded)} source file(s) from prior iter")
        for f in seeded:
            print(f"  carried: {f}")

    if state and state.get("spec", {}).get("observed_revisions"):
        revisions = state["spec"]["observed_revisions"]
        print(f"observed_revisions carried forward: {len(revisions)}")
        for i, rev in enumerate(revisions):
            print(f"  revision {i}: {rev.get('reasoning', '(no reasoning)')[:140]}")

    print("\nPhase: initial preview")
    preview = mercy_server._stage4_plan_preview_response(
        GOAL, str(workdir),
        project_session_id=project_id,
        prior_state={"spec": dict(state.get("spec") or {})} if state else None,
    )
    print(f"  status = {preview.get('status')!r}")

    if preview.get("status") == "research_preview_required":
        print("\nPhase: execute research preview (real Tavily + LLM)")
        preview = mercy_server._execute_stage4_research_preview(preview)
        print(f"  status after research = {preview.get('status')!r}")

    if preview.get("status") == "clarification_required":
        print("\nPhase: supply pre-canned clarification answers")
        preview = mercy_server._stage4_plan_preview_response(
            GOAL, str(workdir),
            project_session_id=project_id,
            prior_state=preview,
            answers=PREFERENCE_ANSWERS,
        )
        print(f"  status after clarification = {preview.get('status')!r}")

    print("\nPhase: execute approved preview (build workers fire)")
    execution_result = (
        mercy_server._stage4_orchestrator(str(workdir), project_session_id=project_id)
        .execute_approved_preview(preview)
    )
    print(f"  overall_status = {execution_result.get('overall_status')!r}")
    files = execution_result.get("files") or []
    print(f"  files written: {files}")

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

    _prior_workdir["path"] = str(workdir)

    return {
        "contract": contract,
        "workdir": str(workdir),
        "preview": preview,
        "execution_result": execution_result,
    }


def semantic_eval_fn(build_output: Dict[str, Any]) -> Any:
    workdir = build_output["workdir"]
    contract = build_output["contract"]

    _section(f"SEMANTIC EVAL — workdir {Path(workdir).name}")
    result = run_semantic_eval(
        workdir, contract,
        proposer_chat_fn=chat_with_proposer,
        judge_chat_fn=chat_with_parent,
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

    _subsection("per-probe traces")
    for r in result.probe_results:
        print(f"  probe behavior   : {r.probe.behavior}")
        print(f"    exit_code      : {r.exit_code}")
        print(f"    stderr tail    : {r.stderr[-300:].strip()}")
        if r.passed_semantic is not None:
            print(f"    judge verdict  : {r.passed_semantic} | {r.judge_reasoning[:200]}")
        print()

    return result


def code_review_fn(build_output: Dict[str, Any], eval_result: Any) -> dict:
    _section("CODE REVIEW PASS — auditor reads the failing build")
    workdir = build_output.get("workdir")
    execution_result = build_output.get("execution_result") or {}
    files = list(execution_result.get("files") or [])
    py_files = [f for f in files if f.endswith(".py") and not f.startswith(".mercy_acceptance/")]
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
    failure_text = "\n".join(failure_summaries) or "Build failed semantic eval."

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


def batch_review_callback(batch_index: int, report: BatchReport) -> str:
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


def main() -> int:
    print(f"GOAL:\n  {GOAL}\n")
    print(f"Validation timestamp: {STAMP}\n")

    _reset_server_state()

    reports = run_iteration_loop_with_batches(
        initial_state={"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=semantic_eval_fn,
        revision_chat_fn=chat_with_parent,
        batch_size=3,
        max_batches=2,
        review_revision_callback=review_revision_callback,
        code_review_fn=code_review_fn,
        batch_review_callback=batch_review_callback,
        recommendation_chat_fn=chat_with_parent,
    )

    _section("FULL RUN COMPLETE")
    print(f"batches run: {len(reports)}")
    final = reports[-1] if reports else None
    if final is None:
        print("(no batches ran)")
        return 0
    print(f"final converged: {final.converged}")
    print(f"final iterations_used in last batch: {final.iterations.iterations_used}/{final.batch_size}")
    print()
    _section("PER-BATCH SUMMARY")
    for r in reports:
        print(f"\nBatch {r.batch_index}: converged={r.converged}, iterations={r.iterations.iterations_used}/{r.batch_size}")
        steps = r.iterations.steps
        for s in steps:
            verified = len(list(getattr(s.semantic_eval_result, "behaviors_verified", []) or []))
            failed = len(list(getattr(s.semantic_eval_result, "behaviors_failed", []) or []))
            print(f"  iter {s.iteration_index}: {verified} verified / {failed} failed")
            if s.code_issues:
                print(f"    code issues:")
                for ci in s.code_issues:
                    span = f"-{ci.get('span_end')}" if ci.get('span_end') else ""
                    print(f"      {ci.get('file')}:{ci.get('line')}{span} — {ci.get('reason')[:200]}")
        if not r.converged:
            print(f"  recommendation: {r.recommendation}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
