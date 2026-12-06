"""Independent acceptance harness for the `csv_summary` build scenario.

Built in response to an integrity audit that found Mercy's own semantic eval was
CIRCULAR (the same model family — qwen — built the code, authored the test
fixture, and judged the result), WEAK (per-run LLM fixtures used trivial inputs
that never exercised the contract's own edge behaviors), and NON-DETERMINISTIC
(convergence depended on a lucky-easy fixture draw). A build that crashes on a
non-numeric score was reported as "4/4 behaviors verified."

This harness is the redesigned measurement, with deliberate controls:

- INDEPENDENT  — fixtures and gold are authored HERE, by the evaluator, not by
  the builder model and not crafted to any specific implementation. The grader
  is pure Python: no LLM judge. This breaks the build/test/judge circularity.
- BEHAVIOR-COVERING — every contract behavior has a fixture, INCLUDING the
  adversarial non-numeric / missing / empty edges the audit showed were untested.
- DETERMINISTIC — a fixed fixture set with gold computed here. Same result every
  run; no lucky-draw cherry-picking, no run-until-pass.
- FAIR — genuinely ambiguous requirements ("handle appropriately") are graded on
  the MINIMAL unambiguous obligation (must not crash; must emit a valid summary),
  not an over-specified gold that would be unfair to the builder.
- HONEST — reports a per-fixture result and an overall pass RATE, not a single
  flattering pass/fail.

Contract under test (the csv_summary CLI):
  goal: read an input CSV with name,score columns; compute row count and the
  average of the score column; write summary.json with fields count (int) and
  average_score (float); stdlib only; handle missing/non-numeric scores.

Usage:
  python csv_summary_acceptance.py <path-to-csv_summary.py>
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures — fixed, independent, behavior-covering. Gold computed here in Python.
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class Fixture:
    name: str
    behavior: str          # which contract behavior this exercises
    csv_text: str          # exact input file content
    check: Callable[["RunOutcome"], Optional[str]]  # returns None on pass, else reason


@dataclass
class RunOutcome:
    exit_code: Optional[int]
    summary: Optional[dict]   # parsed summary.json, or None
    stderr_tail: str


def _exact(expected_count: int, expected_average: float) -> Callable[[RunOutcome], Optional[str]]:
    """Numeric fixtures: exit 0, summary present, count and average match gold."""
    def _check(o: RunOutcome) -> Optional[str]:
        if o.exit_code != 0:
            return f"exit {o.exit_code} (expected 0); stderr: {o.stderr_tail[:160]}"
        if not isinstance(o.summary, dict):
            return "summary.json missing or not a JSON object"
        if int(o.summary.get("count", -1)) != expected_count:
            return f"count={o.summary.get('count')} (expected {expected_count})"
        avg = o.summary.get("average_score")
        try:
            if abs(float(avg) - expected_average) > 1e-6:
                return f"average_score={avg} (expected {expected_average})"
        except (TypeError, ValueError):
            return f"average_score not numeric: {avg!r}"
        return None
    return _check


def _graceful(expected_count: Optional[int] = None) -> Callable[[RunOutcome], Optional[str]]:
    """Edge fixtures (non-numeric / missing / empty): the MINIMAL unambiguous
    obligation is — do not crash (exit 0) and emit a valid summary with numeric
    count and average_score fields. We do not over-specify the exact averaging
    semantics for ambiguous inputs; that would be unfair. When expected_count is
    given (empty input), we additionally require it."""
    def _check(o: RunOutcome) -> Optional[str]:
        if o.exit_code != 0:
            return f"crashed: exit {o.exit_code} (expected graceful exit 0); stderr: {o.stderr_tail[:160]}"
        if not isinstance(o.summary, dict):
            return "summary.json missing or not a JSON object"
        if not isinstance(o.summary.get("count"), int):
            return f"count field not an int: {o.summary.get('count')!r}"
        avg = o.summary.get("average_score")
        if not isinstance(avg, (int, float)):
            return f"average_score field not numeric: {avg!r}"
        if expected_count is not None and int(o.summary.get("count", -1)) != expected_count:
            return f"count={o.summary.get('count')} (expected {expected_count})"
        return None
    return _check


FIXTURES: List[Fixture] = [
    Fixture(
        "multi_row_average", "behavior 2: count + average over MULTIPLE rows",
        "name,score\nAlice,90\nBob,80\nCarol,70\n",
        _exact(expected_count=3, expected_average=80.0),
    ),
    Fixture(
        "single_row", "behavior 2: degenerate single row",
        "name,score\nDan,50\n",
        _exact(expected_count=1, expected_average=50.0),
    ),
    Fixture(
        "non_numeric_score", "behavior 4: handle a NON-NUMERIC score (no crash)",
        "name,score\nAlice,90\nBob,N/A\nCarol,80\n",
        _graceful(),
    ),
    Fixture(
        "missing_score", "behavior 4: handle a MISSING score value (no crash)",
        "name,score\nAlice,\nBob,80\n",
        _graceful(),
    ),
    Fixture(
        "empty_data", "behavior 4: handle EMPTY input (header only, no crash)",
        "name,score\n",
        _graceful(expected_count=0),
    ),
]


# ─────────────────────────────────────────────────────────────────────────────
# Deterministic grader — runs the artifact per fixture, checks pure-Python gold.
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class AcceptanceResult:
    artifact: str
    per_fixture: List[Dict[str, str]] = field(default_factory=list)
    passed: int = 0
    total: int = 0

    @property
    def pass_rate(self) -> float:
        return (self.passed / self.total) if self.total else 0.0

    @property
    def overall_pass(self) -> bool:
        return self.total > 0 and self.passed == self.total


def _run_one(artifact_path: str, fixture: Fixture, timeout_sec: int = 15) -> RunOutcome:
    with tempfile.TemporaryDirectory(prefix="csv_acc_") as tmp:
        # Copy the artifact in (build may write summary.json relative to cwd).
        art_name = os.path.basename(artifact_path)
        with open(artifact_path, encoding="utf-8") as fh:
            art_src = fh.read()
        with open(os.path.join(tmp, art_name), "w", encoding="utf-8") as fh:
            fh.write(art_src)
        with open(os.path.join(tmp, "input.csv"), "w", newline="", encoding="utf-8") as fh:
            fh.write(fixture.csv_text)
        try:
            proc = subprocess.run(
                [sys.executable, art_name, "input.csv"],
                cwd=tmp, capture_output=True, text=True, timeout=timeout_sec,
            )
            exit_code: Optional[int] = proc.returncode
            stderr_tail = (proc.stderr or "")[-400:]
        except subprocess.TimeoutExpired:
            return RunOutcome(exit_code=None, summary=None, stderr_tail="[timeout]")
        except Exception as exc:  # noqa: BLE001
            return RunOutcome(exit_code=None, summary=None, stderr_tail=f"{type(exc).__name__}: {exc}")
        summary: Optional[dict] = None
        sj = os.path.join(tmp, "summary.json")
        if os.path.exists(sj):
            try:
                with open(sj, encoding="utf-8") as fh:
                    loaded = json.load(fh)
                if isinstance(loaded, dict):
                    summary = loaded
            except (json.JSONDecodeError, OSError):
                summary = None
        return RunOutcome(exit_code=exit_code, summary=summary, stderr_tail=stderr_tail)


def evaluate_artifact(artifact_path: str) -> AcceptanceResult:
    result = AcceptanceResult(artifact=artifact_path, total=len(FIXTURES))
    for fixture in FIXTURES:
        outcome = _run_one(artifact_path, fixture)
        reason = fixture.check(outcome)
        ok = reason is None
        if ok:
            result.passed += 1
        result.per_fixture.append({
            "fixture": fixture.name,
            "behavior": fixture.behavior,
            "status": "pass" if ok else "FAIL",
            "detail": "" if ok else str(reason),
        })
    return result


def render_report(result: AcceptanceResult) -> str:
    lines = [
        f"Independent acceptance — {os.path.basename(result.artifact)}",
        f"pass rate: {result.passed}/{result.total} = {result.pass_rate:.0%}"
        + ("  (CONVERGED)" if result.overall_pass else "  (NOT converged)"),
        "",
    ]
    for row in result.per_fixture:
        mark = "OK  " if row["status"] == "pass" else "FAIL"
        lines.append(f"  [{mark}] {row['fixture']:<20} — {row['behavior']}")
        if row["detail"]:
            lines.append(f"         -> {row['detail']}")
    return "\n".join(lines)


def main(argv: List[str]) -> int:
    if len(argv) < 2:
        print("usage: python csv_summary_acceptance.py <path-to-csv_summary.py>")
        return 2
    artifact = argv[1]
    if not os.path.exists(artifact):
        print(f"artifact not found: {artifact}")
        return 2
    result = evaluate_artifact(artifact)
    print(render_report(result))
    return 0 if result.overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
