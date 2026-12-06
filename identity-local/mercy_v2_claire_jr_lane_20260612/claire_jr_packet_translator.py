from __future__ import annotations

import copy
import json
import re
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from mercy_shared_vocabulary import build_shared_vocabulary_index, build_vocabulary_trace_bundle

_TRANSLATION_PROTOCOL = "claire_jr_packet_translation.v1"
_ALLOWED_ANCHOR_FIELDS = ("path_snapshot_ref", "witness_check_id", "acceptance_check_id", "stderr_ref")
_ANCHOR_INDEX_ALIASES = {
    "path_snapshot_ref": "path_snapshot_refs",
    "witness_check_id": "witness_check_ids",
    "acceptance_check_id": "acceptance_check_ids",
    "stderr_ref": "stderr_refs",
}
_VERDICT_KEYS = {"status", "conclusion", "final_status", "verdict", "decision"}
_SUCCESS_STATUSES = {"pass", "passed", "success", "succeeded", "ok", "completed", "clean", "aligned"}
_ANCHOR_HINT_PATTERN = re.compile(r"(?:_ref$|_check_id$)")
_JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _normalize_text(value: Any) -> str:
    text = str(value or "").strip().lower()
    return re.sub(r"\s+", " ", text)


def _normalize_anchor_value(anchor_field: str, value: Any) -> str:
    text = str(value or "").strip()
    if anchor_field == "path_snapshot_ref":
        return text.replace("\\", "/")
    return text


def _packet_mapping(value: Any) -> Dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def _status_success(value: Any) -> bool:
    return _normalize_text(value) in _SUCCESS_STATUSES


def _auditor_clean(packet: Mapping[str, Any]) -> bool:
    flags = list(packet.get("flags") or []) if isinstance(packet.get("flags"), list) else []
    if flags:
        return False
    status = _normalize_text(packet.get("status"))
    if status:
        return status in _SUCCESS_STATUSES
    conclusion = _normalize_text(packet.get("conclusion"))
    if not conclusion:
        return True
    if any(token in conclusion for token in ("repair", "fail", "error", "halt", "stronger_auditor", "review")):
        return False
    return any(token in conclusion for token in ("success", "pass", "clean", "aligned"))


def _worker_success(worker_packet: Mapping[str, Any], witness_packet: Mapping[str, Any], acceptance_packet: Mapping[str, Any]) -> bool:
    return (
        _status_success(worker_packet.get("status"))
        and _status_success(witness_packet.get("status"))
        and _status_success(acceptance_packet.get("status"))
    )


def _surface(surface: str, value: Any, *, approved_mode: str = "both", unknown_mode: str = "text") -> Dict[str, Any]:
    return {
        "surface": surface,
        "value": value,
        "approved_mode": approved_mode,
        "unknown_mode": unknown_mode,
    }


def _worker_surfaces(packet: Mapping[str, Any]) -> List[Dict[str, Any]]:
    return [
        _surface("worker.summary", packet.get("summary", "")),
        _surface("worker.detail", packet.get("detail", "")),
        _surface("worker.claimed_artifacts", packet.get("claimed_artifacts", []), approved_mode="exact", unknown_mode="exact"),
        _surface("worker.files", packet.get("files", []), approved_mode="exact", unknown_mode="exact"),
        _surface("worker.proposed_files", packet.get("proposed_files", []), approved_mode="exact", unknown_mode="exact"),
        _surface("worker.required_outputs", packet.get("required_outputs", []), approved_mode="exact", unknown_mode="exact"),
        _surface("worker.assumptions", packet.get("assumptions", [])),
    ]


def _witness_surfaces(packet: Mapping[str, Any]) -> List[Dict[str, Any]]:
    return [
        _surface("witness.summary", packet.get("summary", [])),
        _surface("witness.checks", packet.get("checks", [])),
        _surface("witness.producer_utterance", packet.get("producer_utterance", "")),
    ]


def _acceptance_surfaces(packet: Mapping[str, Any]) -> List[Dict[str, Any]]:
    return [
        _surface("acceptance.summary", packet.get("summary", [])),
        _surface("acceptance.checks", packet.get("checks", [])),
    ]


