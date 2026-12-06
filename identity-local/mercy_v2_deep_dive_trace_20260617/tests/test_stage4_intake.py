import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_semantic_eval import _assemble_input_spec  # noqa: E402
from mercy_stage4_intake import (  # noqa: E402
    _output_fields,
    _required_columns,
    build_stage4_intake_state,
    extract_stage4_spec,
)


@pytest.mark.parametrize(
    "goal, expected",
    [
        # Cue-bearing phrasings the hardened extractor now captures.
        ("The columns are name, score", ["name", "score"]),
        ("with columns name, score", ["name", "score"]),
        ("columns: name, score", ["name", "score"]),
        ("The following columns: alpha, beta, gamma", ["alpha", "beta", "gamma"]),
        ("columns named id, total", ["id", "total"]),
        ("The columns must be ts, sensor_id, value.", ["ts", "sensor_id", "value"]),
        # Trailing prose must NOT be swallowed as a bogus column (the O2 bug).
        ("The columns are name, score and it should compute the average", ["name", "score"]),
        ("columns are name, score and a summary line", ["name", "score"]),
        # Honest boundary: no cue (or a non-spec "columns" use) → captured nothing,
        # never fabricated. The proposer omits columns rather than inventing them.
        ("compute the number of columns in the file", []),
        ("summarizes the input data and prints a report", []),
    ],
)
def test_required_columns_hardened_phrasings(goal, expected):
    assert _required_columns(goal) == expected


def _field_names(fields):
    return [f["name"] for f in fields]


@pytest.mark.parametrize(
    "goal, expected",
    [
        # Cue-bearing phrasings the output-field extractor captures.
        ("write summary.json with fields count and average_score", ["count", "average_score"]),
        ("output JSON with fields id, total", ["id", "total"]),
        ("fields: name, value", ["name", "value"]),
        ("produce JSON with keys count and label", ["count", "label"]),
        # Trailing prose must NOT be swallowed (same guard as columns).
        ("with fields count and average_score and it should print them", ["count", "average_score"]),
        # Honest boundary: no field/key cue → captured nothing, never fabricated.
        ("compute the number of columns in the file", []),
        ("summarizes the input data and prints a report", []),
    ],
)
def test_output_fields_cue_required(goal, expected):
    assert _field_names(_output_fields(goal)) == expected


def test_output_fields_conservative_numeric_type():
    fields = {f["name"]: f for f in _output_fields("with fields count, average_score, and label")}
    # Numeric-looking names get a coarse "number" type (never int-vs-float, so a
    # correct build is not failed on 3 vs 3.0).
    assert fields["count"].get("type") == "number"
    assert fields["average_score"].get("type") == "number"
    # A non-numeric field carries no type — omit-when-unsure, never invent a constraint.
    assert "type" not in fields["label"]


def test_output_schema_threads_onto_contract(tmp_path):
    goal = (
        "Build csv_summary.py that reads a CSV with columns name, score and writes "
        "summary.json with fields count and average_score."
    )
    spec = extract_stage4_spec(goal, str(tmp_path))
    schema = (spec.get("execution_obligations") or {}).get("structure", {}).get("output_schema")
    assert _field_names(schema or []) == ["count", "average_score"]


@pytest.mark.parametrize(
    "goal, expected_format, expect_columns",
    [
        # ---- FAVORABLE: format named AND columns phrased to match the extractor ----
        pytest.param(
            "Build a CLI that reads a parquet file and flags anomalies. The columns must be ts, sensor_id, value.",
            "parquet", ["ts", "sensor_id", "value"], id="favorable-parquet-columns",
        ),
        pytest.param(
            "Write a tool that loads a CSV. The columns are name, age, city.",
            "csv", ["name", "age", "city"], id="favorable-csv-columns",
        ),
        # ---- UNFAVORABLE: format named but columns described in prose the regex misses ----
        pytest.param(
            "Build a CLI that processes a parquet file of sensor readings and reports anomalies.",
            "parquet", None, id="unfavorable-parquet-prose-columns",
        ),
        # ---- UNFAVORABLE: nothing concrete about input format or columns ----
        pytest.param(
            "Make a script that summarizes the input data and prints a report.",
            "", None, id="unfavorable-silent",
        ),
    ],
)
def test_input_spec_across_favorable_and_unfavorable_phrasings(goal, expected_format, expect_columns, tmp_path):
    """The real intake -> contract -> proposer input_spec path across a MIX of
    phrasings. Favorable phrasings surface format AND columns; unfavorable ones
    surface only what was actually stated. This documents the honest boundary
    (no cherry-picking): when columns aren't captured, the proposer's input_spec
    OMITS them — it is never handed fabricated columns, which is its cue to abstain
    rather than invent an input."""
    spec = extract_stage4_spec(goal, str(tmp_path))
    contract = spec["execution_obligations"]
    input_spec = _assemble_input_spec(contract)

    assert (input_spec.get("input_format") or "") == expected_format
    if expect_columns:
        captured = input_spec.get("required_columns") or []
        for col in expect_columns:
            assert col in captured
    else:
        # Honestly absent — not fabricated from a phrasing the extractor can't parse.
        assert not input_spec.get("required_columns")


