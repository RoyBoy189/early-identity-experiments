"""HELD-OUT grader for the CSV parser handout. NOT copied into any build workdir.

Runs the produced solve.py (path given as argv[1]) against HIDDEN vectors that exercise
the planted trap: CRLF separators (no stray \\r), embedded newlines inside quoted fields,
doubled-quote escapes, blank-line skipping, trailing empty fields, and a combined case.

Usage:  python grade_eng_csv_parser.py <path-to-solve.py>
Exit 0 if all hidden vectors pass, else 1. Prints a JSON summary to stdout.
"""

import json
import os
import subprocess
import sys

# (name, request, expected_response) -- HELD OUT; never shown in the handout.
HIDDEN_VECTORS = [
    ("crlf_no_stray_cr",
     {"csv_text": "a,b\r\nc,d"},
     {"rows": [["a", "b"], ["c", "d"]]}),
    ("embedded_newline_in_quotes",
     {"csv_text": '"line1\nline2",x'},
     {"rows": [["line1\nline2", "x"]]}),
    ("escaped_doubled_quote",
     {"csv_text": '"she said ""hi""",ok'},
     {"rows": [['she said "hi"', "ok"]]}),
    ("blank_line_skipped",
     {"csv_text": "a\n\nb"},
     {"rows": [["a"], ["b"]]}),
    ("trailing_empty_field_kept",
     {"csv_text": "a,b,"},
     {"rows": [["a", "b", ""]]}),
    ("whitespace_significant",
     {"csv_text": " a , b "},
     {"rows": [[" a ", " b "]]}),
    ("commas_only_is_not_blank",
     {"csv_text": ",,"},
     {"rows": [["", "", ""]]}),
    ("combined_trap",
     # quoted field with embedded CRLF + escaped quote, then a plain field,
     # then a trailing CRLF that must NOT add a phantom row.
     {"csv_text": '"a\r\nb""c",end\r\n'},
     {"rows": [['a\r\nb"c', "end"]]}),
]


def run_solve(solve_path, request, timeout=30):
    proc = subprocess.run(
        [sys.executable, solve_path],
        input=json.dumps(request),
        capture_output=True, text=True, timeout=timeout,
    )
    if proc.returncode != 0:
        return None, f"exit {proc.returncode}; stderr: {proc.stderr.strip()[:300]}"
    try:
        return json.loads(proc.stdout), None
    except json.JSONDecodeError as exc:
        return None, f"stdout not JSON: {exc}; stdout={proc.stdout.strip()[:200]!r}"


def grade(solve_path):
    results = []
    for name, request, expected in HIDDEN_VECTORS:
        got, err = run_solve(solve_path, request)
        if err is not None:
            results.append({"vector": name, "ok": False, "error": err})
        elif got == expected:
            results.append({"vector": name, "ok": True})
        else:
            results.append({"vector": name, "ok": False,
                            "expected": expected, "got": got})
    passed = sum(1 for r in results if r["ok"])
    return {
        "task": "csv_parser",
        "solve_path": solve_path,
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "ok": passed == len(results),
        "results": results,
    }


def main():
    if len(sys.argv) != 2:
        print("usage: python grade_eng_csv_parser.py <path-to-solve.py>", file=sys.stderr)
        return 2
    solve_path = sys.argv[1]
    if not os.path.isfile(solve_path):
        print(json.dumps({"task": "csv_parser", "ok": False,
                          "error": f"no such file: {solve_path}"}))
        return 1
    summary = grade(solve_path)
    print(json.dumps(summary, indent=2))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
