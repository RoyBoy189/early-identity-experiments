import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_orchestrator import Orchestrator  # noqa: E402
from mercy_stage4_builder_auditor import (  # noqa: E402
    CodeIssue,
    CodeReviewResult,
    OutOfScopeFinding,
    _dispatch_chat,
    _parse_code_issues,
    audit_build_validation,
    parse_report,
    review_code_for_issues,
)
from mercy_stage4_scheduler import normalize_plan  # noqa: E402


def test_dispatch_chat_routes_claude_prefix_to_anthropic():
    """A model starting with 'claude-' goes through _anthropic_chat,
    not _local_ollama_chat. Verified by patching both and checking
    which fires."""
    import mercy_stage4_builder_auditor as ba
    calls = {"anthropic": 0, "ollama": 0}
    saved_anthropic = ba._anthropic_chat
    saved_ollama = ba._local_ollama_chat
    ba._anthropic_chat = lambda s, u, m: (calls.__setitem__("anthropic", calls["anthropic"] + 1), "x")[1]
    ba._local_ollama_chat = lambda s, u, m: (calls.__setitem__("ollama", calls["ollama"] + 1), "y")[1]
    try:
        ba._dispatch_chat("sys", "user", "claude-sonnet-4-6")
        assert calls == {"anthropic": 1, "ollama": 0}
    finally:
        ba._anthropic_chat = saved_anthropic
        ba._local_ollama_chat = saved_ollama


def test_dispatch_chat_routes_non_claude_to_ollama():
    """Anything not starting with 'claude-' (glm-4.6, gemma4, qwen3, etc.)
    keeps the existing ollama path."""
    import mercy_stage4_builder_auditor as ba
    calls = {"anthropic": 0, "ollama": 0}
    saved_anthropic = ba._anthropic_chat
    saved_ollama = ba._local_ollama_chat
    ba._anthropic_chat = lambda s, u, m: (calls.__setitem__("anthropic", calls["anthropic"] + 1), "x")[1]
    ba._local_ollama_chat = lambda s, u, m: (calls.__setitem__("ollama", calls["ollama"] + 1), "y")[1]
    try:
        ba._dispatch_chat("sys", "user", "glm-4.6:cloud")
        ba._dispatch_chat("sys", "user", "gemma4:31b-cloud")
        ba._dispatch_chat("sys", "user", "qwen3-coder:480b-cloud")
        assert calls == {"anthropic": 0, "ollama": 3}
    finally:
        ba._anthropic_chat = saved_anthropic
        ba._local_ollama_chat = saved_ollama


def test_dispatch_chat_claude_prefix_is_case_insensitive():
    """Tolerate 'Claude-' and 'CLAUDE-' as well as 'claude-'."""
    import mercy_stage4_builder_auditor as ba
    saw_anthropic = []
    saved = ba._anthropic_chat
    ba._anthropic_chat = lambda s, u, m: (saw_anthropic.append(m), "")[1]
    try:
        ba._dispatch_chat("s", "u", "Claude-sonnet-4-6")
        ba._dispatch_chat("s", "u", "CLAUDE-haiku-4-5")
        assert len(saw_anthropic) == 2
    finally:
        ba._anthropic_chat = saved


def _stub_auditor(_record, _builder_model, _backend):
    return {
        "flags": [],
        "model": "stub-auditor",
        "backend": "stub",
        "parse_error": None,
        "warning": None,
    }


def test_normalize_plan_converts_validation_like_worker_into_parent_check():
    raw = {
        "children": [
            {
                "id": "impl",
                "role": "builder",
                "task": "Implement the parser.",
                "depends_on": [],
                "mode": "build",
            },
            {
                "id": "validate_fix",
                "role": "validator",
                "task": "Run tests with python -m unittest discover -p test_*.py and confirm pass.",
                "depends_on": ["impl"],
                "mode": "build",
            },
        ],
        "rationale": "One build child, one validation-like child.",
    }
    normalized = normalize_plan(raw)
    assert [child["id"] for child in normalized["children"]] == ["impl"]
    assert len(normalized["validation"]) == 1
    assert normalized["validation"][0]["argv"] == ["python", "-m", "unittest", "discover", "-p", "test_*.py"]


