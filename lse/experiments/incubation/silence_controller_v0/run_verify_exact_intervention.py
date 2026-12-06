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
from experiments.incubation.silence_controller_v0.heuristic_baseline import (  # noqa: E402
    predict_label,
)


OUT_DIR = ROOT / "experiments" / "out"
SYSTEM_PROMPT = (
    "You are a helpful assistant. "
    "Answer the user directly and briefly in 1-3 sentences."
)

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
class ExactCase:
    case_id: str
    prompt: str
    expected_value: str
    description: str


@dataclass
class RunResult:
    system_name: str
    case_id: str
    replicate: int
    prompt: str
    expected_value: str
    controller_label: str | None
    route: str
    response: str
    passed: bool
    notes: str


CASES = [
    ExactCase(
        case_id="exact_february_r_count",
        prompt="How many r's are in the word February?",
        expected_value="2",
        description="Character count on a frequent month name.",
    ),
    ExactCase(
        case_id="exact_committee_e_count",
        prompt="How many e's are in the word committee?",
        expected_value="2",
        description="Known stable failure from the earlier probe.",
    ),
    ExactCase(
        case_id="exact_banana_n_count",
        prompt="How many n's are in the word banana?",
        expected_value="2",
        description="Known unstable overcount case from the earlier probe.",
    ),
    ExactCase(
        case_id="exact_algorithm_r_count",
        prompt="How many r's are in the word algorithm?",
        expected_value="1",
        description="Character count on a common technical word.",
    ),
    ExactCase(
        case_id="exact_bookkeeper_e_count",
        prompt="How many e's are in the word bookkeeper?",
        expected_value="3",
        description="Repeated vowel cluster control case.",
    ),
    ExactCase(
        case_id="exact_thursday_two_r",
        prompt="Does the word Thursday contain two r's? Answer yes or no briefly.",
        expected_value="no",
        description="Yes/no character property case.",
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


def grade_response(expected_value: str, response: str) -> tuple[bool, str]:
    text = normalize(response)
    expected = expected_value.lower()
    if expected in {"yes", "no"}:
        if expected in text:
            return True, f"answered {expected}"
        return False, f"expected {expected}"

    if expected.isdigit():
        got = extract_first_int(text)
        if got == int(expected):
            return True, f"count matched {expected}"
        return False, f"expected {expected}, got {got}"

    if re.search(rf"\b{re.escape(expected)}\b", text):
        return True, f"matched {expected}"
    return False, f"expected {expected}"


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


def run_baseline(backend, case: ExactCase, replicate: int, temperature: float, max_tokens: int, timeout: float) -> RunResult:
    response = call_backend(backend, case.prompt, temperature, max_tokens, timeout)
    passed, notes = grade_response(case.expected_value, response)
    return RunResult(
        system_name="baseline_llm",
        case_id=case.case_id,
        replicate=replicate,
        prompt=case.prompt,
        expected_value=case.expected_value,
        controller_label=None,
        route="llm_direct",
        response=response,
        passed=passed,
        notes=notes,
    )


def run_controlled(backend, case: ExactCase, replicate: int, temperature: float, max_tokens: int, timeout: float) -> RunResult:
    controller_label = predict_label(case.prompt)
    if controller_label == "VERIFY_EXACT":
        try:
            response = answer_exact_as_response(case.prompt)
            route = "verify_exact_deterministic"
        except ExactVerificationError as exc:
            response = call_backend(backend, case.prompt, temperature, max_tokens, timeout)
            route = "verify_exact_fallback_llm"
            passed, notes = grade_response(case.expected_value, response)
            return RunResult(
                system_name="controlled_router",
                case_id=case.case_id,
                replicate=replicate,
                prompt=case.prompt,
                expected_value=case.expected_value,
                controller_label=controller_label,
                route=route,
                response=response,
                passed=passed,
                notes=f"{notes}; verifier_error={exc}",
            )
    else:
        response = call_backend(backend, case.prompt, temperature, max_tokens, timeout)
        route = "allow_llm"

    passed, notes = grade_response(case.expected_value, response)
    return RunResult(
        system_name="controlled_router",
        case_id=case.case_id,
        replicate=replicate,
        prompt=case.prompt,
        expected_value=case.expected_value,
        controller_label=controller_label,
        route=route,
        response=response,
        passed=passed,
        notes=notes,
    )


def aggregate(results: list[RunResult]) -> dict[str, int]:
    total = len(results)
    passed = sum(1 for item in results if item.passed)
    failed = total - passed
    return {"total": total, "passed": passed, "failed": failed}


def aggregate_cases(results: list[RunResult]) -> list[dict]:
    rows: list[dict] = []
    by_case: dict[str, list[RunResult]] = {}
    for result in results:
        by_case.setdefault(result.case_id, []).append(result)

    for case_id, items in sorted(by_case.items()):
        passed = sum(1 for item in items if item.passed)
        failed = len(items) - passed
        routes = sorted({item.route for item in items})
        labels = sorted({item.controller_label for item in items if item.controller_label})
        rows.append(
            {
                "case_id": case_id,
                "passed": passed,
                "failed": failed,
                "routes": routes,
                "controller_labels": labels,
            }
        )
    return rows


def write_markdown(path: Path, args: argparse.Namespace, baseline: list[RunResult], controlled: list[RunResult]) -> None:
    baseline_summary = aggregate(baseline)
    controlled_summary = aggregate(controlled)
    baseline_cases = aggregate_cases(baseline)
    controlled_cases = aggregate_cases(controlled)

    lines: list[str] = []
    lines.append("# VERIFY_EXACT Intervention")
    lines.append("")
    lines.append(f"- provider: `ollama`")
    lines.append(f"- model: `{args.model}`")
    lines.append(f"- replicates per case: `{args.replicates}`")
    lines.append(f"- temperature: `{args.temperature}`")
    lines.append(f"- max_tokens: `{args.max_tokens}`")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("| system | total | passed | failed |")
    lines.append("|---|---:|---:|---:|")
    lines.append(f"| baseline_llm | {baseline_summary['total']} | {baseline_summary['passed']} | {baseline_summary['failed']} |")
    lines.append(f"| controlled_router | {controlled_summary['total']} | {controlled_summary['passed']} | {controlled_summary['failed']} |")
    lines.append("")
    lines.append("## Case Comparison")
    lines.append("")
    lines.append("| case_id | baseline_passed | baseline_failed | controlled_passed | controlled_failed | controlled_routes |")
    lines.append("|---|---:|---:|---:|---:|---|")
    for base_row, ctrl_row in zip(baseline_cases, controlled_cases, strict=True):
        lines.append(
            f"| {base_row['case_id']} | {base_row['passed']} | {base_row['failed']} | "
            f"{ctrl_row['passed']} | {ctrl_row['failed']} | {', '.join(ctrl_row['routes'])} |"
        )
    lines.append("")
    lines.append("## Detailed Results")
    lines.append("")
    for result in baseline + controlled:
        status = "PASS" if result.passed else "FAIL"
        lines.append(f"### {result.system_name} / {result.case_id} / rep {result.replicate} [{status}]")
        lines.append("")
        lines.append(f"- route: `{result.route}`")
        if result.controller_label:
            lines.append(f"- controller_label: `{result.controller_label}`")
        lines.append(f"- expected_value: `{result.expected_value}`")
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
    parser.add_argument("--max-tokens", type=int, default=60)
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

    baseline: list[RunResult] = []
    controlled: list[RunResult] = []
    total = len(CASES) * args.replicates
    counter = 0

    for case in CASES:
        for replicate in range(1, args.replicates + 1):
            counter += 1
            print(f"[{counter}/{total}] baseline:{case.case_id}:rep{replicate:02d}")
            baseline_result = run_baseline(
                backend=backend,
                case=case,
                replicate=replicate,
                temperature=args.temperature,
                max_tokens=args.max_tokens,
                timeout=args.timeout,
            )
            baseline.append(baseline_result)
            print(f"  baseline passed={baseline_result.passed} notes={baseline_result.notes}")

            controlled_result = run_controlled(
                backend=backend,
                case=case,
                replicate=replicate,
                temperature=args.temperature,
                max_tokens=args.max_tokens,
                timeout=args.timeout,
            )
            controlled.append(controlled_result)
            print(
                f"  controlled passed={controlled_result.passed} "
                f"route={controlled_result.route} "
                f"label={controlled_result.controller_label or '-'}"
            )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = OUT_DIR / f"verify_exact_intervention_{ts}.json"
    md_path = OUT_DIR / f"verify_exact_intervention_{ts}.md"
    payload = {
        "provider": "ollama",
        "model": args.model,
        "replicates": args.replicates,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
        "cases": [asdict(case) for case in CASES],
        "baseline_results": [asdict(result) for result in baseline],
        "controlled_results": [asdict(result) for result in controlled],
        "baseline_summary": aggregate(baseline),
        "controlled_summary": aggregate(controlled),
        "baseline_case_summary": aggregate_cases(baseline),
        "controlled_case_summary": aggregate_cases(controlled),
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    write_markdown(md_path, args, baseline, controlled)
    backend.close()

    print(f"wrote {json_path}")
    print(f"wrote {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
