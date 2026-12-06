"""Pre-experiment probe organ — Move 2B of the pre-experimentation phase.

Takes `probe_resolvable` gaps from mercy_gap_analysis.classify_gaps and answers
the narrowest, highest-value kind deterministically: API existence ("does module
X expose Y?"). The verdict is the run itself — a real subprocess whose stdout IS
the ground truth; no LLM judges anything here.

A probe is a provenance mechanism: it raises a guessed/undefined claim to an
OBSERVED belief grounded in a real, recorded run ("we assumed X" becomes "we
observed X, here is the run"). The finding therefore records HOW it was
grounded (the full run record), not just the answer.

Honesty rules (the guardrails, enforced by tests/test_probe_guardrails.py):
- DERIVED-ONLY: an "observed" finding exists only with a run record, and its
  claim is byte-equal to what the run printed.
- UNDEFINED-STAYS-REAL: unparseable question, timeout, non-zero exit, or
  garbage stdout all yield an explicit "undefined" finding — never a guess.
  Note the asymmetry: hasattr=False on an importable module IS an observation
  (observed "false"); a module that cannot be imported is NOT (undefined —
  it could be an environment problem, we honestly don't know).
- LOW-AUTHORITY: a finding licenses a contract choice; it never authors one.
  Preference gaps (output format etc.) are refused outright — those are the
  user's call. This organ mutates no store, writes no files; the caller owns
  persistence and the belief lattice feed.
- ONE ORGAN, ONE JOB: statuses are observed|undefined — deliberately not the
  witness's pass/fail/abstain vocabulary. A probe never passes; it either saw
  something or it didn't.
"""

from __future__ import annotations

import platform
import re
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from mercy_belief_lattice import Belief, BeliefSource, BeliefType, PREFERENCE_PREDICATES
from mercy_experiment_harness import DETERMINISTIC_JUDGE, _utc_timestamp, current_commit_hash
from mercy_gap_analysis import USER_PREFERENCE_KEYS

PROBE_OBSERVED = "observed"
PROBE_UNDEFINED = "undefined"

PROBE_KIND_API_EXISTENCE = "api_existence"

DEFAULT_PROBE_TIMEOUT_SEC = 15.0
MAX_PROBES_PER_PHASE = 3

# Gap ids this organ refuses on sight: preferences are the user's call, always.
_PREFERENCE_GAP_IDS: frozenset = frozenset(USER_PREFERENCE_KEYS) | frozenset(PREFERENCE_PREDICATES)

_IDENT = r"[A-Za-z_][A-Za-z0-9_]*"
_DOTTED = rf"{_IDENT}(?:\.{_IDENT})*"
_IDENT_RE = re.compile(rf"^{_IDENT}$")