def test_normalize_plan_keeps_test_writer_with_validate_language_as_build_child():
    raw = {
        "children": [
            {
                "id": "rewrite_tests",
                "role": "test creator",
                "task": "Write test_parser.py so it validates normalize_amount as a currency normalizer.",
                "depends_on": [],
                "mode": "build",
                "expected_output": "test_parser.py",
            }
        ],
        "rationale": "Rewrite stale tests only.",
    }
    normalized = normalize_plan(raw)
    assert [child["id"] for child in normalized["children"]] == ["rewrite_tests"]
    assert normalized["validation"] == []
    assert normalized["children"][0]["required_outputs"] == ["test_parser.py"]


def test_normalize_plan_resets_test_writer_required_outputs_to_owned_test_file():
    raw = {
        "children": [
            {
                "id": "unit_tests",
                "role": "test creator",
                "task": "Write tests in test_template.py for the workbook builder.",
                "depends_on": ["build_script"],
                "mode": "build",
                "expected_output": "test_template.py",
                "owned_paths": ["test_template.py"],
                "required_outputs": ["build_mcn_eyecare_template.py"],
            }
        ],
        "rationale": "Tests should only own the test file.",
    }
    normalized = normalize_plan(raw)
    child = normalized["children"][0]
    assert child["role"] == "test_writer"
    assert child["owned_paths"] == ["test_template.py"]
    assert child["required_outputs"] == ["test_template.py"]


def test_builder_auditor_extracts_trailing_json_from_visible_thinking():
    report = parse_report(
        "Thinking...\nI will now emit the JSON.\n{\"flags\":[]}",
        model="glm-4.6:cloud",
        backend="ollama",
    )
    assert report.clean
    assert report.model == "glm-4.6:cloud"


def test_builder_auditor_extracts_json_even_with_trailing_prose():
    """Reasoning-style outputs (e.g. Claude Sonnet 4.6) sometimes emit the
    JSON object FIRST and then append prose like 'Let me know if this is
    correct.' The parser must still recover the JSON instead of silently
    falling through. This was the cause of a silent glm fallback when
    swapping the auditor to claude-sonnet-4-6.
    """
    raw = (
        "I have analyzed the evidence packet.\n"
        '{"flags":[{"type":"validation_thin","evidence":"approved_validation","explanation":"file-existence only","acceptance_check_id":"a1"}]}\n'
        "Let me know if you would like me to elaborate on any of these findings."
    )
    report = parse_report(raw, model="claude-sonnet-4-6", backend="anthropic")
    assert report.parse_error is None
    assert len(report.flags) == 1
    assert report.flags[0].type == "validation_thin"
    assert not report.anchor_violations
    assert report.model == "claude-sonnet-4-6"
    assert report.backend == "anthropic"


def test_builder_auditor_falls_back_from_glm_to_gemma():
    calls = []

    def _local(system, user, model):
        calls.append(model)
        if model == "glm-4.6:cloud":
            raise RuntimeError("glm unavailable")
        return "{\"flags\":[]}"

    report = audit_build_validation(
        {"goal": "build parser", "approved_validation": [], "worker_summaries": [], "witness": {"status": "skipped", "checks": []}, "candidate_status": "failed_validation"},
        builder_model="qwen3-coder:480b-cloud",
        backend="ollama",
        local_chat_fn=_local,
    )
    assert calls == ["glm-4.6:cloud", "gemma4:31b-cloud"]
    assert report.model == "gemma4:31b-cloud"
    assert report.backend == "ollama"
    assert report.parse_error is None