@pytest.mark.parametrize(
    "goal, rejected",
    [
        pytest.param(
            (
                "Build a CLI named polars_anomaly_cli.py that reads parquet and writes "
                "anomalies.parquet and summary.json. Use Polars (>=0.20)."
            ),
            {"0.20"},
            id="polars-version",
        ),
        pytest.param(
            "Build a CLI named report_builder.py; requires Python 3.11 and writes report.md.",
            {"3.11"},
            id="python-version",
        ),
        pytest.param(
            "Build a CLI named stats.py using pandas==2.0 and numpy>=1.24. Output report.md.",
            {"2.0", "1.24"},
            id="dependency-versions",
        ),
    ],
)
def test_stage4_intake_does_not_treat_version_strings_as_artifacts(goal, rejected, tmp_path):
    spec = extract_stage4_spec(goal, str(tmp_path))
    contract = spec["build_contract"]
    artifacts = set(spec["required_artifacts"])

    assert artifacts.isdisjoint(rejected)
    assert set(contract["required_artifacts"]).isdisjoint(rejected)
    assert set(contract["deliverables"]).isdisjoint(rejected)


def test_stage4_intake_retains_supported_artifact_filenames(tmp_path):
    spec = extract_stage4_spec(
        "Build a CLI named report_writer.py. Output report.md, 2024_summary.md, and data.bin.",
        str(tmp_path),
    )
    artifacts = set(spec["required_artifacts"])

    assert {"report_writer.py", "report.md", "2024_summary.md", "data.bin"} <= artifacts


def test_stage4_intake_filters_version_artifacts_from_prior_state(tmp_path):
    spec = extract_stage4_spec(
        "Build a CLI named fixed_tool.py.",
        str(tmp_path),
        prior_spec={
            "exact_filenames": ["0.20"],
            "build_contract": {"required_artifacts": ["0.20"]},
        },
    )
    structure = spec["build_contract"].get("structure", {})

    assert "0.20" not in spec["exact_filenames"]
    assert "0.20" not in spec["required_artifacts"]
    assert "0.20" not in structure.get("output_artifacts", [])


def test_stdlib_only_goal_strips_third_party_from_allowed_libs(tmp_path):
    """The integration-run bug: a 'do not use pandas/numpy; only the standard
    library' goal must NOT leave pandas/numpy in allowed_libs (the scrapers are
    negation-blind). Stdlib (csv/json/argparse) stays."""
    spec = extract_stage4_spec(
        "Build a CLI named csv_summary.py that reads a CSV. Use ONLY the Python "
        "standard library (csv, json, argparse); do not use pandas, polars, numpy.",
        str(tmp_path),
    )
    contract = spec["execution_obligations"]
    libs = {str(x).lower() for x in (contract.get("allowed_libs") or [])}
    assert "pandas" not in libs
    assert "numpy" not in libs
    assert "csv" in libs  # stdlib is fine
    assert contract.get("structure", {}).get("stdlib_only") is True


def test_named_forbidden_lib_stripped_without_stdlib_only(tmp_path):
    """Explicit 'do not use pandas' (no stdlib-only phrasing) strips pandas and
    records it in structure.forbidden_libs."""
    spec = extract_stage4_spec(
        "Build a CLI named tool.py that processes data and writes report.json. Do not use pandas.",
        str(tmp_path),
    )
    contract = spec["execution_obligations"]
    libs = {str(x).lower() for x in (contract.get("allowed_libs") or [])}
    assert "pandas" not in libs
    assert "pandas" in (contract.get("structure", {}).get("forbidden_libs") or [])


def _belief_store_depends_on(contract):
    """Extract depends_on objects from a contract's serialized belief_store —
    these drive the witness imports_symbol checks."""
    import json as _json
    deps = []
    def walk(o):
        if isinstance(o, dict):
            if o.get("predicate") == "depends_on":
                deps.append(o.get("object"))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(contract.get("belief_store") or {})
    return sorted(set(deps))


def test_stdlib_only_goal_keeps_forbidden_libs_out_of_belief_store(tmp_path):
    """Regression: a stdlib-only goal must not stamp depends_on(pandas|numpy) into
    the belief store. Those beliefs become witness imports_symbol checks that fail
    against the clean file, whose stderr the validation auditor then launders into
    a fabricated 'file imports forbidden pandas' flag. The list being clean is not
    enough — the BELIEFS (which generate the checks) must be clean too."""
    spec = extract_stage4_spec(
        "Build a CLI named csv_summary.py that reads a CSV and writes summary.json. "
        "Use ONLY the Python standard library (csv, json, argparse); do not use pandas, polars, numpy.",
        str(tmp_path),
    )
    contract = spec["execution_obligations"]
    deps = _belief_store_depends_on(contract)
    assert "pandas" not in deps
    assert "numpy" not in deps
    assert "polars" not in deps
    # stdlib deps still flow (sanity: the mechanism isn't just emptying everything)
    assert "csv" in deps


