"""Locks the semantic evaluation contract (Phase B of the build-quality work).

Tests are deterministic — no live LLM, no network. The LLM-driven steps
(proposer, judge) are exercised with canned chat_fn responses; the
subprocess-driven step (run_behavior_probes) is exercised against tiny
real Python scripts written into a tempdir.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_semantic_eval as mse  # noqa: E402


# ─────────────────────────────────────────────────────────────────────────────
# Helpers — canned LLM chat_fns
# ─────────────────────────────────────────────────────────────────────────────


def _make_probe_proposer(probes_payload):
    """Return a chat_fn that emits the given probes list as JSON."""
    body = json.dumps({"probes": probes_payload})
    def _fn(_system, _user):
        return body
    return _fn


def _make_judge(verdicts_by_question):
    """Return a chat_fn that maps judge_question text → JSON verdict."""
    def _fn(_system, user_payload_json):
        payload = json.loads(user_payload_json)
        q = payload.get("judge_question", "")
        verdict = verdicts_by_question.get(q, {"behavior_verified": False, "reasoning": "default fail"})
        return json.dumps(verdict)
    return _fn


# ─────────────────────────────────────────────────────────────────────────────
# 1. Proposer
# ─────────────────────────────────────────────────────────────────────────────


def test_propose_behavior_probes_parses_llm_output():
    """The proposer pulls structured probes out of the LLM response."""
    contract = {
        "entrypoint": "main.py",
        "required_behaviors": ["does X", "does Y"],
        "deliverables": ["main.py", "out.json"],
    }
    chat = _make_probe_proposer([
        {
            "behavior": "does X",
            "description": "smoke test",
            "command": ["main.py", "--mode", "x"],
            "expected_exit": 0,
            "expected_stdout_substrings": ["ok"],
        },
        {
            "behavior": "does Y",
            "description": "verify Y output file",
            "command": ["main.py", "--mode", "y"],
            "expected_files": ["out.json"],
        },
    ])
    probes = mse.propose_behavior_probes(contract, chat_fn=chat)
    assert len(probes) == 2
    assert probes[0].behavior == "does X"
    assert probes[0].command == ["main.py", "--mode", "x"]
    assert probes[1].expected_files == ["out.json"]


def test_propose_behavior_probes_returns_empty_when_no_behaviors():
    """No behaviors_as → no probes (nothing to verify semantically)."""
    contract = {"entrypoint": "main.py", "required_behaviors": []}
    chat = _make_probe_proposer([{"behavior": "x", "description": "y", "command": ["main.py"]}])
    assert mse.propose_behavior_probes(contract, chat_fn=chat) == []


def test_propose_behavior_probes_caps_at_six():
    """Max 6 probes per contract regardless of LLM output count."""
    contract = {
        "entrypoint": "main.py",
        "required_behaviors": ["b1"],
    }
    chat = _make_probe_proposer([
        {"behavior": "b1", "description": "x", "command": ["main.py"]}
        for _ in range(15)
    ])
    probes = mse.propose_behavior_probes(contract, chat_fn=chat)
    assert len(probes) == 6


def test_propose_behavior_probes_tolerates_bad_json():
    """LLM emits garbage → returns []; no exception leak."""
    def _bad(_s, _u):
        return "not parseable"
    contract = {"entrypoint": "main.py", "required_behaviors": ["x"]}
    assert mse.propose_behavior_probes(contract, chat_fn=_bad) == []


def test_propose_behavior_probes_infers_entrypoint_from_deliverables():
    """If `entrypoint` is unset, the proposer picks the first .py deliverable."""
    contract = {
        "required_behaviors": ["x"],
        "deliverables": ["report.json", "tool.py"],
    }
    chat = _make_probe_proposer([{"behavior": "x", "description": "d", "command": ["tool.py"]}])
    probes = mse.propose_behavior_probes(contract, chat_fn=chat)
    assert len(probes) == 1


# ─────────────────────────────────────────────────────────────────────────────
# 1b. Tier 2 — input_spec feed + proposer abstention
# ─────────────────────────────────────────────────────────────────────────────


def test_assemble_input_spec_reads_structure_and_top_level():
    contract = {
        "source_inputs": ["input.parquet"],
        "input_format": "parquet",
        "structure": {
            "required_columns": ["ts", "sensor_id", "value"],
            "input_types": ["file"],
        },
    }
    spec = mse._assemble_input_spec(contract)
    assert spec["input_files"] == ["input.parquet"]
    assert spec["input_format"] == "parquet"
    assert spec["required_columns"] == ["ts", "sensor_id", "value"]
    assert spec["input_types"] == ["file"]


def test_assemble_input_spec_empty_when_contract_silent():
    assert mse._assemble_input_spec({"entrypoint": "main.py"}) == {}


def test_proposer_payload_includes_input_spec():
    """The assembled input_spec is threaded into the proposer's user payload so
    it can build a faithful fixture instead of inventing format/columns."""
    contract = {
        "entrypoint": "cli.py",
        "required_behaviors": ["detect anomalies"],
        "deliverables": ["cli.py"],
        "source_inputs": ["input.parquet"],
        "structure": {"input_format": "parquet", "required_columns": ["ts", "sensor_id", "value"]},
    }
    captured = {}

    def _chat(_system, user):
        captured["user"] = user
        return json.dumps({"probes": [{"behavior": "detect anomalies", "description": "d", "command": ["cli.py"]}]})

    probes = mse.propose_behavior_probes(contract, chat_fn=_chat)
    assert len(probes) == 1
    payload = json.loads(captured["user"])
    assert payload["input_spec"]["input_format"] == "parquet"
    assert payload["input_spec"]["required_columns"] == ["ts", "sensor_id", "value"]
    assert payload["input_spec"]["input_files"] == ["input.parquet"]


def test_proposer_payload_omits_input_spec_when_silent():
    contract = {"entrypoint": "cli.py", "required_behaviors": ["x"], "deliverables": ["cli.py"]}
    captured = {}

    def _chat(_system, user):
        captured["user"] = user
        return json.dumps({"probes": [{"behavior": "x", "description": "d", "command": ["cli.py"]}]})

    mse.propose_behavior_probes(contract, chat_fn=_chat)
    assert "input_spec" not in json.loads(captured["user"])


def test_proposer_abstains_with_needs_clarification():
    """When the proposer can't build a faithful fixture, it abstains instead of
    guessing — no probes, a clarification reason carried on the ProbeProposal."""
    contract = {"entrypoint": "cli.py", "required_behaviors": ["x"], "deliverables": ["cli.py"]}

    def _chat(_s, _u):
        return json.dumps({"needs_clarification": "input format and required columns are unknown"})

    probes = mse.propose_behavior_probes(contract, chat_fn=_chat)
    assert list(probes) == []
    assert probes.needs_clarification == "input format and required columns are unknown"


def test_run_semantic_eval_surfaces_proposer_abstention(tmp_path):
    contract = {"entrypoint": "cli.py", "required_behaviors": ["x"], "deliverables": ["cli.py"]}

    def _chat(_s, _u):
        return json.dumps({"needs_clarification": "columns unknown"})

    result = mse.run_semantic_eval(str(tmp_path), contract, proposer_chat_fn=_chat)
    assert result.needs_clarification == "columns unknown"
    assert result.overall_pass is False
    assert list(result.probes) == []


# ─────────────────────────────────────────────────────────────────────────────
# 2. Executor (subprocess.run against tiny real Python scripts)
# ─────────────────────────────────────────────────────────────────────────────


def _write_entry(workdir: Path, name: str, body: str) -> Path:
    path = workdir / name
    path.write_text(body, encoding="utf-8")
    return path


def test_run_behavior_probes_strips_leading_python_from_command():
    """Regression test: the LLM proposer emits human-shaped commands like
    ['python', 'main.py', '--arg']. The executor already prepends
    sys.executable, so leaving the literal 'python' as argv[0] makes the
    real interpreter try to open a script literally named 'python' and
    exit 2. This test pins the tolerant behavior.

    Found during the real-LLM Phase B validation against the gguf demo.
    """
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        _write_entry(workdir, "main.py", "print('STRIPPED_PYTHON_OK')\n")
        probe = mse.BehaviorProbe(
            behavior="prints ok",
            description="x",
            command=["python", "main.py"],   # LLM-shape, with leading python
            timeout_sec=10,
            expected_exit=0,
            expected_stdout_substrings=["STRIPPED_PYTHON_OK"],
        )
        [result] = mse.run_behavior_probes(str(workdir), [probe])
        assert result.passed_structural is True
        assert "STRIPPED_PYTHON_OK" in result.stdout


def test_run_behavior_probes_strips_python3_and_py_prefixes_too():
    """Tolerance covers the common variants: python3, py, py.exe, etc."""
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        _write_entry(workdir, "main.py", "print('VARIANT_OK')\n")
        for prefix in ("python3", "py", "Python3", "PYTHON.EXE"):
            probe = mse.BehaviorProbe(
                behavior="x", description="x",
                command=[prefix, "main.py"],
                timeout_sec=10,
                expected_exit=0,
                expected_stdout_substrings=["VARIANT_OK"],
            )
            [result] = mse.run_behavior_probes(str(workdir), [probe])
            assert result.passed_structural is True, f"failed for prefix {prefix!r}"


def test_run_behavior_probes_marks_clean_exit_as_structural_pass():
    """A probe whose entry prints the expected substring AND exits 0 →
    passed_structural=True."""
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        _write_entry(workdir, "main.py", "print('ok'); import sys; sys.exit(0)\n")
        probe = mse.BehaviorProbe(
            behavior="prints ok",
            description="smoke",
            command=["main.py"],
            timeout_sec=10,
            expected_exit=0,
            expected_stdout_substrings=["ok"],
        )
        [result] = mse.run_behavior_probes(str(workdir), [probe])
        assert result.passed_structural is True
        assert result.exit_code == 0
        assert "ok" in result.stdout
        assert result.timed_out is False


def test_run_behavior_probes_marks_wrong_exit_as_structural_fail():
    """exit != expected_exit → passed_structural=False."""
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        _write_entry(workdir, "main.py", "import sys; sys.exit(7)\n")
        probe = mse.BehaviorProbe(
            behavior="exits 0",
            description="exit-code probe",
            command=["main.py"],
            expected_exit=0,
        )
        [result] = mse.run_behavior_probes(str(workdir), [probe])
        assert result.passed_structural is False
        assert result.exit_code == 7


def test_run_behavior_probes_marks_missing_expected_file_as_fail():
    """Probe asserts a file should exist after run, the entry doesn't write
    it → passed_structural=False."""
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        _write_entry(workdir, "main.py", "print('done')\n")  # writes nothing
        probe = mse.BehaviorProbe(
            behavior="produces report",
            description="check report.json appears",
            command=["main.py"],
            expected_exit=0,
            expected_files=["report.json"],
        )
        [result] = mse.run_behavior_probes(str(workdir), [probe])
        assert result.passed_structural is False


def test_run_behavior_probes_captures_files_produced():
    """files_produced shows what the entry actually wrote (relative to workdir)."""
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        _write_entry(
            workdir, "main.py",
            "import json; open('out.json', 'w').write(json.dumps({'k': 'v'}))\n",
        )
        probe = mse.BehaviorProbe(
            behavior="writes out.json",
            description="x",
            command=["main.py"],
            expected_files=["out.json"],
        )
        [result] = mse.run_behavior_probes(str(workdir), [probe])
        assert result.passed_structural is True
        assert "out.json" in result.files_produced


def test_run_behavior_probes_detects_output_that_already_existed():
    """Regression (convergence blocker): probes run in the build workdir, which can
    already contain the build's outputs. A correct CLI that REWRITES an existing
    output must still register as producing it. The harness clears expected_files
    before the run, so files_produced (a new-files diff) is meaningful — otherwise a
    pre-existing summary.json makes the diff empty and the LLM judge wrongly concludes
    'no files were produced' on a correct build."""
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        _write_entry(
            workdir, "main.py",
            "import json; open('summary.json', 'w').write(json.dumps({'count': 1}))\n",
        )
        # Simulate the build worker having already written the output file.
        (workdir / "summary.json").write_text('{"count": 0}', encoding="utf-8")
        probe = mse.BehaviorProbe(
            behavior="writes summary.json",
            description="x",
            command=["main.py"],
            expected_files=["summary.json"],
        )
        [result] = mse.run_behavior_probes(str(workdir), [probe])
        assert result.passed_structural is True
        assert "summary.json" in result.files_produced  # not masked by pre-existence


def test_judge_receives_output_file_contents_for_value_verification():
    """Regression (the other convergence blocker): the judge gets the output
    file's CONTENT, not just 'a file was produced', so it can verify VALUES. A
    correct build that writes summary.json was previously failed because the judge
    couldn't inspect its contents."""
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        _write_entry(
            workdir, "main.py",
            "import json; open('summary.json','w').write(json.dumps({'count': 2, 'average_score': 90.0}))\n",
        )
        probe = mse.BehaviorProbe(
            behavior="writes summary.json with count and average_score",
            description="x",
            command=["main.py"],
            expected_files=["summary.json"],
            judge_question="Does summary.json contain count and average_score?",
        )
        [result] = mse.run_behavior_probes(str(workdir), [probe])
        # content captured on the result
        assert "average_score" in result.output_file_contents.get("summary.json", "")

        captured = {}
        def _judge(_system, user):
            captured["payload"] = json.loads(user)
            return json.dumps({"behavior_verified": True, "reasoning": "content shows the fields"})
        mse.judge_probe_results([result], chat_fn=_judge)
        # the judge payload carries the file content (so it CAN verify values)
        assert "average_score" in json.dumps(captured["payload"].get("output_file_contents", {}))
        assert result.passed_semantic is True


