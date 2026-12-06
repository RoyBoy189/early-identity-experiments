"""Re-run the csv_summary build loop driven by the INDEPENDENT acceptance harness
instead of Mercy's circular LLM semantic eval.

This is the integrity-controlled redo of the convergence experiment. Same builder
(qwen), same goal, same independent Claude code-review auditor, same Stage 4 build
machinery (reused from run_iteration_loop_validation) — only the JUDGE changes:

  - eval is INDEPENDENT of the builder (deterministic Python gold, no LLM judge),
  - BEHAVIOR-COVERING (includes the non-numeric / missing / empty edges that the
    audit showed Mercy's own eval never tested),
  - DETERMINISTIC and FIXED (no per-run lucky-draw fixtures, no run-until-pass).

"Converged" here = the produced program passes ALL independent fixtures. That is
an honest convergence claim: not circular, not cherry-picked, not inflated.

  OLLAMA_API_KEY=... python -u run_csv_acceptance_loop.py
"""

from __future__ import annotations

import os
import sys

# Must be set BEFORE importing the validation module — its GOAL is computed from
# env at import time. We reuse its proven stdlib build path verbatim.
os.environ.setdefault("MERCY_V2_LOOP_SCENARIO", "stdlib")
os.environ.setdefault("MERCY_V2_EXECUTOR_MODEL", "qwen3-coder:480b-cloud")
os.environ.setdefault("MERCY_V2_STAGE4_AUDITOR_MODEL", "claude-sonnet-4-6")
os.environ.setdefault("MERCY_V2_LOOP_BATCH_SIZE", "4")
os.environ.setdefault("MERCY_V2_LOOP_MAX_BATCHES", "1")

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
except (AttributeError, ValueError):
    pass

import run_iteration_loop_validation as val  # noqa: E402
from mercy_iteration_loop import run_iteration_loop_with_batches  # noqa: E402
from csv_summary_acceptance import evaluate_artifact, render_report  # noqa: E402

ARTIFACT_NAME = "csv_summary.py"


class _Verdict:
    def __init__(self, behavior: str, ok: bool, failure_summary: str):
        self.behavior = behavior
        self.behavior_verified = ok
        self.failure_summary = failure_summary


class _AcceptanceEval:
    """Adapts an AcceptanceResult to the shape the loop + code_review_fn read."""

    needs_clarification = None
    probe_results: list = []

    def __init__(self, result):
        self.acceptance = result
        self.overall_pass = bool(result.overall_pass)
        self.verdicts = [
            _Verdict(f"{r['fixture']} ({r['behavior']})", r["status"] == "pass", r["detail"])
            for r in result.per_fixture
        ]
        self.behaviors_verified = [v.behavior for v in self.verdicts if v.behavior_verified]
        self.behaviors_failed = [v.behavior for v in self.verdicts if not v.behavior_verified]


class _MissingEval:
    overall_pass = False
    needs_clarification = None
    probe_results: list = []
    acceptance = None

    def __init__(self):
        self.verdicts = [_Verdict("artifact_present", False, "csv_summary.py was not produced by the build")]
        self.behaviors_verified: list = []
        self.behaviors_failed = ["artifact_present"]


def acceptance_eval_fn(build_output):
    """Independent, deterministic eval — replaces Mercy's LLM semantic eval."""
    workdir = build_output.get("workdir")
    artifact = os.path.join(workdir, ARTIFACT_NAME) if workdir else ARTIFACT_NAME
    val._section("INDEPENDENT ACCEPTANCE EVAL (deterministic, behavior-covering, no LLM judge)")
    if not artifact or not os.path.exists(artifact):
        print(f"artifact missing: {artifact}")
        return _MissingEval()
    result = evaluate_artifact(artifact)
    print(render_report(result))
    return _AcceptanceEval(result)


def main() -> int:
    print(f"GOAL:\n  {val.GOAL}\n")
    print("EVAL: independent deterministic acceptance harness (csv_summary_acceptance)\n")
    val._reset_server_state()

    reports = run_iteration_loop_with_batches(
        initial_state={"spec": {}},
        build_fn=val.build_fn,
        semantic_eval_fn=acceptance_eval_fn,
        revision_chat_fn=val.chat_with_parent,
        batch_size=int(os.environ["MERCY_V2_LOOP_BATCH_SIZE"]),
        max_batches=int(os.environ["MERCY_V2_LOOP_MAX_BATCHES"]),
        review_revision_callback=val.review_revision_callback,
        code_review_fn=val.code_review_fn,
        batch_review_callback=val.batch_review_callback,
        recommendation_chat_fn=val.chat_with_parent,
    )
    result = reports[-1].iterations

    val._section("INDEPENDENT-EVAL LOOP COMPLETE")
    print(f"converged (ALL independent fixtures pass): {result.converged}")
    print(f"iterations_used: {result.iterations_used}/{result.max_iterations}")
    for note in result.notes:
        print(f"  - {note}")

    final = result.final_eval
    if getattr(final, "acceptance", None) is not None:
        val._section("FINAL INDEPENDENT ACCEPTANCE")
        print(render_report(final.acceptance))
    return 0 if result.converged else 1


if __name__ == "__main__":
    raise SystemExit(main())