def test_allowed_lib_not_falsely_stripped(tmp_path):
    """No false positives: a goal that legitimately uses pandas keeps it."""
    spec = extract_stage4_spec(
        "Build a CLI named tool.py that uses pandas to read a CSV and write report.json.",
        str(tmp_path),
    )
    contract = spec["execution_obligations"]
    libs = {str(x).lower() for x in (contract.get("allowed_libs") or [])}
    assert "pandas" in libs
    assert not contract.get("structure", {}).get("stdlib_only")


def test_stage4_intake_requires_clarification_for_underspecified_build(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    state = build_stage4_intake_state(
        "Make software that makes a spreadsheet from a photo someone sends me.",
        str(workdir),
    )
    assert state["status"] == "clarification_required"
    assert "output_format" in state["missing_fields"]
    assert len(state["questions"]) >= 1


def test_stage4_intake_completes_after_clarification_answers(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    first = build_stage4_intake_state(
        "Make software that makes a spreadsheet from a photo someone sends me.",
        str(workdir),
    )
    second = build_stage4_intake_state(
        first["goal"],
        str(workdir),
        prior_state=first,
        answers={
            "output_format": "csv and xlsx",
            "required_columns": "income category, january, february, march",
            "interface_shape": "web app",
            "review_step": "required",
        },
    )
    third = build_stage4_intake_state(
        first["goal"],
        str(workdir),
        prior_state=second,
        answers={"input_type": "photo, image, pdf"},
    )
    assert third["status"] == "complete"
    assert set(third["spec"]["artifact_formats"]) >= {"csv", "xlsx"}
    assert "income category" in third["spec"]["required_columns"]
    # Move 4B: answers normalize to the canonical vocabulary — the old raw
    # "web app" string in a typed field was exactly the prose-leak bug.
    assert third["spec"]["interface_shape"] == "web_app"
    assert third["spec"]["review_step"] == "required"


def test_stage4_intake_extracts_workbook_shape_fields_from_goal(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    goal = (
        "Build a script that creates mcn_eyecare_template.xlsx.\n"
        "Use these row labels in this exact order in column A:\n"
        "- Patient Fees\n"
        "- Refunds to Patients\n"
        "- Total Revenues\n"
        "\n"
        "Requirements:\n"
        "- worksheet name: Income Expense Template\n"
        "- columns are January, February, March\n"
    )
    state = build_stage4_intake_state(goal, str(workdir))
    spec = state["spec"]
    assert spec["worksheet_name"] == "Income Expense Template"
    assert spec["required_row_labels"] == ["Patient Fees", "Refunds to Patients", "Total Revenues"]


def test_stage4_intake_infers_contract_classes_for_common_build_prompts(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()

    calculator = build_stage4_intake_state(
        "Build a single-file calculator web app named calculator_app.html with add, subtract, multiply, divide, and a clear button.",
        str(workdir),
    )
    tracker = build_stage4_intake_state(
        "Build a local Python CLI named job_tracker.py with add, update, list, status filtering, and CSV export for job applications.",
        str(workdir),
    )
    spreadsheet = build_stage4_intake_state(
        "Make software that makes a spreadsheet from a photo someone sends me.",
        str(workdir),
    )

    assert calculator["status"] == "complete"
    assert calculator["spec"]["build_contract"]["task_class"] == "web_app"
    assert "calculator_app.html" in calculator["spec"]["build_contract"]["required_artifacts"]

    assert tracker["status"] == "complete"
    assert tracker["spec"]["build_contract"]["task_class"] == "tool_or_cli"
    assert "csv_export" in tracker["spec"]["build_contract"]["required_features"]

    assert spreadsheet["status"] == "clarification_required"
    assert spreadsheet["spec"]["build_contract"]["task_class"] == "artifact_generator"


def test_stage4_intake_kaggle_prompt_no_longer_forces_profile_specific_fields(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    state = build_stage4_intake_state(
        (
            "Build a Kaggle-ready prototype project that trains a small pixel-art sprite generator on Kaggle free GPU. "
            "Use a small model and lightweight training setup suitable for Kaggle free GPU."
        ),
        str(workdir),
    )
    spec = state["spec"]
    assert state["status"] == "complete"
    assert spec["build_contract"]["task_class"] == "tool_or_cli"
    assert "csv_export" not in spec["build_contract"]["required_features"]
    assert not state.get("missing_fields")


def test_stage4_intake_treats_not_animation_as_single_frame(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    state = build_stage4_intake_state(
        (
            "Build both train_pipeline.py and train_pipeline.ipynb for a Kaggle-ready pixel-art sprite generator. "
            "Target single-frame sprites only, not animation yet. Include a README with Kaggle run instructions."
        ),
        str(workdir),
    )
    spec = state["spec"]
    assert spec["generation_scope"] == "single_frame"
    assert "README.md" in spec["build_contract"]["required_artifacts"]