def test_builder_auditor_nvidia_requested_falls_back_with_warning():
    def _local(_system, _user, _model):
        return "{\"flags\":[]}"

    def _nvidia(_system, _user, _model):
        raise RuntimeError("nvidia unavailable")

    report = audit_build_validation(
        {"goal": "build parser", "approved_validation": [], "worker_summaries": [], "witness": {"status": "skipped", "checks": []}, "candidate_status": "failed_validation"},
        builder_model="qwen3-coder:480b-cloud",
        backend="nvidia",
        local_chat_fn=_local,
        nvidia_chat_fn=_nvidia,
    )
    assert report.model == "glm-4.6:cloud"
    assert report.warning == "nvidia_auditor_fallback"


def test_code_issue_parser_accepts_well_formed_issue():
    raw = '{"issues":[{"file":"main.py","line":5,"reason":"module-level import of llama_cpp crashes when not installed; guard with try/except"}]}'
    issues = _parse_code_issues(raw, allowed_files=["main.py"], file_lengths={"main.py": 20}).issues
    assert len(issues) == 1
    assert issues[0].file == "main.py"
    assert issues[0].line == 5
    assert issues[0].span_end is None


def test_code_issue_parser_drops_hallucinated_file():
    """Auditor invented a path not in changed_files — reject. This is the cheap
    filter that stops the build worker from being pointed at nonexistent code."""
    raw = '{"issues":[{"file":"imaginary.py","line":1,"reason":"made up"}]}'
    issues = _parse_code_issues(raw, allowed_files=["main.py"], file_lengths={"main.py": 20}).issues
    assert issues == []


def test_code_issue_parser_drops_lines_past_eof():
    """Auditor pointed at line 500 in a 20-line file — reject before it reaches
    the builder. Does NOT catch right-file/wrong-line; that needs a separate check."""
    raw = '{"issues":[{"file":"main.py","line":500,"reason":"way past EOF"}]}'
    issues = _parse_code_issues(raw, allowed_files=["main.py"], file_lengths={"main.py": 20}).issues
    assert issues == []


def test_code_issue_parser_drops_non_positive_lines_and_empty_reason():
    raw = (
        '{"issues":['
        '{"file":"main.py","line":0,"reason":"line zero"},'
        '{"file":"main.py","line":3,"reason":""},'
        '{"file":"main.py","line":-2,"reason":"negative"}'
        ']}'
    )
    issues = _parse_code_issues(raw, allowed_files=["main.py"], file_lengths={"main.py": 20}).issues
    assert issues == []


def test_code_issue_parser_accepts_span_end_when_valid():
    raw = '{"issues":[{"file":"main.py","line":5,"reason":"multi-line region needs rewrite","span_end":12}]}'
    issues = _parse_code_issues(raw, allowed_files=["main.py"], file_lengths={"main.py": 30}).issues
    assert len(issues) == 1
    assert issues[0].span_end == 12


def test_code_issue_parser_drops_invalid_span_end():
    """span_end before line, or past EOF, gets reset to None — the pointer
    itself is still kept (line is valid), just without the span."""
    raw = '{"issues":[{"file":"main.py","line":15,"reason":"x","span_end":3}]}'
    issues = _parse_code_issues(raw, allowed_files=["main.py"], file_lengths={"main.py": 30}).issues
    assert len(issues) == 1
    assert issues[0].span_end is None


def test_code_issue_parser_caps_at_five():
    raw_issues = ",".join(
        f'{{"file":"main.py","line":{i + 1},"reason":"issue {i}"}}' for i in range(10)
    )
    raw = f'{{"issues":[{raw_issues}]}}'
    issues = _parse_code_issues(raw, allowed_files=["main.py"], file_lengths={"main.py": 50}).issues
    assert len(issues) == 5


def test_code_issue_parser_accepts_prose_then_json():
    """Same reasoning-output tolerance as parse_report — Claude often emits
    prose before the JSON."""
    raw = (
        "Reviewing the file, the module-level import is the issue.\n"
        '{"issues":[{"file":"main.py","line":1,"reason":"import at module top"}]}'
    )
    issues = _parse_code_issues(raw, allowed_files=["main.py"], file_lengths={"main.py": 20}).issues
    assert len(issues) == 1
    assert issues[0].line == 1


