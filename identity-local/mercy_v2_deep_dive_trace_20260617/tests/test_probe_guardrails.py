"""Guardrail invariants for the pre-experiment probe organ (Move 2B).

These are the SILENCE_PACKET_GUARDRAILS invariants, written as tests BEFORE the
organ exists. A probe finding must be:

  - DERIVED-ONLY: an "observed" finding exists only with a real run record, and
    its claim is byte-equal to what the run printed. Never speculation.
  - LOW-AUTHORITY: a finding licenses a contract choice; it never writes the
    contract, memory, spec, or disk itself. Preference gaps are refused outright.
  - UNDEFINED-STAYS-REAL: timeout / non-zero exit / unparseable stdout /
    unparseable question -> an explicit "undefined" finding, never a guess.
  - AUDITABLE: every run record exposes command, exit code, stdout/stderr,
    duration, timestamp, and reproducibility info.
  - CONTAINED: standalone until Move 2C wires it (test below is rewritten to
    "sanctioned seams only" when wiring lands).

Statuses are observed|undefined - deliberately NOT the witness's
pass/fail/abstain. A probe never passes or fails; it either saw or it didn't.
"""

import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_pre_experiment as mpe  # noqa: E402
from mercy_belief_lattice import Belief, BeliefSource, BeliefStore, BeliefType  # noqa: E402
from mercy_pre_experiment import (  # noqa: E402
    PROBE_OBSERVED,
    PROBE_UNDEFINED,
    ProbeFinding,
    finding_to_belief,
    run_api_existence_probe,
    run_probes,
)

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
_ORGAN_SOURCE_PATH = os.path.join(_ROOT, "mercy_pre_experiment.py")


def _gap(gap_id="lib", kind="research_gap", probe_question="Does the json library expose a dumps method?"):
    return {
        "gap_id": gap_id,
        "kind": kind,
        "question": probe_question,
        "classification": "probe_resolvable",
        "reason": "empirical question answerable by running code",
        "probe_question": probe_question,
    }


# ---------------------------------------------------------------------------
# Derived-only
# ---------------------------------------------------------------------------

def test_observed_finding_always_carries_run_record():
    findings = run_probes([_gap()])
    assert len(findings) == 1
    f = findings[0]
    assert f.status == PROBE_OBSERVED
    assert f.run_record is not None
    assert f.run_record.exit_code == 0
    assert f.run_record.stdout.strip()


def test_claim_byte_equal_to_run_output():
    f = run_probes([_gap()])[0]
    assert f.object == f.run_record.stdout.strip()
    assert f.object in ("true", "false")


def test_undefined_findings_produce_no_belief():
    for reason in (
        "unparseable_question: gibberish",
        "timeout",
        "os_error: OSError",
        "nonzero_exit: ModuleNotFoundError",
        "unparseable_stdout",
        "preference_refused: preference fields are the user's call",
        "probe_budget_exceeded: max 3 probes per phase",
    ):
        f = ProbeFinding(gap_id="g", probe_question="q", status=PROBE_UNDEFINED, reason=reason)
        assert finding_to_belief(f) is None


# ---------------------------------------------------------------------------
# No direct writes (the organ observes; the caller owns stores and disk)
# ---------------------------------------------------------------------------

def test_organ_source_never_mutates_store_or_disk():
    with open(_ORGAN_SOURCE_PATH, encoding="utf-8") as fh:
        src = fh.read()
    assert "BeliefStore(" not in src, "organ must never instantiate a store"
    assert "store.add" not in src, "organ must never feed a store"
    assert "os.makedirs" not in src, "organ must never create directories"
    assert not re.search(r"\bopen\(", src), "organ must never do file I/O"


def test_finding_to_belief_constructs_but_does_not_add():
    f = run_probes([_gap()])[0]
    store = BeliefStore()
    belief = finding_to_belief(f)
    assert isinstance(belief, Belief)
    assert store.query() == []  # constructing a belief touched no store


# ---------------------------------------------------------------------------
# Undefined stays real
# ---------------------------------------------------------------------------

def test_unparseable_question_is_undefined_never_guessed():
    for question in (
        "please make it nicer somehow",
        "Which modeling approach is most appropriate here?",
        # ambiguous: two distinct candidates -> refuse rather than pick one
        "Does the requests library expose a Session.mount method, or does `json.dumps` exist?",
    ):
        f = run_probes([_gap(probe_question=question)])[0]
        assert f.status == PROBE_UNDEFINED
        assert f.reason.startswith("unparseable_question")
        assert f.run_record is None


def test_timeout_is_undefined(monkeypatch):
    def fake_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=args[0] if args else "probe", timeout=0.01)

    monkeypatch.setattr(mpe.subprocess, "run", fake_run)
    f = run_api_existence_probe("json", "dumps", gap_id="g", probe_question="q")
    assert f.status == PROBE_UNDEFINED
    assert f.reason.startswith("timeout")
    assert f.run_record is not None
    assert f.run_record.exit_code is None
    assert f.run_record.command  # the attempted command is still auditable


def test_nonzero_exit_is_undefined():
    # A missing module could be an environment problem - we honestly don't know,
    # so the verdict is undefined, never "false".
    f = run_api_existence_probe(
        "mercy_definitely_not_a_module_xyz", "anything", gap_id="g", probe_question="q"
    )
    assert f.status == PROBE_UNDEFINED
    assert f.reason.startswith("nonzero_exit")
    assert f.run_record is not None
    assert f.run_record.exit_code not in (0, None)


