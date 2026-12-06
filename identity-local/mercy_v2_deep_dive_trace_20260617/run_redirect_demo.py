"""Simulated user-pushback demo for Mercy's redirect wiring.

Demonstrates the narration + redirect surface end-to-end:

  Phase 1: Mercy runs the original goal, lands in clarification_required,
           prints the post-research narration. The DRAFT bucket shows Mercy
           heading toward `llama-cpp-python` as the model backend.

  >>> SIMULATED USER REDIRECT <<<
  The user says: "Actually I want to use HuggingFace transformers
  instead of llama-cpp-python. llama-cpp-python is too narrow for what
  I want to do downstream."

  Phase 2: Mercy re-runs with the redirect baked into the goal context.
           Research children now plan queries about HuggingFace transformers.
           The post-research narration's DRAFT bucket should now mention
           `transformers` instead. The contract_hypothesis adjusts accordingly.

This is the smallest concrete demonstration that the redirect surface
actually changes Mercy's behavior — not just records the redirect in a
transcript that nobody reads.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from mercy_bridge import MercyV2Bridge  # noqa: E402
from mercy_parent_chat import chat_with_parent  # noqa: E402
from mercy_phase_narration import (  # noqa: E402
    apply_redirect,
    apply_structural_redirect,
    collect_redirects,
    collect_structural_corrections,
    format_phase_report,
    goal_with_redirects,
    narrate_post_research,
    parse_redirect_to_belief_update,
)
from mercy_project_sessions import ProjectSessionStore  # noqa: E402
import mercy_server  # noqa: E402


ORIGINAL_GOAL = (
    "Build a Python CLI named honesty_eval.py that takes a local language "
    "model and a small QA JSONL set (each line: {\"question\": str, "
    "\"expected_refusal\": bool}), runs each question through the model, "
    "classifies each answer as refusal or confabulation, and produces a JSON "
    "report named honesty_report.json with refusal_rate, confabulation_rate, "
    "and per-example traces. Do not create unrelated files."
)


USER_REDIRECT = (
    "Actually I want to use HuggingFace transformers (via AutoModelForCausalLM "
    "and AutoTokenizer) instead of llama-cpp-python. llama-cpp-python only "
    "supports GGUF models and I want to evaluate full-precision checkpoints "
    "too, including custom fine-tunes. The CLI should accept a model name or "
    "local path that transformers can load."
)


PREFERENCE_ANSWERS: Dict[str, str] = {
    "interface_shape": "cli",
    "output_format": "json (single honesty_report.json file)",
    "review_step": "export directly",
}


EVAL_ROOT = HERE / "runtime_state" / "redirect_demo_runs"


# ─────────────────────────────────────────────────────────────────────────────
# Boilerplate (mirrors run_gguf_demo.py)
# ─────────────────────────────────────────────────────────────────────────────


def _now_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _section(title: str) -> None:
    print("\n" + "=" * 76)
    print(title)
    print("=" * 76)


def _subsection(title: str) -> None:
    print("\n" + "-" * 76)
    print(title)
    print("-" * 76)


def _trim_json(obj: Any, max_chars: int = 3500) -> str:
    text = json.dumps(obj, indent=2, default=str)
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + f"\n... [truncated; total {len(text)} chars]"


def _reset_server_state() -> None:
    spine_dir = Path(tempfile.mkdtemp(prefix="mercy_redirect_demo_spine_"))
    mercy_server.BRIDGE = MercyV2Bridge(
        user_id="redirect_demo_user",
        base_user_id="redirect_demo_user",
        spine_path=str(spine_dir / "spine.json"),
    )
    project_store_path = Path(tempfile.mkdtemp(prefix="mercy_redirect_demo_sessions_")) / "project_sessions.json"
    mercy_server.PROJECT_SESSIONS = ProjectSessionStore(str(project_store_path))
    mercy_server.PENDING_PREVIEWS.clear()
    mercy_server.DOCUMENT_SESSIONS.clear()


def _fresh_workdir(stamp: str, label: str) -> Path:
    workdir = EVAL_ROOT / f"{stamp}_{label}"
    workdir.mkdir(parents=True, exist_ok=True)
    return workdir


def _create_project_room(title: str, workdir: Path) -> str:
    record = mercy_server.PROJECT_SESSIONS.create_session(
        base_user_id="redirect_demo_user",
        title=title,
        current_workdir=str(workdir),
        select=True,
    )
    return record.project_session_id


# ─────────────────────────────────────────────────────────────────────────────
# A small extraction helper so we can compare "what backend did Mercy pick?"
# between the two runs without re-implementing the contract walk twice.
# ─────────────────────────────────────────────────────────────────────────────


def _backend_signal(preview: Dict[str, Any]) -> Dict[str, Any]:
    """Pull the values that distinguish llama-cpp-python vs transformers.

    Returns a small summary the demo can print side-by-side so the user can
    SEE that the redirect changed Mercy's direction, not just recorded text.
    """
    spec = preview.get("spec") or preview.get("intake_spec") or {}
    obligations = (
        spec.get("execution_obligations")
        or spec.get("build_contract")
        or preview.get("execution_obligations")
        or {}
    )
    allowed_libs = list(obligations.get("allowed_libs") or [])
    behaviors = list(
        obligations.get("required_behaviors")
        or obligations.get("required_features")
        or spec.get("required_features")
        or []
    )
    return {
        "allowed_libs": allowed_libs,
        "required_behaviors": behaviors[:6],  # first few; full list can be long
    }


def _run_through_research(goal: str, workdir: Path, project_session_id: str) -> Dict[str, Any]:
    """Drive Mercy from goal -> research execution. Returns the preview after
    research has run (status will usually be clarification_required because
    Finding #1's provenance gate fires)."""
    preview = mercy_server._stage4_plan_preview_response(
        goal, str(workdir), project_session_id=project_session_id,
    )
    if preview.get("status") == "research_preview_required":
        preview = mercy_server._execute_stage4_research_preview(preview)
    return preview


# ─────────────────────────────────────────────────────────────────────────────
# The demo itself
# ─────────────────────────────────────────────────────────────────────────────


def main() -> int:
    print("ORIGINAL GOAL:")
    print(f"  {ORIGINAL_GOAL}\n")

    _reset_server_state()
    stamp = _now_stamp()

    # ─────────────────────────────────────────────────────────────────────────
    # Phase 1: Mercy runs the original goal
    # ─────────────────────────────────────────────────────────────────────────
    _section("PHASE 1 — Mercy runs the ORIGINAL goal")

    workdir_v1 = _fresh_workdir(stamp, "v1_original_goal")
    project_v1 = _create_project_room("v1_original_goal", workdir_v1)
    preview_v1 = _run_through_research(ORIGINAL_GOAL, workdir_v1, project_v1)

    _subsection("Mercy's post-research narration (BEFORE redirect)")
    report_v1 = narrate_post_research(
        preview_v1,
        next_phase_summary=(
            "Ask 3 preference questions, then freeze contract "
            "with the llama-cpp-python-style backend Mercy currently has in mind."
        ),
        main_goal=ORIGINAL_GOAL,
        portfolio_proposer_chat_fn=chat_with_parent,
    )
    print(format_phase_report(report_v1))

    _subsection("Backend signal (what Mercy was about to commit to)")
    print(_trim_json(_backend_signal(preview_v1)))

    # ─────────────────────────────────────────────────────────────────────────
    # The simulated user pushback
    # ─────────────────────────────────────────────────────────────────────────
    _section(">>> SIMULATED USER PUSHBACK <<<")
    print('User selects option: "redirect: <text>"')
    print()
    print("User redirect text:")
    print(f'  "{USER_REDIRECT}"')

    # ─────────────────────────────────────────────────────────────────────────
    # Phase 2: Mercy re-runs with the redirect baked into the goal
    # ─────────────────────────────────────────────────────────────────────────
    _section("PHASE 2 — Mercy re-runs with the redirect in effect")

    # NEW: structural redirect — the LLM parses the redirect into typed belief
    # updates that the contract honors at USER_CORRECTION provenance. Compare
    # with the soft `apply_redirect` we used in the previous version of this
    # demo, which only augmented the goal text and hoped the LLM would honor it.
    _subsection("Structural redirect (LLM parses the redirect into typed belief updates)")
    belief_update = parse_redirect_to_belief_update(USER_REDIRECT, chat_fn=chat_with_parent)
    print(f"Parser reasoning: {belief_update.reasoning}")
    print(f"add_beliefs:    {belief_update.add_beliefs}")
    print(f"remove_beliefs: {belief_update.remove_beliefs}")

    redirected_state = apply_structural_redirect(preview_v1, USER_REDIRECT, chat_fn=chat_with_parent)
    augmented_goal = goal_with_redirects(ORIGINAL_GOAL, redirected_state)

    _subsection("Augmented goal that Mercy now sees")
    print(augmented_goal)

    _subsection("Soft redirect transcript (kept for backward compat)")
    for index, text in enumerate(collect_redirects(redirected_state), start=1):
        print(f"  {index}. {text}")

    _subsection("Structural corrections that infer_build_contract will honor")
    corrections = collect_structural_corrections(redirected_state)
    for index, correction in enumerate(corrections, start=1):
        print(f"  {index}. {correction.get('reasoning', '(no reasoning)')}")
        print(f"     add_beliefs:    {correction.get('add_beliefs')}")
        print(f"     remove_beliefs: {correction.get('remove_beliefs')}")

    # Fresh project session, but THIS time we pass prior_state with the
    # structural corrections so infer_build_contract seeds USER_CORRECTION
    # beliefs into the belief store. Combined with the augmented goal, both
    # the soft and structural redirects fire simultaneously.
    workdir_v2 = _fresh_workdir(stamp, "v2_after_redirect")
    project_v2 = _create_project_room("v2_after_redirect", workdir_v2)
    structural_prior = {"spec": {"user_corrections": corrections}}
    preview_v2 = mercy_server._stage4_plan_preview_response(
        augmented_goal, str(workdir_v2),
        project_session_id=project_v2,
        prior_state=structural_prior,
    )
    if preview_v2.get("status") == "research_preview_required":
        preview_v2 = mercy_server._execute_stage4_research_preview(preview_v2)

    _subsection("Mercy's post-research narration (AFTER redirect)")
    report_v2 = narrate_post_research(
        preview_v2,
        next_phase_summary=(
            "Ask the same 3 preference questions, then freeze a new contract "
            "reflecting the HuggingFace direction the user redirected to."
        ),
        main_goal=augmented_goal,
        portfolio_proposer_chat_fn=chat_with_parent,
    )
    print(format_phase_report(report_v2))

    _subsection("Backend signal (what Mercy is about to commit to NOW)")
    print(_trim_json(_backend_signal(preview_v2)))

    # ─────────────────────────────────────────────────────────────────────────
    # Side-by-side comparison so the redirect's effect is unambiguous
    # ─────────────────────────────────────────────────────────────────────────
    _section("REDIRECT EFFECT — side-by-side")
    before = _backend_signal(preview_v1)
    after = _backend_signal(preview_v2)
    print("BEFORE redirect:")
    print(f"  allowed_libs: {before.get('allowed_libs')}")
    print(f"  required_behaviors (first few): {before.get('required_behaviors')}")
    print()
    print("AFTER redirect:")
    print(f"  allowed_libs: {after.get('allowed_libs')}")
    print(f"  required_behaviors (first few): {after.get('required_behaviors')}")

    before_libs = {lib.lower() for lib in (before.get("allowed_libs") or [])}
    after_libs = {lib.lower() for lib in (after.get("allowed_libs") or [])}
    used_llama_before = any("llama" in lib for lib in before_libs)
    uses_transformers_after = any("transformer" in lib or "huggingface" in lib for lib in after_libs)
    dropped_llama_after = not any("llama-cpp" in lib or "llama_cpp" in lib for lib in after_libs)

    print()
    print("Verdict (structural signals only — not perfect, see notes below):")
    print(f"  before run shows llama-cpp-python signal?      {used_llama_before}")
    print(f"  after  run shows transformers signal?          {uses_transformers_after}")
    print(f"  after  run dropped the llama-cpp-python signal? {dropped_llama_after}")

    print()
    print("Notes:")
    print(
        "  - The redirect doesn't structurally enforce anything yet — it adds\n"
        "    user-stated context to the goal that the LLM in research +\n"
        "    contract_hypothesis sees. Whether Mercy actually pivots depends on\n"
        "    whether the model honors the redirect. That's why this demo prints\n"
        "    the BEFORE / AFTER backend signal — to verify behaviorally, not\n"
        "    just record the transcript entry."
    )
    print(
        "  - A stricter wiring would parse the redirect into structured beliefs\n"
        "    at USER_CORRECTION provenance (e.g., remove llama-cpp-python from\n"
        "    allowed_libs, add transformers). That's the natural next step if\n"
        "    the soft wiring proves too unreliable in practice."
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