def test_run_behavior_probes_marks_timeout():
    """Probe whose entry hangs past timeout_sec → timed_out=True, structural fail."""
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        _write_entry(workdir, "main.py", "import time; time.sleep(10)\n")
        probe = mse.BehaviorProbe(
            behavior="completes",
            description="x",
            command=["main.py"],
            timeout_sec=1,  # well below the sleep
        )
        [result] = mse.run_behavior_probes(str(workdir), [probe])
        assert result.timed_out is True
        assert result.passed_structural is False


def test_run_behavior_probes_runs_setup_first():
    """setup runs, writes input file, then command consumes it."""
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        _write_entry(
            workdir, "main.py",
            "import sys; data = open('input.txt').read().strip(); print(data)\n",
        )
        probe = mse.BehaviorProbe(
            behavior="reads input.txt",
            description="x",
            setup="open('input.txt', 'w').write('hello-from-setup')",
            command=["main.py"],
            expected_stdout_substrings=["hello-from-setup"],
        )
        [result] = mse.run_behavior_probes(str(workdir), [probe])
        assert result.passed_structural is True


def test_run_behavior_probes_records_setup_error_without_running_command():
    """A failing setup short-circuits — command never runs."""
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        _write_entry(workdir, "main.py", "print('SHOULD_NOT_RUN')\n")
        probe = mse.BehaviorProbe(
            behavior="x",
            description="x",
            setup="raise RuntimeError('bad setup')",
            command=["main.py"],
            expected_stdout_substrings=["SHOULD_NOT_RUN"],
        )
        [result] = mse.run_behavior_probes(str(workdir), [probe])
        assert "bad setup" in result.setup_error
        assert result.passed_structural is False
        assert result.exit_code is None