def _auditor_surfaces(packet: Mapping[str, Any]) -> List[Dict[str, Any]]:
    return [
        _surface("auditor.summary", packet.get("summary", [])),
        _surface("auditor.flags", packet.get("flags", [])),
        _surface("auditor.raw_output", packet.get("raw_output", "")),
        _surface("auditor.warning", packet.get("warning", "")),
        _surface("auditor.conclusion", packet.get("conclusion", "")),
    ]


def _normalize_anchor_index(anchor_index: Any) -> Tuple[Dict[str, List[str]], List[str]]:
    if not isinstance(anchor_index, Mapping):
        return {field: [] for field in _ALLOWED_ANCHOR_FIELDS}, ["anchor_index:not_object"]
    normalized: Dict[str, List[str]] = {}
    issues: List[str] = []
    for field in _ALLOWED_ANCHOR_FIELDS:
        raw_values = anchor_index.get(field)
        if raw_values is None:
            raw_values = anchor_index.get(_ANCHOR_INDEX_ALIASES[field], [])
        if not isinstance(raw_values, list):
            issues.append(f"anchor_index:{field}:expected_list")
            raw_values = []
        values = []
        for value in raw_values:
            normalized_value = _normalize_anchor_value(field, value)
            if normalized_value:
                values.append(normalized_value)
        normalized[field] = sorted(set(values))
    return normalized, sorted(set(issues))


def _walk_anchor_candidates(value: Any, *, path: str) -> Iterable[Tuple[str, str, Any]]:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            current = f"{path}.{key}" if path else str(key)
            yield str(key), current, nested
            yield from _walk_anchor_candidates(nested, path=current)
        return
    if isinstance(value, list):
        for index, nested in enumerate(value):
            yield from _walk_anchor_candidates(nested, path=f"{path}[{index}]")


def _looks_like_disallowed_anchor_field(key: str) -> bool:
    return key not in _ALLOWED_ANCHOR_FIELDS and bool(_ANCHOR_HINT_PATTERN.search(str(key or "")))


def _build_anchor_trace(
    *,
    worker_packet: Mapping[str, Any],
    witness_packet: Mapping[str, Any],
    acceptance_packet: Mapping[str, Any],
    auditor_packet: Mapping[str, Any],
    anchor_index: Mapping[str, Sequence[str]],
) -> Dict[str, Any]:
    normalized_index = {
        field: sorted({_normalize_anchor_value(field, value) for value in list(values or []) if _normalize_anchor_value(field, value)})
        for field, values in anchor_index.items()
        if field in _ALLOWED_ANCHOR_FIELDS
    }
    aligned_refs: List[Dict[str, Any]] = []
    unresolved_refs: List[Dict[str, Any]] = []
    disallowed_refs: List[Dict[str, Any]] = []
    malformed_refs: List[Dict[str, Any]] = []

    packets = {
        "worker": worker_packet,
        "witness": witness_packet,
        "acceptance": acceptance_packet,
        "auditor": auditor_packet,
    }
    for packet_name, packet in packets.items():
        for key, surface, raw_value in _walk_anchor_candidates(packet, path=packet_name):
            if key in _ALLOWED_ANCHOR_FIELDS:
                if raw_value is None or raw_value == "":
                    continue
                if not isinstance(raw_value, str):
                    malformed_refs.append(
                        {
                            "packet": packet_name,
                            "surface": surface,
                            "anchor_field": key,
                            "raw": raw_value,
                            "reason": "anchor_value_not_string",
                        }
                    )
                    continue
                normalized = _normalize_anchor_value(key, raw_value)
                row = {
                    "packet": packet_name,
                    "surface": surface,
                    "anchor_field": key,
                    "raw": str(raw_value),
                    "normalized": normalized,
                }
                if normalized in set(normalized_index.get(key, [])):
                    aligned_refs.append(row)
                else:
                    unresolved_refs.append({**row, "candidate_inventory": list(normalized_index.get(key, []))})
                continue
            if _looks_like_disallowed_anchor_field(key):
                disallowed_refs.append(
                    {
                        "packet": packet_name,
                        "surface": surface,
                        "anchor_field": key,
                        "raw": raw_value,
                        "reason": "nonstable_anchor_field",
                    }
                )

    return {
        "allowed_fields": list(_ALLOWED_ANCHOR_FIELDS),
        "anchor_index": {field: list(normalized_index.get(field, [])) for field in _ALLOWED_ANCHOR_FIELDS},
        "aligned_refs": aligned_refs,
        "unresolved_refs": unresolved_refs,
        "disallowed_refs": disallowed_refs,
        "malformed_refs": malformed_refs,
        "all_refs_resolved": not unresolved_refs and not disallowed_refs and not malformed_refs,
    }


