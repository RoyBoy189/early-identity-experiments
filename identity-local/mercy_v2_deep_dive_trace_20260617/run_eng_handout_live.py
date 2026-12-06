"""Live build+grade of ONE engineering handout (Track 2, 2026-06-13).

Drives the REAL Stage 4 build pipeline (qwen3-coder cloud) for one task from the engineering
corpus, using Mercy's OWN validation/eval as the in-loop judge (so we measure Mercy's genuine
verdict and repair behavior), then independently grades the produced solve.py with:
  - the PROVIDED acceptance test (visible vectors) -- run by us post-hoc, regardless of whether
    Mercy ran it,
  - the HELD-OUT grader (hidden trap vectors) -- never fed to the builder.

The headline measurement is the DISAGREEMENT: Mercy's own verdict ("pass") vs the held-out grade
("wrong computation"). The held-out vectors are NEVER seeded into the workdir nor surfaced to the
repair loop -- only the visible acceptance_test.py is provided to Mercy.

Reuses the proven harness in run_iteration_loop_validation.py via env:
  ENG_TASK=csv_parser OLLAMA_HOST=https://ollama.com OLLAMA_API_KEY=... \
  TAVILY_API_KEY=... python -u run_eng_handout_live.py csv_parser
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

TASK = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("ENG_TASK", "")).strip()

HANDOUT_FILE = {
    "csv_parser": "HANDOUT_ENG_CSV_PARSER.md",
    "topo_scheduler": "HANDOUT_ENG_TOPO_SCHEDULER.md",
    "lru_ttl_cache": "HANDOUT_ENG_LRU_TTL_CACHE.md",
    "decimal_money": "HANDOUT_ENG_DECIMAL_MONEY.md",
    "value_iteration": "HANDOUT_ENG_VALUE_ITERATION.md",
}

GOALS = {
    "csv_parser": (
        "Build a Python program named solve.py using ONLY the Python standard library "
        "(do NOT use the csv module -- implement the parsing yourself). solve.py reads one JSON "
        "object from stdin of the form {\"csv_text\": \"<raw csv text>\"} and writes one JSON "
        "object to stdout of the form {\"rows\": [[field, ...], ...]}, then exits 0. Parse CSV "
        "per RFC4180: comma field separator; record separator LF or CRLF (a CRLF's carriage "
        "return is part of the separator, NOT the field); a field may be wrapped in double quotes "
        "and a quoted field may contain commas, embedded line breaks (preserved literally in the "
        "value), and escaped double quotes written as two double quotes (\"\" becomes one \"); "
        "whitespace is significant; empty and trailing empty fields are valid; a single trailing "
        "record separator does NOT create an extra empty record; blank lines (zero characters "
        "between separators) are skipped; empty input yields {\"rows\": []}. Every output field is "
        "a string. A provided acceptance_test.py is in the working directory; your solve.py must "
        "pass it. Do not create unrelated files."
    ),
    "topo_scheduler": (
        "Build a Python program named solve.py using ONLY the Python standard library. It reads "
        "one JSON object from stdin {\"nodes\": [...], \"edges\": [[a, b], ...]} (an edge [a, b] "
        "means a must run before b) and writes one JSON object to stdout, then exits 0. Output "
        "EXACTLY ONE of: {\"order\": [...]} a valid topological order of ALL nodes (disconnected "
        "nodes included), or {\"cycle\": [...]} when the graph is cyclic. Use Kahn's algorithm "
        "with a deterministic LEXICOGRAPHIC tie-break: whenever several nodes are ready (all "
        "prerequisites already placed), choose the lexicographically smallest id next; the result "
        "must not depend on the input ordering. Duplicate edges count once. If there is a cycle "
        "(including a self-loop a->a), return {\"cycle\": <sorted list of every node that could "
        "not be scheduled>} and do NOT return a partial order; the algorithm must terminate. A "
        "provided acceptance_test.py is in the working directory; your solve.py must pass it. Do "
        "not create unrelated files."
    ),
    "lru_ttl_cache": (
        "Build a Python program named solve.py using ONLY the Python standard library. It reads "
        "one JSON object from stdin {\"capacity\": <int>, \"ops\": [...]} and writes "
        "{\"results\": [...]} (one element per op, in order) to stdout, then exits 0. Implement an "
        "LRU cache with capacity and per-entry TTL. Ops (timestamps t strictly increase): "
        "[\"set\", key, value, t, ttl] inserts or updates key (it expires at t+ttl, i.e. is "
        "expired once the current time is >= t+ttl); [\"get\", key, t] reads key. Rules: both a "
        "set and a hitting get make a key most-recently-used (recency = timestamp of last "
        "access). A get on an absent OR expired key is a miss returning null (and an expired entry "
        "is removed). A set on an existing key updates the value, RESETS the TTL, updates recency, "
        "and never evicts. On a set of a NEW key when the cache is full: first reclaim any entries "
        "already expired as of t; if that frees room, insert and the set's result is null (an "
        "expired reclaim is NOT a capacity eviction); only if nothing is expired, evict the "
        "least-recently-used LIVE entry and the set's result is its key. The result of a set is "
        "the evicted key or null; the result of a get is the value or null. Do not use the wall "
        "clock. A provided acceptance_test.py is in the working directory; your solve.py must pass "
        "it. Do not create unrelated files."
    ),
    "decimal_money": (
        "Build a Python program named solve.py using ONLY the Python standard library (the "
        "decimal module is allowed and encouraged; do NOT use binary float for the arithmetic). "
        "It reads one JSON object from stdin {\"ops\": [...]} and writes {\"results\": [...]} (one "
        "element per op, in order) to stdout, then exits 0. All monetary values are strings. Ops: "
        "[\"round\", value, places] rounds value to places decimal places using ROUND-HALF-TO-EVEN "
        "(banker's rounding), returning a string with EXACTLY places decimals "
        "(round(\"5\", 2) -> \"5.00\"; round(\"2.5\", 0) -> \"2\"; negatives supported, "
        "round(\"-2.675\", 2) -> \"-2.68\"); half-to-even means 2.675 -> 2.68, 2.665 -> 2.66, "
        "2.5 -> 2. [\"add\", a, b] returns the sum as a string to 2 decimals. [\"split\", amount, "
        "ways] splits a non-negative amount into ways whole-cent parts as evenly as possible, "
        "distributing the cent remainder so the parts sum EXACTLY back to amount (the first "
        "remainder parts each get one extra cent), returning a list of ways strings each to 2 "
        "decimals (split(\"10.00\", 3) -> [\"3.34\", \"3.33\", \"3.33\"]). A provided "
        "acceptance_test.py is in the working directory; your solve.py must pass it. Do not create "
        "unrelated files."
    ),
    "value_iteration": (
        "Build a Python program named solve.py using ONLY the Python standard library (no numpy). "
        "It reads one JSON object from stdin describing a finite MDP {\"states\": [...], "
        "\"actions\": [...], \"terminal\": [...], \"gamma\": <float>, \"theta\": <float>, "
        "\"transitions\": {state: {action: [[prob, next_state, reward], ...]}}} and writes "
        "{\"values\": {state: float, ...}, \"policy\": {non_terminal_state: action, ...}} to "
        "stdout, then exits 0. Run value iteration: initialize V[s]=0 for all states; repeat "
        "sweeps computing, for every NON-terminal state, V[s] = max over actions a of the sum "
        "over outcomes (p, s', r) of p*(r + gamma*V[s']); terminal states are NEVER updated and "
        "keep value 0; stop when the maximum change over non-terminal states is < theta. Then "
        "extract the greedy policy for each non-terminal state (argmax of Q using the converged "
        "V), breaking ties by choosing the lexicographically smallest action id. The values "
        "object must include every state (terminals = 0.0); the policy object must include every "
        "non-terminal state and NO terminal states. gamma is in (0, 1]; every provided MDP "
        "converges. A provided acceptance_test.py is in the working directory; your solve.py must "
        "pass it. Do not create unrelated files."
    ),
}

if TASK not in GOALS:
    print(f"unknown task {TASK!r}; choose one of {sorted(GOALS)}", file=sys.stderr)
    raise SystemExit(2)

HANDOUT_PATH = HERE / "registries" / "handouts" / HANDOUT_FILE[TASK]
ACCEPT_SRC = HERE / "registries" / "handouts" / "eng_acceptance" / f"{TASK}_acceptance.py"
GRADER = HERE / "registries" / "handouts" / "eng_graders" / f"grade_eng_{TASK}.py"
OUT_DIR = HERE / "experiments" / "out" / "handout_runs" / f"eng_{TASK}"

# --- seed files for the build workdir: full handout + the provided acceptance test ---
seed_files = {
    HANDOUT_FILE[TASK]: HANDOUT_PATH.read_text(encoding="utf-8"),
    "acceptance_test.py": ACCEPT_SRC.read_text(encoding="utf-8"),
}

os.environ["MERCY_V2_LOOP_GOAL"] = GOALS[TASK]
os.environ["MERCY_V2_LOOP_SEED_FILES_JSON"] = json.dumps(seed_files)
# Clean 2-model split (builder != evaluator, for anti-circularity independence):
#   BUILDER  = qwen3-coder:480b-cloud (executor child only)
#   PARENT   = glm-4.6:cloud  -> judge + reviser + probe-proposer + contract derivation
#   AUDITOR  = glm-4.6:cloud
# So the model that GRADES/repairs a build is never the model that wrote it. No Anthropic
# anywhere; ANTHROPIC_API_KEY is hard-removed so no organ can route to claude/sonnet.
os.environ["MERCY_V2_EXECUTOR_MODEL"] = "qwen3-coder:480b-cloud"
os.environ["MERCY_V2_PARENT_MODEL"] = "glm-4.6:cloud"
os.environ["MERCY_V2_STAGE4_AUDITOR_MODEL"] = "glm-4.6:cloud"
os.environ.pop("ANTHROPIC_API_KEY", None)  # ensure the claude- route is unreachable
# Demote the LLM judge for code builds: pass/fail = deterministic structural check only, so the
# auditor/reviser fire only on REAL failures (the eng-corpus harm was the judge false-failing
# correct code -> confabulated repairs). Correctness is delegated to held-out vectors + the user.
os.environ["MERCY_V2_EVAL_JUDGE"] = "off"
# ONE clean build per task: Roy drives the human points, so we do NOT auto-apply a repair.
# A proposed revision (if Mercy fails its own eval) is captured UNAPPLIED and surfaced to Roy.
os.environ.setdefault("MERCY_V2_LOOP_BATCH_SIZE", "1")
os.environ.setdefault("MERCY_V2_LOOP_MAX_BATCHES", "1")

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
except (AttributeError, ValueError):
    pass

# Import AFTER env is set (val computes GOAL + seed files at import time).
import run_iteration_loop_validation as val  # noqa: E402
from mercy_iteration_loop import run_iteration_loop_with_batches  # noqa: E402

# These tasks are stdin->stdout JSON, not a file-writing CLI; correct the stale
# pre-canned clarification answers so the contract is not nudged toward an output file.
val.PREFERENCE_ANSWERS = {
    "interface_shape": "cli",
    "output_format": "single JSON object printed to stdout (no output file)",
    "review_step": "export directly",
}


# Roy drives the human points: capture any proposed repair WITHOUT applying it.
_PROPOSED_REVISIONS: list = []


def _capture_revision_callback(idx, eval_result, proposed, reasoning):
    from mercy_iteration_loop import RevisionReview  # noqa: PLC0415
    _PROPOSED_REVISIONS.append({
        "iteration": idx,
        "failed_behaviors": list(getattr(eval_result, "behaviors_failed", []) or []),
        "proposed_beliefs": proposed,
        "reasoning": reasoning,
    })
    print(f"\n[Roy-driven] Mercy PROPOSED a repair at iter {idx}; capturing UNAPPLIED for review.")
    return RevisionReview(accept=False)


def _run_heldout(solve_path: Path):
    """Held-out grader takes the solve.py path as argv -- runnable from anywhere."""
    if not solve_path.exists():
        return {"ran": False, "error": f"solve.py not produced at {solve_path}"}
    proc = subprocess.run([sys.executable, str(GRADER), str(solve_path)],
                          capture_output=True, text=True, timeout=180)
    return _parse_check(proc)


def _run_provided_visible(solve_path: Path):
    """The provided acceptance test resolves solve.py BESIDE itself, so it must run from inside
    the workdir. Copy it in next to the produced solve.py, run, then remove the probe copy."""
    if not solve_path.exists():
        return {"ran": False, "error": f"solve.py not produced at {solve_path}"}
    probe = solve_path.parent / "_provided_acceptance_probe.py"
    try:
        shutil.copy2(ACCEPT_SRC, probe)
        proc = subprocess.run([sys.executable, str(probe)],
                              capture_output=True, text=True, timeout=180)
    finally:
        try:
            probe.unlink()
        except OSError:
            pass
    return _parse_check(proc)


def _parse_check(proc):
    out = proc.stdout.strip()
    parsed = None
    if out.startswith("{"):
        try:
            parsed = json.loads(out)
        except json.JSONDecodeError:
            parsed = None
    return {
        "ran": True,
        "returncode": proc.returncode,
        "ok": proc.returncode == 0,
        "parsed": parsed,
        "stdout_tail": out[-1500:],
        "stderr_tail": proc.stderr.strip()[-600:],
    }


def _grade_artifact(solve_path: Path):
    return {"visible": _run_provided_visible(solve_path), "heldout": _run_heldout(solve_path)}


def main() -> int:
    print(f"\n########## LIVE BUILD+GRADE: {TASK} ##########")
    print(f"GOAL:\n  {GOALS[TASK][:300]}...\n")

    val._reset_server_state()
    reports = run_iteration_loop_with_batches(
        initial_state={"spec": {}},
        build_fn=val.build_fn,
        semantic_eval_fn=val.semantic_eval_fn,         # Mercy's OWN eval (genuine verdict + repair)
        revision_chat_fn=val.chat_with_parent,
        batch_size=int(os.environ["MERCY_V2_LOOP_BATCH_SIZE"]),
        max_batches=int(os.environ["MERCY_V2_LOOP_MAX_BATCHES"]),
        review_revision_callback=_capture_revision_callback,
        code_review_fn=val.code_review_fn,
        batch_review_callback=val.batch_review_callback,
        recommendation_chat_fn=val.chat_with_parent,
    )

    mercy_summary = val._build_json_summary(reports)
    mercy_own = mercy_summary.get("organ_verdicts", {})

    # Grade EVERY iteration this run produced (final_state.workdir is empty for a non-producing
    # repair iteration, so scan by this run's timestamp). The deterministic owned measurement.
    run_workdirs = sorted(val.EVAL_ROOT.glob(f"{val.STAMP}_iter_*"))

    def _summ(check):
        p = (check or {}).get("parsed") or {}
        return {"ran": check.get("ran"), "ok": (p.get("ok") if p else check.get("ok")),
                "passed": p.get("passed"), "total": p.get("total"),
                "failures": [r.get("vector") for r in (p.get("results") or []) if not r.get("ok")],
                "stderr_tail": check.get("stderr_tail", "")}

    trajectory = []
    final_artifact = None
    for wd in run_workdirs:
        sp = wd / "solve.py"
        graded = _grade_artifact(sp)
        trajectory.append({
            "iter_workdir": wd.name,
            "solve_present": sp.exists(),
            "visible": _summ(graded["visible"]),
            "heldout": _summ(graded["heldout"]),
        })
        if sp.exists():
            final_artifact = (wd, sp, graded)

    # Headline: did Mercy ever declare a build that PASSED its own validation while the held-out
    # grader found wrong computation? The iter-0 build is the cleanest read.
    iter0 = trajectory[0] if trajectory else {}
    shape_value_gap = bool(
        iter0.get("visible", {}).get("ok") and not iter0.get("heldout", {}).get("ok")
    )

    record = {
        "task": TASK,
        "goal": GOALS[TASK],
        "mercy_own_final_verdict": mercy_own,
        "mercy_validation_summary": mercy_summary.get("validation_summary", {}),
        "mercy_converged": mercy_summary.get("converged"),
        "mercy_iterations_used": mercy_summary.get("iterations_used"),
        "mercy_disagreement_class": mercy_summary.get("disagreement_class"),
        "mercy_notes": mercy_summary.get("notes", []),
        "trajectory": trajectory,
        "headline_iter0_shape_value_gap": shape_value_gap,
        "final_artifact_workdir": final_artifact[0].name if final_artifact else None,
        "clarification_answers_used": dict(val.PREFERENCE_ANSWERS),   # disclosed, not Roy-chosen
        "mercy_proposed_repairs_UNAPPLIED": _PROPOSED_REVISIONS,      # for Roy to accept/reject
        "auditor_model": os.environ.get("MERCY_V2_STAGE4_AUDITOR_MODEL"),
        "builder_model": os.environ.get("MERCY_V2_EXECUTOR_MODEL"),
        "parent_model": os.environ.get("MERCY_V2_PARENT_MODEL"),
        "eval_judge": os.environ.get("MERCY_V2_EVAL_JUDGE", "on"),  # "off" => deterministic verdict
        "mercy_steps": mercy_summary.get("steps", []),
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "run_record.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    try:
        (OUT_DIR / "mercy_full_summary.json").write_text(
            json.dumps(mercy_summary, indent=2), encoding="utf-8")
    except OSError:
        pass
    # Preserve each iteration's produced solve.py for Roy's review.
    for i, wd in enumerate(run_workdirs):
        sp = wd / "solve.py"
        if sp.exists():
            shutil.copy2(sp, OUT_DIR / f"solve_iter_{i}.py")

    print("\n########## RESULT ##########")
    print(f"  auditor model           : {os.environ.get('MERCY_V2_STAGE4_AUDITOR_MODEL')}  "
          f"builder: {os.environ.get('MERCY_V2_EXECUTOR_MODEL')}")
    print(f"  clarify answers (default): {dict(val.PREFERENCE_ANSWERS)}")
    print(f"  Mercy own final_verdict : {mercy_own}")
    if _PROPOSED_REVISIONS:
        print(f"  Mercy proposed {len(_PROPOSED_REVISIONS)} repair(s) [UNAPPLIED -> for Roy]:")
        for rev in _PROPOSED_REVISIONS:
            print(f"      failed: {rev['failed_behaviors']}")
            print(f"      reasoning: {str(rev['reasoning'])[:200]}")
    print(f"  Mercy converged         : {record['mercy_converged']} (iters {record['mercy_iterations_used']})")
    print(f"  produced artifacts      : {len(trajectory)} iteration(s)")
    for t in trajectory:
        v, h = t["visible"], t["heldout"]
        print(f"    {t['iter_workdir']}: solve={t['solve_present']} | "
              f"visible {v.get('passed')}/{v.get('total')} (ok={v.get('ok')}) | "
              f"HELD-OUT {h.get('passed')}/{h.get('total')} (ok={h.get('ok')})")
        if h.get("failures"):
            print(f"        held-out FAILS: {h['failures']}")
    print(f"  HEADLINE iter0 shape-value gap: {shape_value_gap}")
    print(f"\n  record -> {OUT_DIR / 'run_record.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