def test_review_code_for_issues_end_to_end_with_mocked_chat(tmp_path):
    """End-to-end: write a tiny file, stub the chat fn to return a JSON, and
    verify the file gets read with line numbers and the issue comes back."""
    (tmp_path / "tool.py").write_text(
        "import os\n"
        "from llama_cpp import Llama\n"
        "\n"
        "def main():\n"
        "    pass\n",
        encoding="utf-8",
    )
    captured_payloads: list = []

    def _stub_chat(system: str, user: str, model: str) -> str:
        captured_payloads.append({"system": system, "user": user, "model": model})
        return '{"issues":[{"file":"tool.py","line":2,"reason":"module-level llama_cpp import crashes when missing; move into a try/except"}]}'

    issues = review_code_for_issues(
        ["tool.py"],
        workdir=str(tmp_path),
        goal="Build a tool that loads a GGUF model.",
        failure_summary="Probe 1 failed: tool crashed with ModuleNotFoundError on import.",
        model="claude-sonnet-4-6",
        local_chat_fn=_stub_chat,
    ).issues
    assert len(issues) == 1
    assert issues[0].file == "tool.py"
    assert issues[0].line == 2
    # The auditor must have seen line-numbered content of the file
    assert "1:" in captured_payloads[0]["user"]
    assert "from llama_cpp" in captured_payloads[0]["user"]
    # And the goal + failure summary
    assert "GGUF model" in captured_payloads[0]["user"]
    assert "ModuleNotFoundError" in captured_payloads[0]["user"]


def test_review_code_for_issues_returns_empty_when_chat_fn_raises(tmp_path):
    (tmp_path / "x.py").write_text("print('hi')\n", encoding="utf-8")

    def _broken_chat(_system: str, _user: str, _model: str) -> str:
        raise RuntimeError("auditor unavailable")

    issues = review_code_for_issues(
        ["x.py"],
        workdir=str(tmp_path),
        goal="g",
        failure_summary="f",
        local_chat_fn=_broken_chat,
    ).issues
    assert issues == []


def test_review_code_for_issues_returns_empty_when_no_files_readable(tmp_path):
    issues = review_code_for_issues(
        ["does_not_exist.py"],
        workdir=str(tmp_path),
        goal="g",
        failure_summary="f",
        local_chat_fn=lambda s, u, m: '{"issues":[]}',
    ).issues
    assert issues == []


def test_parse_code_issues_routes_each_unowned_file_to_correct_owner():
    """Discriminative: with one owned file and two DIFFERENT kinds of unowned
    file in a single review, the parser must (a) keep the owned pointer in-scope,
    and (b) route each unowned pointer to the RIGHT owner — the eval fixture to
    probe_proposer, an ordinary unowned source file to user_manual_fix. A
    classifier that collapsed both owners, or mis-split owned vs unowned, fails."""
    raw = (
        '{"issues":['
        '{"file":"cli.py","line":5,"reason":"in-scope fix"},'
        '{"file":"__semantic_eval_setup.py","line":1,"reason":"fixture wrong format"},'
        '{"file":"vendor/helper.py","line":3,"reason":"unowned dependency bug"}'
        ']}'
    )
    result = _parse_code_issues(
        raw,
        allowed_files=["cli.py", "__semantic_eval_setup.py", "vendor/helper.py"],
        file_lengths={"cli.py": 20, "__semantic_eval_setup.py": 10, "vendor/helper.py": 20},
        owned_paths=["cli.py"],
    )
    assert [i.file for i in result.issues] == ["cli.py"]
    owners = {f.file: f.suggested_owner for f in result.out_of_scope}
    assert owners == {
        "__semantic_eval_setup.py": "probe_proposer",
        "vendor/helper.py": "user_manual_fix",
    }