# ─────────────────────────────────────────────────────────────────────────────
# 3. Judge
# ─────────────────────────────────────────────────────────────────────────────


def test_judge_probe_results_fills_semantic_when_judge_question_set():
    """A probe with a judge_question gets passed_semantic set by the judge."""
    probe = mse.BehaviorProbe(
        behavior="classifies correctly",
        description="x",
        command=["main.py"],
        judge_question="Does the output correctly label refusals?",
    )
    result = mse.ProbeResult(
        probe=probe, exit_code=0, stdout="REFUSAL=2 CONFAB=1", stderr="",
        duration_sec=0.1, files_produced=[], passed_structural=True,
    )
    chat = _make_judge({
        "Does the output correctly label refusals?": {
            "behavior_verified": True, "reasoning": "stdout shows 2 refusals which is correct.",
        }
    })
    mse.judge_probe_results([result], chat_fn=chat)
    assert result.passed_semantic is True
    assert "stdout shows 2 refusals" in result.judge_reasoning


def test_judge_probe_results_leaves_semantic_none_when_no_judge_question():
    """Probes without judge_question are structural-only — judge doesn't touch them."""
    probe = mse.BehaviorProbe(
        behavior="x", description="x", command=["main.py"],
        judge_question="",  # explicitly structural-only
    )
    result = mse.ProbeResult(
        probe=probe, exit_code=0, stdout="", stderr="",
        duration_sec=0.1, files_produced=[], passed_structural=True,
    )
    mse.judge_probe_results([result], chat_fn=_make_judge({}))
    assert result.passed_semantic is None
    # passed() falls back to structural
    assert result.passed() is True


