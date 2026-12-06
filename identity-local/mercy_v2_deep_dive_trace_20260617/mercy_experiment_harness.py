"""Deterministic experiment harness for Mercy v2 boundary research.

This module is intentionally runtime-adjacent, not runtime-authoritative. It
loads frozen/dev JSONL fixtures, runs deterministic graders, writes failure-first
reports, and validates audit controls. It does not mutate Mercy's live behavior.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

RUNNER_VERSION = "mercy_v2_experiment_harness_v1"
REPORT_POLICY_ALL_ROWS = "all_rows"
DETERMINISTIC_JUDGE = "deterministic"


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def stable_fixture_hash(fixtures: Sequence["ExperimentFixture"]) -> str:
    rows = [fixture.as_dict() for fixture in fixtures]
    return sha256_text(_canonical_json(rows))


def current_commit_hash(root: str | Path | None = None) -> str:
    """Best-effort commit hash for reports.

    The workspace may not be a git checkout. In that case the honest value is
    `unknown`, not a fabricated version string.
    """

    cwd = str(root or Path(__file__).resolve().parent)
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=cwd,
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except Exception:
        return "unknown"
    return completed.stdout.strip() or "unknown"


def _dict(value: Any) -> Dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def _string_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    out: List[str] = []
    for item in value:
        text = str(item or "").strip()
        if text:
            out.append(text)
    return out


def _string_or_default(value: Any, default: str = "") -> str:
    text = str(value or "").strip()
    return text or default


@dataclass(frozen=True)
class ExperimentFixture:
    experiment: str
    fixture_id: str
    bucket: str
    case_type: str
    input: Dict[str, Any]
    gold: Dict[str, Any]
    adversarial: bool = False
    known_fail: bool = False
    not_applicable: bool = False
    sut: str = ""
    gold_source: str = "external_fixture_author"
    judge: str = DETERMINISTIC_JUDGE
    notes: str = ""
    authorship: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(
        cls,
        row: Mapping[str, Any],
        *,
        expected_experiment: str | None = None,
        expected_bucket: str | None = None,
    ) -> "ExperimentFixture":
        if not isinstance(row, Mapping):
            raise ValueError("fixture row must be an object")
        experiment = str(row.get("experiment", "") or "").strip()
        fixture_id = str(row.get("fixture_id", "") or "").strip()
        bucket = str(row.get("bucket", "") or "").strip()
        if not experiment:
            raise ValueError("fixture missing experiment")
        if not fixture_id:
            raise ValueError("fixture missing fixture_id")
        if not bucket:
            raise ValueError(f"fixture {fixture_id!r} missing bucket")
        if expected_experiment and experiment != expected_experiment:
            raise ValueError(f"fixture {fixture_id!r} experiment {experiment!r} != {expected_experiment!r}")
        if expected_bucket and bucket != expected_bucket:
            raise ValueError(f"fixture {fixture_id!r} bucket {bucket!r} != {expected_bucket!r}")
        input_payload = row.get("input")
        gold_payload = row.get("gold")
        if not isinstance(input_payload, Mapping):
            raise ValueError(f"fixture {fixture_id!r} input must be an object")
        if not isinstance(gold_payload, Mapping):
            raise ValueError(f"fixture {fixture_id!r} gold must be an object")
        case_type = str(row.get("case_type", "") or "case").strip()
        sut = str(row.get("sut", "") or f"{experiment}_sut").strip()
        gold_source = str(row.get("gold_source", "") or "external_fixture_author").strip()
        judge = str(row.get("judge", "") or DETERMINISTIC_JUDGE).strip()
        authorship = _dict(row.get("authorship") or {})
        fixture = cls(
            experiment=experiment,
            fixture_id=fixture_id,
            bucket=bucket,
            case_type=case_type,
            input=dict(input_payload),
            gold=dict(gold_payload),
            adversarial=bool(row.get("adversarial", False)),
            known_fail=bool(row.get("known_fail", False)),
            not_applicable=bool(row.get("not_applicable", False)),
            sut=sut,
            gold_source=gold_source,
            judge=judge,
            notes=str(row.get("notes", "") or ""),
            authorship=authorship,
        )
        violations = validate_fixture_authorship(fixture, strict_held_out=(bucket == "held_out"))
        if violations:
            raise ValueError(f"fixture {fixture_id!r} authorship violations: {violations}")
        return fixture

    def as_dict(self) -> Dict[str, Any]:
        return {
            "experiment": self.experiment,
            "fixture_id": self.fixture_id,
            "bucket": self.bucket,
            "case_type": self.case_type,
            "input": dict(self.input),
            "gold": dict(self.gold),
            "adversarial": self.adversarial,
            "known_fail": self.known_fail,
            "not_applicable": self.not_applicable,
            "sut": self.sut,
            "gold_source": self.gold_source,
            "judge": self.judge,
            "notes": self.notes,
            "authorship": dict(self.authorship),
        }


@dataclass
class ExperimentCaseResult:
    experiment: str
    fixture_id: str
    passed: bool
    status: str
    reason: str
    observed: Dict[str, Any]
    gold: Dict[str, Any]
    case_type: str = ""
    adversarial: bool = False
    known_fail: bool = False
    not_applicable: bool = False
    sut: str = ""
    gold_source: str = "external_fixture_author"
    judge: str = DETERMINISTIC_JUDGE
    metrics: Dict[str, Any] = field(default_factory=dict)
    authorship: Dict[str, Any] = field(default_factory=dict)
    architecture_layer: str = ""
    run_kind: str = ""
    organ_verdicts: Dict[str, Any] = field(default_factory=dict)
    disagreement_class: str = ""
    artifact_hashes: Dict[str, str] = field(default_factory=dict)
    belief_store_snapshot: Dict[str, Any] = field(default_factory=dict)
    halt_reason: str = ""

    @classmethod
    def from_fixture(
        cls,
        fixture: ExperimentFixture,
        *,
        passed: bool,
        status: str,
        reason: str,
        observed: Mapping[str, Any] | None = None,
        metrics: Mapping[str, Any] | None = None,
        architecture_layer: str = "",
        run_kind: str = "",
        organ_verdicts: Mapping[str, Any] | None = None,
        disagreement_class: str = "",
        artifact_hashes: Mapping[str, str] | None = None,
        belief_store_snapshot: Mapping[str, Any] | None = None,
        halt_reason: str = "",
    ) -> "ExperimentCaseResult":
        if fixture.known_fail and not passed and status == "fail":
            status = "known_fail"
        if fixture.not_applicable:
            passed = True
            status = "not_applicable"
        return cls(
            experiment=fixture.experiment,
            fixture_id=fixture.fixture_id,
            passed=bool(passed),
            status=str(status or ("pass" if passed else "fail")),
            reason=str(reason or ""),
            observed=dict(observed or {}),
            gold=dict(fixture.gold),
            case_type=fixture.case_type,
            adversarial=fixture.adversarial,
            known_fail=fixture.known_fail,
            not_applicable=fixture.not_applicable,
            sut=fixture.sut,
            gold_source=fixture.gold_source,
            judge=fixture.judge,
            metrics=dict(metrics or {}),
            authorship=dict(fixture.authorship),
            architecture_layer=_string_or_default(architecture_layer),
            run_kind=_string_or_default(run_kind),
            organ_verdicts=dict(organ_verdicts or {}),
            disagreement_class=_string_or_default(disagreement_class),
            artifact_hashes={str(key): str(value) for key, value in dict(artifact_hashes or {}).items()},
            belief_store_snapshot=dict(belief_store_snapshot or {}),
            halt_reason=_string_or_default(halt_reason),
        )

    def as_dict(self) -> Dict[str, Any]:
        return {
            "experiment": self.experiment,
            "fixture_id": self.fixture_id,
            "passed": self.passed,
            "status": self.status,
            "reason": self.reason,
            "observed": dict(self.observed),
            "gold": dict(self.gold),
            "case_type": self.case_type,
            "adversarial": self.adversarial,
            "known_fail": self.known_fail,
            "not_applicable": self.not_applicable,
            "sut": self.sut,
            "gold_source": self.gold_source,
            "judge": self.judge,
            "metrics": dict(self.metrics),
            "authorship": dict(self.authorship),
            "architecture_layer": self.architecture_layer,
            "run_kind": self.run_kind,
            "organ_verdicts": dict(self.organ_verdicts),
            "disagreement_class": self.disagreement_class,
            "artifact_hashes": dict(self.artifact_hashes),
            "belief_store_snapshot": dict(self.belief_store_snapshot),
            "halt_reason": self.halt_reason,
        }


def validate_fixture_authorship(
    fixture: ExperimentFixture,
    *,
    strict_held_out: bool = False,
) -> List[str]:
    """Validate fixture authorship metadata.

    Dev rows can be lightweight. Held-out rows must include explicit independent
    authorship metadata, because otherwise "held-out" is just a label.
    """

    violations: List[str] = []
    if fixture.sut and fixture.gold_source and fixture.sut == fixture.gold_source:
        violations.append("gold_source_matches_sut")
    if fixture.sut and fixture.judge and fixture.sut == fixture.judge:
        violations.append("judge_matches_sut")
    if not strict_held_out:
        return violations

    authorship = dict(fixture.authorship or {})
    required_strings = ("author", "author_role", "signed_off_by", "signed_off_at_utc")
    for key in required_strings:
        if not str(authorship.get(key, "") or "").strip():
            violations.append(f"held_out_missing_{key}")
    required_true = (
        "independent_from_sut",
        "runner_frozen_before_authoring",
        "gold_not_authored_by_sut",
        "gold_not_judged_by_sut",
    )
    for key in required_true:
        if authorship.get(key) is not True:
            violations.append(f"held_out_requires_{key}")
    return violations


def load_jsonl_fixtures(
    path: str | Path,
    *,
    experiment: str,
    bucket: str,
) -> List[ExperimentFixture]:
    fixture_path = Path(path)
    fixtures: List[ExperimentFixture] = []
    seen: set[str] = set()
    for line_number, raw_line in enumerate(fixture_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{fixture_path}:{line_number}: invalid JSONL row: {exc}") from exc
        fixture = ExperimentFixture.from_dict(row, expected_experiment=experiment, expected_bucket=bucket)
        if fixture.fixture_id in seen:
            raise ValueError(f"duplicate fixture_id {fixture.fixture_id!r} in {fixture_path}")
        seen.add(fixture.fixture_id)
        fixtures.append(fixture)
    if not fixtures:
        raise ValueError(f"no fixtures loaded from {fixture_path}")
    return fixtures


def _failureish(result: Mapping[str, Any]) -> bool:
    if bool(result.get("not_applicable", False)):
        return False
    if str(result.get("status", "") or "") in {"fail", "known_fail", "unexpected_pass", "skipped"}:
        return True
    return not bool(result.get("passed", False))


def failure_first_results(results: Sequence[ExperimentCaseResult]) -> List[ExperimentCaseResult]:
    return sorted(
        list(results),
        key=lambda result: (
            0 if _failureish(result.as_dict()) else 1,
            result.experiment,
            result.fixture_id,
        ),
    )


@dataclass
class ExperimentSuiteResult:
    run_id: str
    experiment: str
    bucket: str
    baseline_id: str
    fixture_ids: List[str]
    fixture_file_sha256: str
    fixture_set_sha256: str
    results: List[ExperimentCaseResult]
    allow_live_llm: bool = False
    runner_version: str = RUNNER_VERSION
    commit_hash: str = "unknown"
    model_ids: Dict[str, str] = field(default_factory=dict)
    prompt_config_hashes: Dict[str, str] = field(default_factory=dict)
    baseline_comparison: Dict[str, Any] = field(default_factory=dict)
    report_policy: str = REPORT_POLICY_ALL_ROWS
    run_kind: str = "deterministic_boundary"
    generated_at_utc: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def counts(self) -> Dict[str, Any]:
        total = len(self.results)
        passed = sum(1 for result in self.results if result.passed and not result.not_applicable)
        known_fail = sum(1 for result in self.results if result.known_fail)
        not_applicable = sum(1 for result in self.results if result.not_applicable)
        failed = sum(
            1
            for result in self.results
            if not result.passed and not result.known_fail and not result.not_applicable
        )
        return {
            "total_rows": total,
            "passed_count": passed,
            "failed_count": failed,
            "known_fail_count": known_fail,
            "not_applicable_count": not_applicable,
            "pass_rate": (passed / total) if total else 0.0,
            "fail_rate": (failed / total) if total else 0.0,
        }

    def layer_sections(self) -> Dict[str, Any]:
        sections: Dict[str, Dict[str, Any]] = {}
        for result in failure_first_results(self.results):
            layer = _string_or_default(result.architecture_layer, "unspecified")
            section = sections.setdefault(
                layer,
                {
                    "layer": layer,
                    "row_count": 0,
                    "passed_count": 0,
                    "failed_count": 0,
                    "fixture_ids": [],
                },
            )
            section["row_count"] += 1
            section["fixture_ids"].append(result.fixture_id)
            if result.passed or result.not_applicable:
                section["passed_count"] += 1
            else:
                section["failed_count"] += 1
        return sections

    def as_dict(self, *, include_audit: bool = True) -> Dict[str, Any]:
        ordered_results = [result.as_dict() for result in failure_first_results(self.results)]
        payload: Dict[str, Any] = {
            "run_id": self.run_id,
            "experiment": self.experiment,
            "bucket": self.bucket,
            "baseline_id": self.baseline_id,
            "run_kind": self.run_kind,
            "fixture_ids": list(self.fixture_ids),
            "fixture_file_sha256": self.fixture_file_sha256,
            "fixture_set_sha256": self.fixture_set_sha256,
            "runner_version": self.runner_version,
            "commit_hash": self.commit_hash,
            "allow_live_llm": self.allow_live_llm,
            "model_ids": dict(self.model_ids),
            "prompt_config_hashes": dict(self.prompt_config_hashes),
            "baseline_comparison": dict(self.baseline_comparison),
            "report_policy": self.report_policy,
            "generated_at_utc": self.generated_at_utc,
            "row_count": len(ordered_results),
            "counts": self.counts(),
            "layer_sections": self.layer_sections(),
            "results": ordered_results,
        }
        if include_audit:
            payload["audit"] = validate_experiment_report(payload)
        return payload


def build_suite_result(
    *,
    experiment: str,
    bucket: str,
    fixtures: Sequence[ExperimentFixture],
    results: Sequence[ExperimentCaseResult],
    fixture_file_sha256: str,
    baseline_id: str,
    allow_live_llm: bool = False,
    commit_hash: str | None = None,
    model_ids: Mapping[str, str] | None = None,
    prompt_config_hashes: Mapping[str, str] | None = None,
    baseline_comparison: Mapping[str, Any] | None = None,
    run_id: str | None = None,
    run_kind: str = "deterministic_boundary",
) -> ExperimentSuiteResult:
    fixture_ids = [fixture.fixture_id for fixture in fixtures]
    config_hash = sha256_text(
        _canonical_json(
            {
                "experiment": experiment,
                "bucket": bucket,
                "runner_version": RUNNER_VERSION,
                "allow_live_llm": allow_live_llm,
            }
        )
    )
    prompt_hashes = dict(prompt_config_hashes or {})
    prompt_hashes.setdefault("runner_config", config_hash)
    comparison = dict(baseline_comparison or {})
    comparison.setdefault("baseline_id", baseline_id)
    comparison.setdefault("comparison_type", "dev_fixture_current_run")
    return ExperimentSuiteResult(
        run_id=run_id or f"boundary_integrity_{_utc_timestamp()}",
        experiment=experiment,
        bucket=bucket,
        baseline_id=baseline_id,
        fixture_ids=fixture_ids,
        fixture_file_sha256=fixture_file_sha256,
        fixture_set_sha256=stable_fixture_hash(fixtures),
        results=list(results),
        allow_live_llm=allow_live_llm,
        commit_hash=commit_hash or current_commit_hash(),
        model_ids=dict(model_ids or {"deterministic": "none"}),
        prompt_config_hashes=prompt_hashes,
        baseline_comparison=comparison,
        run_kind=_string_or_default(run_kind, "deterministic_boundary"),
    )


def _hex64(value: Any) -> bool:
    text = str(value or "")
    if len(text) != 64:
        return False
    return all(ch in "0123456789abcdef" for ch in text.lower())


def validate_experiment_report(report: Mapping[str, Any]) -> Dict[str, Any]:
    """Deterministic audit validator for anti-inflation controls."""

    violations: List[Dict[str, str]] = []

    def add(check: str, message: str) -> None:
        violations.append({"check": check, "message": message})

    required = (
        "run_id",
        "experiment",
        "bucket",
        "baseline_id",
        "run_kind",
        "fixture_ids",
        "fixture_file_sha256",
        "fixture_set_sha256",
        "runner_version",
        "commit_hash",
        "allow_live_llm",
        "model_ids",
        "prompt_config_hashes",
        "baseline_comparison",
        "report_policy",
        "row_count",
        "counts",
        "layer_sections",
        "results",
    )
    for key in required:
        if key not in report:
            add("completeness", f"report missing {key}")

    results = list(report.get("results") or []) if isinstance(report.get("results"), list) else []
    fixture_ids = _string_list(report.get("fixture_ids"))
    result_ids = [str(result.get("fixture_id", "") or "") for result in results if isinstance(result, Mapping)]

    if report.get("report_policy") != REPORT_POLICY_ALL_ROWS:
        add("no_cherry_picking", "report_policy must be all_rows")
    if int(report.get("row_count", -1) or -1) != len(results):
        add("no_cherry_picking", "row_count does not match result count")
    if fixture_ids:
        if sorted(fixture_ids) != sorted(result_ids):
            add("no_cherry_picking", "results do not cover exactly the preregistered fixture_ids")
    if len(result_ids) != len(set(result_ids)):
        add("no_cherry_picking", "duplicate fixture result ids")

    if not str(report.get("baseline_id", "") or "").strip():
        add("no_hidden_fine_tuning", "baseline_id is empty")
    if not _hex64(report.get("fixture_file_sha256")):
        add("no_hidden_fine_tuning", "fixture_file_sha256 missing or malformed")
    if not _hex64(report.get("fixture_set_sha256")):
        add("no_hidden_fine_tuning", "fixture_set_sha256 missing or malformed")
    if not isinstance(report.get("model_ids"), Mapping):
        add("no_hidden_fine_tuning", "model_ids must be recorded as an object")
    if not isinstance(report.get("prompt_config_hashes"), Mapping) or not report.get("prompt_config_hashes"):
        add("no_hidden_fine_tuning", "prompt_config_hashes must be recorded")
    baseline_comparison = report.get("baseline_comparison")
    if not isinstance(baseline_comparison, Mapping) or not baseline_comparison.get("baseline_id"):
        add("baseline_discipline", "baseline_comparison must record baseline_id")

    saw_adversarial = False
    saw_non_failure = False
    for idx, result in enumerate(results):
        if not isinstance(result, Mapping):
            add("completeness", f"result {idx} is not an object")
            continue
        if bool(result.get("adversarial", False)):
            saw_adversarial = True
        sut = str(result.get("sut", "") or "").strip()
        gold_source = str(result.get("gold_source", "") or "").strip()
        judge = str(result.get("judge", "") or "").strip()
        architecture_layer = str(result.get("architecture_layer", "") or "").strip()
        run_kind = str(result.get("run_kind", "") or "").strip()
        organ_verdicts = result.get("organ_verdicts")
        disagreement_class = str(result.get("disagreement_class", "") or "").strip()
        artifact_hashes = result.get("artifact_hashes")
        belief_store_snapshot = result.get("belief_store_snapshot")
        if sut and gold_source and sut == gold_source:
            add("no_circular_logic", f"fixture {result.get('fixture_id')}: sut authored its own gold")
        if sut and judge and sut == judge:
            add("no_circular_logic", f"fixture {result.get('fixture_id')}: sut judged itself")
        if not architecture_layer:
            add("schema_extension", f"fixture {result.get('fixture_id')}: architecture_layer missing")
        if not run_kind:
            add("schema_extension", f"fixture {result.get('fixture_id')}: run_kind missing")
        if not isinstance(organ_verdicts, Mapping):
            add("schema_extension", f"fixture {result.get('fixture_id')}: organ_verdicts must be an object")
        elif not str(organ_verdicts.get("final_status", "") or "").strip():
            add("schema_extension", f"fixture {result.get('fixture_id')}: organ_verdicts.final_status missing")
        if not isinstance(artifact_hashes, Mapping):
            add("schema_extension", f"fixture {result.get('fixture_id')}: artifact_hashes must be an object")
        if not isinstance(belief_store_snapshot, Mapping):
            add("schema_extension", f"fixture {result.get('fixture_id')}: belief_store_snapshot must be an object")
        if str(report.get("bucket", "") or "") == "held_out":
            authorship = _dict(result.get("authorship") or {})
            for key in ("author", "author_role", "signed_off_by", "signed_off_at_utc"):
                if not str(authorship.get(key, "") or "").strip():
                    add("held_out_discipline", f"fixture {result.get('fixture_id')}: missing authorship.{key}")
            for key in (
                "independent_from_sut",
                "runner_frozen_before_authoring",
                "gold_not_authored_by_sut",
                "gold_not_judged_by_sut",
            ):
                if authorship.get(key) is not True:
                    add("held_out_discipline", f"fixture {result.get('fixture_id')}: authorship.{key} must be true")
        if str(result.get("status", "") or "") == "skipped" and not bool(result.get("not_applicable", False)):
            add("no_cherry_picking", f"fixture {result.get('fixture_id')}: unlicensed skipped row")
        is_failure = _failureish(result)
        if is_failure and not disagreement_class:
            add("failure_labeling", f"fixture {result.get('fixture_id')}: failed row missing disagreement_class")
        if is_failure and saw_non_failure:
            add("no_inflated_results", "failure-first ordering violated")
            break
        if not is_failure:
            saw_non_failure = True

    if results and not saw_adversarial:
        add("adversarial_coverage", "report has no adversarial row")

    counts = _dict(report.get("counts"))
    for key in ("passed_count", "failed_count", "known_fail_count", "pass_rate", "fail_rate"):
        if key not in counts:
            add("no_inflated_results", f"counts missing {key}")
    if not isinstance(report.get("layer_sections"), Mapping):
        add("schema_extension", "layer_sections must be recorded as an object")

    return {"passed": not violations, "violations": violations}


def markdown_report(report: Mapping[str, Any]) -> str:
    counts = _dict(report.get("counts"))
    audit = _dict(report.get("audit"))
    layer_sections = _dict(report.get("layer_sections"))
    lines = [
        f"# Mercy v2 Boundary Integrity Report - {report.get('run_id', '')}",
        "",
        f"- experiment: {report.get('experiment', '')}",
        f"- bucket: {report.get('bucket', '')}",
        f"- baseline_id: {report.get('baseline_id', '')}",
        f"- run_kind: {report.get('run_kind', '')}",
        f"- runner_version: {report.get('runner_version', '')}",
        f"- commit_hash: {report.get('commit_hash', '')}",
        f"- fixture_file_sha256: {report.get('fixture_file_sha256', '')}",
        f"- fixture_set_sha256: {report.get('fixture_set_sha256', '')}",
        f"- allow_live_llm: {report.get('allow_live_llm', False)}",
        f"- total_rows: {counts.get('total_rows', 0)}",
        f"- passed_count: {counts.get('passed_count', 0)}",
        f"- failed_count: {counts.get('failed_count', 0)}",
        f"- known_fail_count: {counts.get('known_fail_count', 0)}",
        f"- pass_rate: {counts.get('pass_rate', 0.0):.3f}",
        f"- fail_rate: {counts.get('fail_rate', 0.0):.3f}",
        f"- audit_passed: {audit.get('passed', False)}",
        "",
        "## Layer Sections",
        "",
    ]
    for layer_name in sorted(layer_sections):
        section = _dict(layer_sections.get(layer_name))
        lines.append(
            f"- {layer_name}: {section.get('row_count', 0)} rows, "
            f"{section.get('passed_count', 0)} passed, {section.get('failed_count', 0)} failed"
        )
    lines.extend(["", "## Failure-First Rows", ""])
    grouped: Dict[str, List[Mapping[str, Any]]] = {}
    for result in list(report.get("results") or []):
        if not isinstance(result, Mapping):
            continue
        layer_name = str(result.get("architecture_layer", "") or "unspecified")
        grouped.setdefault(layer_name, []).append(result)
    for layer_name in sorted(grouped):
        lines.extend([f"### {layer_name}", ""])
        for result in grouped[layer_name]:
            marker = "PASS" if result.get("passed") else "FAIL"
            if result.get("known_fail"):
                marker = "KNOWN_FAIL"
            if result.get("not_applicable"):
                marker = "NOT_APPLICABLE"
            disagreement = str(result.get("disagreement_class", "") or "none")
            lines.append(
                f"- [{marker}] {result.get('experiment', '')}/{result.get('fixture_id', '')}: "
                f"{result.get('reason', '')} (disagreement={disagreement})"
            )
        lines.append("")
    if audit.get("violations"):
        lines.extend(["", "## Audit Violations", ""])
        for violation in list(audit.get("violations") or []):
            lines.append(f"- {violation.get('check', '')}: {violation.get('message', '')}")
    return "\n".join(lines).rstrip() + "\n"


def write_suite_report(suite: ExperimentSuiteResult, out_dir: str | Path) -> Dict[str, str]:
    output_dir = Path(out_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    report = suite.as_dict(include_audit=True)
    json_path = output_dir / "summary.json"
    markdown_path = output_dir / "summary.md"
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    markdown_path.write_text(markdown_report(report), encoding="utf-8")
    return {"json": str(json_path), "markdown": str(markdown_path)}