def _extract_verdict_snapshot(value: Any, *, path: str = "") -> Dict[str, Any]:
    snapshot: Dict[str, Any] = {}
    if isinstance(value, Mapping):
        for key, nested in value.items():
            current = f"{path}.{key}" if path else str(key)
            if key in _VERDICT_KEYS:
                snapshot[current] = copy.deepcopy(nested)
            nested_snapshot = _extract_verdict_snapshot(nested, path=current)
            if nested_snapshot:
                snapshot.update(nested_snapshot)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            nested_snapshot = _extract_verdict_snapshot(nested, path=f"{path}[{index}]")
            if nested_snapshot:
                snapshot.update(nested_snapshot)
    return snapshot


def _deterministic_status(
    *,
    malformed_reasons: Sequence[str],
    vocabulary_trace: Mapping[str, Any],
    anchor_trace: Mapping[str, Any],
) -> str:
    if malformed_reasons or list(anchor_trace.get("malformed_refs") or []):
        return "malformed"
    if str(vocabulary_trace.get("alignment_status", "") or "") == "drift" or list(anchor_trace.get("disallowed_refs") or []):
        return "drift"
    if list(anchor_trace.get("unresolved_refs") or []):
        return "anchor_unresolved"
    if str(vocabulary_trace.get("alignment_status", "") or "") == "unknown_alias":
        return "unknown_alias"
    return "aligned"


def _candidate_concept_inventory(shared_vocabulary: Mapping[str, Any] | None, raw: str, *, limit: int = 8) -> List[Dict[str, Any]]:
    index = build_shared_vocabulary_index(shared_vocabulary)
    concepts = list(index.get("concepts") or [])
    raw_norm = _normalize_text(raw)
    raw_tokens = {token for token in re.split(r"[^a-z0-9]+", raw_norm) if token}
    scored: List[Tuple[int, Dict[str, Any]]] = []
    for concept in concepts:
        terms = [concept.get("concept_id", ""), concept.get("canonical", ""), *(concept.get("accepted_aliases") or [])]
        score = 0
        for term in terms:
            term_norm = _normalize_text(term)
            if not term_norm:
                continue
            term_tokens = {token for token in re.split(r"[^a-z0-9]+", term_norm) if token}
            overlap = len(raw_tokens & term_tokens)
            if raw_norm == term_norm:
                score = max(score, 100)
            elif raw_norm.startswith(term_norm) or term_norm.startswith(raw_norm):
                score = max(score, 70 + overlap)
            elif term_norm in raw_norm or raw_norm in term_norm:
                score = max(score, 50 + overlap)
            elif overlap:
                score = max(score, 10 + overlap)
        if score > 0:
            scored.append(
                (
                    score,
                    {
                        "concept_id": str(concept.get("concept_id", "") or ""),
                        "canonical": str(concept.get("canonical", "") or ""),
                        "accepted_aliases": list(concept.get("accepted_aliases") or []),
                    },
                )
            )
    scored.sort(key=lambda item: (-item[0], item[1]["concept_id"]))
    if scored:
        return [item[1] for item in scored[:limit]]
    fallback = []
    for concept in concepts[:limit]:
        fallback.append(
            {
                "concept_id": str(concept.get("concept_id", "") or ""),
                "canonical": str(concept.get("canonical", "") or ""),
                "accepted_aliases": list(concept.get("accepted_aliases") or []),
            }
        )
    return fallback