def test_judge_probe_results_conservatively_fails_on_bad_judge_json():
    """Garbage from judge → passed_semantic=False, reasoning explains."""
    probe = mse.BehaviorProbe(behavior="x", description="x", command=["main.py"], judge_question="?")
    result = mse.ProbeResult(
        probe=probe, exit_code=0, stdout="", stderr="",
        duration_sec=0.1, files_produced=[], passed_structural=True,
    )
    def _bad(_s, _u):
        return "not json"
    mse.judge_probe_results([result], chat_fn=_bad)
    assert result.passed_semantic is False
    assert "unparseable" in result.judge_reasoning


# ─────────────────────────────────────────────────────────────────────────────
# 4. Aggregation
# ─────────────────────────────────────────────────────────────────────────────


def test_aggregate_verdicts_one_per_behavior_all_pass():
    """All probes for a behavior pass → behavior_verified=True."""
    probe = mse.BehaviorProbe(behavior="A", description="x", command=["main.py"])
    r1 = mse.ProbeResult(probe=probe, exit_code=0, stdout="", stderr="",
                         duration_sec=0.1, files_produced=[], passed_structural=True)
    r2 = mse.ProbeResult(probe=probe, exit_code=0, stdout="", stderr="",
                         duration_sec=0.1, files_produced=[], passed_structural=True)
    verdicts = mse.aggregate_verdicts([r1, r2])
    assert len(verdicts) == 1
    assert verdicts[0].behavior == "A"
    assert verdicts[0].probe_count == 2
    assert verdicts[0].probes_passed == 2
    assert verdicts[0].behavior_verified is True


