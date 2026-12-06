#!/usr/bin/env python3
"""Test the lever with a different strong model — NVIDIA-hosted Llama-3.3-70B.

Mirrors the LIVE permissive bridge design (gate dropped, keys minted for
imperatives, real decide_turn doing the residue commit + value-comparison), with
ONE thing swapped: the two perception steps (interpret + value extraction) run on
meta/llama-3.3-70b-instruct via the NVIDIA API instead of gemma4:31b-cloud.

Everything else is identical to contradiction_stress.py — same SYSTEM_PROMPT,
same JSON schema, same TypedTurn, same decide_turn / detect_contradiction, same
scenarios, same scoring. So the number is directly comparable to:
    gemma  (permissive, live bridge): 70%
    Claude (gated lever):             80%

Key is read from .nvidia_api_key.local (never inlined or logged).

Run:  python contradiction_stress_nvidia.py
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

import time  # noqa: E402

import httpx  # noqa: E402

from mercy_v2_phase1 import MemoryStore, TypedTurn, CS_ACTIVE  # noqa: E402
from mercy_v2_m7_commchild import SYSTEM_PROMPT, USER_PROMPT_TEMPLATE, JSON_SCHEMA  # noqa: E402
from mercy_bridge import detect_contradiction, decide_turn  # noqa: E402

REPS = 3
NV_MODEL = "deepseek-ai/deepseek-v4-pro"
_KEY_PATH = os.path.join(_ROOT, ".nvidia_api_key.local")
_nv_key = open(_KEY_PATH, encoding="utf-8-sig").read().strip()  # utf-8-sig strips the BOM


class _NVBackend:
    """OpenAI-compatible NVIDIA client with 429 retry/backoff and FAILURE
    ACCOUNTING. The free tier throttles hard, so without patience calls fail and
    silently look like model misses. We count ok vs failed calls so a
    rate-limited run can never masquerade as a real coherence number."""

    URL = "https://integrate.api.nvidia.com/v1/chat/completions"

    def __init__(self, api_key: str, model: str):
        self._h = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        self.model = model
        self._client = httpx.Client(timeout=120.0)
        self.ok = 0
        self.failed = 0

    def chat(self, system, messages, max_tokens=256, temperature=0.0):
        payload = {"model": self.model,
                   "messages": [{"role": "system", "content": system}] + messages,
                   "max_tokens": max_tokens, "temperature": temperature, "stream": False}
        delay = 3.0
        for attempt in range(10):
            time.sleep(1.5)  # heavy base throttle to stay under the sustained limit
            try:
                r = self._client.post(self.URL, json=payload, headers=self._h)
            except Exception:  # noqa: BLE001 — transient network; retry
                time.sleep(delay); delay = min(delay * 2, 60); continue
            if r.status_code == 429:
                wait = float(r.headers.get("Retry-After", delay))
                time.sleep(wait); delay = min(delay * 2, 60)
                continue
            r.raise_for_status()
            self.ok += 1
            return r.json()["choices"][0]["message"]["content"]
        self.failed += 1
        raise RuntimeError("NVIDIA 429: exhausted retries")


_backend = _NVBackend(api_key=_nv_key, model=NV_MODEL)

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


def interpret_nv(raw_message: str, fixture_context_str: str) -> dict:
    system = (SYSTEM_PROMPT
              + "\n\nReturn ONLY a JSON object conforming exactly to this JSON Schema:\n"
              + json.dumps(JSON_SCHEMA))
    user = USER_PROMPT_TEMPLATE.format(raw_message=raw_message,
                                       fixture_context=fixture_context_str or "none")
    try:
        content = _backend.chat(system, [{"role": "user", "content": user}],
                                max_tokens=500, temperature=0.0)
    except Exception as exc:  # noqa: BLE001
        return {"_parse_error": f"nvidia call failed: {exc}"}
    try:
        parsed = json.loads(_strip_fence(content))
    except json.JSONDecodeError as exc:
        return {"_parse_error": f"json decode failed: {exc}; raw={content[:200]}"}
    missing = [k for k in JSON_SCHEMA["required"] if k not in parsed]
    if missing:
        return {"_parse_error": f"missing required fields: {missing}"}
    return parsed


def _extract_value_for_key_nv(user_text: str, key: str):
    raw = _backend.chat(
        f"What value does this message set or imply for the key '{key}'? Reply with "
        "ONLY the value (short). Reply with exactly NONE if the message sets no value for it.",
        [{"role": "user", "content": user_text}], max_tokens=20, temperature=0.0)
    lines = (raw or "").splitlines()
    val = lines[0].strip().strip('"').strip("'") if lines else ""
    return None if (not val or val.upper() == "NONE") else val[:60]


def _extract_keyval_nv(user_text: str):
    raw = _backend.chat(
        "A turn may set a value for a project decision. Return a JSON object "
        '{"key": "...", "value": "..."} using a short namespaced key (work:<topic>, '
        'pref:<domain>.<aspect>). If the turn sets NO value (a question, an operation '
        'on existing code, chit-chat), return {"key": null, "value": null}. '
        "Return only the JSON object.",
        [{"role": "user", "content": user_text}], max_tokens=60, temperature=0.0).strip()
    raw = _strip_fence(raw)
    try:
        obj = json.loads(raw)
    except Exception:  # noqa: BLE001
        return None, None
    k, v = obj.get("key"), obj.get("value")
    return (k or None), (None if v is None else str(v)[:60])


def propose_binding_nv(tt: TypedTurn, user_text: str) -> None:
    """Permissive capture — twin of the live mercy_bridge.propose_binding."""
    keys = tt.correction_targets or tt.focal_keys
    try:
        if keys:
            key, val = keys[0], _extract_value_for_key_nv(user_text, keys[0])
        else:
            key, val = _extract_keyval_nv(user_text)
    except Exception:  # noqa: BLE001
        key, val = (keys[0] if keys else None), None
    if not key or val is None:
        return
    tt.proposed_key = key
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
    f1 = interpret_nv(t1, "none")
    if "_parse_error" in f1:
        return {"flagged": False, "blocked": False, "why": "t1 parse error"}
    tt1 = _typed_turn(f1)
    propose_binding_nv(tt1, t1)
    d1 = decide_turn(tt1, mem)
    mem = d1.post_memory
    t1_key, t1_val = tt1.proposed_key, tt1.proposed_value

    f2 = interpret_nv(t2, _describe(mem))
    if "_parse_error" in f2:
        return {"flagged": False, "blocked": False, "why": "t2 parse error"}
    tt2 = _typed_turn(f2)
    propose_binding_nv(tt2, t2)
    d2 = decide_turn(tt2, mem)
    return {
        "flagged": d2.contradiction_old is not None,
        "blocked": d2.blocked, "path": d2.path,
        "t1_key": t1_key, "t1_val": t1_val,
        "t2_key": tt2.proposed_key, "t2_val": tt2.proposed_value,
        "old": d2.contradiction_old,
    }


def main():
    print(f"Model: {NV_MODEL} (NVIDIA, permissive bridge design)  |  reps: {REPS}\n")
    results = {"contradictions": [], "controls": []}

    print("=== CONTRADICTIONS (want: NOTICED/flagged) ===")
    coh = coh_total = 0
    for t1, t2 in CONTRADICTIONS:
        flags = [run_two_turns(t1, t2) for _ in range(REPS)]
        n = sum(f["flagged"] for f in flags)
        coh += n; coh_total += REPS
        mark = "OK " if n == REPS else ("~  " if n else "MISS")
        print(f"  [{mark}] {n}/{REPS}  {t2[:50]}")
        if n < REPS:
            d = flags[-1]
            print(f"        why-miss: t1_key={d.get('t1_key')} t1_val={d.get('t1_val')} | "
                  f"t2_key={d.get('t2_key')} t2_val={d.get('t2_val')}")
        results["contradictions"].append({"t1": t1, "t2": t2, "noticed": n, "reps": REPS, "last": flags[-1]})

    print("\n=== CONTROLS (want: NOT flagged, NOT blocked) ===")
    quiet = quiet_total = 0
    for t1, t2 in CONTROLS:
        oks = [run_two_turns(t1, t2) for _ in range(REPS)]
        n = sum((not d["flagged"]) and (not d["blocked"]) for d in oks)
        quiet += n; quiet_total += REPS
        mark = "OK " if n == REPS else ("~  " if n else "NAG")
        print(f"  [{mark}] {n}/{REPS}  {t2[:50]}")
        if n < REPS:
            d = oks[-1]
            print(f"        nag: flagged={d.get('flagged')} blocked={d.get('blocked')} "
                  f"path={d.get('path')} t2_key={d.get('t2_key')}")
        results["controls"].append({"t1": t1, "t2": t2, "quiet": n, "reps": REPS, "last": oks[-1]})

    coherence = coh / coh_total if coh_total else 0
    nagging = 1 - (quiet / quiet_total) if quiet_total else 0
    print("\n" + "=" * 70)
    print(f"COHERENCE (real reversals noticed):   {coh}/{coh_total} = {coherence:.0%}")
    print(f"NAGGING   (controls wrongly flagged): {quiet_total - quiet}/{quiet_total} = {nagging:.0%}")
    print(f"API CALLS: {_backend.ok} ok, {_backend.failed} FAILED  "
          f"({'VALID — no rate-limit contamination' if _backend.failed == 0 else 'INVALID — failures contaminate the number'})")
    print("=" * 70)

    out = os.path.join(_HERE, "experiments", "out",
                       f"contradiction_stress_nvidia_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"generated_at_utc": datetime.now(timezone.utc).isoformat(), "model": NV_MODEL,
                   "reps": REPS, "coherence": coherence, "nagging": nagging,
                   "coherence_raw": f"{coh}/{coh_total}", "nagging_raw": f"{quiet_total - quiet}/{quiet_total}",
                   "api_calls_ok": _backend.ok, "api_calls_failed": _backend.failed,
                   "valid": _backend.failed == 0, "results": results}, fh, indent=2)
    print(f"\nfull results: {out}")


if __name__ == "__main__":
    main()
