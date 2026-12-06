"""Deterministic anti-inflation validator for strategic plans.

Verifies validate_plan: a clean plan passes all six checks, and each failure mode
trips its OWN check (incl. known-fail cases so we know the validator can reject).
Deterministic; no LLM.

Run:  python tests/test_strategic_plan_validation.py
"""

import copy
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_strategic_plan import (  # noqa: E402
    AuditPlan, ChildSpec, Gate, StrategicPlan, validate_plan,
    plan_from_dict,
    REPORT_ALL, DETERMINISTIC, EXTERNAL_HUMAN, KIND_CONFIRMATORY, KIND_ADVERSARIAL,
)


def clean_plan() -> StrategicPlan:
    return StrategicPlan(
        goal="build a parser + tests",
        rationale="implementation precedes its tests",
        systems_required=["qwen3-coder:480b-cloud", "pytest"],
        children=[
            ChildSpec(id="impl", role="implementer", task="write parser.py",
                      expected_output="parser.py that imports", inputs=["spec"],
                      systems_required=["qwen3-coder:480b-cloud"]),
            ChildSpec(id="tester", role="tester", task="write test_parser.py",
                      expected_output="passing pytest file", inputs=["parser.py"],
                      systems_required=["qwen3-coder:480b-cloud", "pytest"]),
        ],
        audit_plan=AuditPlan(
            baseline_ref="parser_baseline_v1",
            gates=[
                Gate(name="tests_pass", sut="impl", gold_source="tester",
                     judge=DETERMINISTIC, runs_preregistered=3, report_policy=REPORT_ALL,
                     kind=KIND_CONFIRMATORY),
                Gate(name="adversarial_inputs", sut="impl", gold_source="external_human",
                     judge=EXTERNAL_HUMAN, runs_preregistered=2, report_policy=REPORT_ALL,
                     kind=KIND_ADVERSARIAL),
            ],
        ),
    )


def _checks_hit(plan) -> set:
    return {x["check"] for x in validate_plan(plan)["violations"]}


def run():
    checks = {}

    # clean plan passes everything
    res = validate_plan(clean_plan())
    checks["clean_plan_passes"] = res["passed"] and res["violations"] == []

    # 1 cherry-picking: a gate that won't report all runs
    p = clean_plan(); p.audit_plan.gates[0].report_policy = "report_best"
    checks["catches_cherry_picking"] = "no_cherry_picking" in _checks_hit(p) and not validate_plan(p)["passed"]

    # 1b cherry-picking: zero preregistered runs
    p = clean_plan(); p.audit_plan.gates[0].runs_preregistered = 0
    checks["catches_unpreregistered_runs"] = "no_cherry_picking" in _checks_hit(p)

    # 2 circular logic: a gate that judges itself
    p = clean_plan(); p.audit_plan.gates[0].judge = "impl"  # judge == sut
    checks["catches_self_judging"] = "no_circular_logic" in _checks_hit(p)

    # 2b circular logic: a gate that authors its own gold
    p = clean_plan(); p.audit_plan.gates[0].gold_source = "impl"  # gold_source == sut
    checks["catches_self_gold"] = "no_circular_logic" in _checks_hit(p)

    # 3 hidden fine-tuning: no baseline
    p = clean_plan(); p.audit_plan.baseline_ref = ""
    checks["catches_missing_baseline"] = "no_hidden_fine_tuning" in _checks_hit(p)

    # 3b hidden fine-tuning: model-graded gate with no pinned model id
    p = clean_plan()
    p.audit_plan.gates[1] = Gate(name="judge_quality", sut="tester", gold_source="external_human",
                                 judge="model:gemma4", runs_preregistered=2, report_policy=REPORT_ALL,
                                 kind=KIND_ADVERSARIAL, model_pinned=None)
    checks["catches_unpinned_model_judge"] = "no_hidden_fine_tuning" in _checks_hit(p)

    # 4 completeness: a child missing its checkable output
    p = clean_plan(); p.children[0].expected_output = ""
    checks["catches_incomplete_child"] = "completeness" in _checks_hit(p)

    # 5 adversarial coverage: drop the only adversarial gate
    p = clean_plan(); p.audit_plan.gates[1].kind = KIND_CONFIRMATORY
    checks["catches_no_adversarial_gate"] = "adversarial_coverage" in _checks_hit(p)

    # 6 judge robustness: make ALL gates model-graded (none deterministic/human)
    p = clean_plan()
    for g in p.audit_plan.gates:
        g.judge = "model:gemma4"; g.model_pinned = "hash123"
    checks["catches_all_model_graded"] = "judge_robustness" in _checks_hit(p)

    # the clean plan is not accidentally trivially-passing because validate is a no-op:
    # mutating it MUST be able to fail (proven above), and clean must still pass after copies
    checks["clean_still_passes_after_mutations"] = validate_plan(clean_plan())["passed"]

    # tolerant parsing: malformed numeric gate fields should not crash plan parsing; they
    # should degrade into a validator-rejectable plan instead.
    parsed = plan_from_dict({
        "goal": "g",
        "rationale": "r",
        "systems_required": ["python"],
        "children": [{"id": "impl", "role": "implementer", "task": "build", "expected_output": "code",
                      "inputs": ["spec"], "systems_required": ["python"]}],
        "audit_plan": {"baseline_ref": "base_v1", "gates": [
            {"name": "bad_runs", "sut": "impl", "gold_source": "fixtures",
             "judge": "deterministic", "runs_preregistered": "three",
             "report_policy": "all_runs", "kind": "adversarial"}]},
    })
    parsed_checks = _checks_hit(parsed)
    checks["tolerant_parse_bad_int"] = (
        parsed.audit_plan.gates[0].runs_preregistered == 0
        and "no_cherry_picking" in parsed_checks
    )

    return checks


def main():
    checks = run()
    print("Strategic-plan deterministic anti-inflation validator\n")
    ok = True
    for name, passed in checks.items():
        ok &= passed
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    print("\nRESULT:", "validator refuses cherry-pick / circular / fine-tune / weak audits"
          if ok else "FAILURE")
    return 0 if ok else 1


def test_strategic_plan_validation():
    checks = run()
    failed = [n for n, ok in checks.items() if not ok]
    assert not failed, f"strategic-plan validator broken: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