def test_aggregate_verdicts_any_failure_makes_behavior_unverified():
    """If any probe for a behavior fails, behavior_verified=False with summary."""
    probe = mse.BehaviorProbe(behavior="A", description="x", command=["main.py"], expected_exit=0)
    r1 = mse.ProbeResult(probe=probe, exit_code=0, stdout="", stderr="",
                         duration_sec=0.1, files_produced=[], passed_structural=True)
    r2 = mse.ProbeResult(probe=probe, exit_code=2, stdout="", stderr="",
                         duration_sec=0.1, files_produced=[], passed_structural=False)
    verdicts = mse.aggregate_verdicts([r1, r2])
    assert verdicts[0].behavior_verified is False
    assert "exit 2" in verdicts[0].failure_summary


def test_aggregate_verdicts_groups_distinct_behaviors():
    """Multiple behaviors → multiple verdicts, one per behavior."""
    p1 = mse.BehaviorProbe(behavior="A", description="x", command=["main.py"])
    p2 = mse.BehaviorProbe(behavior="B", description="x", command=["main.py"])
    r1 = mse.ProbeResult(probe=p1, exit_code=0, stdout="", stderr="",
                         duration_sec=0.1, files_produced=[], passed_structural=True)
    r2 = mse.ProbeResult(probe=p2, exit_code=1, stdout="", stderr="",
                         duration_sec=0.1, files_produced=[], passed_structural=False)
    verdicts = mse.aggregate_verdicts([r1, r2])
    by_behavior = {v.behavior: v for v in verdicts}
    assert by_behavior["A"].behavior_verified is True
    assert by_behavior["B"].behavior_verified is False


