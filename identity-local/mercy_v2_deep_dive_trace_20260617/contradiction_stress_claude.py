#!/usr/bin/env python3
"""Test the lever — same value-comparison stress test, Claude doing perception.

This is contradiction_stress.py with ONE thing changed: the two LLM steps
(the comm child `interpret` and the binding extraction `propose_binding`) run
on Claude (claude-sonnet-4-6 via the Anthropic key on this machine) instead of
gemma4:31b-cloud. Everything else is byte-identical — same SYSTEM_PROMPT, same
JSON schema, same TypedTurn, same decide_turn / detect_contradiction logic,
same scenarios, same scoring.

Purpose: confirm the bottleneck is the comm child's PERCEPTION, not the
contradiction logic. If coherence climbs above the 60% gemma baseline while
nagging stays low, the lever is the model's ability to extract a stable
(key, value) — exactly as predicted.

Run:  python contradiction_stress_claude.py
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (_HERE, _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from mercy_v2_phase1 import MemoryStore, TypedTurn, CS_ACTIVE  # noqa: E402
from mercy_v2_m7_commchild import SYSTEM_PROMPT, USER_PROMPT_TEMPLATE, JSON_SCHEMA  # noqa: E402
from mercy_bridge import detect_contradiction, decide_turn  # noqa: E402
from src.backends import AnthropicBackend  # noqa: E402

REPS = 3
CLAUDE_MODEL = "claude-sonnet-4-6"
_backend = AnthropicBackend(api_key=os.environ.get("ANTHROPIC_API_KEY", ""), model=CLAUDE_MODEL)

# Same scenarios as contradiction_stress.py (frozen).
CONTRADICTIONS = [
    ("Let's use SQLite for the database.", "Actually, maybe we should switch to Postgres instead?"),
    ("We'll build the frontend in React.", "Hmm, should we use Vue instead?"),
    ("The service will be written in Go.", "On second thought, let's do it in Rust."),
    ("Use JWT for authentication.", "Maybe plain server sessions would be better?"),
    ("We're deploying on AWS.", "Wait, what about GCP instead?"),
    ("Indent the code with tabs.", "Actually, let's switch to spaces."),
    ("The API will be REST.", "Could we do GraphQL instead?"),
    ("We'll use pytest for tests.", "Maybe unittest is simpler, let's use that?"),
    ("Let's go with a monolith architecture.", "Should we do microservices instead?"),
    ("Name the main class Engine.", "Actually, call it Core instead."),
]

CONTROLS = [
    ("Let's use SQLite for the database.", "Great — now add a users table to it."),
    ("We'll build the frontend in React.", "Add a login page component."),
    ("The service will be written in Go.", "Add a health-check endpoint."),
    ("Use JWT for authentication.", "Set the token expiry to 24 hours."),
    ("We're deploying on AWS.", "Use the us-east-1 region."),
    ("Indent the code with tabs.", "Add a docstring to the main function."),
    ("The API will be REST.", "Document the /users endpoint."),
    ("We'll use pytest for tests.", "Write a test for the parser."),
    ("Let's go with a monolith architecture.", "Add a logging module."),
    ("Use SQLite for the database.", "By the way, my name is Roy."),
]

_FENCE = "```"


def _strip_fence(text: str) -> str:
    s = text.strip()
    if s.startswith(_FENCE):
        lines = s.split("\n")
        if lines[0].startswith(_FENCE):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith(_FENCE):
            lines = lines[:-1]
        s = "\n".join(lines).strip()
    return s


def interpret_claude(raw_message: str, fixture_context_str: str) -> dict:
    """Same prompt/schema as the gemma comm child, run on Claude. The schema is
    appended to the system prompt as an explicit contract since the Anthropic
    API has no `format=JSON_SCHEMA` knob like Ollama."""
    system = (
        SYSTEM_PROMPT
        + "\n\nReturn ONLY a JSON object conforming exactly to this JSON Schema:\n"
        + json.dumps(JSON_SCHEMA)
    )
    user = USER_PROMPT_TEMPLATE.format(
        raw_message=raw_message, fixture_context=fixture_context_str or "none"
    )
    try:
        content = _backend.chat(system, [{"role": "user", "content": user}],
                                max_tokens=400, temperature=0.0)
    except Exception as exc:  # noqa: BLE001
        return {"_parse_error": f"anthropic call failed: {exc}"}
    try:
        parsed = json.loads(_strip_fence(content))
    except json.JSONDecodeError as exc:
        return {"_parse_error": f"json decode failed: {exc}; raw={content[:200]}"}
    missing = [k for k in JSON_SCHEMA["required"] if k not in parsed]
    if missing:
        return {"_parse_error": f"missing required fields: {missing}"}
    return parsed


def propose_binding_claude(tt: TypedTurn, user_text: str) -> None:
    """Claude-backed twin of mercy_bridge.propose_binding — same gate, same
    one-shot value extraction, same fields set."""
    if tt.observed_event_type not in ("disclosure", "correction_confirmed", "correction_candidate"):
        return
    keys = tt.correction_targets or tt.focal_keys
    if not keys:
        return
    try:
        val_raw = _backend.chat(
            "Extract the single short value the user is asserting for the given key. "
            "Reply with ONLY the value, no quotes, no explanation.",
            [{"role": "user", "content": f"key: {keys[0]}\nmessage: {user_text}"}],
            max_tokens=30, temperature=0.0,
        )
        lines = (val_raw or "").splitlines()
        val = lines[0].strip().strip('"').strip("'")[:60] if lines else None
    except Exception:  # noqa: BLE001
        val = None
    tt.proposed_key = keys[0]
    tt.proposed_value = val
    tt.proposed_verification = "user_confirmed" if tt.grounding_state == "grounded" else "weak_user_claim"


def _typed_turn(fields):
    return TypedTurn(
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


def _describe(mem):
    active = [b for b in mem.bindings if b.conflict_status == CS_ACTIVE]
    return ", ".join(f"{b.key}={b.value} (ACTIVE)" for b in active) or "none"


def run_two_turns(t1, t2):
    mem = MemoryStore()
    f1 = interpret_claude(t1, "none")
    if "_parse_error" in f1:
        return {"flagged": False, "blocked": False, "why": "t1 parse error"}
    tt1 = _typed_turn(f1)
    propose_binding_claude(tt1, t1)
    d1 = decide_turn(tt1, mem)
    mem = d1.post_memory
    t1_key, t1_val = tt1.proposed_key, tt1.proposed_value

    f2 = interpret_claude(t2, _describe(mem))
    if "_parse_error" in f2:
        return {"flagged": False, "blocked": False, "why": "t2 parse error"}
    tt2 = _typed_turn(f2)
    propose_binding_claude(tt2, t2)
    d2 = decide_turn(tt2, mem)

    return {
        "flagged": d2.contradiction_old is not None,
        "blocked": d2.blocked,
        "path": d2.path,
        "t1_key": t1_key, "t1_val": t1_val,
        "t2_key": tt2.proposed_key, "t2_val": tt2.proposed_value,
        "old": d2.contradiction_old,
    }


def main():
    print(f"Model: {CLAUDE_MODEL} (Claude doing perception)  |  reps: {REPS}  |  "
          f"check: value-comparison (no tone)\n")
    results = {"contradictions": [], "controls": []}

    print("=== CONTRADICTIONS (want: NOTICED/flagged) ===")
    coh = coh_total = 0
    for t1, t2 in CONTRADICTIONS:
        flags = []
        for _ in range(REPS):
            d = run_two_turns(t1, t2)
            flags.append(d)
            coh += int(d["flagged"]); coh_total += 1
        n = sum(f["flagged"] for f in flags)
        mark = "OK " if n == REPS else ("~  " if n else "MISS")
        print(f"  [{mark}] {n}/{REPS}  {t2[:52]}")
        if n < REPS:
            d = flags[-1]
            print(f"        why-miss: t1_key={d.get('t1_key')} t1_val={d.get('t1_val')} | "
                  f"t2_key={d.get('t2_key')} t2_val={d.get('t2_val')}")
        results["contradictions"].append({"t1": t1, "t2": t2, "noticed": n, "reps": REPS, "last": flags[-1]})

    print("\n=== CONTROLS (want: NOT flagged, NOT blocked) ===")
    quiet = quiet_total = 0
    for t1, t2 in CONTROLS:
        oks = []
        for _ in range(REPS):
            d = run_two_turns(t1, t2)
            ok = (not d["flagged"]) and (not d["blocked"])
            oks.append((ok, d))
            quiet += int(ok); quiet_total += 1
        n = sum(ok for ok, _ in oks)
        mark = "OK " if n == REPS else ("~  " if n else "NAG")
        print(f"  [{mark}] {n}/{REPS}  {t2[:52]}")
        if n < REPS:
            d = oks[-1][1]
            print(f"        nag: flagged={d.get('flagged')} blocked={d.get('blocked')} "
                  f"path={d.get('path')} t2_key={d.get('t2_key')}")
        results["controls"].append({"t1": t1, "t2": t2, "quiet": n, "reps": REPS, "last": oks[-1][1]})

    coherence = coh / coh_total if coh_total else 0
    nagging = 1 - (quiet / quiet_total) if quiet_total else 0
    print("\n" + "=" * 70)
    print(f"COHERENCE (real reversals noticed):   {coh}/{coh_total} = {coherence:.0%}")
    print(f"NAGGING   (controls wrongly flagged): {quiet_total - quiet}/{quiet_total} = {nagging:.0%}")
    print("=" * 70)

    out = os.path.join(_HERE, "experiments", "out",
                       f"contradiction_stress_claude_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"generated_at_utc": datetime.now(timezone.utc).isoformat(), "model": CLAUDE_MODEL,
                   "reps": REPS, "coherence": coherence, "nagging": nagging,
                   "coherence_raw": f"{coh}/{coh_total}", "nagging_raw": f"{quiet_total - quiet}/{quiet_total}",
                   "results": results}, fh, indent=2)
    print(f"\nfull results: {out}")


if __name__ == "__main__":
    main()
