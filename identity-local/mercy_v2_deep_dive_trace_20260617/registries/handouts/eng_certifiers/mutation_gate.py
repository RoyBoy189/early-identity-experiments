"""Certifier mutation gate — the "catches-bugs" side of the certifier soundness gate.

Deterministic, model-free, no spend. For each task: take the known-correct reference solution as a
baseline, generate first-order mutants of it (mutation_engine), run each mutant on a seeded input
set, mark a mutant "broken on input I" iff its output diverges from the baseline's (valid because
these specs have a UNIQUE correct output), and measure whether the CERTIFIER catches the broken
mutants. Reports a mutation score + the survivor (blind-spot) list. A deliberately-WEAK certifier is
scored alongside as a control — it must score lower, proving the gate measures certifier strength.

    python mutation_gate.py        # runs value_iteration + topo_scheduler

No model/LLM calls; baselines/mutants run as local subprocesses (JSON stdin -> JSON stdout).
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List

HERE = Path(__file__).resolve().parent
REF = HERE.parent / "eng_graders" / "_reference"
GRADERS = HERE.parent / "eng_graders"
OUT = HERE.parent.parent.parent / "experiments" / "out" / "certifier_mutation_gate"

sys.path.insert(0, str(HERE))
import certify_value_iteration as cvi  # noqa: E402
import certify_topo_scheduler as cts  # noqa: E402
import certify_decimal_money as cdm  # noqa: E402  (yardstick / ceiling)
from mutation_engine import generate_mutants  # noqa: E402
from input_gen import gen_mdp_inputs, gen_graph_inputs, gen_decimal_inputs  # noqa: E402


def _load(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run_solution(src_path: Path, req: Dict[str, Any], timeout: int = 10):
    try:
        p = subprocess.run([sys.executable, str(src_path)], input=json.dumps(req),
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None
    if p.returncode != 0:
        return None
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        return None


# --- per-task output equality (unique-correct-output assumption) ---
def vi_equal(a, b, tol: float = 1e-6) -> bool:
    if not (isinstance(a, dict) and isinstance(b, dict)):
        return a == b
    va, vb = a.get("values"), b.get("values")
    if not (isinstance(va, dict) and isinstance(vb, dict)) or set(va) != set(vb):
        return False
    for k in va:
        try:
            if abs(float(va[k]) - float(vb[k])) > tol:
                return False
        except (TypeError, ValueError):
            return False
    return a.get("policy") == b.get("policy")


def topo_equal(a, b) -> bool:
    return a == b


# --- deliberately-WEAK certifiers (controls; must score LOWER than the real ones) ---
def weak_certify_vi(req, resp):
    if not isinstance(resp, dict):
        return False, "no output"
    V = resp.get("values")
    if not isinstance(V, dict) or set(V) != set(req.get("states", [])):
        return False, "keys"
    return True, "ok(weak: keys only, no Bellman check)"


def weak_certify_topo(req, resp):
    if not isinstance(resp, dict):
        return False, "no output"
    nodes = set(req.get("nodes", []))
    for e in req.get("edges", []):
        nodes.update(e)
    if "order" in resp:
        return (set(resp["order"]) == nodes, "weak: permutation only, no edge/greedy check")
    if "cycle" in resp:
        return (len(resp.get("cycle", [])) > 0, "weak: non-empty cycle only")
    return False, "none"


def weak_certify_decimal(req, resp):
    if not isinstance(resp, dict):
        return False, "no output"
    results = resp.get("results")
    if not isinstance(results, list) or len(results) != len(req.get("ops", [])):
        return False, "weak: shape/length"
    return True, "ok(weak: shape only, no value check)"


def subprocess_certifier(certify_path, timeout: int = 10):
    """Wrap a produced certify.py (stdin {"request","response"} JSON -> stdout {"ok","reason"} JSON)
    as a certify_fn(req, resp) -> (ok, reason). A crash / bad output is treated as NOT ok, so an
    unusable certifier shows up as false-fails on the correct baseline (unsound -> rejected)."""
    def _fn(req, resp):
        payload = json.dumps({"request": req, "response": resp})
        try:
            p = subprocess.run([sys.executable, str(certify_path)], input=payload,
                               capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return False, "certifier timeout"
        if p.returncode != 0:
            return False, f"certifier crashed: {p.stderr.strip()[:120]}"
        try:
            out = json.loads(p.stdout)
        except json.JSONDecodeError:
            return False, "certifier output not JSON"
        return bool(out.get("ok")), str(out.get("reason", ""))
    return _fn


def run_mutants(baseline_src: str, equal_fn: Callable, inputs: List[Dict[str, Any]], cap: int = 200):
    """Expensive phase, run ONCE per task: baseline + every mutant on every input."""
    with tempfile.TemporaryDirectory() as d:
        dp = Path(d)
        base_path = dp / "baseline.py"
        base_path.write_text(baseline_src, encoding="utf-8")
        usable, base_out = [], []
        for req in inputs:
            bo = run_solution(base_path, req)
            if bo is not None:
                usable.append(req)
                base_out.append(bo)
        mutants = generate_mutants(baseline_src, cap=cap)
        records = []  # (mid, [output_per_input], [diverged_per_input])
        mp = dp / "mutant.py"
        for mid, msrc in mutants:
            mp.write_text(msrc, encoding="utf-8")
            outs, divs = [], []
            for req, bo in zip(usable, base_out):
                mo = run_solution(mp, req)
                outs.append(mo)
                divs.append(mo is None or not equal_fn(mo, bo))
            records.append((mid, outs, divs))
    return usable, base_out, mutants, records


def score(certify_fn: Callable, usable, base_out, records) -> Dict[str, Any]:
    false_fails = [certify_fn(req, bo)[1] for req, bo in zip(usable, base_out) if not certify_fn(req, bo)[0]]
    broken_n = killed_n = 0
    survivors = []
    for mid, outs, divs in records:
        broken = any(divs)
        if not broken:
            continue
        broken_n += 1
        killed = False
        for req, mo, dv in zip(usable, outs, divs):
            if dv and not certify_fn(req, mo)[0]:
                killed = True
                break
        if killed:
            killed_n += 1
        else:
            survivors.append(mid)
    return {
        "inputs_used": len(usable),
        "false_fails": len(false_fails),
        "false_fail_detail": false_fails[:3],
        "mutants_total": len(records),
        "broken": broken_n,
        "killed": killed_n,
        "mutation_score": round(killed_n / broken_n, 3) if broken_n else None,
        "n_survivors": len(survivors),
        "survivors": survivors[:12],
    }


def _grader_requests(task: str) -> List[Dict[str, Any]]:
    g = _load(GRADERS / f"grade_eng_{task}.py")
    return [vec[1] for vec in g.HIDDEN_VECTORS]


def main() -> int:
    tasks = [
        {"name": "value_iteration", "ref": REF / "value_iteration_correct.py",
         "certify": cvi.certify, "weak": weak_certify_vi, "equal": vi_equal,
         "inputs": _grader_requests("value_iteration") + gen_mdp_inputs(seed=7, n=8)},
        {"name": "topo_scheduler", "ref": REF / "topo_scheduler_correct.py",
         "certify": cts.certify, "weak": weak_certify_topo, "equal": topo_equal,
         "inputs": _grader_requests("topo_scheduler") + gen_graph_inputs(seed=7, n=8)},
        {"name": "decimal_money", "ref": REF / "decimal_money_correct.py",
         "certify": cdm.certify, "weak": weak_certify_decimal, "equal": lambda a, b: a == b,
         "inputs": _grader_requests("decimal_money") + gen_decimal_inputs(seed=7, n=8)},
    ]
    summary = {}
    for t in tasks:
        baseline_src = Path(t["ref"]).read_text(encoding="utf-8")
        usable, base_out, mutants, records = run_mutants(baseline_src, t["equal"], t["inputs"])
        strong = score(t["certify"], usable, base_out, records)
        weak = score(t["weak"], usable, base_out, records)
        summary[t["name"]] = {"strong_certifier": strong, "weak_certifier": weak}
        print(f"\n=== {t['name']} ===")
        print(f"  inputs used: {strong['inputs_used']} | mutants: {strong['mutants_total']} | "
              f"broken (diverged): {strong['broken']}")
        print(f"  STRONG certifier: mutation_score={strong['mutation_score']} "
              f"(killed {strong['killed']}/{strong['broken']}), false_fails={strong['false_fails']}, "
              f"survivors={strong['n_survivors']}")
        print(f"  WEAK   certifier: mutation_score={weak['mutation_score']} "
              f"(killed {weak['killed']}/{weak['broken']}), false_fails={weak['false_fails']}")
        if strong["survivors"]:
            print(f"    strong survivors (blind spots): {strong['survivors']}")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "mutation_gate_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nsaved -> {OUT / 'mutation_gate_results.json'}")
    # exit 0 iff each strong certifier has 0 false-fails and beats its weak control
    ok = all(s["strong_certifier"]["false_fails"] == 0
             and (s["strong_certifier"]["mutation_score"] or 0) >= (s["weak_certifier"]["mutation_score"] or 0)
             for s in summary.values())
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
