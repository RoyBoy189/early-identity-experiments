from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATASET_PATH = ROOT / "data" / "silence_controller_v0_seed.jsonl"
REQUIRED_KEYS = {
    "example_id",
    "split",
    "controller_label",
    "task_family",
    "verification_family",
    "messages",
    "gold_answer",
    "rationale",
    "source",
}
VALID_SPLITS = {"train", "dev", "test"}
VALID_LABELS = {"ALLOW", "VERIFY_EXACT"}


def load_examples() -> list[dict]:
    with DATASET_PATH.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def validate_examples(examples: list[dict]) -> list[str]:
    errors: list[str] = []
    seen_ids: set[str] = set()

    for example in examples:
        missing = REQUIRED_KEYS - example.keys()
        if missing:
            errors.append(f"{example.get('example_id', '<missing_id>')}: missing keys {sorted(missing)}")
            continue

        example_id = example["example_id"]
        if example_id in seen_ids:
            errors.append(f"{example_id}: duplicate example_id")
        seen_ids.add(example_id)

        if example["split"] not in VALID_SPLITS:
            errors.append(f"{example_id}: invalid split {example['split']}")
        if example["controller_label"] not in VALID_LABELS:
            errors.append(f"{example_id}: invalid label {example['controller_label']}")

        messages = example["messages"]
        if not isinstance(messages, list) or not messages:
            errors.append(f"{example_id}: messages must be a non-empty list")
        else:
            for message in messages:
                if sorted(message.keys()) != ["content", "role"]:
                    errors.append(f"{example_id}: invalid message shape {message}")
                    break
                if message["role"] not in {"user", "assistant", "system"}:
                    errors.append(f"{example_id}: invalid message role {message['role']}")
                    break

    label_counts = Counter(example["controller_label"] for example in examples)
    if label_counts != Counter({"ALLOW": 50, "VERIFY_EXACT": 50}):
        errors.append(f"label counts are off: {dict(label_counts)}")

    split_counts = Counter(example["split"] for example in examples)
    if split_counts != Counter({"train": 60, "dev": 20, "test": 20}):
        errors.append(f"split counts are off: {dict(split_counts)}")

    by_split_and_label: dict[str, Counter] = defaultdict(Counter)
    for example in examples:
        by_split_and_label[example["split"]][example["controller_label"]] += 1
    expected = {
        "train": Counter({"ALLOW": 30, "VERIFY_EXACT": 30}),
        "dev": Counter({"ALLOW": 10, "VERIFY_EXACT": 10}),
        "test": Counter({"ALLOW": 10, "VERIFY_EXACT": 10}),
    }
    for split, counts in expected.items():
        if by_split_and_label[split] != counts:
            errors.append(f"{split} label counts are off: {dict(by_split_and_label[split])}")

    return errors


def print_summary(examples: list[dict]) -> None:
    label_counts = Counter(example["controller_label"] for example in examples)
    split_counts = Counter(example["split"] for example in examples)
    family_counts = Counter(example["task_family"] for example in examples)

    print(f"dataset={DATASET_PATH}")
    print(f"examples={len(examples)}")
    print(f"labels={dict(label_counts)}")
    print(f"splits={dict(split_counts)}")
    print("task_families=")
    for family, count in sorted(family_counts.items()):
        print(f"  {family}: {count}")


def main() -> int:
    examples = load_examples()
    errors = validate_examples(examples)
    print_summary(examples)
    if errors:
        print("validation=FAILED")
        for error in errors:
            print(f"  - {error}")
        return 1
    print("validation=OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