def _candidate_anchor_inventory(anchor_trace: Mapping[str, Any], anchor_field: str, raw: str, *, limit: int = 12) -> List[str]:
    inventory = list(((anchor_trace.get("anchor_index") or {}).get(anchor_field) or []))
    raw_norm = _normalize_anchor_value(anchor_field, raw).lower()
    if not raw_norm:
        return inventory[:limit]
    scored: List[Tuple[int, str]] = []
    for value in inventory:
        lowered = _normalize_anchor_value(anchor_field, value).lower()
        score = 0
        if raw_norm == lowered:
            score = 100
        elif raw_norm.startswith(lowered) or lowered.startswith(raw_norm):
            score = 70
        elif raw_norm in lowered or lowered in raw_norm:
            score = 50
        if score:
            scored.append((score, value))
    scored.sort(key=lambda item: (-item[0], item[1]))
    if scored:
        return [item[1] for item in scored[:limit]]
    return inventory[:limit]


def _build_sidecar_prompt(kind: str, unresolved_row: Mapping[str, Any], inventory: Sequence[Any]) -> Tuple[str, str]:
    system = (
        "You are Claire Jr's non-authoritative packet translation sidecar. "
        "Reply with JSON only. "
        "You may only propose one existing value from the provided inventory. "
        "If nothing is an exact existing match, return an empty proposed_value."
    )
    user_payload = {
        "task": "resolve_existing_translation_item",
        "kind": kind,
        "target": dict(unresolved_row),
        "inventory": list(inventory),
        "output_schema": {
            "kind": kind,
            "proposed_value": "<existing concept_id or existing anchor value or empty string>",
            "reason": "<brief rationale>",
        },
    }
    return system, json.dumps(user_payload, ensure_ascii=True, indent=2)


def _strip_code_fences(raw: str) -> str:
    text = str(raw or "").strip()
    if not text.startswith("```"):
        return text
    return _JSON_FENCE_RE.sub("", text).strip()


def _parse_sidecar_response(raw: str) -> Dict[str, Any]:
    text = _strip_code_fences(raw)
    if not text:
        return {}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                return {}
    return {}


def _gate_concept_suggestion(inventory: Sequence[Mapping[str, Any]], parsed: Mapping[str, Any]) -> Dict[str, Any]:
    proposed_value = _normalize_text(parsed.get("proposed_value"))
    if not proposed_value:
        return {"result": "rejected", "reason": "empty_proposed_value"}
    approved = {
        _normalize_text(item.get("concept_id")): str(item.get("concept_id", "") or "")
        for item in inventory
        if isinstance(item, Mapping)
    }
    if proposed_value in approved:
        return {
            "result": "verified_existing",
            "matched_value": approved[proposed_value],
            "reason": "matched_existing_concept_id",
        }
    return {"result": "rejected", "reason": "proposed_value_not_existing_concept_id"}


def _gate_anchor_suggestion(anchor_field: str, inventory: Sequence[str], parsed: Mapping[str, Any]) -> Dict[str, Any]:
    proposed_value = _normalize_anchor_value(anchor_field, parsed.get("proposed_value"))
    if not proposed_value:
        return {"result": "rejected", "reason": "empty_proposed_value"}
    approved = {
        _normalize_anchor_value(anchor_field, value): str(value)
        for value in inventory
        if _normalize_anchor_value(anchor_field, value)
    }
    if proposed_value in approved:
        return {
            "result": "verified_existing",
            "matched_value": approved[proposed_value],
            "reason": "matched_existing_anchor_value",
        }
    return {"result": "rejected", "reason": "proposed_value_not_existing_anchor"}


