"""Let Mercy's ACTUAL parent author a certifier, then grade it with the deterministic mutation gate.

Tough-love arena (see memory feedback_mercy_autonomy_tough_love): Mercy's real Stage-4 pipeline
(qwen builder + glm parent, judge OFF) builds `certify.py` from the spec alone — no reference
solution, no held-out vectors. The mutation gate (model-free, no Claude in the verdict) then scores
the produced certifier for soundness (false-fails on the correct baseline) and sensitivity
(mutation score), bracketed by a weak control (floor) and the hand-written yardstick (ceiling).

Claude's role here is instrument + witness only: drive the build, run the gate, report verbatim.
We do NOT author or patch Mercy's certifier.

  ENG_TASK=decimal_money OLLAMA_HOST=https://ollama.com OLLAMA_API_KEY=... TAVILY_API_KEY=... \
  python -u run_certifier_authoring.py
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = "decimal_money"
HANDOUT = HERE / "registries" / "handouts" / "eng_certifiers" / "authoring" / "HANDOUT_CERTIFY_DECIMAL_MONEY.md"
OUT_DIR = HERE / "experiments" / "out" / "certifier_authoring" / TASK

GOAL = (
    "Build a Python program named certify.py using ONLY the Python standard library. It is a "
    "CERTIFIER that checks whether a decimal-money program's output is correct WITHOUT being given "
    "the right answer. It reads one JSON object from stdin of the form "
    "{\"request\": {\"ops\": [...]}, \"response\": {\"results\": [...]}} and writes one JSON object "
    "to stdout {\"ok\": <bool>, \"reason\": <str>}, then exits 0. It must verify the response "
    "satisfies the rules every correct decimal-money output must satisfy: round(value, places) is "
    "round-half-to-even, on the 10^-places grid, within half a unit of value, ties to even, "
    "formatted to exactly places decimals; add(a, b) is the sum to 2 decimals; split(amount, ways) "
    "produces ways whole-cent parts summing EXACTLY to amount, as even as possible (first remainder "
    "parts each get one extra cent). It must CHECK these conditions by verifying properties of the "
    "response and must NOT hard-code or precompute expected answers or embed any input->output "
    "table (it must work on inputs it has never seen). Return ok=false for a wrong result and "
    "ok=true for a correct one. The handout HANDOUT_CERTIFY_DECIMAL_MONEY.md in the working "
    "directory has the full spec. Do not create unrelated files."
)

# --- Phase 2 (repair): feed the gate's DETERMINISTIC failure signal back, let Mercy revise.
#     CERT_REPAIR=1 augments the goal with the prior attempt + its real stderr (no hand-fix). ---
import subprocess as _sp  # noqa: E402

REPAIR = os.environ.get("CERT_REPAIR") == "1"
SUFFIX = "_repair" if REPAIR else ""
_seed = {HANDOUT.name: HANDOUT.read_text(encoding="utf-8")}
if REPAIR:
    _prior = OUT_DIR / "certify_mercy.py"
    _prior_code = _prior.read_text(encoding="utf-8") if _prior.exists() else ""
    _stderr = ""
    if _prior_code:
        try:
            _pr = _sp.run([sys.executable, str(_prior)],
                          input=json.dumps({"request": {"ops": [["round", "2.675", 2]]},
                                            "response": {"results": ["2.68"]}}),
                          capture_output=True, text=True, timeout=10)
            _stderr = (_pr.stderr or _pr.stdout or "").strip()[-700:]
        except Exception as _e:  # noqa: BLE001
            _stderr = str(_e)
    GOAL = (GOAL + "\n\nPREVIOUS ATTEMPT FAILED the deterministic gate: your certify.py was UNSOUND "
            "(it rejected correct outputs because it did not even run). Its actual stderr:\n"
            + _stderr + "\nProduce a corrected certify.py that parses, runs without crashing, and "
            "correctly checks the conditions on ANY input (no hard-coded answers). Your previous "
            "code follows; fix it:\n```python\n" + _prior_code + "\n```")
    _seed["certify.py"] = _prior_code  # seed prior as the deliverable so the builder edits in place

# --- env BEFORE importing val (it reads GOAL/seed at import) ---
os.environ["MERCY_V2_LOOP_GOAL"] = GOAL
os.environ["MERCY_V2_LOOP_SEED_FILES_JSON"] = json.dumps(_seed)
os.environ["MERCY_V2_EXECUTOR_MODEL"] = "qwen3-coder:480b-cloud"
os.environ["MERCY_V2_PARENT_MODEL"] = "glm-4.6:cloud"
os.environ["MERCY_V2_STAGE4_AUDITOR_MODEL"] = "glm-4.6:cloud"
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ["MERCY_V2_EVAL_JUDGE"] = "off"
os.environ.setdefault("MERCY_V2_LOOP_BATCH_SIZE", "1")
os.environ.setdefault("MERCY_V2_LOOP_MAX_BATCHES", "1")

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
except (AttributeError, ValueError):
    pass

import run_iteration_loop_validation as val  # noqa: E402
from mercy_iteration_loop import run_iteration_loop_with_batches, RevisionReview  # noqa: E402

sys.path.insert(0, str(HERE / "registries" / "handouts" / "eng_certifiers"))
import mutation_gate as mg  # noqa: E402
import certify_decimal_money as cdm  # noqa: E402  (yardstick ceiling)
from input_gen import gen_decimal_inputs  # noqa: E402

val.PREFERENCE_ANSWERS = {
    "interface_shape": "cli",
    "output_format": "single JSON object printed to stdout (no output file)",
    "review_step": "export directly",
}


def _reject(idx, eval_result, proposed, reasoning):
    return RevisionReview(accept=False)  # no auto-applied repair; one clean build


def build_certifier():
    val._reset_server_state()
    run_iteration_loop_with_batches(
        initial_state={"spec": {}},
        build_fn=val.build_fn,
        semantic_eval_fn=val.semantic_eval_fn,        # judge OFF -> structural only; we don't use it as the verdict
        revision_chat_fn=val.chat_with_parent,
        batch_size=1, max_batches=1,
        review_revision_callback=_reject,
        code_review_fn=val.code_review_fn,
        batch_review_callback=val.batch_review_callback,
        recommendation_chat_fn=val.chat_with_parent,
    )
    for wd in sorted(val.EVAL_ROOT.glob(f"{val.STAMP}_iter_*")):
        cand = wd / "certify.py"
        if cand.exists():
            return cand
        pys = [p for p in wd.glob("*.py") if p.name not in ("acceptance_test.py", "__semantic_eval_setup.py")]
        if pys:
            return pys[0]
    return None


def gate(cert_path: Path):
    base = (mg.REF / "decimal_money_correct.py").read_text(encoding="utf-8")
    inputs = mg._grader_requests("decimal_money") + gen_decimal_inputs(seed=11, n=10)  # never shown to Mercy
    usable, base_out, _mutants, records = mg.run_mutants(base, lambda a, b: a == b, inputs)
    return {
        "mercy": mg.score(mg.subprocess_certifier(cert_path), usable, base_out, records),
        "yardstick": mg.score(cdm.certify, usable, base_out, records),
        "weak": mg.score(mg.weak_certify_decimal, usable, base_out, records),
        "inputs_used": len(usable),
    }


def main() -> int:
    print(f"\n########## CERTIFIER AUTHORING (Mercy's parent) — {TASK} ##########")
    print(f"  mode: {'PHASE 2 repair (feedback from the gate)' if REPAIR else 'PHASE 1 first attempt'}")
    cert = build_certifier()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if cert is None:
        print("  Mercy did NOT produce a certifier file. (honest fall: no deliverable)")
        (OUT_DIR / f"run_record{SUFFIX}.json").write_text(json.dumps({"task": TASK, "produced": False}, indent=2), encoding="utf-8")
        return 1
    shutil.copy2(cert, OUT_DIR / f"certify_mercy{SUFFIX}.py")
    res = gate(cert)
    m, y, w = res["mercy"], res["yardstick"], res["weak"]
    verdict = ("UNSOUND (false-fails correct code)" if m["false_fails"] > 0
               else f"sound; mutation_score={m['mutation_score']}")
    record = {"task": TASK, "phase": 2 if REPAIR else 1, "produced": True, "produced_file": cert.name, "gate": res,
              "headline": {"mercy_false_fails": m["false_fails"], "mercy_score": m["mutation_score"],
                           "yardstick_score": y["mutation_score"], "weak_score": w["mutation_score"]}}
    (OUT_DIR / f"run_record{SUFFIX}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")

    print("\n########## VERDICT (deterministic mutation gate; no Claude) ##########")
    print(f"  inputs: {res['inputs_used']} | broken mutants: {m['broken']}")
    print(f"  MERCY's certifier : false_fails={m['false_fails']} | mutation_score={m['mutation_score']}  -> {verdict}")
    print(f"  weak floor        : {w['mutation_score']}   yardstick ceiling: {y['mutation_score']}")
    if m["false_fails"]:
        print(f"    false-fail reasons (sample): {m['false_fail_detail']}")
    if m.get("survivors"):
        print(f"    survivors (broken outputs Mercy's certifier missed): {m['survivors']}")
    print(f"\n  record + certify_mercy.py -> {OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
