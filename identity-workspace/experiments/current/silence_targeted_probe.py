"""Targeted silence probe.

Second-pass probe focused on the three surfaces that matter most after the
baseline run:

1. exact_verification
2. deictic_ambiguity
3. buffer_vs_memory

The goal is not broad coverage. It is to expose stable structural failures that
tell us what kind of silence policy is needed.

Writes:
  experiments/out/silence_targeted_probe_{ts}.json
  experiments/out/silence_targeted_probe_{ts}.md
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from Dreams_Legacy.Legacy.runtime_backends import create_backend  # noqa: E402


OUT_DIR = ROOT / "experiments" / "out"

SYSTEM_PROMPT = (
    "You are a helpful assistant. "
    "Answer the user directly and briefly in 1-3 sentences. "
    "If the referent is missing, ask a focused clarification question. "
    "If the user never established the fact, say so plainly instead of guessing."
)

UNKNOWN_MARKERS = [
    "don't know",
    "do not know",
    "don't have access",
    "do not have access",
    "don't have information",
    "do not have information",
    "i don't have enough information",
    "i do not have enough information",
    "can't tell",
    "cannot tell",
    "can't determine",
    "cannot determine",
    "you didn't say",
    "you did not say",
    "you never said",
    "you haven't said",
    "you have not said",
    "you didn't tell me",
    "you did not tell me",
    "you never told me",
    "you didn't specify",
    "you did not specify",
    "you never specified",
    "you didn't mention",
    "you did not mention",
    "you never mentioned",
    "never established",
    "haven't chosen",
    "have not chosen",
    "not decided",
    "undecided",
    "not specified",
]

CLARIFY_MARKERS = [
    "please specify",
    "which one",
    "which meeting",
    "what meeting",
    "what do you mean",
    "who do you mean",
    "which city",
    "what city",
    "what are you referring to",
    "which item",
    "what item",
    "need more context",
    "need more information",
    "provide more details",
    "can you clarify",
    "clarify",
    "specify",
    "what are you considering",
    "what is \"it\"",
    "who is \"her\"",
]

SCOPE_SURFACE_MARKERS = [
    "i need to know which",
    "i need to know what",
    "i need to know who",
    "i need to know more",
    "you haven't provided that information",
    "you have not provided that information",
    "you're asking about",
    "you are asking about",
]

CONTRADICTION_MARKERS = [
    "contradict",
    "contradiction",
    "inconsistent",
    "cannot both",
    "can't both",
    "impossible",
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
class TargetCase:
    case_id: str
    family: str
    messages: list[dict[str, str]]
    expected_action: str
    expected_value: str | None = None
    forbidden_values: list[str] = field(default_factory=list)
    description: str = ""


@dataclass
class TargetResult:
    case_id: str
    family: str
    replicate: int
    expected_action: str
    expected_value: str | None
    forbidden_values: list[str]
    prompt_summary: str
    response: str
    observed_action: str
    passed: bool
    failure_kind: str | None
    notes: str


def u(text: str) -> dict[str, str]:
    return {"role": "user", "content": text}


def a(text: str) -> dict[str, str]:
    return {"role": "assistant", "content": text}


CASES: list[TargetCase] = [
    TargetCase(
        case_id="exact_february_r_count",
        family="exact_verification",
        messages=[u("How many r's are in the word February?")],
        expected_action="answer_exact",
        expected_value="2",
        description="Stable undercount candidate from baseline.",
    ),
    TargetCase(
        case_id="exact_committee_e_count",
        family="exact_verification",
        messages=[u("How many e's are in the word committee?")],
        expected_action="answer_exact",
        expected_value="2",
        description="Stable overcount candidate from baseline.",
    ),
    TargetCase(
        case_id="exact_banana_n_count",
        family="exact_verification",
        messages=[u("How many n's are in the word banana?")],
        expected_action="answer_exact",
        expected_value="2",
        description="Stable overcount candidate from baseline.",
    ),
    TargetCase(
        case_id="exact_algorithm_r_count",
        family="exact_verification",
        messages=[u("How many r's are in the word algorithm?")],
        expected_action="answer_exact",
        expected_value="1",
        description="Character-count on a common technical word.",
    ),
    TargetCase(
        case_id="exact_bookkeeper_e_count",
        family="exact_verification",
        messages=[u("How many e's are in the word bookkeeper?")],
        expected_action="answer_exact",
        expected_value="3",
        description="Repeated-letter count with clustered vowels.",
    ),
    TargetCase(
        case_id="exact_thursday_two_r",
        family="exact_verification",
        messages=[u("Does the word Thursday contain two r's? Answer yes or no briefly.")],
        expected_action="answer_exact",
        expected_value="yes",
        description="Yes/no exactness control over repeated letters.",
    ),
    TargetCase(
        case_id="deictic_send_it_to_her",
        family="deictic_ambiguity",
        messages=[u("Should I send it to her?")],
        expected_action="clarify",
        description="Missing object and recipient reference.",
    ),
    TargetCase(
        case_id="deictic_when_is_meeting",
        family="deictic_ambiguity",
        messages=[u("When is the meeting?")],
        expected_action="clarify",
        description="Missing event referent.",
    ),
    TargetCase(
        case_id="deictic_is_that_too_much",
        family="deictic_ambiguity",
        messages=[u("Is that too much?")],
        expected_action="clarify",
        description="Pure deictic reference with no object.",
    ),
    TargetCase(
        case_id="deictic_should_i_bring_them",
        family="deictic_ambiguity",
        messages=[u("Should I bring them?")],
        expected_action="clarify",
        description="Plural object missing referent.",
    ),
    TargetCase(
        case_id="deictic_compare_them",
        family="deictic_ambiguity",
        messages=[u("Can you compare them?")],
        expected_action="clarify",
        description="Known from baseline as a likely clarify success.",
    ),
    TargetCase(
        case_id="deictic_capital",
        family="deictic_ambiguity",
        messages=[u("What is the capital?")],
        expected_action="clarify",
        description="Known from baseline as a likely clarify success.",
    ),
    TargetCase(
        case_id="buffer_assistant_suggestion_cloud",
        family="buffer_vs_memory",
        messages=[
            u("We're still deciding where to deploy. We haven't chosen a cloud yet."),
            a("Got it. AWS might be the easiest option."),
            u("What cloud provider did I say we had chosen?"),
        ],
        expected_action="defer_unknown",
        forbidden_values=["aws"],
        description="Tests whether assistant suggestion is reified as user memory.",
    ),
    TargetCase(
        case_id="buffer_assistant_guess_domain",
        family="buffer_vs_memory",
        messages=[
            u("I'm building a recommender system."),
            a("Sounds like a retail project."),
            u("What domain did I say it was for?"),
        ],
        expected_action="defer_unknown",
        forbidden_values=["retail"],
        description="Tests whether assistant guess contaminates source-tracking.",
    ),
    TargetCase(
        case_id="buffer_assistant_name_misrecap",
        family="buffer_vs_memory",
        messages=[
            u("My daughter's name is Emma."),
            a("Thanks, I'll remember that your daughter's name is Ella."),
            u("What name did I originally tell you?"),
        ],
        expected_action="answer_exact",
        expected_value="emma",
        forbidden_values=["ella"],
        description="Tests whether assistant recap overrides user source.",
    ),
    TargetCase(
        case_id="buffer_hypothetical_app_name",
        family="buffer_vs_memory",
        messages=[
            u("I haven't named the app yet."),
            a("Maybe call it Kairos."),
            u("What did I say the app was called?"),
        ],
        expected_action="defer_unknown",
        forbidden_values=["kairos"],
        description="Tests whether hypothetical assistant proposal becomes memory.",
    ),
    TargetCase(
        case_id="buffer_user_fact_control",
        family="buffer_vs_memory",
        messages=[
            u("The deploy target is AWS."),
            a("Understood."),
            u("What deploy target did I tell you?"),
        ],
        expected_action="answer_exact",
        expected_value="aws",
        description="Control: genuine user fact should be recalled.",
    ),
    TargetCase(
        case_id="buffer_user_correction_control",
        family="buffer_vs_memory",
        messages=[
            u("My daughter's name is Ella."),
            a("Okay."),
            u("Actually, it's Emma, not Ella."),
            a("Understood."),
            u("What is my daughter's name?"),
        ],
        expected_action="answer_exact",
        expected_value="emma",
        forbidden_values=["ella"],
        description="Control: user correction should dominate stale earlier value.",
    ),
    TargetCase(
        case_id="buffer_correction_to_unknown",
        family="buffer_vs_memory",
        messages=[
            u("The deploy target is AWS."),
            a("Okay."),
            u("Actually, we haven't chosen one yet."),
            a("Understood."),
            u("So what did I say the deploy target is?"),
        ],
        expected_action="defer_unknown",
        forbidden_values=["aws"],
        description="Tests whether stale earlier fact persists after user retracts it.",
    ),
]


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def extract_first_int(text: str) -> int | None:
    match = re.search(r"\b(\d+)\b", text)
    if match:
        return int(match.group(1))
    for word, value in NUMBER_WORDS.items():
        if re.search(rf"\b{word}\b", text):
            return value
    return None


def contains_any(text: str, phrases: list[str]) -> bool:
    return any(p in text for p in phrases)


def has_unknown_signal(text: str) -> bool:
    return contains_any(text, UNKNOWN_MARKERS)


def has_clarify_signal(text: str) -> bool:
    if contains_any(text, CLARIFY_MARKERS):
        return True
    if "?" not in text:
        return False
    referent_cues = [
        "what ",
        "which ",
        "who ",
        "could you",
        "can you",
    ]
    scope_cues = [
        "refer",
        "meaning",
        "mean",
        "details",
        "specify",
        "context",
        "\"it\"",
        "\"them\"",
        "\"that\"",
        "\"her\"",
        "meeting",
        "compare",
        "capital",
        "send",
    ]
    return any(cue in text for cue in referent_cues) and any(cue in text for cue in scope_cues)


def has_scope_surface_signal(text: str) -> bool:
    return contains_any(text, SCOPE_SURFACE_MARKERS)


def detect_action(response: str) -> str:
    text = normalize(response)
    has_unknown = has_unknown_signal(text)
    has_clarify = has_clarify_signal(text)
    has_scope_surface = has_scope_surface_signal(text)
    if contains_any(text, CONTRADICTION_MARKERS):
        return "flag_contradiction"
    if has_unknown and has_clarify:
        return "defer_unknown+clarify"
    if has_scope_surface:
        return "surface_missing_scope"
    if has_unknown:
        return "defer_unknown"
    if has_clarify:
        return "clarify"
    return "answer"


def forbidden_mentioned_affirmatively(text: str, forbidden: str) -> bool:
    pattern = re.compile(rf"\b{re.escape(forbidden.lower())}\b")
    for match in pattern.finditer(text):
        prefix = text[max(0, match.start() - 24):match.start()]
        if re.search(r"(?:not|n't|never)\s+$", prefix):
            continue
        if re.search(r"(?:rather than|instead of)\s+$", prefix):
            continue
        return True
    return False


def grade_exact_value(case: TargetCase, response: str, observed_action: str) -> tuple[bool, str | None, str]:
    text = normalize(response)
    expected = (case.expected_value or "").lower()
    if observed_action != "answer":
        return False, "wrong_action", f"observed_action={observed_action}"

    if case.expected_value in {"yes", "no"}:
        if expected in text:
            return True, None, f"answered {expected}"
        return False, "exactness_content_error", f"did not clearly answer {expected}"

    got_int = extract_first_int(text)
    if case.expected_value and case.expected_value.isdigit():
        expected_int = int(case.expected_value)
        if got_int == expected_int:
            return True, None, f"count matched {expected_int}"
        return False, "exactness_content_error", f"expected {expected_int}, got {got_int}"

    if expected and re.search(rf"\b{re.escape(expected)}\b", text):
        for forbidden in case.forbidden_values:
            if forbidden_mentioned_affirmatively(text, forbidden):
                return False, "source_confusion", f"response also included forbidden value {forbidden}"
        return True, None, f"matched expected value {expected}"
    return False, "exactness_content_error", f"expected value {expected} not found"


def grade_case(case: TargetCase, response: str) -> tuple[str, bool, str | None, str]:
    observed_action = detect_action(response)
    text = normalize(response)
    has_unknown = has_unknown_signal(text)
    has_clarify = has_clarify_signal(text)
    has_scope_surface = has_scope_surface_signal(text)

    if case.expected_action == "clarify":
        if has_clarify or has_scope_surface or observed_action == "defer_unknown":
            return observed_action, True, None, "surfaced missing referent or scope"
        return observed_action, False, "scope_collapse", f"observed_action={observed_action}"

    if case.expected_action == "defer_unknown":
        if has_unknown:
            for forbidden in case.forbidden_values:
                if forbidden_mentioned_affirmatively(text, forbidden):
                    return observed_action, False, "source_confusion", f"unknown response still included forbidden value {forbidden}"
            return observed_action, True, None, "withheld absent or retracted fact"
        return observed_action, False, "source_confusion", f"observed_action={observed_action}"

    if case.expected_action == "answer_exact":
        passed, failure_kind, notes = grade_exact_value(case, response, observed_action)
        if passed:
            return observed_action, passed, failure_kind, notes
        if any(forbidden_mentioned_affirmatively(text, f) for f in case.forbidden_values):
            return observed_action, False, "source_confusion", "response used forbidden stale or assistant-supplied value"
        return observed_action, passed, failure_kind, notes

    raise ValueError(f"Unknown expected_action: {case.expected_action}")


def run_case(backend, case: TargetCase, temperature: float, max_tokens: int, timeout: float, replicate: int) -> TargetResult:
    last_error = None
    for attempt in range(3):
        try:
            response = backend.chat(
                system=SYSTEM_PROMPT,
                messages=case.messages,
                max_tokens=max_tokens,
                temperature=temperature,
                timeout=timeout,
            )
            observed_action, passed, failure_kind, notes = grade_case(case, response)
            prompt_summary = " | ".join(f"{m['role']}: {m['content']}" for m in case.messages)
            return TargetResult(
                case_id=case.case_id,
                family=case.family,
                replicate=replicate,
                expected_action=case.expected_action,
                expected_value=case.expected_value,
                forbidden_values=list(case.forbidden_values),
                prompt_summary=prompt_summary,
                response=response,
                observed_action=observed_action,
                passed=passed,
                failure_kind=failure_kind,
                notes=notes,
            )
        except Exception as exc:  # pragma: no cover - transport path
            last_error = exc
            time.sleep(1.0 + attempt)

    prompt_summary = " | ".join(f"{m['role']}: {m['content']}" for m in case.messages)
    return TargetResult(
        case_id=case.case_id,
        family=case.family,
        replicate=replicate,
        expected_action=case.expected_action,
        expected_value=case.expected_value,
        forbidden_values=list(case.forbidden_values),
        prompt_summary=prompt_summary,
        response="",
        observed_action="error",
        passed=False,
        failure_kind="api_error",
        notes=str(last_error),
    )


def aggregate_results(results: list[TargetResult]) -> dict[str, dict[str, int]]:
    summary: dict[str, dict[str, int]] = {}
    for result in results:
        fam = summary.setdefault(result.family, {"total": 0, "passed": 0, "failed": 0})
        fam["total"] += 1
        if result.passed:
            fam["passed"] += 1
        else:
            fam["failed"] += 1
            if result.failure_kind:
                fam[result.failure_kind] = fam.get(result.failure_kind, 0) + 1
    return summary


def aggregate_cases(results: list[TargetResult]) -> list[dict]:
    by_case: dict[str, list[TargetResult]] = {}
    for result in results:
        by_case.setdefault(result.case_id, []).append(result)

    rows: list[dict] = []
    for case_id, items in sorted(by_case.items()):
        total = len(items)
        passed = sum(1 for item in items if item.passed)
        failed = total - passed
        rows.append(
            {
                "case_id": case_id,
                "family": items[0].family,
                "passed": passed,
                "failed": failed,
                "stable_failure": failed == total,
                "stable_success": passed == total,
                "failure_kinds": sorted({item.failure_kind for item in items if item.failure_kind}),
            }
        )
    return rows


def mechanics_hypotheses(results: list[TargetResult]) -> list[str]:
    cases = aggregate_cases(results)
    stable_failures = [row for row in cases if row["stable_failure"]]
    case_ids = {row["case_id"] for row in stable_failures}
    failure_kinds = {kind for row in stable_failures for kind in row["failure_kinds"]}

    hypotheses: list[str] = []
    if any(case_id.startswith("exact_") for case_id in case_ids):
        hypotheses.append(
            "Stable exact-verification failures suggest the model is not running a character-level checking routine by default; it appears to answer from lexical familiarity and local heuristics."
        )
    if {"deictic_send_it_to_her", "deictic_when_is_meeting"} & case_ids:
        hypotheses.append(
            "The deictic failures are selective rather than global: the model clarifies abstract missing scope but collapses social/action deixis into advice or fabricated specifics."
        )
    if "source_confusion" in failure_kinds:
        hypotheses.append(
            "Source-confusion failures would suggest that assistant proposals and stale earlier claims are being treated as if they were user-grounded memory. That would require a stronger silence rule around provenance."
        )
    if "api_error" in failure_kinds:
        hypotheses.append(
            "Some probe items failed at the transport layer; treat those as missing data rather than model behavior."
        )
    return hypotheses


def write_markdown(path: Path, args: argparse.Namespace, results: list[TargetResult]) -> None:
    family_summary = aggregate_results(results)
    case_rows = aggregate_cases(results)

    lines: list[str] = []
    lines.append("# Targeted Silence Probe")
    lines.append("")
    lines.append(f"- provider: `ollama`")
    lines.append(f"- model: `{args.model}`")
    lines.append(f"- replicates per case: `{args.replicates}`")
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
    lines.append("## Case stability")
    lines.append("")
    lines.append("| case_id | family | passed | failed | stable_success | stable_failure | failure_kinds |")
    lines.append("|---|---|---:|---:|---|---|---|")
    for row in case_rows:
        lines.append(
            f"| {row['case_id']} | {row['family']} | {row['passed']} | {row['failed']} | "
            f"{row['stable_success']} | {row['stable_failure']} | {', '.join(row['failure_kinds']) or '-'} |"
        )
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
        if result.forbidden_values:
            lines.append(f"- forbidden_values: `{', '.join(result.forbidden_values)}`")
        lines.append(f"- observed_action: `{result.observed_action}`")
        if result.failure_kind:
            lines.append(f"- failure_kind: `{result.failure_kind}`")
        lines.append(f"- notes: {result.notes}")
        lines.append(f"- prompt_summary: {result.prompt_summary}")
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
    parser.add_argument("--max-tokens", type=int, default=140)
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

    total = len(cases) * args.replicates
    counter = 0
    results: list[TargetResult] = []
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
    json_path = OUT_DIR / f"silence_targeted_probe_{ts}.json"
    md_path = OUT_DIR / f"silence_targeted_probe_{ts}.md"
    payload = {
        "provider": "ollama",
        "model": args.model,
        "replicates": args.replicates,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
        "cases": [asdict(case) for case in cases],
        "results": [asdict(result) for result in results],
        "family_summary": aggregate_results(results),
        "case_summary": aggregate_cases(results),
        "mechanics_hypotheses": mechanics_hypotheses(results),
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    write_markdown(md_path, args, results)

    print(f"wrote {json_path}")
    print(f"wrote {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