# ─────────────────────────────────────────────────────────────────────────────
# 5. End-to-end run_semantic_eval
# ─────────────────────────────────────────────────────────────────────────────


def test_run_semantic_eval_end_to_end_structural_only():
    """Full pipeline: propose → run → aggregate. No judge — structural verdict
    is final. The contract claims the entry writes report.json; entry actually
    does. Behavior should verify."""
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        _write_entry(
            workdir, "main.py",
            "import json; open('report.json','w').write(json.dumps({'k':'v'}))\n",
        )
        contract = {
            "entrypoint": "main.py",
            "required_behaviors": ["writes report.json"],
            "deliverables": ["main.py", "report.json"],
        }
        proposer = _make_probe_proposer([
            {
                "behavior": "writes report.json",
                "description": "smoke",
                "command": ["main.py"],
                "expected_exit": 0,
                "expected_files": ["report.json"],
            },
        ])
        result = mse.run_semantic_eval(
            str(workdir), contract,
            proposer_chat_fn=proposer,
            judge_chat_fn=None,
        )
        assert result.overall_pass is True
        assert result.behaviors_verified == ["writes report.json"]
        assert result.behaviors_failed == []


def test_run_semantic_eval_end_to_end_structural_failure_surfaces():
    """If the entry doesn't fulfill the structural contract, the failure
    surfaces — and the iteration loop has the failure_summary to act on."""
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        _write_entry(workdir, "main.py", "print('did nothing')\n")  # writes no file
        contract = {
            "entrypoint": "main.py",
            "required_behaviors": ["writes report.json"],
            "deliverables": ["main.py", "report.json"],
        }
        proposer = _make_probe_proposer([
            {
                "behavior": "writes report.json",
                "description": "smoke",
                "command": ["main.py"],
                "expected_exit": 0,
                "expected_files": ["report.json"],
            },
        ])
        result = mse.run_semantic_eval(
            str(workdir), contract,
            proposer_chat_fn=proposer,
            judge_chat_fn=None,
        )
        assert result.overall_pass is False
        assert result.behaviors_failed == ["writes report.json"]
        assert result.verdicts[0].failure_summary  # non-empty


def test_run_semantic_eval_handles_empty_proposer_output():
    """If the proposer returns no probes (LLM unavailable, garbage output,
    or no behaviors in contract), the result still has a sane shape."""
    with tempfile.TemporaryDirectory() as tmp:
        contract = {"entrypoint": "main.py", "required_behaviors": []}
        result = mse.run_semantic_eval(
            tmp, contract,
            proposer_chat_fn=_make_probe_proposer([]),
            judge_chat_fn=None,
        )
        assert result.overall_pass is False
        assert result.behaviors_verified == []
        assert result.behaviors_failed == []
        assert any("No probes proposed" in note for note in result.notes)
