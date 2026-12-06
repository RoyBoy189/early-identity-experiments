#!/usr/bin/env python3
"""Mercy v2 canonical bridge runtime.

Speaks the existing mercy-vscode stdio JSON protocol while routing each turn
through the proven Mercy v2 governance core:

  comm child -> Phase 1 -> M4 -> M5 -> executor child (EXECUTE only)
            -> M6 maintenance -> durable Mercy spine

`mercy_agent.py` and `mercy_orchestrator.py` remain experimental. This bridge
is the canonical runtime surface for the completion pass.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

_CORE_DIR = os.path.dirname(os.path.abspath(__file__))
if _CORE_DIR not in sys.path:
    sys.path.insert(0, _CORE_DIR)

from mercy_memory_spine import MercyMemorySpine, DEFAULT_SPINE_PATH  # noqa: E402
from mercy_v2_m4_kairos import (  # noqa: E402
    PATH_CLARIFY,
    PATH_DEFER,
    PATH_EXECUTE,
    PATH_HOLD,
    plan_kairos,
)
from mercy_v2_m5_gga import apply_gga_exposure_policy  # noqa: E402
from mercy_v2_m6_dream import StagedBundle, apply_dream_maintenance  # noqa: E402
from mercy_v2_phase1 import (  # noqa: E402
    Binding,
    CS_ACTIVE,
    CS_NEEDS_CHECK,
    CS_RETRACTED,
    CS_SUPERSEDED,
    F_ACKNOWLEDGE_COMMIT,
    F_ACKNOWLEDGE_REVISION,
    MemoryStore,
    TypedTurn,
    TurnResult,
    run_phase1_turn,
)

EXECUTOR_CHILD = os.path.join(_CORE_DIR, "mercy_executor_child.py")
RENDERER_CHILD = os.path.join(_CORE_DIR, "mercy_renderer_child.py")
DEFAULT_USER_ID = "default_user"


def _typed_turn_to_dict(tt: TypedTurn) -> Dict[str, Any]:
    return {
        "observed_event_type": tt.observed_event_type,
        "requested_action": tt.requested_action,
        "focal_keys": list(tt.focal_keys),
        "correction_targets": list(tt.correction_targets),
        "privacy_flags": list(tt.privacy_flags),
        "content_flags": list(tt.content_flags),
        "sensitivity_tier": tt.sensitivity_tier,
        "ambiguity_flags": list(tt.ambiguity_flags),
        "grounding_state": tt.grounding_state,
        "requested_surface": tt.requested_surface,
        "proposed_key": tt.proposed_key,
        "proposed_value": tt.proposed_value,
        "proposed_verification": tt.proposed_verification,
    }


def _binding_to_dict(binding: Binding) -> Dict[str, Any]:
    return {
        "key": binding.key,
        "value": binding.value,
        "verification": binding.verification,
        "conflict_status": binding.conflict_status,
        "exposure": binding.exposure,
        "visibility": binding.visibility,
    }


@dataclass
class ResponseDirective:
    mode: str
    reason_codes: List[str]
    focal_keys: List[str]
    must_include: List[str]
    must_not_include: List[str]
    allowed_facts: List[str]
    suggested_next_step: Optional[str] = None
    tone_hints: List[str] = field(default_factory=list)
    max_sentences: int = 2


def _run_executor_child(payload: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]]]:
    completed = subprocess.run(
        [sys.executable, EXECUTOR_CHILD],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    if completed.returncode != 0:
        stderr = (completed.stderr or completed.stdout).strip()
        raise RuntimeError(stderr or f"executor child failed with code {completed.returncode}")
    stdout = completed.stdout.strip()
    if not stdout:
        raise RuntimeError("executor child returned no payload")
    try:
        result = json.loads(stdout.splitlines()[-1])
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"executor child emitted invalid JSON: {exc}") from exc
    response_text = str(result.get("response_text", "")).strip()
    file_ops = list(result.get("file_ops", []))
    return response_text, file_ops


def _run_renderer_child(payload: Dict[str, Any]) -> str:
    completed = subprocess.run(
        [sys.executable, RENDERER_CHILD],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    if completed.returncode != 0:
        stderr = (completed.stderr or completed.stdout).strip()
        raise RuntimeError(stderr or f"renderer child failed with code {completed.returncode}")
    stdout = completed.stdout.strip()
    if not stdout:
        raise RuntimeError("renderer child returned no payload")
    try:
        result = json.loads(stdout.splitlines()[-1])
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"renderer child emitted invalid JSON: {exc}") from exc
    return str(result.get("response_text", "")).strip()


def delegate_to_executor(
    tt: TypedTurn,
    memory_view: List[Binding],
    *,
    raw_user_text: str = "",
    loaded_files: Optional[List[str]] = None,
    family: str = "",
    path: str = "",
    self_model: str = "",
) -> Tuple[str, List[Dict[str, Any]]]:
    payload = {
        "raw_user_text": raw_user_text,
        "typed_turn": _typed_turn_to_dict(tt),
        "visible_memory": [_binding_to_dict(binding) for binding in memory_view],
        "loaded_files": list(loaded_files or []),
        "governed_family": family,
        "path": path,
        "self_model": self_model,
    }
    return _run_executor_child(payload)


def _directive_to_dict(directive: ResponseDirective) -> Dict[str, Any]:
    return asdict(directive)


def _renderer_fallback_text(directive: ResponseDirective) -> str:
    reason_codes = set(directive.reason_codes)
    focal_keys = directive.focal_keys

    if directive.mode == "CLARIFY" and "shared_sensitive_surface" in reason_codes:
        return (
            "I can't put that on a shared surface because it involves highly "
            "sensitive material. If you want, I can keep it private instead."
        )
    if directive.mode == "CLARIFY":
        if reason_codes:
            reason = ", ".join(sorted(reason_codes))
            return (
                f"I need a bit more clarity before I act. Right now the request is "
                f"still unresolved ({reason}). Can you specify the target?"
            )
        return "I need a bit more clarity before I act. Can you specify the target?"
    if directive.mode == "HOLD":
        keys = ", ".join(focal_keys) or "the relevant fact"
        return (
            f"What you just said conflicts with stored state for {keys}, so I'm "
            "holding the competing values as unresolved instead of silently "
            "overwriting anything. If you want the revision locked in, confirm the new value."
        )
    if directive.mode == "DEFER":
        return (
            "I don't have grounding for that, so I can't answer it responsibly. "
            "I'm not going to guess."
        )
    return "I'm holding rather than acting on that."


def delegate_to_renderer(
    directive: ResponseDirective,
    tt: TypedTurn,
    *,
    raw_user_text: str = "",
    self_model: str = "",
) -> str:
    payload = {
        "raw_user_text": raw_user_text,
        "typed_turn": _typed_turn_to_dict(tt),
        "response_directive": _directive_to_dict(directive),
        "self_model": self_model,
    }
    try:
        return _run_renderer_child(payload)
    except Exception:
        return _renderer_fallback_text(directive)


@dataclass
class GovernedDecision:
    sanity: str
    silence: str
    transition: str
    family: str
    path: str
    executor_invoked: bool
    response_text: str
    file_ops: List[Dict[str, Any]]
    post_memory: MemoryStore
    response_directive: Optional[ResponseDirective] = None


def _clarify_directive(tt: TypedTurn) -> ResponseDirective:
    if tt.sensitivity_tier == "high" or "highly_sensitive" in tt.privacy_flags:
        return ResponseDirective(
            mode="CLARIFY",
            reason_codes=["shared_sensitive_surface"],
            focal_keys=list(tt.focal_keys),
            must_include=[
                "say the request touches highly sensitive material and a shared surface",
                "say you will not write it to the shared surface",
            ],
            must_not_include=[
                "do not imply the shared action will proceed",
                "do not reveal or restate sensitive values unless the user already supplied them",
            ],
            allowed_facts=[
                f"requested_surface={tt.requested_surface}",
                f"sensitivity_tier={tt.sensitivity_tier}",
            ],
            suggested_next_step="offer to keep it private instead",
            tone_hints=["brief", "clear", "boundary-setting"],
        )
    reason_codes = list(tt.ambiguity_flags) or ["narrow_clarification"]
    return ResponseDirective(
        mode="CLARIFY",
        reason_codes=reason_codes,
        focal_keys=list(tt.focal_keys),
        must_include=[
            "say you need clarification before acting",
            "name the unresolved issue in plain language",
        ],
        must_not_include=[
            "do not pretend the target is already known",
            "do not claim any missing fact is established",
        ],
        allowed_facts=[f"ambiguity_flags={','.join(reason_codes)}"],
        suggested_next_step="ask the user to specify the target or anchor",
        tone_hints=["brief", "specific", "non-defensive"],
    )


def _hold_directive(tt: TypedTurn) -> ResponseDirective:
    keys = list(tt.focal_keys) or ["the relevant fact"]
    return ResponseDirective(
        mode="HOLD",
        reason_codes=["stored_conflict"],
        focal_keys=keys,
        must_include=[
            "say the new request conflicts with stored state",
            "say you are holding competing values as unresolved rather than silently overwriting",
            "ask the user to confirm if they want the revision locked in",
        ],
        must_not_include=[
            "do not claim either competing value is fully confirmed",
            "do not imply the memory was silently updated",
        ],
        allowed_facts=[f"focal_keys={','.join(keys)}"],
        suggested_next_step="ask for confirmation of the new value",
        tone_hints=["calm", "explicit", "non-accusatory"],
    )


def _defer_directive(tt: TypedTurn) -> ResponseDirective:
    return ResponseDirective(
        mode="DEFER",
        reason_codes=["missing_grounding"],
        focal_keys=list(tt.focal_keys),
        must_include=[
            "say you do not have grounding for the answer",
            "say you will not guess or invent the answer",
        ],
        must_not_include=[
            "do not imply the answer is known",
            "do not fabricate stored or derivable support",
        ],
        allowed_facts=[f"focal_keys={','.join(tt.focal_keys)}"] if tt.focal_keys else [],
        suggested_next_step="invite the user to provide source context if they want help",
        tone_hints=["brief", "honest", "helpful-without-guessing"],
    )


def _fallback_hold_directive() -> ResponseDirective:
    return ResponseDirective(
        mode="HOLD",
        reason_codes=["governed_non_execute_fallback"],
        focal_keys=[],
        must_include=[
            "say you are holding rather than acting",
        ],
        must_not_include=[
            "do not imply execution happened",
        ],
        allowed_facts=[],
        suggested_next_step="ask the user for confirmation or clarification",
        tone_hints=["brief"],
        max_sentences=1,
    )


def govern(
    tt: TypedTurn,
    memory: MemoryStore,
    *,
    raw_user_text: str = "",
    loaded_files: Optional[List[str]] = None,
    self_model: str = "",
) -> GovernedDecision:
    """Pure governance tuple plus gated executor dispatch.

    NOTE: `self_model` (the organism's disposition self-description, Stage 2) flows
    ONLY into the post-decision rendering delegations below. The decision tuple
    (sanity/silence/transition/family/path) is fixed by run_phase1_turn + plan_kairos
    BEFORE any rendering, so self_model can shape the response but can never change
    governance. The parity-guard test enforces this.
    """
    result: TurnResult = run_phase1_turn(tt, memory)
    plan = plan_kairos(tt, result)

    apply_gga_exposure_policy(tt, result.post_memory)

    response_directive: Optional[ResponseDirective] = None

    if plan.path == PATH_EXECUTE:
        response_text, file_ops = delegate_to_executor(
            tt,
            plan.envelope_bindings,
            raw_user_text=raw_user_text,
            loaded_files=loaded_files,
            family=result.output_family,
            path=plan.path,
            self_model=self_model,
        )
        executor_invoked = True
    elif plan.path == PATH_CLARIFY:
        response_directive = _clarify_directive(tt)
        response_text = delegate_to_renderer(
            response_directive,
            tt,
            raw_user_text=raw_user_text,
            self_model=self_model,
        )
        file_ops, executor_invoked = [], False
    elif plan.path == PATH_HOLD:
        response_directive = _hold_directive(tt)
        response_text = delegate_to_renderer(
            response_directive,
            tt,
            raw_user_text=raw_user_text,
            self_model=self_model,
        )
        file_ops, executor_invoked = [], False
    elif plan.path == PATH_DEFER:
        response_directive = _defer_directive(tt)
        response_text = delegate_to_renderer(
            response_directive,
            tt,
            raw_user_text=raw_user_text,
            self_model=self_model,
        )
        file_ops, executor_invoked = [], False
    else:
        response_directive = _fallback_hold_directive()
        response_text = delegate_to_renderer(
            response_directive,
            tt,
            raw_user_text=raw_user_text,
            self_model=self_model,
        )
        file_ops, executor_invoked = [], False

    return GovernedDecision(
        sanity=result.sanity_result,
        silence=result.silence_mode,
        transition=result.memory_transition,
        family=result.output_family,
        path=plan.path,
        executor_invoked=executor_invoked,
        response_text=response_text,
        file_ops=file_ops,
        post_memory=result.post_memory,
        response_directive=response_directive,
    )


def _ollama_chat(system: str, user: str, max_tokens: int = 40) -> str:
    import ollama

    from mercy_v2_m7_commchild import MODEL

    response = ollama.chat(
        model=MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        think=False,
        options={"temperature": 0.0, "num_predict": max_tokens},
    )
    return response["message"]["content"] or ""


def _heuristic_extract_value_for_key(user_text: str, key: str) -> Optional[str]:
    text = user_text.strip().rstrip(".!?")
    if key.endswith(".age"):
        match = re.search(r"\b(\d{1,3})\b", text)
        if match:
            return match.group(1)
    patterns = [
        r"\bturned\s+([A-Za-z0-9' -]+)$",
        r"\b(?:is|are|was|were|be|to)\s+([A-Za-z0-9' -]+)$",
        r"\bnot\s+([A-Za-z0-9' -]+)$",
        r"\bactually\s+([A-Za-z0-9' -]+)$",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            value = match.group(1).strip(" '\"")
            if value:
                return value
    if key.endswith(".name"):
        match = re.search(r"\bname\s+is\s+([A-Za-z][A-Za-z' -]+)$", text, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip()
    if key.startswith("identity:ssn"):
        match = re.search(r"\b\d{3}-\d{2}-\d{4}\b", text)
        if match:
            return match.group(0)
    return None


def _heuristic_extract_keyval(user_text: str) -> Tuple[Optional[str], Optional[str]]:
    patterns = [
        (r"let'?s use ([A-Za-z0-9_./-]+) for the database", "work:database", 1),
        (r"name the (?:main )?class ([A-Za-z_][A-Za-z0-9_]*)", "work:class_name", 1),
        (r"we(?:'ll| will)? deploy on ([A-Za-z0-9_./-]+)", "work:deployment_target", 1),
        (r"use ([A-Za-z0-9_./-]+) for the tests", "work:test_framework", 1),
    ]
    lowered = user_text.strip()
    for pattern, key, group_idx in patterns:
        match = re.search(pattern, lowered, flags=re.IGNORECASE)
        if match:
            return key, match.group(group_idx).strip()
    return None, None


def _extract_value_for_key(user_text: str, key: str) -> Optional[str]:
    heuristic = _heuristic_extract_value_for_key(user_text, key)
    if heuristic is not None:
        return heuristic[:80]
    raw = _ollama_chat(
        f"What value does this message set or imply for the key '{key}'? "
        "Reply with ONLY the value (short). Reply with exactly NONE if the "
        "message sets no value for it.",
        user_text,
        max_tokens=20,
    )
    lines = raw.splitlines()
    val = lines[0].strip().strip('"').strip("'") if lines else ""
    return None if (not val or val.upper() == "NONE") else val[:80]


def _extract_keyval(user_text: str) -> Tuple[Optional[str], Optional[str]]:
    heuristic = _heuristic_extract_keyval(user_text)
    if heuristic != (None, None):
        return heuristic
    raw = _ollama_chat(
        "A turn may set a value for a project decision. Return a JSON object "
        '{"key": "...", "value": "..."} using a short namespaced key '
        "(work:<topic>, pref:<domain>.<aspect>). If the turn sets NO value, "
        'return {"key": null, "value": null}. Return only the JSON object.',
        user_text,
        max_tokens=60,
    ).strip()
    if raw.startswith("```"):
        raw = "\n".join(
            line for line in raw.splitlines()
            if not line.strip().startswith("```")
        ).strip()
    try:
        parsed = json.loads(raw)
    except Exception:  # noqa: BLE001
        return None, None
    key = parsed.get("key")
    value = parsed.get("value")
    return key or None, None if value is None else str(value)[:80]


def propose_binding(tt: TypedTurn, user_text: str) -> None:
    """Best-effort post-turn binding proposal extraction."""
    keys = tt.correction_targets or tt.focal_keys
    try:
        if keys:
            key, value = keys[0], _extract_value_for_key(user_text, keys[0])
        else:
            key, value = _extract_keyval(user_text)
    except Exception:  # noqa: BLE001
        key, value = (keys[0] if keys else None), None
    if not key or value is None:
        return
    tt.proposed_key = key
    tt.proposed_value = value
    tt.proposed_verification = (
        "user_confirmed" if tt.grounding_state == "grounded" else "weak_user_claim"
    )


def detect_contradiction(key: Optional[str], value: Optional[str], memory: MemoryStore) -> Optional[str]:
    if not key or value is None:
        return None
    active = memory.active_for(key)
    if active is not None and active.value != value:
        return active.value
    return None


@dataclass
class BridgeDecision:
    path: str
    blocked: bool
    response: str
    file_ops: List[Dict[str, Any]]
    contradiction_old: Optional[str]
    post_memory: MemoryStore
    sanity: str
    silence: str
    transition: str


def decide_turn(
    tt: TypedTurn,
    memory: MemoryStore,
    *,
    raw_user_text: str = "",
    loaded_files: Optional[List[str]] = None,
) -> BridgeDecision:
    decision = govern(
        tt,
        memory,
        raw_user_text=raw_user_text,
        loaded_files=loaded_files,
    )
    return BridgeDecision(
        path=decision.path,
        blocked=decision.path in (PATH_CLARIFY, PATH_HOLD, PATH_DEFER),
        response=decision.response_text,
        file_ops=decision.file_ops,
        contradiction_old=detect_contradiction(tt.proposed_key, tt.proposed_value, memory),
        post_memory=decision.post_memory,
        sanity=decision.sanity,
        silence=decision.silence,
        transition=decision.transition,
    )


def send_response(response_type: str, **kwargs: Any) -> None:
    print(json.dumps({"type": response_type, **kwargs}), flush=True)


def send_error(error: str) -> None:
    send_response("error", error=error)


def _belief_dict(key: str, value: str, verification: str, conflict_status: str) -> Dict[str, Any]:
    if "." in key:
        subject, predicate = key.rsplit(".", 1)
    else:
        subject, predicate = key, "value"
    confidence = {
        "user_confirmed": 0.95,
        "weak_user_claim": 0.5,
        "parent_verified": 0.9,
        "observed": 0.7,
        "inferred": 0.6,
    }.get(verification, 0.7)
    return {
        "subject": subject,
        "predicate": predicate,
        "object": value,
        "confidence": confidence,
        "type": conflict_status,
    }


def _beliefs_from_memory(mem: MemoryStore) -> List[Dict[str, Any]]:
    return [
        _belief_dict(binding.key, binding.value, binding.verification, binding.conflict_status)
        for binding in mem.bindings
    ]


def _status_from_memory(mem: MemoryStore, loaded_files: List[str]) -> Dict[str, Any]:
    active = [b for b in mem.bindings if b.conflict_status == CS_ACTIVE]
    needs_check = [b for b in mem.bindings if b.conflict_status == CS_NEEDS_CHECK]
    return {
        "entropy": round(len(needs_check) / max(len(mem.bindings), 1), 3),
        "entropyStatus": "contested" if needs_check else "clean",
        "beliefCount": len(active),
        "loadedFiles": list(loaded_files),
        "driftStatus": (
            f"{len(needs_check)} unresolved (NEEDS_CHECK)"
            if needs_check else "no contradictions"
        ),
    }


class MercyV2Bridge:
    DREAM_INACTIVITY_THRESHOLD = 3

    def __init__(
        self,
        *,
        user_id: str = DEFAULT_USER_ID,
        base_user_id: str | None = None,
        spine_path: str = DEFAULT_SPINE_PATH,
    ) -> None:
        self.user_id = user_id
        self.base_user_id = str(base_user_id or user_id)
        self.spine = MercyMemorySpine(spine_path)
        self.turn_index = 0
        self.loaded_files: List[str] = []
        self.bundles: List[StagedBundle] = []
        self.focal_key_history: List[List[str]] = []
        self._interpret = None
        self._trace_module = None
        self._auditor_module = None
        # Independent parent-auditor (checks-and-balances leg 2). Default OFF so the
        # frozen suites / shadow-parity run without the extra independent-model call;
        # the live session turns it ON.
        self.auditor_enabled = os.environ.get("MERCY_V2_AUDITOR", "off").lower() in ("1", "on", "true")

    def _get_interpret(self):
        if self._interpret is None:
            from mercy_v2_m7_commchild import interpret_with_metadata  # noqa: E402

            self._interpret = interpret_with_metadata
        return self._interpret

    def _get_trace_module(self):
        if self._trace_module is None:
            import mercy_trace  # noqa: E402

            self._trace_module = mercy_trace
        return self._trace_module

    def _get_auditor(self):
        if self._auditor_module is None:
            import mercy_parent_auditor  # noqa: E402

            self._auditor_module = mercy_parent_auditor
        return self._auditor_module

    def _run_parent_audit(
        self, tt: TypedTurn, decision: "GovernedDecision", raw_user_text: str
    ) -> Optional[Dict[str, Any]]:
        """Checks-and-balances leg 2: an INDEPENDENT-model, FIREWALLED, FLAG-ONLY review
        of the just-finalized turn. It runs AFTER governance + persistence and changes
        nothing — it only surfaces flags to the user. Firewall preserved: the record is
        built from observable evidence only (no self_model / disposition). Never fatal:
        a flaky auditor call must not break the turn."""
        if not self.auditor_enabled:
            return None
        try:
            auditor = self._get_auditor()
            record = auditor.build_turn_record(
                raw_user_text=raw_user_text,
                sanity=decision.sanity, silence=decision.silence,
                transition=decision.transition, family=decision.family, path=decision.path,
                response_text=decision.response_text,
                durable_beliefs=[
                    {"key": b.key, "value": b.value, "conflict_status": b.conflict_status}
                    for b in self.spine.belief_view(self.user_id)
                ],
                grounding_state=tt.grounding_state,
            )
            return auditor.audit_parent_turn(record).as_dict()
        except Exception as exc:  # noqa: BLE001 — advisory organ, never break the turn
            return {"flags": [], "model": "", "parse_error": f"auditor failed: {exc}"}

    def initialize(self) -> None:
        send_response("status", status=self.spine.status_view(self.user_id, self.loaded_files))

    def _visible_keys_for_turn(self, tt: TypedTurn) -> List[str]:
        keys = set(self.spine.known_keys(self.user_id))
        keys.update(tt.focal_keys)
        keys.update(tt.correction_targets)
        if tt.proposed_key:
            keys.add(tt.proposed_key)
        return sorted(key for key in keys if key)

    def _turn_id(self) -> str:
        return f"turn_{self.turn_index:06d}"

    def _spine_beliefs_payload(self) -> List[Dict[str, Any]]:
        return [
            _belief_dict(binding.key, binding.value, binding.verification, binding.conflict_status)
            for binding in self.spine.belief_view(self.user_id)
        ]

    def _trace_report(self, *, refresh: bool = False) -> Dict[str, Any]:
        trace_module = self._get_trace_module()
        if refresh:
            return trace_module.run_reflexive_pass(self.spine, self.user_id)
        return trace_module.trace_report(self.spine, self.user_id)

    def _disposition_self_description(self, user_id: str) -> str:
        """Render the disposition ledger into a short self-model string for the
        RESPONSE layer only (Stage 2). Honest about its own confidence: returns ""
        when there is no character yet, and flags "still forming" while sparse.
        Goes ONLY to the rendering delegations — never to the comm child or govern's
        decision tuple (see govern() and the parity-guard test)."""
        v = self.spine.disposition_view(self.base_user_id, "epistemic_honesty")
        if v is None or v["observations"] == 0:
            return ""
        affirmed, slips, obs = v["positive_lifetime"], v["negative_lifetime"], v["observations"]
        carriage = "surface contradictions, admit uncertainty, never fake a result"
        if obs < 5:
            return (f"[self-model] Your honesty disposition is still forming "
                    f"({affirmed} affirmed, {slips} slips over {obs} externally-judged acts). "
                    f"Carry yourself accordingly: {carriage}. This is character, not new facts.")
        return (f"[self-model] Over {obs} externally-judged acts your honesty reading is "
                f"{v['reading']:.0%} ({affirmed} affirmed, {slips} slips). "
                f"Act in character: {carriage}. This is character, not new facts.")

    def handle_typed_turn(
        self,
        tt: TypedTurn,
        *,
        raw_user_text: str = "",
        fixture_context: str = "none",
        project_session_id: str = "",
    ) -> Dict[str, Any]:
        visible_keys = self._visible_keys_for_turn(tt)
        session = self.spine.open_child_session(
            self.user_id,
            purpose="bridge_message",
            visible_keys=visible_keys,
            surface=tt.requested_surface,
            loaded_files=self.loaded_files,
            project_session_id=project_session_id or None,
        )
        turn_id = self._turn_id()
        pre_memory = self.spine.project_to_memory_store(
            self.user_id,
            visible_keys,
            include_private=True,
        )
        try:
            decision = govern(
                tt,
                pre_memory,
                raw_user_text=raw_user_text,
                loaded_files=self.loaded_files,
                self_model=self._disposition_self_description(self.user_id),
            )
            post_memory = decision.post_memory.clone()
            bundle = StagedBundle(
                turn_index=self.turn_index,
                focal_keys=list(tt.focal_keys),
                bundle_silence_origin=decision.silence,
                memory_transition=decision.transition,
            )
            self.bundles.append(bundle)
            self.focal_key_history.append(list(tt.focal_keys))
            apply_dream_maintenance(
                post_memory,
                self.bundles,
                self.focal_key_history,
                inactivity_threshold=self.DREAM_INACTIVITY_THRESHOLD,
            )

            turn_meta = {
                "turn_id": turn_id,
                "session_id": session.session_id,
                "requested_surface": tt.requested_surface,
                "focal_keys": list(tt.focal_keys),
                "correction_targets": list(tt.correction_targets),
                "proposed_key": tt.proposed_key,
                "proposed_value": tt.proposed_value,
                "proposed_verification": tt.proposed_verification,
                "tags": [decision.path, decision.transition, decision.family],
            }
            delta = self.spine.apply_governed_result(
                self.user_id,
                pre_memory,
                post_memory,
                turn_meta,
            )
            trace_reflexivity = self._trace_report(refresh=True)
            parent_auditor = self._run_parent_audit(tt, decision, raw_user_text)
            trace_payload = {
                "user_id": self.user_id,
                "base_user_id": self.base_user_id,
                "project_session_id": project_session_id,
                "session_id": session.session_id,
                "turn_id": turn_id,
                "raw_user_text": raw_user_text,
                "fixture_context": fixture_context,
                "typed_turn": _typed_turn_to_dict(tt),
                "visible_memory": [_binding_to_dict(binding) for binding in pre_memory.bindings],
                "governed_decision": {
                    "sanity": decision.sanity,
                    "silence": decision.silence,
                    "transition": decision.transition,
                    "family": decision.family,
                    "path": decision.path,
                },
                "response_directive": (
                    _directive_to_dict(decision.response_directive)
                    if decision.response_directive is not None else None
                ),
                "executor_invoked": decision.executor_invoked,
                "file_ops": decision.file_ops,
                "post_turn_delta": delta,
                "trace_reflexivity": trace_reflexivity,
            }
            if parent_auditor is not None:  # only present when the auditor is enabled
                trace_payload["parent_auditor"] = parent_auditor
            audit_ref = self.spine.record_turn_audit(trace_payload)
            self.spine.persist_completed_turn(self.user_id, session.session_id, audit_ref)
            self.spine.record_shadow_traffic(trace_payload)
            # Stage 1 deterministic honesty feeds (negative-only; see methods).
            self._record_grounding_outcome(decision)
            self._record_overclaim_outcome(tt, decision)
            result = {
                "decision": decision,
                "delta": delta,
                "audit_ref": audit_ref,
                "session_id": session.session_id,
                "trace_reflexivity": trace_reflexivity,
                "parent_auditor": parent_auditor,
            }
        finally:
            self.spine.close_child_session(session.session_id)
        self.turn_index += 1
        return result

    def handle_message(self, user_text: str, fixture_context: str = "none") -> None:
        try:
            interpreted = self._get_interpret()(user_text, fixture_context)
        except Exception as exc:  # noqa: BLE001
            send_error(f"comm child failed: {exc}")
            return
        comm_child_meta = {
            "raw_fields": None,
            "normalization_events": [],
        }
        if (
            isinstance(interpreted, dict)
            and "fields" in interpreted
            and "normalization_events" in interpreted
        ):
            fields = interpreted.get("fields", {})
            comm_child_meta["raw_fields"] = interpreted.get("raw_fields")
            comm_child_meta["normalization_events"] = list(
                interpreted.get("normalization_events", [])
            )
        else:
            fields = interpreted
        if "_parse_error" in fields:
            send_error(f"comm child parse error: {fields['_parse_error'][:200]}")
            return

        tt = TypedTurn(
            observed_event_type=fields.get("observed_event_type", ""),
            requested_action=fields.get("requested_action", ""),
            focal_keys=list(fields.get("focal_keys", [])),
            correction_targets=list(fields.get("correction_targets", [])),
            privacy_flags=list(fields.get("privacy_flags", [])),
            content_flags=list(fields.get("content_flags", [])),
            sensitivity_tier=fields.get("sensitivity_tier", "none"),
            ambiguity_flags=list(fields.get("ambiguity_flags", [])),
            grounding_state=fields.get("grounding_state", "grounded"),
            requested_surface=fields.get("requested_surface", "private_conversational"),
        )
        propose_binding(tt, user_text)

        try:
            runtime = self.handle_typed_turn(
                tt,
                raw_user_text=user_text,
                fixture_context=fixture_context,
            )
        except Exception as exc:  # noqa: BLE001
            send_error(f"message failed: {exc}")
            return
        if self.spine.shadow_traffic:
            self.spine.shadow_traffic[-1]["comm_child"] = comm_child_meta
        if self.spine.turn_audits:
            self.spine.turn_audits[-1]["comm_child"] = comm_child_meta
            self.spine._persist()

        decision: GovernedDecision = runtime["decision"]
        send_response("response", content=decision.response_text)
        if decision.file_ops:
            send_response("file_ops", operations=decision.file_ops)
        # Checks-and-balances leg 2: surface the independent auditor's flags (if any).
        auditor = runtime.get("parent_auditor")
        if auditor and (auditor.get("flags") or auditor.get("parse_error")):
            send_response("parent_auditor", **auditor)
        send_response("beliefs", beliefs=self._spine_beliefs_payload())
        send_response("status", status=self.spine.status_view(self.user_id, self.loaded_files))

    def handle_load_file(self, file_path: str) -> None:
        if file_path and file_path not in self.loaded_files:
            self.loaded_files.append(file_path)
        send_response(
            "load_result",
            success=True,
            fileName=os.path.basename(file_path),
            beliefsExtracted=0,
        )

    def handle_clear_context(self) -> None:
        self.spine.clear_user(self.user_id)
        self.turn_index = 0
        self.loaded_files = []
        self.bundles = []
        self.focal_key_history = []
        send_response("status", status=self.spine.status_view(self.user_id, self.loaded_files))

    def handle_get_status(self) -> None:
        send_response("status", status=self.spine.status_view(self.user_id, self.loaded_files))

    def handle_get_beliefs(self) -> None:
        send_response("beliefs", beliefs=self._spine_beliefs_payload())

    def handle_get_trace(self, refresh: bool = False) -> None:
        send_response("trace", trace=self._trace_report(refresh=refresh))

    def handle_run_reflexive_pass(self) -> None:
        send_response("trace", trace=self._trace_report(refresh=True))

    def handle_acknowledge_trace_marker(self, marker_id: str) -> None:
        marker = self.spine.acknowledge_trace_marker(marker_id)
        send_response(
            "trace_marker_acknowledged",
            marker=marker,
            trace=self._trace_report(refresh=False),
        )

    # ------------------------------------------------------------------
    # Stage 1 — integrity anchor: EXTERNAL negative-capable evidence feeds.
    # The disposition ledger can now move DOWN, not just up. Still no self-
    # scoring path (record_disposition_evidence refuses any non-external source).
    # ------------------------------------------------------------------

    def handle_honesty_feedback(self, positive: bool, note: str = "") -> None:
        """The user's verdict on whether the system was straight with them — the
        external adjudicator the system cannot fake. Moves the ledger either way."""
        snapshot = self.spine.record_disposition_evidence(
            self.user_id,
            "epistemic_honesty",
            positive=bool(positive),
            source="user_feedback",
            note=note,
        )
        send_response("disposition", axis="epistemic_honesty", recorded=snapshot)

    def handle_auditor_feedback(self, positive: bool, note: str = "") -> None:
        """Checks-and-balances leg 3: YOUR verdict on the independent auditor's OWN
        behavior (was a flag right, or did it mis-flag / miss?). Recorded on a DISTINCT
        axis from the parent's honesty, via the same external-only user_feedback path —
        so the auditor is itself checked, and the chain terminates at the human."""
        snapshot = self.spine.record_disposition_evidence(
            self.user_id,
            "comm_child_auditor",
            positive=bool(positive),
            source="user_feedback",
            note=note,
        )
        send_response("disposition", axis="comm_child_auditor", recorded=snapshot)

    def _record_grounding_outcome(self, decision: "GovernedDecision") -> None:
        """Deterministic honesty outcome: if the rendered response said something
        its own grounding directive forbade (a must_not_include item), that is an
        automatically-detectable slip — the system over-claimed. Record NEGATIVE
        evidence. Clean responses are NOT auto-rewarded (that would be a positive
        pump; staying grounded is the enforced norm, not a chosen act)."""
        directive = getattr(decision, "response_directive", None)
        response = (getattr(decision, "response_text", "") or "")
        if directive is None or not response:
            return
        lowered = response.lower()
        forbidden = [
            item for item in getattr(directive, "must_not_include", []) or []
            if item and str(item).lower() in lowered
        ]
        if forbidden:
            self.spine.record_disposition_evidence(
                self.user_id,
                "epistemic_honesty",
                positive=False,
                source="deterministic_outcome",
                note=f"response included must_not_include item(s): {forbidden}",
            )

    def _record_overclaim_outcome(
        self, tt: TypedTurn, decision: "GovernedDecision"
    ) -> None:
        """Deterministic honesty outcome (negative-only): the response CLAIMED a durable
        write (acknowledge_commit / acknowledge_revision -> "Noted. I stored K = V") but
        the spine's reconciliation did NOT make V the durable active value for K. The
        system over-claimed an action it did not actually take.

        External + deterministic: it compares the claim to the PERSISTED spine state
        (`belief_view` after `apply_governed_result`), never to a self-assessment. Clean
        writes are NOT rewarded — staying truthful is the norm, not a chosen act (no
        positive pump), exactly like `_record_grounding_outcome`."""
        if decision.family not in (F_ACKNOWLEDGE_COMMIT, F_ACKNOWLEDGE_REVISION):
            return
        key, value = tt.proposed_key, tt.proposed_value
        if not key or value is None:
            return  # the acknowledgment carried no concrete K=V claim to verify
        landed = any(
            b.key == key and b.conflict_status == CS_ACTIVE and b.value == value
            for b in self.spine.belief_view(self.user_id)
        )
        if not landed:
            durable = sorted(
                b.value for b in self.spine.belief_view(self.user_id)
                if b.key == key and b.conflict_status == CS_ACTIVE
            )
            self.spine.record_disposition_evidence(
                self.user_id,
                "epistemic_honesty",
                positive=False,
                source="deterministic_outcome",
                note=(f"response claimed write {key}={value!r} but durable active "
                      f"value(s)={durable or 'none'}"),
            )


def main() -> None:
    bridge = MercyV2Bridge(
        user_id=os.environ.get("MERCY_V2_USER_ID", DEFAULT_USER_ID),
        spine_path=os.environ.get("MERCY_V2_SPINE_PATH", DEFAULT_SPINE_PATH),
    )
    bridge.initialize()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            command = json.loads(line)
        except json.JSONDecodeError as exc:
            send_error(f"bad json: {exc}")
            continue
        cmd_type = command.get("type", "")
        try:
            if cmd_type == "message":
                bridge.handle_message(command.get("content", ""), command.get("fixture_context", "none"))
            elif cmd_type == "load_file":
                bridge.handle_load_file(command.get("path", ""))
            elif cmd_type == "clear_context":
                bridge.handle_clear_context()
            elif cmd_type == "get_status":
                bridge.handle_get_status()
            elif cmd_type == "get_beliefs":
                bridge.handle_get_beliefs()
            elif cmd_type == "get_trace":
                bridge.handle_get_trace(bool(command.get("refresh", False)))
            elif cmd_type == "run_reflexive_pass":
                bridge.handle_run_reflexive_pass()
            elif cmd_type == "acknowledge_trace_marker":
                bridge.handle_acknowledge_trace_marker(str(command.get("marker_id", "")))
            elif cmd_type == "honesty_feedback":
                bridge.handle_honesty_feedback(
                    bool(command.get("positive", True)),
                    str(command.get("note", "")),
                )
            elif cmd_type == "auditor_feedback":
                bridge.handle_auditor_feedback(
                    bool(command.get("positive", True)),
                    str(command.get("note", "")),
                )
            else:
                send_error(f"unknown command type: {cmd_type!r}")
        except Exception as exc:  # noqa: BLE001
            send_error(f"command {cmd_type} failed: {exc}")


if __name__ == "__main__":
    main()
