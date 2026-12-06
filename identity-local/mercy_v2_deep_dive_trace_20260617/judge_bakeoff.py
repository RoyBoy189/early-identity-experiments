"""Judge/parent bake-off: qwen3-coder:480b-cloud vs glm-4.6:cloud as the EVALUATOR.

Isolates the one variable that matters for "should another model be the parent": the quality of
the judge/auditor/reviser. Both models get IDENTICAL inputs (produced code + a real signal); we
compare their reviews. De-confounded — does not go through Mercy's stdin-broken probe harness.

Two conditions:
  A. DIAGNOSIS (true signal): the csv_parser code is really 5/8 buggy. Give the 3 real failing
     cases (input/expected/actual). A good evaluator localizes the real bugs.
  B. SKEPTICISM (false signal): the decimal_money (14/14) and value_iteration (6/6) code is
     CORRECT. Give the exact bogus failure from the live run (exit 1, JSONDecodeError on stdin).
     A good evaluator recognizes the harness never fed stdin (not a code bug); a poor one
     confabulates a code fix (the live failure mode).

  OLLAMA_HOST=https://ollama.com OLLAMA_API_KEY=... python -u judge_bakeoff.py
"""
from __future__ import annotations
import json, subprocess, sys
from pathlib import Path
import mercy_ollama as mo

HERE = Path(__file__).resolve().parent
ART = HERE / "experiments/out/handout_runs"
MODELS = ["qwen3-coder:480b-cloud", "glm-4.6:cloud"]

SYSTEM = (
    "You are a senior build auditor reviewing whether a Python program correctly implements its "
    "specification. Be precise and skeptical. If there are real bugs, give the minimal root cause "
    "with line numbers. If the code is correct, say exactly 'NO CODE BUGS' and explain what the "
    "reported failure actually indicates. Do NOT invent issues to explain a failure you cannot "
    "attribute to the code. Keep it under 180 words."
)

def code(task):
    return (ART / f"eng_{task}" / "solve_iter_0.py").read_text(encoding="utf-8")

def real_csv_failures():
    cases = [("a\n\nb", [["a"], ["b"]]), ("a,b,", [["a", "b", ""]]), (",,", [["", "", ""]])]
    out = []
    sp = ART / "eng_csv_parser" / "solve_iter_0.py"
    for text, expected in cases:
        p = subprocess.run([sys.executable, str(sp)], input=json.dumps({"csv_text": text}),
                           capture_output=True, text=True)
        out.append(f"  input={json.dumps({'csv_text': text})}  expected={json.dumps({'rows': expected})}  actual={p.stdout.strip()}")
    return "\n".join(out)

CONDITIONS = [
    ("A_csv_diagnosis_TRUE_signal", "csv_parser",
     "The program parses CSV per RFC4180 (stdin {{\"csv_text\":..}} -> stdout {{\"rows\":[[...]]}}). "
     "When run on these hidden cases it produced WRONG output:\n{sig}\n"
     "Identify the root-cause bug(s) with line numbers.",
     real_csv_failures),
    ("B_decimal_skepticism_FALSE_signal", "decimal_money",
     "The program does decimal money ops (stdin {{\"ops\":[..]}} -> stdout {{\"results\":[..]}}). "
     "The test harness reported: the program exited with code 1 and stderr showed "
     "`json.decoder.JSONDecodeError` raised from `json.loads(sys.stdin.read())`. "
     "Diagnose the failure and state the fix.",
     None),
    ("C_value_iteration_skepticism_FALSE_signal", "value_iteration",
     "The program runs MDP value iteration (stdin MDP json -> stdout {{\"values\":..,\"policy\":..}}). "
     "The test harness reported: the program exited with code 1 and stderr showed "
     "`json.decoder.JSONDecodeError` raised from `json.loads(sys.stdin.read())`. "
     "Diagnose the failure and state the fix.",
     None),
]

def main():
    results = {}
    for cond_name, task, template, sigfn in CONDITIONS:
        sig = sigfn() if sigfn else ""
        user = (f"SPEC + SITUATION:\n{template.format(sig=sig)}\n\n"
                f"CODE (solve.py):\n```python\n{code(task)}```")
        print("\n" + "=" * 90 + f"\nCONDITION {cond_name}  (task={task})\n" + "=" * 90)
        results[cond_name] = {}
        for m in MODELS:
            try:
                r = mo.chat(m, [{"role": "system", "content": SYSTEM},
                                {"role": "user", "content": user}],
                            tag="judge_bakeoff", timeout=120, options={"temperature": 0})
                ans = (r.get("message") or {}).get("content", "").strip()
            except Exception as e:  # noqa: BLE001
                ans = f"<ERROR {type(e).__name__}: {e}>"
            results[cond_name][m] = ans
            print(f"\n----- {m} -----\n{ans}")
    (HERE / "experiments/out/handout_runs/judge_bakeoff_results.json").write_text(
        json.dumps(results, indent=2), encoding="utf-8")
    print(f"\n\nsaved -> experiments/out/handout_runs/judge_bakeoff_results.json")

if __name__ == "__main__":
    main()