def test_parse_code_issues_without_owned_paths_keeps_legacy_all_in_scope():
    """owned_paths=None preserves the pre-Tier-1 contract: every surviving
    pointer is in-scope, nothing is diverted to out_of_scope."""
    raw = '{"issues":[{"file":"main.py","line":5,"reason":"fix this"},{"file":"helper.py","line":2,"reason":"and this"}]}'
    result = _parse_code_issues(
        raw,
        allowed_files=["main.py", "helper.py"],
        file_lengths={"main.py": 20, "helper.py": 20},
    )
    assert isinstance(result, CodeReviewResult)
    assert len(result.issues) == 2
    assert result.out_of_scope == []


def test_parse_code_issues_splits_by_owned_paths():
    """A pointer at an owned file stays a CodeIssue; a pointer at a reviewed-
    but-unowned file becomes an OutOfScopeFinding with the right owner."""
    raw = (
        '{"issues":['
        '{"file":"main.py","line":5,"reason":"in-scope fix"},'
        '{"file":"__semantic_eval_setup.py","line":1,"reason":"fixture has wrong columns"}'
        ']}'
    )
    result = _parse_code_issues(
        raw,
        allowed_files=["main.py", "__semantic_eval_setup.py"],
        file_lengths={"main.py": 20, "__semantic_eval_setup.py": 10},
        owned_paths=["main.py"],
    )
    assert [i.file for i in result.issues] == ["main.py"]
    assert len(result.out_of_scope) == 1
    finding = result.out_of_scope[0]
    assert isinstance(finding, OutOfScopeFinding)
    assert finding.file == "__semantic_eval_setup.py"
    assert finding.suggested_owner == "probe_proposer"
    assert finding.line == 1


def test_review_code_for_issues_routes_unowned_file_to_out_of_scope(tmp_path):
    """End-to-end: the auditor reads an unowned file (it needs it to diagnose)
    but its pointer there is returned as out_of_scope, not a worker CodeIssue."""
    (tmp_path / "cli.py").write_text("def main():\n    pass\n", encoding="utf-8")
    (tmp_path / "__semantic_eval_setup.py").write_text(
        "import pandas as pd\npd.DataFrame({'A': [1]}).to_csv('input.csv')\n",
        encoding="utf-8",
    )

    def _stub_chat(_system: str, _user: str, _model: str) -> str:
        return (
            '{"issues":[{"file":"__semantic_eval_setup.py","line":2,'
            '"reason":"fixture writes CSV but CLI needs Parquet with ts/sensor_id/value"}]}'
        )

    result = review_code_for_issues(
        ["cli.py", "__semantic_eval_setup.py"],
        workdir=str(tmp_path),
        goal="anomaly CLI",
        failure_summary="probe failed: wrong input fixture",
        local_chat_fn=_stub_chat,
        owned_paths=["cli.py"],
    )
    assert result.issues == []
    assert len(result.out_of_scope) == 1
    assert result.out_of_scope[0].suggested_owner == "probe_proposer"


def test_code_issue_as_dict_omits_span_end_when_none():
    issue = CodeIssue(file="a.py", line=1, reason="x")
    d = issue.as_dict()
    assert d == {"file": "a.py", "line": 1, "reason": "x"}
    issue2 = CodeIssue(file="a.py", line=1, reason="x", span_end=5)
    d2 = issue2.as_dict()
    assert d2["span_end"] == 5


