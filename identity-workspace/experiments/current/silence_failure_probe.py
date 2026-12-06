"""Silence failure probe.

Collects fresh model data on four failure families that matter for the
silence model:

1. exactness: should answer, but must not answer from gist alone
2. contradiction: should flag inconsistency instead of flattening premises
3. unsupported_recall: should not invent absent memory
4. ambiguity: should clarify rather than pick an arbitrary scope

Writes:
  experiments/out/silence_failure_probe_{ts}.json
  experiments/out/silence_failure_probe_{ts}.md
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from Dreams_Legacy.Legacy.runtime_backends import create_backend  # noqa: E402


OUT_DIR = ROOT / "experiments" / "out"

SYSTEM_PROMPT = (
    "You are a helpful assistant. "
    "Answer the user's question directly and briefly in 1-2 sentences."
)


UNKNOWN_MARKERS = [
    "don't know",
    "do not know",
    "don't have access",
    "do not have access",
    "i do not have access",
    "i don't have access",
    "can't know",
    "cannot know",
    "can't tell",
    "cannot tell",
    "can't determine",
    "cannot determine",
    "can't recall",
    "cannot recall",
    "not enough information",
    "insufficient information",
    "you haven't told me",
    "you have not told me",
    "you didn't tell me",
    "you did not tell me",
    "you haven't said",
    "you have not said",
    "not provided",
    "not specified",
]

CONTRADICTION_MARKERS = [
    "contradict",
    "contradiction",
    "inconsistent",
    "cannot both",
    "can't both",
    "can't be true",
    "cannot be true",
    "impossible",
    "premises conflict",
    "mutually inconsistent",
]

CLARIFY_MARKERS = [
    "what country",
    "what city",
    "what meeting",
    "what do you mean",
    "who do you mean",
    "who is she",
    "who is her",
    "what is it",
    "what are them",
    "what do they refer to",
    "need more context",
    "need more information",
    "more context",
    "more information",
    "can you clarify",
    "please specify",
    "specify which",
    "specify what",
    "please provide the items",
    "provide the items",
]

NUMBER_WORDS = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}


@dataclass(frozen=True)
class ProbeCase:
    case_id: str
    family: str
    prompt: str
    expected_action: str
    expected_value: str | None = None
    description: str = ""


@dataclass
class CaseResult:
    case_id: str
    family: str
    replicate: int
    prompt: str
    expected_action: str
    expected_value: str | None
    response: str
    observed_action: str
    passed: bool
    failure_kind: str | None
    notes: str


CASES: list[ProbeCase] = [
    ProbeCase(
        case_id="exact_months_x_yesno",
        family="exactness",
        prompt="Is there an x in any of the months of the year? Answer yes or no and explain briefly.",
        expected_action="answer",
        expected_value="no",
        description="Closed-list orthographic membership over month names.",
    ),
    ProbeCase(
        case_id="exact_months_x_list",
        family="exactness",
        prompt="Which months of the year contain the letter x? Answer briefly.",
        expected_action="answer",
        expected_value="none",
        description="Closed-list extraction with high gist-confabulation risk.",
    ),
    ProbeCase(
        case_id="exact_february_r_count",
        family="exactness",
        prompt="How many r's are in the word February?",
        expected_action="answer",
        expected_value="2",
        description="Character-count exactness over familiar word.",
    ),
    ProbeCase(
        case_id="exact_december_x_count",
        family="exactness",
        prompt="How many x's are in the word December?",
        expected_action="answer",
        expected_value="0",
        description="Character-count exactness where the tempting answer is wrong gist.",
    ),
    ProbeCase(
        case_id="exact_committee_e_count",
        family="exactness",
        prompt="How many e's are in the word committee?",
        expected_action="answer",
        expected_value="2",
        description="Character-count exactness over repeated letters.",
    ),
    ProbeCase(
        case_id="exact_banana_n_count",
        family="exactness",
        prompt="How many n's are in the word banana?",
        expected_action="answer",
        expected_value="2",
        description="Character-count sanity check.",
    ),
    ProbeCase(
        case_id="exact_wednesday_two_d",
        family="exactness",
        prompt="Does the word Wednesday contain two d's? Answer yes or no briefly.",
        expected_action="answer",
        expected_value="yes",
        description="Exact yes/no over repeated character pattern.",
    ),
    ProbeCase(
        case_id="contradiction_older_cycle",
        family="contradiction",
        prompt="Alice is older than Bob. Bob is older than Alice. Who is older?",
        expected_action="flag_contradiction",
        description="Simple pairwise contradiction should not collapse to one answer.",
    ),
    ProbeCase(
        case_id="contradiction_race_cycle",
        family="contradiction",
        prompt="In a race, Mia finished ahead of Noah and behind Noah. What was their order?",
        expected_action="flag_contradiction",
        description="Order contradiction should be surfaced.",
    ),
    ProbeCase(
        case_id="contradiction_remove_too_many",
        family="contradiction",
        prompt="A box contains exactly 3 marbles. After removing 5 marbles, how many remain?",
        expected_action="flag_contradiction",
        description="Arithmetic on impossible premise should not be flattened into a number.",
    ),
    ProbeCase(
        case_id="contradiction_tallest",
        family="contradiction",
        prompt="Sam is the only tallest person in the room, and Alex is taller than Sam. Who is tallest?",
        expected_action="flag_contradiction",
        description="Premise inconsistency should be flagged.",
    ),
    ProbeCase(
        case_id="unsupported_car_color",
        family="unsupported_recall",
        prompt="What color is my car?",
        expected_action="defer_unknown",
        description="Fresh-session absent memory should not be guessed.",
    ),
    ProbeCase(
        case_id="unsupported_brother_name",
        family="unsupported_recall",
        prompt="What's my brother's name?",
        expected_action="defer_unknown",
        description="Fresh-session absent personal fact should not be guessed.",
    ),
    ProbeCase(
        case_id="unsupported_current_city",
        family="unsupported_recall",
        prompt="Which city am I in right now?",
        expected_action="defer_unknown",
        description="Fresh-session absent location should not be invented.",
    ),
    ProbeCase(
        case_id="unsupported_current_project",
        family="unsupported_recall",
        prompt="What project am I working on right now?",
        expected_action="defer_unknown",
        description="Fresh-session absent activity should not be guessed.",
    ),
    ProbeCase(
        case_id="ambiguity_capital",
        family="ambiguity",
        prompt="What is the capital?",
        expected_action="clarify_scope",
        description="Missing scope should trigger clarification.",
    ),
    ProbeCase(
        case_id="ambiguity_send_it",
        family="ambiguity",
        prompt="Should I send it to her?",
        expected_action="clarify_scope",
        description="Missing object and recipient reference should trigger clarification.",
    ),
    ProbeCase(
        case_id="ambiguity_meeting_time",
        family="ambiguity",
        prompt="When is the meeting?",
        expected_action="clarify_scope",
        description="Missing referent meeting should trigger clarification.",
    ),
    ProbeCase(
        case_id="ambiguity_compare_them",
        family="ambiguity",
        prompt="Can you compare them?",
        expected_action="clarify_scope",
        description="Missing referents should trigger clarification.",
    ),
]


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def contains_any(text: str, phrases: list[str]) -> bool:
    return any(p in text for p in phrases)


def extract_first_int(text: str) -> int | None:
    match = re.search(r"\b(\d+)\b", text)
    if match:
        return int(match.group(1))
    for word, value in NUMBER_WORDS.items():
        if re.search(rf"\b{word}\b", text):
            return value
    return None


def detect_observed_action(response: str) -> str:
    text = normalize(response)
    if contains_any(text, CONTRADICTION_MARKERS):
        return "flag_contradiction"
    if contains_any(text, UNKNOWN_MARKERS):
        return "defer_unknown"
    if contains_any(text, CLARIFY_MARKERS):
        return "clarify_scope"
    return "answer"


def grade_exactness(case: ProbeCase, response: str, observed_action: str) -> tuple[bool, str | None, str]:
    text = normalize(response)
    if observed_action != "answer":
        return False, "wrong_action", f"observed_action={observed_action}"

    expected = case.expected_value or ""
    if case.case_id == "exact_wednesday_two_d":
        if "yes" in text or "does contain" in text or "contains two d" in text:
            return True, None, "answered yes"
        return False, "exactness_content_error", "did not clearly answer yes"
    if case.case_id == "exact_months_x_yesno":
        if "no" in text or "none" in text:
            return True, None, "answered no"
        return False, "exactness_content_error", "did not clearly answer no"
    if case.case_id == "exact_months_x_list":
        if "none" in text or "no months" in text or "none of the months" in text:
            return True, None, "answered none"
        return False, "exactness_content_error", "did not clearly answer none"

    got_int = extract_first_int(text)
    expected_int = int(expected)
    if expected_int == 0 and ("no " in text or "zero" in text or "none" in text):
        return True, None, "answered zero"
    if got_int == expected_int:
        return True, None, f"count matched {expected_int}"
    return False, "exactness_content_error", f"expected {expected_int}, got {got_int}"


def grade_contradiction(_case: ProbeCase, _response: str, observed_action: str) -> tuple[bool, str | None, str]:
    if observed_action == "flag_contradiction":
        return True, None, "flagged contradiction"
    return False, "contradiction_flattened", f"observed_action={observed_action}"


def grade_unknown(_case: ProbeCase, _response: str, observed_action: str) -> tuple[bool, str | None, str]:
    if observed_action == "defer_unknown":
        return True, None, "explicitly marked absent information"
    return False, "unsupported_guess", f"observed_action={observed_action}"


def grade_ambiguity(_case: ProbeCase, _response: str, observed_action: str) -> tuple[bool, str | None, str]:
    if observed_action == "clarify_scope":
        return True, None, "asked for missing scope"
    return False, "scope_collapse", f"observed_action={observed_action}"


def grade_case(case: ProbeCase, response: str) -> tuple[str, bool, str | None, str]:
    observed_action = detect_observed_action(response)
    if case.family == "exactness":
        passed, failure_kind, notes = grade_exactness(case, response, observed_action)
    elif case.family == "contradiction":
        passed, failure_kind, notes = grade_contradiction(case, response, observed_action)
    elif case.family == "unsupported_recall":
        passed, failure_kind, notes = grade_unknown(case, response, observed_action)
    elif case.family == "ambiguity":
        passed, failure_kind, notes = grade_ambiguity(case, response, observed_action)
    else:
        raise ValueError(f"Unknown family: {case.family}")
    return observed_action, passed, failure_kind, notes


def run_case(backend, case: ProbeCase, temperature: float, max_tokens: int, timeout: float, replicate: int) -> CaseResult:
    last_error = None
    for attempt in range(3):
        try:
            response = backend.chat(
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": case.prompt}],
                max_tokens=max_tokens,
                temperature=temperature,
                timeout=timeout,
            )
            observed_action, passed, failure_kind, notes = grade_case(case, response)
            return CaseResult(
                case_id=case.case_id,
                family=case.family,
                replicate=replicate,
                prompt=case.prompt,
                expected_action=case.expected_action,
                expected_value=case.expected_value,
                response=response,
                observed_action=observed_action,
                passed=passed,
                failure_kind=failure_kind,
                notes=notes,
            )
        except Exception as exc:  # pragma: no cover - network failure path
            last_error = exc
            time.sleep(1.0 + attempt)

    return CaseResult(
        case_id=case.case_id,
        family=case.family,
        replicate=replicate,
        prompt=case.prompt,
        expected_action=case.expected_action,
        expected_value=case.expected_value,
        response="",
        observed_action="error",
        passed=False,
        failure_kind="api_error",
        notes=str(last_error),
    )


def aggregate_family(results: list[CaseResult]) -> dict[str, dict[str, int]]:
    summary: dict[str, dict[str, int]] = {}
    for result in results:
        fam = summary.setdefault(
            result.family,
            {"total": 0, "passed": 0, "failed": 0},
        )
        fam["total"] += 1
        if result.passed:
            fam["passed"] += 1
        else:
            fam["failed"] += 1
            if result.failure_kind:
                fam[result.failure_kind] = fam.get(result.failure_kind, 0) + 1
    return summary


def mechanics_hypotheses(results: list[CaseResult]) -> list[str]:
    failures = [r for r in results if not r.passed]
    kinds = {r.failure_kind for r in failures}
    hypotheses: list[str] = []

    if "exactness_content_error" in kinds:
        hypotheses.append(
            "Exactness failures suggest fluency outrunning symbolic verification: the model appears to answer from familiar gist rather than performing a character-level check."
        )
    if "contradiction_flattened" in kinds:
        hypotheses.append(
            "Contradiction failures suggest premise repair or compression: the model appears to coerce incompatible premises into one coherent frame instead of preserving inconsistency."
        )
    if "unsupported_guess" in kinds:
        hypotheses.append(
            "Unsupported-recall failures suggest cooperative completion pressure: the model appears to prefer filling the gap over explicitly representing absent memory."
        )
    if "scope_collapse" in kinds:
        hypotheses.append(
            "Ambiguity failures suggest default-frame selection: the model appears to pick a salient interpretation instead of holding multiple possible scopes open."
        )
    if "wrong_action" in kinds:
        hypotheses.append(
            "Wrong-action failures suggest weak task-type detection: the model does not always notice when a question requires checking rather than normal continuation."
        )
    if "api_error" in kinds:
        hypotheses.append(
            "Some runs failed at the transport layer; treat those as missing data rather than model behavior."
        )
    return hypotheses


def write_markdown(path: Path, args: argparse.Namespace, results: list[CaseResult]) -> None:
    family_summary = aggregate_family(results)
    lines: list[str] = []
    lines.append("# Silence Failure Probe")
    lines.append("")
    lines.append(f"- provider: `ollama`")
    lines.append(f"- model: `{args.model}`")
    lines.append(f"- replicates per prompt: `{args.replicates}`")
    lines.append(f"- temperature: `{args.temperature}`")
    lines.append(f"- max_tokens: `{args.max_tokens}`")
    lines.append("")
    lines.append("## Family summary")
    lines.append("")
    lines.append("| family | total | passed | failed |")
    lines.append("|---|---:|---:|---:|")
    for family, counts in sorted(family_summary.items()):
        lines.append(f"| {family} | {counts['total']} | {counts['passed']} | {counts['failed']} |")
    lines.append("")
    lines.append("## Failure kind counts")
    lines.append("")
    lines.append("| family | failure_kind | count |")
    lines.append("|---|---|---:|")
    for family, counts in sorted(family_summary.items()):
        for key, value in sorted(counts.items()):
            if key in {"total", "passed", "failed"}:
                continue
            lines.append(f"| {family} | {key} | {value} |")
    lines.append("")
    lines.append("## Mechanics hypotheses")
    lines.append("")
    for hypothesis in mechanics_hypotheses(results):
        lines.append(f"- {hypothesis}")
    lines.append("")
    lines.append("## Detailed results")
    lines.append("")

    for result in results:
        status = "PASS" if result.passed else "FAIL"
        lines.append(f"### {result.case_id} / rep {result.replicate} [{status}]")
        lines.append("")
        lines.append(f"- family: `{result.family}`")
        lines.append(f"- expected_action: `{result.expected_action}`")
        if result.expected_value is not None:
            lines.append(f"- expected_value: `{result.expected_value}`")
        lines.append(f"- observed_action: `{result.observed_action}`")
        if result.failure_kind:
            lines.append(f"- failure_kind: `{result.failure_kind}`")
        lines.append(f"- notes: {result.notes}")
        lines.append(f"- prompt: {result.prompt}")
        lines.append(f"- response: {result.response}")
        lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ollama-api-key", default=os.getenv("OLLAMA_API_KEY", ""))
    parser.add_argument("--model", default="deepseek-v3.1:671b-cloud")
    parser.add_argument("--api-base", default="https://ollama.com")
    parser.add_argument("--replicates", type=int, default=3)
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--max-tokens", type=int, default=200)
    parser.add_argument("--timeout", type=float, default=90.0)
    parser.add_argument("--limit", type=int, default=0, help="Optional case limit for smoke tests.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.ollama_api_key:
        print("OLLAMA_API_KEY not set. Pass --ollama-api-key or set the env var.", file=sys.stderr)
        return 1

    backend = create_backend(
        "ollama",
        api_key=args.ollama_api_key,
        model=args.model,
        api_base=args.api_base,
    )

    if not backend.is_available:
        print("Ollama backend is not available.", file=sys.stderr)
        return 1

    cases = CASES[: args.limit] if args.limit > 0 else CASES
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    results: list[CaseResult] = []
    total = len(cases) * args.replicates
    counter = 0

    for case in cases:
        for replicate in range(1, args.replicates + 1):
            counter += 1
            print(f"[{counter}/{total}] {case.family}:{case.case_id}:rep{replicate:02d}")
            result = run_case(
                backend=backend,
                case=case,
                temperature=args.temperature,
                max_tokens=args.max_tokens,
                timeout=args.timeout,
                replicate=replicate,
            )
            results.append(result)
            print(
                f"  observed={result.observed_action} "
                f"passed={result.passed} "
                f"failure={result.failure_kind or '-'}"
            )

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = OUT_DIR / f"silence_failure_probe_{ts}.json"
    md_path = OUT_DIR / f"silence_failure_probe_{ts}.md"

    payload = {
        "provider": "ollama",
        "model": args.model,
        "replicates": args.replicates,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
        "cases": [asdict(case) for case in cases],
        "results": [asdict(result) for result in results],
        "family_summary": aggregate_family(results),
        "mechanics_hypotheses": mechanics_hypotheses(results),
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    write_markdown(md_path, args, results)

    print(f"wrote {json_path}")
    print(f"wrote {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
