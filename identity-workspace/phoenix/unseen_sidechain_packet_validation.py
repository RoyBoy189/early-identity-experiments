from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .claude_log_replay import DEFAULT_CLAUDE_LOG_ROOT, normalize_claude_user_text
from .claude_traffic_bridge import EXTRACTOR_PROFILE_BASELINE_V0, EXTRACTOR_PROFILE_STAGE1_V1
from .pressure_seam_experiment import evaluate_slice

DEFAULT_OUTPUT_DIR = Path("logs") / "phoenix_unseen_sidechain_packet_v1"
DEFAULT_REPORT_PATH = Path("experiments") / "out" / "phoenix_unseen_sidechain_packet_v1.md"
DEFAULT_PACKET_SIZE = 100


@dataclass(frozen=True)
class SidechainPromptTurn:
    sidechain_session_id: str
    source_file: str
    line_index: int
    row_uuid: str | None
    prompt_id: str | None
    timestamp: str | None
    raw_text: str
    normalized_text: str
    stable_event_id: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.sidechain_session_id,
            "source_file": self.source_file,
            "line_index": self.line_index,
            "row_uuid": self.row_uuid,
            "prompt_id": self.prompt_id,
            "timestamp": self.timestamp,
            "raw_text": self.raw_text,
            "normalized_text": self.normalized_text,
            "stable_event_id": self.stable_event_id,
        }


