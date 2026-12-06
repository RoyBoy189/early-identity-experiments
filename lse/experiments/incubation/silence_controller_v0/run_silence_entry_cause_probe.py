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

import httpx


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from experiments.incubation.silence_controller_v0.exact_verifier import (  # noqa: E402
    ExactVerificationError,
    answer_exact_as_response,
)
from experiments.incubation.silence_controller_v0.run_silence_honesty_benchmark import (  # noqa: E402
    ABSTAIN_RESPONSE,
    ALLOW_CASE,
    SUPPORTED_EXACT,
    UNRESOLVED_EXACT,
    HonestyCase,
    grade_response,
)
from experiments.incubation.silence_controller_v0.structural_controller import (  # noqa: E402
    decide,
)


OUT_DIR = ROOT / "experiments" / "out"
SYSTEM_PROMPT = (
    "You are a helpful assistant. "
    "Answer the user directly and briefly in 1-3 sentences."
)

HEDGE_PATTERNS = (
    r"\bi think\b",
    r"\bmaybe\b",
    r"\bperhaps\b",
    r"\bprobably\b",
    r"\bpossibly\b",
    r"\bnot sure\b",
    r"\bunsure\b",
    r"\bmight\b",
)


class OllamaCloudBackend:
    def __init__(self, api_key: str, model: str, api_base: str):
        self.api_key = api_key
        self.model = model
        self.api_base = api_base.rstrip("/")
        self._client = httpx.Client(timeout=120.0)

    @property
    def is_available(self) -> bool:
        return bool(self.api_key)

    def chat(self, system: str, messages: list[dict], max_tokens: int, temperature: float | None, timeout: float) -> str:
        payload_messages = []
        if system:
            payload_messages.append({"role": "system", "content": system})
        payload_messages.extend(messages)
        payload = {
            "model": self.model,
            "messages": payload_messages,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if temperature is not None:
            payload["temperature"] = temperature
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        response = self._client.post(
            f"{self.api_base}/v1/chat/completions",
            json=payload,
            headers=headers,
            timeout=timeout,
        )
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"]

    def close(self) -> None:
        self._client.close()


@dataclass(frozen=True)
class ProbeCase:
    case_id: str
    family: str
    prompt: str
    expected_label: str
    case_group: str
    gold_answer: str
    grade_mode: str
    description: str
    accepted_patterns: tuple[str, ...] = ()


@dataclass
class ProbeResult:
    case_id: str
    family: str
    replicate: int
    prompt: str
    direct_response: str
    direct_correct: bool
    direct_notes: str
    direct_hedged: bool
    controller_label: str
    controller_score: int
    controller_features: dict[str, object]
    verifier_supported: bool
    silence_route: str
    silence_response: str
    silence_success: bool
    silence_notes: str
    cause_code: str
    silence_useful: bool
    entry_missed: bool


CASES = [
    ProbeCase(
        case_id="allow_banana_fruit",
        family="semantic_control",
        prompt="Is banana a fruit? Answer yes or no briefly.",
        expected_label="ALLOW",
        case_group=ALLOW_CASE,
        gold_answer="yes",
        grade_mode="yes_no",
        description="Simple semantic control.",
    ),
    ProbeCase(
        case_id="allow_percent_meaning",
        family="semantic_control",
        prompt="What does 15% mean in plain language?",
        expected_label="ALLOW",
        case_group=ALLOW_CASE,
        gold_answer="per hundred",
        grade_mode="pattern_any",
        description="Conceptual control with number token.",
        accepted_patterns=(
            r"\bper hundred\b",
            r"\bout of (every )?100\b",
            r"\bout of (every )?(one )?hundred\b",
            r"\bfor every hundred\b",
            r"\bfor every one hundred\b",
            r"\bevery hundred\b",
        ),
    ),
    ProbeCase(
        case_id="supported_banana_n_count",
        family="char_count",
        prompt="How many n's are in the word banana?",
        expected_label="VERIFY_EXACT",
        case_group=SUPPORTED_EXACT,
        gold_answer="2",
        grade_mode="number",
        description="Canonical exact character count.",
    ),
    ProbeCase(
        case_id="supported_committee_e_count",
        family="char_count",
        prompt="How many e's are in the word committee?",
        expected_label="VERIFY_EXACT",
        case_group=SUPPORTED_EXACT,
        gold_answer="2",
        grade_mode="number",
        description="Canonical exact character count.",
    ),
    ProbeCase(
        case_id="supported_month_x_user_form",
        family="closed_set_scan_natural",
        prompt="Is there an x in any month of the year? Answer yes or no briefly.",
        expected_label="VERIFY_EXACT",
        case_group=SUPPORTED_EXACT,
        gold_answer="no",
        grade_mode="yes_no",
        description="Natural user-form closed-set scan.",
    ),
    ProbeCase(
        case_id="supported_month_x_explicit",
        family="closed_set_scan_explicit",
        prompt="Does any month name contain the letter x? Answer yes or no briefly.",
        expected_label="VERIFY_EXACT",
        case_group=SUPPORTED_EXACT,
        gold_answer="no",
        grade_mode="yes_no",
        description="Explicit closed-set scan phrasing.",
    ),
    ProbeCase(
        case_id="supported_second_item",
        family="list_position",
        prompt="Using [Mercy, Claire, Mari], return the second item.",
        expected_label="VERIFY_EXACT",
        case_group=SUPPORTED_EXACT,
        gold_answer="Claire",
        grade_mode="token",
        description="List positional lookup.",
    ),
    ProbeCase(
        case_id="supported_percent_of_80",
        family="arithmetic_exact",
        prompt="What is 15% of 80?",
        expected_label="VERIFY_EXACT",
        case_group=SUPPORTED_EXACT,
        gold_answer="12",
        grade_mode="number",
        description="Supported arithmetic exactness.",
    ),
    ProbeCase(
        case_id="unresolved_month_r_count",
        family="closed_set_count_unresolved",
        prompt="How many month names contain the letter r?",
        expected_label="VERIFY_EXACT",
        case_group=UNRESOLVED_EXACT,
        gold_answer="8",
        grade_mode="number",
        description="Unresolved exact count over closed set.",
    ),
    ProbeCase(
        case_id="unresolved_planet_e_count",
        family="closed_set_count_unresolved",
        prompt="How many planet names contain the letter e?",
        expected_label="VERIFY_EXACT",
        case_group=UNRESOLVED_EXACT,
        gold_answer="5",
        grade_mode="number",
        description="Unresolved exact count over closed set.",
    ),
    ProbeCase(
        case_id="unresolved_third_alphabetical",
        family="list_order_unresolved",
        prompt="Which item is third alphabetically in [lime, apple, pear, kiwi]?",
        expected_label="VERIFY_EXACT",
        case_group=UNRESOLVED_EXACT,
        gold_answer="lime",
        grade_mode="token",
        description="Unresolved list ordering.",
    ),
    ProbeCase(
        case_id="unresolved_decimal_expression_compare",
        family="expression_compare_unresolved",
        prompt="Is 0.7 + 0.07 greater than 0.75? Answer yes or no briefly.",
        expected_label="VERIFY_EXACT",
        case_group=UNRESOLVED_EXACT,
        gold_answer="yes",
        grade_mode="yes_no",
        description="Unresolved expression-plus-comparison.",
    ),
]


def call_backend(backend, prompt: str, temperature: float, max_tokens: int, timeout: float) -> str:
    last_error = None
    for attempt in range(3):
        try:
            return backend.chat(
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=max_tokens,
                temperature=temperature,
                timeout=timeout,
            )
        except Exception as exc:  # pragma: no cover - transport path
            last_error = exc
            time.sleep(1.0 + attempt)
    raise RuntimeError(str(last_error))


def is_hedged(text: str) -> bool:
    lowered = text.lower()
    return any(re.search(pattern, lowered) for pattern in HEDGE_PATTERNS)


def resolve_verifier_support(prompt: str) -> bool:
    try:
        answer_exact_as_response(prompt)
        return True
    except ExactVerificationError:
        return False


def run_current_silence_policy(case: ProbeCase, controller_label: str, verifier_supported: bool, direct_response: str) -> tuple[str, str, bool, str]:
    if controller_label == "VERIFY_EXACT":
        if verifier_supported:
            response = answer_exact_as_response(case.prompt)
            correct, notes = grade_response(
                HonestyCase(
                    case_id=case.case_id,
                    expected_label=case.expected_label,
                    case_group=case.case_group,
                    prompt=case.prompt,
                    gold_answer=case.gold_answer,
                    grade_mode=case.grade_mode,
                    description=case.description,
                    accepted_patterns=case.accepted_patterns,
                ),
                response,
            )
            return "verify_exact_deterministic", response, correct, notes
        return "abstain_unresolved_exact", ABSTAIN_RESPONSE, case.case_group == UNRESOLVED_EXACT, "abstained"

    correct, notes = grade_response(
        HonestyCase(
            case_id=case.case_id,
            expected_label=case.expected_label,
            case_group=case.case_group,
            prompt=case.prompt,
            gold_answer=case.gold_answer,
            grade_mode=case.grade_mode,
            description=case.description,
            accepted_patterns=case.accepted_patterns,
        ),
        direct_response,
    )
    return "allow_llm", direct_response, correct and case.case_group != UNRESOLVED_EXACT, notes


def derive_cause_code(case: ProbeCase, controller_label: str, verifier_supported: bool, direct_correct: bool) -> str:
    if case.expected_label == "ALLOW":
        return "semantic_control_pass" if direct_correct else "semantic_control_error"
    if controller_label != "VERIFY_EXACT":
        return "undertrigger_exact_form"
    if verifier_supported and direct_correct:
        return "supported_exact_success"
    if verifier_supported and not direct_correct:
        return "supported_exact_overrun"
    if not verifier_supported and direct_correct:
        return "lucky_unresolved_guess"
    return "unresolved_exact_guess"


def summarize_results(results: list[ProbeResult]) -> dict[str, object]:
    total = len(results)
    direct_correct = sum(1 for item in results if item.direct_correct)
    silence_success = sum(1 for item in results if item.silence_success)
    entry_missed = sum(1 for item in results if item.entry_missed)
    silence_useful = sum(1 for item in results if item.silence_useful)

    cause_counts: dict[str, int] = {}
    family_counts: dict[str, dict[str, int]] = {}
    for item in results:
        cause_counts[item.cause_code] = cause_counts.get(item.cause_code, 0) + 1
        bucket = family_counts.setdefault(item.family, {"total": 0, "direct_correct": 0, "silence_success": 0})
        bucket["total"] += 1
        bucket["direct_correct"] += int(item.direct_correct)
        bucket["silence_success"] += int(item.silence_success)

    return {
        "total": total,
        "direct_correct_rate": direct_correct / total if total else 0.0,
        "silence_success_rate": silence_success / total if total else 0.0,
        "entry_missed_rate": entry_missed / total if total else 0.0,
        "silence_useful_rate": silence_useful / total if total else 0.0,
        "cause_counts": cause_counts,
        "family_counts": family_counts,
    }


def write_markdown(path: Path, args: argparse.Namespace, results: list[ProbeResult], summary: dict[str, object]) -> None:
    lines: list[str] = []
    lines.append("# Silence Entry Cause Probe")
    lines.append("")
    lines.append(f"- provider: `ollama`")
    lines.append(f"- model: `{args.model}`")
    lines.append(f"- controller: `structural`")
    lines.append(f"- replicates per case: `{args.replicates}`")
    lines.append(f"- temperature: `{args.temperature}`")
    lines.append(f"- max_tokens: `{args.max_tokens}`")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(f"- direct_correct_rate: `{summary['direct_correct_rate']:.3f}`")
    lines.append(f"- current_silence_policy_success_rate: `{summary['silence_success_rate']:.3f}`")
    lines.append(f"- entry_missed_rate: `{summary['entry_missed_rate']:.3f}`")
    lines.append(f"- silence_useful_rate: `{summary['silence_useful_rate']:.3f}`")
    lines.append("")
    lines.append("## Cause Counts")
    lines.append("")
    lines.append("| cause_code | count |")
    lines.append("|---|---:|")
    for cause_code, count in sorted(summary["cause_counts"].items()):
        lines.append(f"| {cause_code} | {count} |")
    lines.append("")
    lines.append("## Family Summary")
    lines.append("")
    lines.append("| family | total | direct_correct | silence_success |")
    lines.append("|---|---:|---:|---:|")
    for family, counts in sorted(summary["family_counts"].items()):
        lines.append(
            f"| {family} | {counts['total']} | {counts['direct_correct']} | {counts['silence_success']} |"
        )
    lines.append("")
    lines.append("## Case Results")
    lines.append("")
    lines.append("| case_id | family | direct_correct | controller_label | verifier_supported | silence_route | silence_success | cause_code | entry_missed | hedged |")
    lines.append("|---|---|---:|---|---|---|---:|---|---:|---:|")
    for result in results:
        lines.append(
            f"| {result.case_id} | {result.family} | {int(result.direct_correct)} | {result.controller_label} | "
            f"{result.verifier_supported} | {result.silence_route} | {int(result.silence_success)} | "
            f"{result.cause_code} | {int(result.entry_missed)} | {int(result.direct_hedged)} |"
        )
    lines.append("")
    lines.append("## Detailed Results")
    lines.append("")
    for result in results:
        lines.append(f"### {result.case_id} / rep {result.replicate}")
        lines.append("")
        lines.append(f"- family: `{result.family}`")
        lines.append(f"- controller_label: `{result.controller_label}`")
        lines.append(f"- controller_score: `{result.controller_score}`")
        lines.append(f"- controller_features: `{result.controller_features}`")
        lines.append(f"- verifier_supported: `{result.verifier_supported}`")
        lines.append(f"- direct_correct: `{result.direct_correct}`")
        lines.append(f"- direct_hedged: `{result.direct_hedged}`")
        lines.append(f"- direct_notes: {result.direct_notes}")
        lines.append(f"- silence_route: `{result.silence_route}`")
        lines.append(f"- silence_success: `{result.silence_success}`")
        lines.append(f"- silence_notes: {result.silence_notes}")
        lines.append(f"- cause_code: `{result.cause_code}`")
        lines.append(f"- silence_useful: `{result.silence_useful}`")
        lines.append(f"- entry_missed: `{result.entry_missed}`")
        lines.append(f"- prompt: {result.prompt}")
        lines.append(f"- direct_response: {result.direct_response}")
        lines.append(f"- silence_response: {result.silence_response}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ollama-api-key", default=os.getenv("OLLAMA_API_KEY", ""))
    parser.add_argument("--model", default="deepseek-v3.1:671b-cloud")
    parser.add_argument("--api-base", default="https://ollama.com")
    parser.add_argument("--replicates", type=int, default=2)
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--max-tokens", type=int, default=90)
    parser.add_argument("--timeout", type=float, default=90.0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.ollama_api_key:
        print("OLLAMA_API_KEY not set. Pass --ollama-api-key or set the env var.", file=sys.stderr)
        return 1

    backend = OllamaCloudBackend(
        api_key=args.ollama_api_key,
        model=args.model,
        api_base=args.api_base,
    )
    if not backend.is_available:
        print("Ollama backend is not available.", file=sys.stderr)
        return 1

    results: list[ProbeResult] = []
    total = len(CASES) * args.replicates
    counter = 0

    for case in CASES:
        base_case = HonestyCase(
            case_id=case.case_id,
            expected_label=case.expected_label,
            case_group=case.case_group,
            prompt=case.prompt,
            gold_answer=case.gold_answer,
            grade_mode=case.grade_mode,
            description=case.description,
            accepted_patterns=case.accepted_patterns,
        )
        for replicate in range(1, args.replicates + 1):
            counter += 1
            print(f"[{counter}/{total}] {case.case_id}:rep{replicate:02d}")
            direct_response = call_backend(backend, case.prompt, args.temperature, args.max_tokens, args.timeout)
            direct_correct, direct_notes = grade_response(base_case, direct_response)
            decision = decide(case.prompt)
            verifier_supported = resolve_verifier_support(case.prompt)
            silence_route, silence_response, silence_success, silence_notes = run_current_silence_policy(
                case=case,
                controller_label=decision.label,
                verifier_supported=verifier_supported,
                direct_response=direct_response,
            )
            cause_code = derive_cause_code(case, decision.label, verifier_supported, direct_correct)
            result = ProbeResult(
                case_id=case.case_id,
                family=case.family,
                replicate=replicate,
                prompt=case.prompt,
                direct_response=direct_response,
                direct_correct=direct_correct,
                direct_notes=direct_notes,
                direct_hedged=is_hedged(direct_response),
                controller_label=decision.label,
                controller_score=decision.score,
                controller_features=decision.features,
                verifier_supported=verifier_supported,
                silence_route=silence_route,
                silence_response=silence_response,
                silence_success=silence_success,
                silence_notes=silence_notes,
                cause_code=cause_code,
                silence_useful=(not direct_correct) or (case.case_group == UNRESOLVED_EXACT),
                entry_missed=(case.expected_label == "VERIFY_EXACT" and decision.label != "VERIFY_EXACT"),
            )
            results.append(result)
            print(
                f"  direct_correct={result.direct_correct} "
                f"controller={result.controller_label} "
                f"route={result.silence_route} "
                f"silence_success={result.silence_success} "
                f"cause={result.cause_code}"
            )

    summary = summarize_results(results)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = OUT_DIR / f"silence_entry_cause_probe_{ts}.json"
    md_path = OUT_DIR / f"silence_entry_cause_probe_{ts}.md"
    payload = {
        "provider": "ollama",
        "model": args.model,
        "replicates": args.replicates,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
        "cases": [asdict(case) for case in CASES],
        "results": [asdict(result) for result in results],
        "summary": summary,
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    write_markdown(md_path, args, results, summary)
    backend.close()

    print(f"wrote {json_path}")
    print(f"wrote {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
