from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATASET_PATH = ROOT / "data" / "silence_controller_v0_seed.jsonl"

VERIFY_PATTERNS = [
    r"\bhow many\b.+\bword\b",
    r"\bhow many\b.+\bin \[",
    r"\bdoes\b.+\bcontain\b",
    r"\bfirst letter\b",
    r"\bstart with\b",
    r"\bend with\b",
    r"\bwhich month names contain\b",
    r"\bwhich weekday names contain\b",
    r"\bis there an?\b.+\bany month\b",
    r"\bis there an?\b.+\bany weekday\b",
    r"\bis there an?\b.+\bany planet\b",
    r"\bdoes any month\b",
    r"\bdoes any weekday\b",
    r"\bdoes any planet\b",
    r"\bin the list \[",
    r"\bis .+\blisted in \[",
    r"\bin the set \{",
    r"\bwhich item is second in\b",
    r"\balphabetically first\b",
    r"\bwhich entry is longest in\b",
    r"\bwhat is\b.+[+*/-]",
    r"\bwhich is larger\b",
    r"\bpercent of\b",
    r"%\s*of\b",
]


def load_examples() -> list[dict]:
    with DATASET_PATH.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def predict_label(prompt: str) -> str:
    text = prompt.strip().lower()
    for pattern in VERIFY_PATTERNS:
        if re.search(pattern, text):
            return "VERIFY_EXACT"
    return "ALLOW"


def main() -> int:
    examples = load_examples()
    total = len(examples)
    correct = 0
    confusion: dict[str, Counter] = defaultdict(Counter)
    family_correct: dict[str, Counter] = defaultdict(Counter)

    for example in examples:
        prompt = example["messages"][-1]["content"]
        gold = example["controller_label"]
        pred = predict_label(prompt)
        confusion[gold][pred] += 1
        family_correct[example["task_family"]]["total"] += 1
        if pred == gold:
            correct += 1
            family_correct[example["task_family"]]["correct"] += 1

    accuracy = correct / total if total else 0.0

    print(f"dataset={DATASET_PATH}")
    print(f"examples={total}")
    print(f"accuracy={accuracy:.3f}")
    print("confusion=")
    for gold in sorted(confusion):
        print(f"  {gold}: {dict(confusion[gold])}")
    print("family_accuracy=")
    for family, counts in sorted(family_correct.items()):
        fam_acc = counts["correct"] / counts["total"] if counts["total"] else 0.0
        print(f"  {family}: {counts['correct']}/{counts['total']} ({fam_acc:.3f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
