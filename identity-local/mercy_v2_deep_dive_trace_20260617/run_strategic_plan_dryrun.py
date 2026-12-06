"""DRY RUN of strategic planning — design a plan and self-audit it. NOTHING is executed.

Flow: goal -> live planner emits a StrategicPlan -> deterministic validator audits it
-> print the plan + the audit verdict. No child is spawned, no file is written, no spine
is touched. This is the inspection surface that earns your sign-off BEFORE any child runs.

Usage:
  python mercy_v2/run_strategic_plan_dryrun.py "your goal here"
  python mercy_v2/run_strategic_plan_dryrun.py            # uses a default sample goal
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from mercy_strategic_plan import plan_with_research, plan_from_dict  # noqa: E402

DEFAULT_GOAL = "Build a small CLI todo app with add/list/done commands, persisted to JSON, with tests."


def _print_plan(plan) -> None:
    print(f"\nGOAL: {plan.goal}")
    print(f"RATIONALE: {plan.rationale}")
    print(f"n_children: {plan.n_children}")
    print(f"systems_required (aggregate): {plan.systems_required}")
    print("\nCHILDREN:")
    for c in plan.children:
        print(f"  [{c.id}] {c.role}")
        print(f"      task: {c.task}")
        print(f"      inputs: {c.inputs}")
        print(f"      expected_output: {c.expected_output}")
        print(f"      systems_required: {c.systems_required}")
    print(f"\nAUDIT PLAN (baseline_ref={plan.audit_plan.baseline_ref!r}):")
    for g in plan.audit_plan.gates:
        print(f"  - {g.name} [{g.kind}]  sut={g.sut!r} gold={g.gold_source!r} "
              f"judge={g.judge!r} runs={g.runs_preregistered} report={g.report_policy!r}"
              + (f" model_pinned={g.model_pinned!r}" if g.model_pinned else ""))


def main() -> int:
    goal = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_GOAL
    print("=" * 74)
    print("STRATEGIC PLAN — DRY RUN (design + self-audit only; nothing executed)")
    print("=" * 74)
    print(f"\nresearch phase (live web) + planner ({os.environ.get('MERCY_V2_PLANNER_MODEL', 'gemma4:31b-cloud')}) ...")

    r = plan_with_research(goal)
    research = r.get("research", [])
    if research:
        print("\nRESEARCH PHASE (children studied current practice via live web):")
        for rc in research:
            print(f"  • {rc['question']}  [{rc['result_count']} source(s)]")
            print(f"      {rc['brief'][:300]}")
    if "_error" in r:
        print(f"\n[planner error] {r['_error']}")
        return 1

    plan = plan_from_dict(r["plan"])
    print()
    _print_plan(plan)

    lim = r.get("limits", {})
    gaps, oqs = lim.get("grounded_gaps", []), lim.get("open_questions", [])
    if gaps or oqs:
        print("\nLIMITS & OPEN QUESTIONS:")
        for g in gaps:
            print(f"  [grounded:{g['kind']}] {g['detail']}")
        for q in oqs:
            print(f"  [self-report:{q.get('want')}] {q.get('topic')} — {q.get('why')}")

    result = r["audit"]
    print("\n" + "-" * 74)
    print("DETERMINISTIC ANTI-INFLATION AUDIT")
    if result["passed"]:
        print("  PASSED — plan structurally refuses cherry-picking / circular / fine-tune / weak-audit.")
        print("  (Still requires your external sign-off before any child is spawned.)")
    else:
        print(f"  REJECTED — {len(result['violations'])} violation(s):")
        for x in result["violations"]:
            print(f"    [{x['check']}] {x['detail']}")
        print("  The planner must revise the plan until the audit passes. NOTHING was executed.")
    print("-" * 74)
    return 0 if result["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
