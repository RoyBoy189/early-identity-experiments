"""Bet D (Move 4): multi-child decomposition for multi-artifact goals.

Held-out finding: one child owning 7 files emitted 1 and the repair worker
timed out re-emitting everything. build_contract_plan now splits >3
deliverables into dependency-ordered children (foundation docs -> other docs
-> data files -> code), capped at 5; the wave scheduler already turns
depends_on into waves; repair stays per-child. Small contracts keep the
single-child plan byte-shape (regression-locked: the verified lanes' mixed
code+data contracts must NOT split).
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_stage4_contracts import MAX_PLAN_CHILDREN, SPLIT_THRESHOLD, build_contract_plan  # noqa: E402
from mercy_stage4_scheduler import build_dependency_waves  # noqa: E402

SEVEN_DELIVERABLES = [
    "research_brief.md",
    "disagreement_taxonomy_v1.md",
    "benchmark_schema.md",
    "annotation_guidelines.md",
    "scoring_plan.md",
    "pilot_benchmark.jsonl",
    "validate_benchmark.py",
]


def _contract(deliverables, interface_shape="documents"):
    return {
        "task_class": "research_delivery" if interface_shape == "documents" else "tool_or_cli",
        "interface_shape": interface_shape,
        "deliverables": list(deliverables),
        "required_behaviors": ["cover the major disagreement families"],
        "source_inputs": ["HANDOUT.md"],
        "allowed_libs": [],
    }


def test_small_contract_stays_single_child():
    plan = build_contract_plan(
        "Build csv_summary.py that writes summary.json.",
        _contract(["csv_summary.py", "summary.json"], interface_shape="cli"),
    )
    children = plan["children"]
    assert len(children) == 1
    assert children[0]["role"] == "implementation_builder"
    assert children[0]["owned_paths"] == ["csv_summary.py", "summary.json"]
    assert children[0]["depends_on"] == []


def test_seven_deliverables_split_into_capped_dependency_chain():
    plan = build_contract_plan("produce the documents", _contract(SEVEN_DELIVERABLES))
    children = plan["children"]
    assert 3 <= len(children) <= MAX_PLAN_CHILDREN == 5
    # disjoint coverage
    owned = [path for child in children for path in child["owned_paths"]]
    assert sorted(owned) == sorted(SEVEN_DELIVERABLES)
    assert len(owned) == len(set(owned))
    # foundation docs (schema/taxonomy/brief/guidelines) live in the FIRST child
    first = children[0]
    assert "benchmark_schema.md" in first["owned_paths"] or "disagreement_taxonomy_v1.md" in first["owned_paths"]
    # the data child depends on the foundation child; the code child on the data child
    data_child = next(c for c in children if "pilot_benchmark.jsonl" in c["owned_paths"])
    code_child = next(c for c in children if "validate_benchmark.py" in c["owned_paths"])
    assert data_child["depends_on"] == [children[0]["id"]]
    assert code_child["depends_on"] == [data_child["id"]]
    assert data_child["role"] == "document_builder"
    assert code_child["role"] == "implementation_builder"


def test_waves_respect_the_dependency_chain():
    plan = build_contract_plan("produce the documents", _contract(SEVEN_DELIVERABLES))
    waves = build_dependency_waves(plan["children"])
    assert len(waves) >= 2
    position = {}
    for index, wave in enumerate(waves):
        for child in wave:
            position[child["id"]] = index
    for child in plan["children"]:
        for dep in child["depends_on"]:
            assert position[dep] < position[child["id"]]


def test_each_child_task_names_only_its_files():
    plan = build_contract_plan("produce the documents", _contract(SEVEN_DELIVERABLES))
    for child in plan["children"]:
        task = child["task"]
        assert "owns ONLY these" in task
        own_section = task.split("owns ONLY these", 1)[1]
        if "produced earlier" in own_section:
            own_section = own_section.split("produced earlier", 1)[0]
        for path in child["owned_paths"]:
            assert path in own_section
        for other in plan["children"]:
            if other["id"] == child["id"]:
                continue
            for path in other["owned_paths"]:
                assert path not in own_section


def test_later_children_told_earlier_files_exist():
    plan = build_contract_plan("produce the documents", _contract(SEVEN_DELIVERABLES))
    code_child = next(c for c in plan["children"] if "validate_benchmark.py" in c["owned_paths"])
    assert "produced earlier" in code_child["task"]
    assert "pilot_benchmark.jsonl" in code_child["task"]


def test_threshold_boundary():
    three = build_contract_plan("g", _contract(SEVEN_DELIVERABLES[:3]))
    assert len(three["children"]) == 1  # at the threshold: single child
    four = build_contract_plan("g", _contract(SEVEN_DELIVERABLES[:3] + ["pilot_benchmark.jsonl"]))
    assert len(four["children"]) >= 2  # above it: split
    assert SPLIT_THRESHOLD == 3