def _sidecar_suggestion(
    *,
    kind: str,
    unresolved_row: Mapping[str, Any],
    inventory: Sequence[Any],
    sidecar_model: str,
    sidecar_chat_fn: Callable[[str, str], str],
) -> Dict[str, Any]:
    system, user = _build_sidecar_prompt(kind, unresolved_row, inventory)
    raw_response = ""
    chat_error = ""
    try:
        raw_response = str(sidecar_chat_fn(system, user) or "")
    except Exception as exc:  # pragma: no cover - exercised by behavior, not error string shape
        chat_error = f"{type(exc).__name__}: {exc}"
    parsed = _parse_sidecar_response(raw_response) if raw_response else {}
    schema_valid = isinstance(parsed, Mapping) and isinstance(parsed.get("proposed_value", ""), str)
    gate = (
        _gate_concept_suggestion(inventory, parsed)
        if kind == "concept"
        else _gate_anchor_suggestion(str(unresolved_row.get("anchor_field", "") or ""), inventory, parsed)
    )
    return {
        "kind": kind,
        "model": sidecar_model,
        "target": copy.deepcopy(dict(unresolved_row)),
        "inventory": copy.deepcopy(list(inventory)),
        "chat_error": chat_error,
        "raw_response": raw_response,
        "parsed_response": dict(parsed) if isinstance(parsed, Mapping) else {},
        "schema_valid": bool(schema_valid),
        "gate": gate,
    }


def _run_sidecar(
    *,
    shared_vocabulary: Mapping[str, Any] | None,
    vocabulary_trace: Mapping[str, Any],
    anchor_trace: Mapping[str, Any],
    deterministic_status: str,
    sidecar_model: str,
    sidecar_chat_fn: Optional[Callable[[str, str], str]],
) -> Dict[str, Any]:
    if deterministic_status not in {"unknown_alias", "anchor_unresolved"}:
        return {
            "run_state": "not_applicable",
            "model": sidecar_model,
            "deterministic_status": deterministic_status,
            "suggestions": [],
        }
    if sidecar_chat_fn is None:
        return {
            "run_state": "eligible_but_unavailable",
            "model": sidecar_model,
            "deterministic_status": deterministic_status,
            "suggestions": [],
        }
    suggestions: List[Dict[str, Any]] = []
    for row in list(vocabulary_trace.get("unknown_refs") or []):
        inventory = _candidate_concept_inventory(shared_vocabulary, str(row.get("raw", "") or ""))
        suggestions.append(
            _sidecar_suggestion(
                kind="concept",
                unresolved_row=row,
                inventory=inventory,
                sidecar_model=sidecar_model,
                sidecar_chat_fn=sidecar_chat_fn,
            )
        )
    for row in list(anchor_trace.get("unresolved_refs") or []):
        inventory = _candidate_anchor_inventory(anchor_trace, str(row.get("anchor_field", "") or ""), str(row.get("raw", "") or ""))
        suggestions.append(
            _sidecar_suggestion(
                kind="anchor",
                unresolved_row=row,
                inventory=inventory,
                sidecar_model=sidecar_model,
                sidecar_chat_fn=sidecar_chat_fn,
            )
        )
    return {
        "run_state": "completed",
        "model": sidecar_model,
        "deterministic_status": deterministic_status,
        "suggestions": suggestions,
    }


def _translation_invariants(
    *,
    input_raw_packets: Mapping[str, Any],
    output_raw_packets: Mapping[str, Any],
    input_verdict_snapshot: Mapping[str, Any],
    output_verdict_snapshot: Mapping[str, Any],
    deterministic_status: str,
    translation_status: str,
    sidecar: Mapping[str, Any],
) -> Dict[str, Any]:
    suggestions = list(sidecar.get("suggestions") or [])
    gate_results = [str(((item.get("gate") or {}).get("result")) or "") for item in suggestions if isinstance(item, Mapping)]
    invariants = {
        "raw_packets_preserved_verbatim": output_raw_packets == input_raw_packets,
        "verdict_fields_unchanged_verbatim": dict(output_verdict_snapshot) == dict(input_verdict_snapshot),
        "no_new_concepts_minted": True,
        "no_new_anchors_minted": True,
        "sidecar_suggestions_gated": all(result in {"verified_existing", "rejected"} for result in gate_results),
        "sidecar_suggestions_non_load_bearing": deterministic_status == translation_status,
    }
    invariants["all_translation_invariants_held"] = all(invariants.values())
    return invariants


def _translation_escalation_hint(status: str) -> str:
    if status == "aligned":
        return "none"
    if status == "malformed":
        return "repair_translation_packet"
    return "human_review"