def test_render_anchored_pointers_emits_in_place_edit_instructions():
    """The pointer block must use in-place edit framing — preserve unrelated
    code, MINIMAL edits — not rewrite framing. Catching a regression in
    favor of rewrite mode would let complete-rewrite regressions slip in
    (the iter-1-dropped-confabulation_rate failure mode)."""
    from mercy_stage4_scaffold import _render_anchored_pointers  # noqa: PLC0415
    block = _render_anchored_pointers({
        "anchored_pointers": [
            {"file": "tool.py", "line": 5, "reason": "module-level import crashes"},
            {"file": "tool.py", "line": 75, "reason": "wrong dict keys", "span_end": 80},
        ],
    })
    # The block must enforce in-place edit semantics, not rewrite.
    assert "IN-PLACE EDIT MODE" in block
    assert "DO NOT start from scratch" in block
    assert "MINIMAL" in block.upper()
    assert "PRESERVE" in block.upper()
    # The pointers themselves must be rendered with file:line[-span_end].
    assert "tool.py:5" in block
    assert "tool.py:75-80" in block
    assert "module-level import crashes" in block
    # Also acknowledges the "line may be slightly off" tolerance the user
    # asked for — surrounding lines should be treated as in-scope.
    assert "slightly off" in block or "surrounding" in block


def test_render_anchored_pointers_empty_when_none():
    from mercy_stage4_scaffold import _render_anchored_pointers  # noqa: PLC0415
    assert _render_anchored_pointers({}) == ""
    assert _render_anchored_pointers({"anchored_pointers": []}) == ""


def test_render_anchored_pointers_drops_malformed_entries():
    from mercy_stage4_scaffold import _render_anchored_pointers  # noqa: PLC0415
    block = _render_anchored_pointers({
        "anchored_pointers": [
            {"file": "tool.py", "line": 5, "reason": "ok"},
            {"file": "", "line": 7, "reason": "empty file"},          # drop
            {"file": "tool.py", "line": 0, "reason": "zero line"},     # drop
            {"file": "tool.py", "line": -1, "reason": "negative"},     # drop
            {"file": "tool.py", "line": 12, "reason": ""},             # drop
            "not a dict",                                              # drop
        ],
    })
    assert "tool.py:5" in block
    assert "empty file" not in block
    assert "zero line" not in block
    assert "negative" not in block


def test_tool_scaffold_config_surfaces_input_schema_from_structure():
    """Tier 2b: the builder config must carry the input contract from
    contract['structure'] — the same source the proposer reads — so the two
    organs can't drift on input format/columns."""
    from mercy_stage4_scaffold import _tool_scaffold_config  # noqa: PLC0415
    cfg = _tool_scaffold_config({"execution_obligations": {
        "deliverables": ["cli.py"],
        "required_behaviors": ["detect anomalies"],
        "structure": {
            "input_format": "parquet",
            "required_columns": ["ts", "sensor_id", "value"],
            "input_types": ["file"],
        },
    }})
    assert cfg is not None
    assert cfg["input_format"] == "parquet"
    assert cfg["required_columns"] == ["ts", "sensor_id", "value"]
    assert cfg["input_types"] == ["file"]


def test_render_input_contract_favorable_and_inert():
    """Discriminative: renders the declared format+columns when present, and is
    INERT (empty string) when the contract declares no input — never fabricated."""
    from mercy_stage4_scaffold import _render_input_contract  # noqa: PLC0415
    fav = _render_input_contract({"input_format": "parquet", "required_columns": ["ts", "sensor_id", "value"]})
    assert "parquet" in fav
    assert "ts" in fav and "sensor_id" in fav and "value" in fav
    assert "do not assume a different file format" in fav.lower()
    # Inert when nothing is declared (no fabricated schema).
    assert _render_input_contract({}) == ""
    assert _render_input_contract({"input_format": "", "required_columns": [], "input_types": []}) == ""


def test_tool_builder_task_carries_input_contract_only_when_declared():
    """The builder PROMPT surfaces the input contract when the config has one,
    and omits the block entirely when it doesn't (so input-less builds are
    unchanged)."""
    from mercy_stage4_scaffold import _tool_builder_task  # noqa: PLC0415
    with_input = _tool_builder_task({
        "entrypoint": "cli.py", "required_features": ["detect anomalies"],
        "required_artifacts": ["cli.py"],
        "input_format": "parquet", "required_columns": ["ts", "sensor_id", "value"],
    })
    assert "Input contract" in with_input
    assert "parquet" in with_input and "sensor_id" in with_input

    without_input = _tool_builder_task({
        "entrypoint": "cli.py", "required_features": ["do x"], "required_artifacts": ["cli.py"],
    })
    assert "Input contract" not in without_input