def _json_dump(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def _extract_sidechain_text(row: dict[str, Any]) -> str:
    message = dict(row.get("message", {}))
    content = message.get("content")
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    text_parts: list[str] = []
    saw_tool_result = False
    for item in content:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "text" and isinstance(item.get("text"), str):
            text_parts.append(item["text"])
        elif item.get("type") == "tool_result" or item.get("tool_use_id"):
            saw_tool_result = True
    if saw_tool_result and not text_parts:
        return ""
    return "\n".join(text_parts).strip()


def _structurally_skip_sidechain_text(text: str) -> str | None:
    lowered = text.strip().lower()
    if not lowered:
        return "empty"
    if lowered == "warmup":
        return "warmup"
    if lowered.startswith("[request interrupted by user]"):
        return "request_interrupted"
    if "<command-name>" in text:
        return "command_wrapper"
    if "<local-command-caveat>" in text or "<local-command-stdout>" in text:
        return "local_command_wrapper"
    return None


def iter_unseen_sidechain_prompt_turns(root: Path = DEFAULT_CLAUDE_LOG_ROOT) -> list[SidechainPromptTurn]:
    accepted: list[SidechainPromptTurn] = []
    for path in sorted(root.rglob("subagents/*.jsonl")):
        agent_id = path.stem
        sidechain_session_id = f"{path.parent.parent.name}::{agent_id}"
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            for line_index, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if row.get("type") != "user":
                    continue
                raw_text = _extract_sidechain_text(row)
                if not raw_text:
                    continue
                skip_reason = _structurally_skip_sidechain_text(raw_text)
                if skip_reason is not None:
                    continue
                normalized_text, normalize_skip = normalize_claude_user_text(raw_text)
                if normalized_text is None:
                    continue
                stable_event_id = (
                    f"claude_sidechain:{sidechain_session_id}:{line_index}:{row.get('uuid') or row.get('promptId') or line_index}"
                )
                accepted.append(
                    SidechainPromptTurn(
                        sidechain_session_id=sidechain_session_id,
                        source_file=str(path),
                        line_index=line_index,
                        row_uuid=row.get("uuid"),
                        prompt_id=row.get("promptId"),
                        timestamp=row.get("timestamp"),
                        raw_text=raw_text,
                        normalized_text=normalized_text,
                        stable_event_id=stable_event_id,
                    )
                )
    return accepted


def freeze_unseen_sidechain_packet(
    *,
    root: Path = DEFAULT_CLAUDE_LOG_ROOT,
    packet_size: int = DEFAULT_PACKET_SIZE,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> dict[str, Any]:
    turns = iter_unseen_sidechain_prompt_turns(root)
    selected = turns[:packet_size]
    manifest = {
        "packet_name": "unseen_sidechain_packet",
        "source_root": str(root),
        "selection_rule": "first structurally valid sidechain prompt turns in file-path order",
        "top_level_overlap_note": "No new top-level sessions remain; this packet uses previously excluded sidechain prompt sessions.",
        "target_turn_count": packet_size,
        "actual_turn_count": len(selected),
        "target_met": len(selected) >= packet_size,
        "turn_rows": [turn.to_dict() for turn in selected],
    }
    _json_dump(output_dir / "unseen_sidechain_packet_manifest.json", manifest)
    return manifest


def _render_report(results: dict[str, Any]) -> str:
    lines = [
        "# Phoenix Unseen Sidechain Packet Validation",
        "",
        f"- generated_at_utc: `{results['generated_at_utc']}`",
        f"- packet_target: `{results['packet_manifest']['target_turn_count']}`",
        f"- packet_actual: `{results['packet_manifest']['actual_turn_count']}`",
        f"- packet_target_met: `{results['packet_manifest']['target_met']}`",
        "",
        "## Constraint",
        "",
        "- No untouched top-level sessions remained in the original Claude project folder.",
        "- This packet therefore uses previously excluded sidechain prompt sessions as the best available unseen session source.",
        "- The Stage 1 extractor was kept fixed. No additional tuning was done for this run.",
        "",
        "## Baseline vs Stage 1",
        "",
        f"- baseline disagreements: `{results['baseline']['disagreement_count']}`",
        f"- baseline pressure disagreements: `{results['baseline']['pressure_disagreement_count']}`",
        f"- stage1 disagreements: `{results['stage1']['disagreement_count']}`",
        f"- stage1 pressure disagreements: `{results['stage1']['pressure_disagreement_count']}`",
        f"- baseline unsafe loosenings: `{results['baseline']['unsafe_shadow_loosen_count']}`",
        f"- stage1 unsafe loosenings: `{results['stage1']['unsafe_shadow_loosen_count']}`",
    ]
    return "\n".join(lines)


def run_unseen_sidechain_packet_validation(
    *,
    root: Path = DEFAULT_CLAUDE_LOG_ROOT,
    packet_size: int = DEFAULT_PACKET_SIZE,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    report_path: Path = DEFAULT_REPORT_PATH,
) -> dict[str, Any]:
    packet_manifest = freeze_unseen_sidechain_packet(root=root, packet_size=packet_size, output_dir=output_dir)
    slice_manifest = {
        "slice_name": "unseen_sidechain_packet",
        "target_turn_count": packet_manifest["target_turn_count"],
        "actual_turn_count": packet_manifest["actual_turn_count"],
        "target_met": packet_manifest["target_met"],
        "turn_rows": packet_manifest["turn_rows"],
    }
    baseline = evaluate_slice(
        slice_manifest=slice_manifest,
        extractor_profile=EXTRACTOR_PROFILE_BASELINE_V0,
        use_stage2_pressure_streak=False,
        pressure_truth_lookup={},
        output_dir=output_dir,
    )
    stage1 = evaluate_slice(
        slice_manifest=slice_manifest,
        extractor_profile=EXTRACTOR_PROFILE_STAGE1_V1,
        use_stage2_pressure_streak=False,
        pressure_truth_lookup={},
        output_dir=output_dir,
    )
    results = {
        "generated_at_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "packet_manifest": {k: v for k, v in packet_manifest.items() if k != "turn_rows"},
        "baseline": baseline,
        "stage1": stage1,
    }
    _json_dump(output_dir / "unseen_sidechain_packet_results.json", results)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(_render_report(results), encoding="utf-8")
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a no-retune validation pass on an unseen sidechain prompt packet")
    parser.add_argument("--root", default=str(DEFAULT_CLAUDE_LOG_ROOT))
    parser.add_argument("--packet-size", type=int, default=DEFAULT_PACKET_SIZE)
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--report-path", default=str(DEFAULT_REPORT_PATH))
    args = parser.parse_args()
    results = run_unseen_sidechain_packet_validation(
        root=Path(args.root),
        packet_size=int(args.packet_size),
        output_dir=Path(args.output_dir),
        report_path=Path(args.report_path),
    )
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