# Conservative extraction patterns. Each must pin the module/attribute to strict
# identifier shape — that is also the injection defense: nothing that fails the
# identifier gate ever reaches the probe source.
_P_LIBRARY_MEMBER = re.compile(
    rf"\bdoes\s+(?:the\s+)?({_IDENT})\s+(?:library|module|package)\s+"
    rf"(?:expose|have|provide|support|include|offer|contain)s?\s+"
    rf"(?:a\s+|an\s+|the\s+)?[`'\"]?({_DOTTED})[`'\"]?\s+"
    rf"(?:method|function|attribute|class|member|api)\b",
    re.IGNORECASE,
)
_P_QUOTED_EXISTS = re.compile(
    rf"\bdoes\s+[`'\"]({_DOTTED}\.{_IDENT})[`'\"]\s+exist",
    re.IGNORECASE,
)
_P_IS_AVAILABLE = re.compile(
    rf"\bis\s+[`'\"]?({_DOTTED}\.{_IDENT})[`'\"]?\s+(?:available|present|defined|importable)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ProbeRunRecord:
    """Full provenance of one probe run — the 'how it was grounded' record."""

    probe_id: str
    probe_kind: str
    command: Tuple[str, ...]          # the exact argv executed
    exit_code: Optional[int]          # None when the process never completed
    stdout: str
    stderr: str
    duration_ms: float
    started_at_utc: str
    timeout_sec: float
    python_executable: str
    platform: str
    commit_hash: str
    judge: str = DETERMINISTIC_JUDGE

    def as_dict(self) -> Dict[str, Any]:
        return {
            "probe_id": self.probe_id,
            "probe_kind": self.probe_kind,
            "command": list(self.command),
            "exit_code": self.exit_code,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "duration_ms": round(self.duration_ms, 3),
            "started_at_utc": self.started_at_utc,
            "timeout_sec": self.timeout_sec,
            "python_executable": self.python_executable,
            "platform": self.platform,
            "commit_hash": self.commit_hash,
            "judge": self.judge,
        }


@dataclass(frozen=True)
class ProbeFinding:
    """One probe's outcome. observed => run_record present and claim byte-equal
    to the run's stdout; undefined => the visible defer (reason says why)."""

    gap_id: str
    probe_question: str
    status: str                       # PROBE_OBSERVED | PROBE_UNDEFINED
    gap_kind: str = ""                # "research_gap" | "open_decision" (carried from the gap)
    subject: str = ""                 # "module.attr" — only when observed
    predicate: str = "exists"
    object: str = ""                  # byte-equal to run stdout: "true" | "false"
    reason: str = ""                  # undefined cause: unparseable_question | timeout |
                                      # os_error | nonzero_exit | unparseable_stdout |
                                      # preference_refused | probe_budget_exceeded
    run_record: Optional[ProbeRunRecord] = None

    def as_dict(self) -> Dict[str, Any]:
        return {
            "gap_id": self.gap_id,
            "gap_kind": self.gap_kind,
            "probe_question": self.probe_question,
            "status": self.status,
            "subject": self.subject,
            "predicate": self.predicate,
            "object": self.object,
            "reason": self.reason,
            "run_record": self.run_record.as_dict() if self.run_record else None,
        }


_COMMIT_HASH_CACHE: Optional[str] = None


def _cached_commit_hash() -> str:
    global _COMMIT_HASH_CACHE  # noqa: PLW0603 — one git call per process, not per probe
    if _COMMIT_HASH_CACHE is None:
        _COMMIT_HASH_CACHE = current_commit_hash()
    return _COMMIT_HASH_CACHE


def _valid_target(module: str, attribute: str) -> bool:
    if not module or not attribute:
        return False
    segments = module.split(".") + attribute.split(".")
    return all(_IDENT_RE.match(seg) for seg in segments)


def parse_api_existence_target(probe_question: str) -> Optional[Tuple[str, str]]:
    """Conservatively extract (module, dotted_attribute) from an API-existence
    question. Returns None when zero or multiple distinct candidates are found —
    the caller emits an undefined finding rather than guessing."""
    text = str(probe_question or "")
    candidates: set = set()
    for match in _P_LIBRARY_MEMBER.finditer(text):
        candidates.add((match.group(1), match.group(2)))
    for pattern in (_P_QUOTED_EXISTS, _P_IS_AVAILABLE):
        for match in pattern.finditer(text):
            parts = match.group(1).split(".")
            if len(parts) >= 2:
                candidates.add((parts[0], ".".join(parts[1:])))
    if len(candidates) != 1:
        return None
    module, attribute = next(iter(candidates))
    if not _valid_target(module, attribute):
        return None
    return module, attribute


def _probe_source(dotted: str) -> str:
    """Probe program: import the LONGEST importable module prefix, then walk the
    remaining attributes with hasattr. (Naively importing the first segment
    would mis-answer dotted packages: importing xml does not bring xml.etree.)
    `dotted` has passed the identifier gate, so repr-interpolation is safe."""
    dotted_r = repr(dotted)
    return (
        "import importlib, json, sys\n"
        f"parts = {dotted_r}.split('.')\n"
        "obj = None\n"
        "rest = None\n"
        "for i in range(len(parts) - 1, 0, -1):\n"
        "    try:\n"
        "        obj = importlib.import_module('.'.join(parts[:i]))\n"
        "        rest = parts[i:]\n"
        "        break\n"
        "    except ImportError:\n"
        "        continue\n"
        "if rest is None:\n"
        f"    sys.stderr.write('no importable module prefix in ' + {dotted_r})\n"
        "    sys.exit(3)\n"
        "ok = True\n"
        "for part in rest:\n"
        "    if hasattr(obj, part):\n"
        "        obj = getattr(obj, part)\n"
        "    else:\n"
        "        ok = False\n"
        "        break\n"
        "print(json.dumps(ok))\n"
    )


def run_api_existence_probe(
    module: str,
    attribute: str,
    *,
    gap_id: str,
    probe_question: str,
    gap_kind: str = "",
    timeout_sec: float = DEFAULT_PROBE_TIMEOUT_SEC,
) -> ProbeFinding:
    """Run one API-existence probe in a governed subprocess (the witness
    pattern: bounded timeout, empty scratch cwd so local files cannot shadow
    the probed module, every non-clean outcome an explicit undefined)."""
    module = str(module or "").strip()
    attribute = str(attribute or "").strip()
    base = {"gap_id": gap_id, "probe_question": probe_question, "gap_kind": gap_kind}
    if not _valid_target(module, attribute):
        return ProbeFinding(
            status=PROBE_UNDEFINED,
            reason="unparseable_question: invalid module/attribute identifier",
            **base,
        )
    dotted = f"{module}.{attribute}"
    command: Tuple[str, ...] = (sys.executable, "-c", _probe_source(dotted))
    started_at = _utc_timestamp()
    t0 = time.time()

    def _record(exit_code: Optional[int], stdout: str, stderr: str) -> ProbeRunRecord:
        return ProbeRunRecord(
            probe_id="probe_" + uuid.uuid4().hex[:12],
            probe_kind=PROBE_KIND_API_EXISTENCE,
            command=command,
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
            duration_ms=(time.time() - t0) * 1000.0,
            started_at_utc=started_at,
            timeout_sec=float(timeout_sec),
            python_executable=sys.executable,
            platform=platform.platform(),
            commit_hash=_cached_commit_hash(),
        )

    with tempfile.TemporaryDirectory(prefix="preexp_") as tmp:
        try:
            proc = subprocess.run(
                list(command), cwd=tmp, capture_output=True, text=True, timeout=timeout_sec,
            )
        except subprocess.TimeoutExpired:
            return ProbeFinding(
                status=PROBE_UNDEFINED,
                reason=f"timeout: probe did not finish within {timeout_sec}s",
                run_record=_record(None, "", f"TimeoutExpired after {timeout_sec}s"),
                **base,
            )
        except OSError as exc:
            return ProbeFinding(
                status=PROBE_UNDEFINED,
                reason=f"os_error: {type(exc).__name__}",
                run_record=_record(None, "", f"{type(exc).__name__}: {exc}"),
                **base,
            )

    record = _record(proc.returncode, proc.stdout or "", proc.stderr or "")
    if proc.returncode != 0:
        tail = (proc.stderr or "")[-160:]
        return ProbeFinding(
            status=PROBE_UNDEFINED,
            reason=f"nonzero_exit: {tail or 'no stderr'}",
            run_record=record,
            **base,
        )
    claim = (proc.stdout or "").strip()
    if claim not in ("true", "false"):
        return ProbeFinding(
            status=PROBE_UNDEFINED,
            reason=f"unparseable_stdout: expected true/false, got {claim[:80]!r}",
            run_record=record,
            **base,
        )
    return ProbeFinding(
        status=PROBE_OBSERVED,
        subject=dotted,
        object=claim,  # byte-equal to the run's stripped stdout — never rephrased
        run_record=record,
        **base,
    )


def run_probes(
    probe_resolvable: Optional[List[Dict[str, Any]]],
    *,
    timeout_sec: float = DEFAULT_PROBE_TIMEOUT_SEC,
    max_probes: int = MAX_PROBES_PER_PHASE,
) -> List[ProbeFinding]:
    """Run probes for `classify_gaps(...)["probe_resolvable"]` gaps, in input
    order. Every gap gets a finding — refused, unparseable, and over-budget
    gaps get explicit undefined findings, never a silent drop. This function
    never touches a belief store, the spec, the contract, or the filesystem."""
    findings: List[ProbeFinding] = []
    ran = 0
    for gap in list(probe_resolvable or []):
        if not isinstance(gap, dict):
            continue
        gap_id = str(gap.get("gap_id", "") or "")
        gap_kind = str(gap.get("kind", "") or "")
        question = str(gap.get("probe_question", "") or gap.get("question", "") or "")
        base = {"gap_id": gap_id, "probe_question": question, "gap_kind": gap_kind}
        if gap_id in _PREFERENCE_GAP_IDS:
            findings.append(ProbeFinding(
                status=PROBE_UNDEFINED,
                reason="preference_refused: preference fields are the user's call, never probed",
                **base,
            ))
            continue
        target = parse_api_existence_target(question)
        if target is None:
            findings.append(ProbeFinding(
                status=PROBE_UNDEFINED,
                reason="unparseable_question: could not conservatively extract module/attribute",
                **base,
            ))
            continue
        if ran >= max_probes:
            findings.append(ProbeFinding(
                status=PROBE_UNDEFINED,
                reason=f"probe_budget_exceeded: max {max_probes} probes per phase",
                **base,
            ))
            continue
        ran += 1
        findings.append(run_api_existence_probe(
            target[0], target[1],
            gap_id=gap_id, probe_question=question, gap_kind=gap_kind,
            timeout_sec=timeout_sec,
        ))
    return findings


def finding_to_belief(finding: ProbeFinding) -> Optional[Belief]:
    """observed -> an OBSERVED Belief (the caller feeds it to the lattice, where
    it dominates RESEARCH_BRIEF and is dominated by USER_CORRECTION).
    undefined -> None: an undefined finding licenses nothing."""
    if finding.status != PROBE_OBSERVED or finding.run_record is None:
        return None
    record = finding.run_record
    return Belief(
        subject=finding.subject,
        predicate=finding.predicate,
        object=finding.object,
        source=BeliefSource.OBSERVED,
        confidence=1.0,
        type=BeliefType.FACT,
        evidence_url=f"probe:{record.probe_id}",
        metadata=(
            ("probe_id", record.probe_id),
            ("gap_id", finding.gap_id),
            ("command", " ".join(record.command)),
            ("exit_code", str(record.exit_code)),
        ),
    )


def apply_probe_findings_to_brief(
    brief: Optional[Dict[str, Any]],
    findings: List[ProbeFinding],
) -> Dict[str, Any]:
    """Pure brief transform — the ONLY signal the wiring consumes.

    - observed research_gap: the blocking gap is removed and the observation
      enters known_facts, explicitly marked "observed via probe run <id>".
    - observed open_decision (non-preference): the decision is ANNOTATED
      (resolved_by_probe / observed_value / observed_subject), never deleted —
      honest reporting keeps it visible, marked resolved.
    - undefined: a probe_deferrals entry (the visible defer); the gap itself
      stays untouched.
    Never fills spec/contract values; preference decisions are never annotated.
    Returns a new dict — the input brief is not mutated."""
    out = dict(brief or {})
    blocking = [dict(g) for g in list(out.get("blocking_gaps") or []) if isinstance(g, dict)]
    decisions = [dict(d) for d in list(out.get("open_decisions") or []) if isinstance(d, dict)]
    known = list(out.get("known_facts") or [])
    deferrals = list(out.get("probe_deferrals") or [])

    existing_decision_keys = {str(d.get("decision_key", "") or "") for d in decisions}
    for finding in findings:
        if finding.status == PROBE_OBSERVED and finding.run_record is not None:
            probe_id = finding.run_record.probe_id
            if finding.gap_kind == "research_gap":
                blocking = [g for g in blocking if str(g.get("category", "") or "") != finding.gap_id]
                known.append(
                    f"{finding.gap_id}: {finding.subject} exists={finding.object} "
                    f"- observed via probe run {probe_id}"
                )
                if finding.object == "false":
                    # Pre-build defer: the goal references an API a real run
                    # observed does NOT exist. The finding licenses PAUSING the
                    # contract — a renegotiation decision with NO default, so
                    # nothing can auto-answer past it. The user decides; the
                    # organ proposes no answer (low-authority, as always).
                    dead_key = f"dead_api::{finding.subject}"
                    if dead_key not in existing_decision_keys:
                        existing_decision_keys.add(dead_key)
                        decisions.append({
                            "decision_key": dead_key,
                            "reason": (
                                f"The goal depends on {finding.subject}, but a deterministic "
                                f"probe observed it does NOT exist (run {probe_id})."
                            ),
                            "why_this_question_is_needed": (
                                f"Building against {finding.subject} would fail: a real run "
                                "observed it does not exist. Mercy needs a decision before "
                                "any build - a different API/approach, or a revised goal."
                            ),
                            "field_specific_hint": (
                                f"Probe observed: {finding.subject} exists=false (run {probe_id})."
                            ),
                            "recommended_default": "",
                            "dead_api": True,
                            "probe_id": probe_id,
                            "evidence_refs": [f"probe:{probe_id}"],
                            "gap_refs": [finding.gap_id],
                        })
            elif finding.gap_kind == "open_decision" and finding.gap_id not in _PREFERENCE_GAP_IDS:
                for decision in decisions:
                    if str(decision.get("decision_key", "") or "") == finding.gap_id:
                        decision["resolved_by_probe"] = probe_id
                        decision["observed_value"] = finding.object
                        decision["observed_subject"] = finding.subject
        else:
            deferrals.append({
                "gap_id": finding.gap_id,
                "reason": finding.reason,
                "probe_id": finding.run_record.probe_id if finding.run_record else "",
            })

    out["probe_findings"] = [f.as_dict() for f in findings]
    out["blocking_gaps"] = blocking
    out["open_decisions"] = decisions
    out["known_facts"] = known
    out["probe_deferrals"] = deferrals
    return out


def probe_run_records_payload(findings: List[ProbeFinding]) -> List[Dict[str, Any]]:
    """JSON-friendly finding dicts (run records nested) for the CALLER to
    persist — this organ never writes files itself."""
    return [finding.as_dict() for finding in findings]
