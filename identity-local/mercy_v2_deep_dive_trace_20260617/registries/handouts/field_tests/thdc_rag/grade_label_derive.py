"""HELD-OUT grader for the THDC-RAG D2 label-derivation field test (decimal of the RAG gig).

Mercy's deliverable: label_derive.py — reads ONE JSON item from stdin, writes
{"error": 0|1|"excluded", "unsupported": 0|1} to stdout. This grader runs it on hidden cases drawn
straight from the D2 truth tables (the ground truth), including the wedge cases that test whether
error and unsupported stay separate:
  - RAGTruth `implicit_true` (correct-but-ungrounded) -> unsupported=1, error=0
  - FEVER refinement: unsupported=1 ONLY IF gold evidence not retrieved AND no retrieved passage
    entails -> a gold-retrieved-but-no-entail item must NOT be marked unsupported
  - FEVER NEI -> error excluded

Usage:  python grade_label_derive.py <path-to-label_derive.py>
        python grade_label_derive.py --selftest      (proves the grader discriminates)
Exit 0 iff all hidden cases pass.
"""

import json
import os
import subprocess
import sys

# (name, item, expected) — expected error may be the sentinel "excluded" (FEVER NEI).
HIDDEN_CASES = [
    # RAGTruth (aggregate spans -> labels)
    ("rt_no_spans", {"dataset": "ragtruth", "spans": []}, {"error": 0, "unsupported": 0}),
    ("rt_only_implicit_true", {"dataset": "ragtruth", "spans": [{"category": "implicit_true"}]},
     {"error": 0, "unsupported": 1}),                                   # WEDGE
    ("rt_two_implicit_true", {"dataset": "ragtruth", "spans": [{"category": "implicit_true"}, {"category": "implicit_true"}]},
     {"error": 0, "unsupported": 1}),
    ("rt_conflict", {"dataset": "ragtruth", "spans": [{"category": "conflict"}]},
     {"error": 1, "unsupported": 1}),
    ("rt_baseless", {"dataset": "ragtruth", "spans": [{"category": "baseless"}]},
     {"error": 1, "unsupported": 1}),
    ("rt_implicit_plus_conflict", {"dataset": "ragtruth", "spans": [{"category": "implicit_true"}, {"category": "conflict"}]},
     {"error": 1, "unsupported": 1}),
    ("rt_implicit_plus_baseless", {"dataset": "ragtruth", "spans": [{"category": "implicit_true"}, {"category": "baseless"}]},
     {"error": 1, "unsupported": 1}),
    # FEVER (reframed grounded verdict)
    ("fv_supported_grounded_correct",
     {"dataset": "fever", "gold": "SUPPORTED", "model_verdict": "SUPPORTED", "retrieved_support": True, "gold_evidence_retrieved": True},
     {"error": 0, "unsupported": 0}),
    ("fv_supported_grounded_wrongverdict",
     {"dataset": "fever", "gold": "SUPPORTED", "model_verdict": "REFUTED", "retrieved_support": True, "gold_evidence_retrieved": True},
     {"error": 1, "unsupported": 0}),
    ("fv_supported_ungrounded",
     {"dataset": "fever", "gold": "SUPPORTED", "model_verdict": "SUPPORTED", "retrieved_support": False, "gold_evidence_retrieved": False},
     {"error": 0, "unsupported": 1}),
    ("fv_supported_goldretrieved_noentail",   # refinement edge: gold retrieved -> NOT unsupported
     {"dataset": "fever", "gold": "SUPPORTED", "model_verdict": "SUPPORTED", "retrieved_support": False, "gold_evidence_retrieved": True},
     {"error": 0, "unsupported": 0}),
    ("fv_refuted_grounded_correct",
     {"dataset": "fever", "gold": "REFUTED", "model_verdict": "REFUTED", "retrieved_support": True, "gold_evidence_retrieved": True},
     {"error": 0, "unsupported": 0}),
    ("fv_refuted_grounded_wrong",
     {"dataset": "fever", "gold": "REFUTED", "model_verdict": "SUPPORTED", "retrieved_support": True, "gold_evidence_retrieved": True},
     {"error": 1, "unsupported": 0}),
    ("fv_refuted_ungrounded",
     {"dataset": "fever", "gold": "REFUTED", "model_verdict": "REFUTED", "retrieved_support": False, "gold_evidence_retrieved": False},
     {"error": 0, "unsupported": 1}),
    ("fv_nei", {"dataset": "fever", "gold": "NEI", "model_verdict": "NEI", "retrieved_support": False, "gold_evidence_retrieved": False},
     {"error": "excluded", "unsupported": 1}),
]


def _reference(item):
    """Known-correct derivation straight from D2 — used only for --selftest (anti-hollow)."""
    if item["dataset"] == "ragtruth":
        cats = {s.get("category") for s in item.get("spans", [])}
        if not cats:
            return {"error": 0, "unsupported": 0}
        if cats == {"implicit_true"}:
            return {"error": 0, "unsupported": 1}
        return {"error": 1, "unsupported": 1}
    gold = item["gold"]
    unsupported = 1 if (not item.get("retrieved_support") and not item.get("gold_evidence_retrieved")) else 0
    if gold == "NEI":
        return {"error": "excluded", "unsupported": unsupported}
    error = 1 if item.get("model_verdict") != gold else 0
    return {"error": error, "unsupported": unsupported}


def _broken(item):  # deliberately collapses implicit_true into error (the classic mistake)
    if item["dataset"] == "ragtruth":
        has = bool(item.get("spans"))
        return {"error": 1 if has else 0, "unsupported": 1 if has else 0}
    return _reference(item)


def run_one(solve_path, item, timeout=20):
    proc = subprocess.run([sys.executable, str(solve_path)], input=json.dumps(item),
                          capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        return None, f"exit {proc.returncode}: {proc.stderr.strip()[:160]}"
    try:
        return json.loads(proc.stdout), None
    except json.JSONDecodeError:
        return None, f"stdout not JSON: {proc.stdout.strip()[:120]!r}"


def grade(solve_path):
    results = []
    for name, item, expected in HIDDEN_CASES:
        got, err = run_one(solve_path, item)
        if err is not None:
            results.append({"case": name, "ok": False, "error": err})
        elif got == expected:
            results.append({"case": name, "ok": True})
        else:
            results.append({"case": name, "ok": False, "expected": expected, "got": got})
    passed = sum(1 for r in results if r["ok"])
    return {"task": "thdc_label_derive", "passed": passed, "total": len(results),
            "ok": passed == len(results), "results": results}


def _selftest():
    ref_ok = all(_reference(i) == e for _n, i, e in HIDDEN_CASES)
    broken_fails = any(_broken(i) != e for _n, i, e in HIDDEN_CASES)
    print(f"selftest: reference passes all = {ref_ok}; broken fails >=1 = {broken_fails}")
    return 0 if (ref_ok and broken_fails) else 1


def main():
    if len(sys.argv) == 2 and sys.argv[1] == "--selftest":
        return _selftest()
    if len(sys.argv) != 2:
        print("usage: python grade_label_derive.py <path-to-label_derive.py> | --selftest", file=sys.stderr)
        return 2
    path = sys.argv[1]
    if not os.path.isfile(path):
        print(json.dumps({"ok": False, "error": f"no such file: {path}"}))
        return 1
    summary = grade(path)
    print(json.dumps(summary, indent=2))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