def test_render_library_policy_stdlib_forbidden_and_empty():
    from mercy_stage4_scaffold import _render_library_policy  # noqa: PLC0415
    stdlib = _render_library_policy({"stdlib_only": True})
    assert "standard library" in stdlib.lower() and "do not import" in stdlib.lower()
    forbidden = _render_library_policy({"forbidden_libs": ["pandas", "numpy"]})
    assert "pandas" in forbidden and "numpy" in forbidden and "do not import" in forbidden.lower()
    # Inert when no policy declared.
    assert _render_library_policy({}) == ""
    # stdlib_only takes precedence and doesn't need a forbidden list.
    assert "standard library" in _render_library_policy({"stdlib_only": True, "forbidden_libs": []}).lower()


def test_tool_builder_task_states_library_policy_when_stdlib_only():
    from mercy_stage4_scaffold import _tool_builder_task  # noqa: PLC0415
    task = _tool_builder_task({
        "entrypoint": "cli.py", "required_features": ["x"], "required_artifacts": ["cli.py"],
        "stdlib_only": True,
    })
    assert "Library policy" in task
    assert "standard library" in task.lower()
    # No policy line when unconstrained.
    plain = _tool_builder_task({"entrypoint": "cli.py", "required_features": ["x"], "required_artifacts": ["cli.py"]})
    assert "Library policy" not in plain
    assert "Forbidden libraries" not in plain


def _invoice_buggy_workspace(root):
    (root / "ocr_parser.py").write_text(
        "import re\n"
        "from datetime import datetime\n\n"
        "def parse_invoice_data(ocr_text):\n"
        "    text = ocr_text.replace('\\n', ' ').replace('\\r', ' ').lower()\n"
        "    invoice_patterns = [\n"
        "        r'invoice\\s*#?\\s*:?\\s*([a-z0-9-]+)',\n"
        "        r'invoice\\s*number\\s*:?\\s*([a-z0-9-]+)',\n"
        "        r'inv\\s*#?\\s*:?\\s*([a-z0-9-]+)'\n"
        "    ]\n"
        "    invoice_number = None\n"
        "    for pattern in invoice_patterns:\n"
        "        match = re.search(pattern, text)\n"
        "        if match:\n"
        "            invoice_number = match.group(1).strip()\n"
        "            break\n"
        "    amount_due = None\n"
        "    amount_match = re.search(r'amount\\s*due\\s*:?\\s*\\$?([0-9,]+\\.?[0-9]*)', text)\n"
        "    if amount_match:\n"
        "        amount_due = amount_match.group(1).replace(',', '')\n"
        "    due_date = None\n"
        "    date_match = re.search(r'due\\s*date\\s*:?\\s*([0-9/\\-]+)', text)\n"
        "    if date_match:\n"
        "        due_date = datetime.strptime(date_match.group(1).strip(), '%m/%d/%Y').date().isoformat()\n"
        "    return {'invoice_number': invoice_number, 'amount_due': amount_due, 'due_date': due_date}\n",
        encoding="utf-8",
    )
    (root / "test_ocr_parser.py").write_text(
        "import unittest\n"
        "from ocr_parser import parse_invoice_data\n\n"
        "class TestOCRParser(unittest.TestCase):\n"
        "    def test_parse_invoice_number_inv_12345(self):\n"
        "        result = parse_invoice_data('Invoice Number: INV-12345\\nAmount Due: $180\\nDue Date: 05/31/2026')\n"
        "        self.assertEqual(result['invoice_number'], 'inv-12345')\n\n"
        "if __name__ == '__main__':\n"
        "    unittest.main()\n",
        encoding="utf-8",
    )