def test_garbage_stdout_is_undefined(monkeypatch):
    class FakeProc:
        returncode = 0
        stdout = "maybe\n"
        stderr = ""

    monkeypatch.setattr(mpe.subprocess, "run", lambda *a, **k: FakeProc())
    f = run_api_existence_probe("json", "dumps", gap_id="g", probe_question="q")
    assert f.status == PROBE_UNDEFINED
    assert f.reason.startswith("unparseable_stdout")


def test_observed_false_for_missing_attribute():
    # Absence on an importable module IS an observation, not undefined.
    f = run_api_existence_probe(
        "json", "parse_strict_definitely_absent_xyz", gap_id="g", probe_question="q"
    )
    assert f.status == PROBE_OBSERVED
    assert f.object == "false"
    assert f.run_record.exit_code == 0


# ---------------------------------------------------------------------------
# Auditability
# ---------------------------------------------------------------------------

def test_run_record_carries_full_provenance():
    f = run_probes([_gap()])[0]
    rec = f.run_record.as_dict()
    for key in (
        "probe_id", "probe_kind", "command", "exit_code", "stdout", "stderr",
        "duration_ms", "started_at_utc", "timeout_sec", "python_executable",
        "platform", "commit_hash", "judge",
    ):
        assert key in rec, f"run record missing {key!r}"
    assert rec["judge"] == "deterministic"
    assert rec["probe_id"].startswith("probe_")
    assert rec["command"], "the exact argv must be recorded"


# ---------------------------------------------------------------------------
# Low authority
# ---------------------------------------------------------------------------

def test_preference_gap_refused(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("a preference gap must never spawn a probe")

    monkeypatch.setattr(mpe.subprocess, "run", boom)
    # The probe question is deliberately parseable - refusal must happen FIRST.
    f = run_probes([_gap(gap_id="output_format", kind="open_decision")])[0]
    assert f.status == PROBE_UNDEFINED
    assert f.reason.startswith("preference_refused")
    assert f.run_record is None


def test_injection_shaped_question_refused(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("an injection-shaped question must never spawn a probe")

    monkeypatch.setattr(mpe.subprocess, "run", boom)
    f = run_probes([_gap(probe_question="does `os; __import__('shutil').rmtree('x')` exist?")])[0]
    assert f.status == PROBE_UNDEFINED
    assert f.reason.startswith("unparseable_question")


# ---------------------------------------------------------------------------
# Containment + no LLM / no network
# ---------------------------------------------------------------------------

def test_wiring_only_at_sanctioned_seams():
    # Move 2C wired the organ. Containment now means: the ONLY production
    # module that imports it is mercy_server.py (the probe phase seam).
    # mercy_build_contract consumes dict-shaped findings without importing the
    # organ; everything else must stay out.
    production_modules = (
        "mercy_stage4_intake.py",
        "mercy_orchestrator.py",
        "mercy_build_contract.py",
        "mercy_parent_loop.py",
        "mercy_agent.py",
        "mercy_bridge.py",
    )
    organ_import = re.compile(r"^\s*(?:import|from)\s+mercy_pre_experiment\b", flags=re.M)
    for name in production_modules:
        with open(os.path.join(_ROOT, name), encoding="utf-8") as fh:
            assert not organ_import.search(fh.read()), f"{name} must not import the organ"
    with open(os.path.join(_ROOT, "mercy_server.py"), encoding="utf-8") as fh:
        assert organ_import.search(fh.read()), "the sanctioned seam (mercy_server) lost its wiring"


def test_no_llm_and_no_network_imports():
    with open(_ORGAN_SOURCE_PATH, encoding="utf-8") as fh:
        src = fh.read()
    imported = re.findall(r"^\s*(?:import|from)\s+([\w.]+)", src, flags=re.M)
    forbidden = ("ollama", "mercy_ollama", "requests", "urllib", "socket", "http")
    for module in imported:
        root = module.split(".")[0]
        assert root not in forbidden, f"organ imports {module!r} - slice 1 is LLM-free and offline"


# ---------------------------------------------------------------------------
# Lattice: a probe belief dominates research, never the user
# ---------------------------------------------------------------------------

def test_observed_belief_dominates_research_brief_but_not_user():
    f = run_probes([_gap()])[0]
    probe_belief = finding_to_belief(f)

    store = BeliefStore()
    researched = Belief(
        subject=probe_belief.subject, predicate=probe_belief.predicate, object=probe_belief.object,
        source=BeliefSource.RESEARCH_BRIEF, confidence=0.8, type=BeliefType.FACT,
        evidence_url="https://example.com/docs",
    )
    store.add(researched)
    dominant = store.add(probe_belief)
    assert dominant.source == BeliefSource.OBSERVED

    user = Belief(
        subject=probe_belief.subject, predicate=probe_belief.predicate, object=probe_belief.object,
        source=BeliefSource.USER_CORRECTION, confidence=1.0, type=BeliefType.FACT,
    )
    dominant = store.add(user)
    assert dominant.source == BeliefSource.USER_CORRECTION
    # And once the user has spoken, a fresh probe cannot overwrite it.
    assert store.add(probe_belief).source == BeliefSource.USER_CORRECTION