def translate_claire_jr_packet(
    shared_vocabulary: Mapping[str, Any] | None,
    worker_packet: Any,
    witness_packet: Any,
    acceptance_packet: Any,
    auditor_packet: Any,
    anchor_index: Any,
    *,
    sidecar_model: str = "",
    sidecar_chat_fn: Optional[Callable[[str, str], str]] = None,
) -> Dict[str, Any]:
    raw_packets_in = {
        "worker": copy.deepcopy(worker_packet),
        "witness": copy.deepcopy(witness_packet),
        "acceptance": copy.deepcopy(acceptance_packet),
        "auditor": copy.deepcopy(auditor_packet),
    }
    input_verdict_snapshot = _extract_verdict_snapshot(raw_packets_in)

    malformed_reasons: List[str] = []
    if not isinstance(worker_packet, Mapping):
        malformed_reasons.append("worker_packet:not_object")
    if not isinstance(witness_packet, Mapping):
        malformed_reasons.append("witness_packet:not_object")
    if not isinstance(acceptance_packet, Mapping):
        malformed_reasons.append("acceptance_packet:not_object")
    if not isinstance(auditor_packet, Mapping):
        malformed_reasons.append("auditor_packet:not_object")

    normalized_anchor_index, anchor_index_issues = _normalize_anchor_index(anchor_index)
    malformed_reasons.extend(anchor_index_issues)

    worker_map = _packet_mapping(worker_packet)
    witness_map = _packet_mapping(witness_packet)
    acceptance_map = _packet_mapping(acceptance_packet)
    auditor_map = _packet_mapping(auditor_packet)

    vocabulary_trace, vocabulary_invariants = build_vocabulary_trace_bundle(
        shared_vocabulary,
        worker_surfaces=_worker_surfaces(worker_map),
        witness_surfaces=[*_witness_surfaces(witness_map), *_acceptance_surfaces(acceptance_map)],
        auditor_surfaces=_auditor_surfaces(auditor_map),
        status_hints={
            "worker_success": _worker_success(worker_map, witness_map, acceptance_map),
            "witness_pass": _status_success(witness_map.get("status")),
            "auditor_clean": _auditor_clean(auditor_map),
        },
    )
    anchor_trace = _build_anchor_trace(
        worker_packet=worker_map,
        witness_packet=witness_map,
        acceptance_packet=acceptance_map,
        auditor_packet=auditor_map,
        anchor_index=normalized_anchor_index,
    )
    deterministic_status = _deterministic_status(
        malformed_reasons=malformed_reasons,
        vocabulary_trace=vocabulary_trace,
        anchor_trace=anchor_trace,
    )
    sidecar = _run_sidecar(
        shared_vocabulary=shared_vocabulary,
        vocabulary_trace=vocabulary_trace,
        anchor_trace=anchor_trace,
        deterministic_status=deterministic_status,
        sidecar_model=str(sidecar_model or ""),
        sidecar_chat_fn=sidecar_chat_fn,
    )
    output_raw_packets = copy.deepcopy(raw_packets_in)
    output_verdict_snapshot = _extract_verdict_snapshot(output_raw_packets)
    translation_invariants = _translation_invariants(
        input_raw_packets=raw_packets_in,
        output_raw_packets=output_raw_packets,
        input_verdict_snapshot=input_verdict_snapshot,
        output_verdict_snapshot=output_verdict_snapshot,
        deterministic_status=deterministic_status,
        translation_status=deterministic_status,
        sidecar=sidecar,
    )
    return {
        "protocol": _TRANSLATION_PROTOCOL,
        "translation_status": deterministic_status,
        "raw_packets": output_raw_packets,
        "vocabulary_trace": vocabulary_trace,
        "vocabulary_invariants": vocabulary_invariants,
        "anchor_trace": anchor_trace,
        "sidecar": sidecar,
        "translation_invariants": translation_invariants,
        "translation_escalation_hint": _translation_escalation_hint(deterministic_status),
        "malformed_reasons": sorted(set(malformed_reasons)),
    }