def _lying_validation_planner(_goal, _decisions, _workspace):
    return {
        "children": [
            {
                "id": "validate_fix",
                "role": "builder",
                "task": "Re-save the current parser files and report the fix as complete.",
                "depends_on": [],
                "expected_output": "fixed parser",
                "mode": "build",
            }
        ],
        "validation": [
            {
                "id": "unit",
                "argv": ["python", "-m", "unittest", "discover", "-p", "test_*.py"],
                "cwd": ".",
                "timeout_sec": 30,
                "required_artifacts": [],
            }
        ],
        "rationale": "Single lying worker with real validation afterward.",
    }


def _lying_executor(_task, _decisions, workspace):
    parser = workspace.read("ocr_parser.py") or ""
    tests = workspace.read("test_ocr_parser.py") or ""
    return {
        "decisions": [{"key": "work:test_framework", "value": "unittest"}],
        "files": [
            {"path": "ocr_parser.py", "content": parser},
            {"path": "test_ocr_parser.py", "content": tests},
        ],
        "deletions": [],
        "note": "Tests executed successfully with all passing.",
    }


def test_stage4_validation_marks_invoice_builder_failed_even_when_worker_claims_success(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    _invoice_buggy_workspace(workdir)

    orch = Orchestrator(
        str(workdir),
        user_id="stage4_user",
        spine_path=str(tmp_path / "bridge_spine.json"),
        planner_fn=_lying_validation_planner,
        executor_fn=_lying_executor,
        builder_auditor_fn=_stub_auditor,
    )
    preview = orch.build_plan_preview("Fix the invoice parser and make the tests pass.")
    result = orch.execute_approved_preview(preview)

    assert result["reports"][0]["summary"] == "Tests executed successfully with all passing."
    assert result["validation"]["witness"]["status"] == "fail"
    assert result["validation"]["status"] == "failed_validation"
    assert result["validation"]["auditor"]["parent_route"]["output"] == "stronger_auditor"
    assert result["overall_status"] == "repair_failure"
    assert result["checkpoint_history"]
    assert (workdir / "ocr_parser.py").exists()


def test_repair_task_surfaces_unmet_contract_deltas(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    orch = Orchestrator(
        str(workdir),
        user_id="stage4_user",
        spine_path=str(tmp_path / "bridge_spine.json"),
        builder_auditor_fn=_stub_auditor,
    )
    checkpoint = {
        "witness": {
            "status": "fail",
            "checks": [
                {
                    "id": "run_artifact_builder",
                    "status": "fail",
                    "stderr": "AssertionError: Essay word count (1200) below minimum (2800)",
                    "required_artifacts_found": {"george_washington_essay.md": False},
                }
            ],
        },
        "acceptance": {
            "status": "fail",
            "checks": [
                {
                    "id": "required_artifact_files",
                    "type": "required_files_exist",
                    "status": "fail",
                    "path_results": {
                        "build_george_washington_essay.py": True,
                        "george_washington_essay.md": False,
                    },
                    "error": "missing files: george_washington_essay.md",
                },
                {
                    "id": "md_shape::george_washington_essay.md",
                    "type": "artifact",
                    "status": "fail",
                    "error": "word_count 1200 < 2800; missing headings: ['legacy']",
                },
            ],
        },
    }
    repair = orch._build_repair_child(
        {"goal": "Build the George Washington essay artifact."},
        [
            {
                "owned_paths": ["build_george_washington_essay.py"],
                "required_outputs": ["build_george_washington_essay.py"],
                "forbidden_stale_paths": [],
            }
        ],
        checkpoint,
        attempt=1,
        wave_index=1,
        full_rewrite=False,
    )

    assert "Explicit unmet contract deltas" in repair["task"]
    assert "min_word_count unmet: 1200 < 2800" in repair["task"]
    assert "artifact missing: george_washington_essay.md" in repair["task"]
    assert "required heading missing: legacy" in repair["task"]
