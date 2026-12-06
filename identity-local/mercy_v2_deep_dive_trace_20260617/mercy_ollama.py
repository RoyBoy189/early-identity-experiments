"""Single governed gateway for ollama model calls.

Every Mercy model call should route through here, so that the three failures we
hit today are structurally prevented:

1. TIMEOUT — a stalled call raises fast instead of hanging forever (the 113-minute
   silent hang). Bounded via ollama.Client(timeout=...). The ollama client has NO
   default request timeout, so an unguarded call blocks indefinitely.

2. GOVERNED SILENCE — a timeout / transport failure becomes a *licensed, visible*
   signal (`ModelUnavailable`), the infra-level analog of SILENCE_DEFER_UNKNOWN:
   "the model could not supply grounding." Callers surface it; nothing silently
   hangs or returns empty. This extends Mercy's silence law down to the metal.

3. TELEMETRY — every call is counted (model, tag, duration, status) into
   runtime_state/ollama_calls/<utc-date>.jsonl, so we can SEE where request volume
   goes (e.g. ~285/day) and cut it. `summarize()` aggregates a day's calls by tag.
"""

from __future__ import annotations

import json
import os
import time
from collections import Counter
from typing import Any, Dict, List, Optional

DEFAULT_TIMEOUT = float(os.environ.get("MERCY_V2_OLLAMA_TIMEOUT", "180"))

_HERE = os.path.dirname(os.path.abspath(__file__))
_TELE_DIR = os.path.join(_HERE, "runtime_state", "ollama_calls")


class ModelUnavailable(Exception):
    """A governed, visible model-call failure (timeout / transport stall).

    The infrastructure analog of SILENCE_DEFER_UNKNOWN — the model could not be
    reached to supply grounding. Callers should surface this as a visible defer,
    never swallow it into a hang or an empty result.
    """

    def __init__(self, model: str, tag: str, reason: str) -> None:
        self.model = model
        self.tag = tag
        self.reason = reason
        super().__init__(f"model unavailable ({model}, tag={tag!r}): {reason}")


def _record(model: str, tag: str, status: str, duration_ms: float, reason: str = "") -> None:
    try:
        os.makedirs(_TELE_DIR, exist_ok=True)
        path = os.path.join(_TELE_DIR, time.strftime("%Y%m%d", time.gmtime()) + ".jsonl")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "model": model, "tag": tag, "status": status,
                "duration_ms": round(duration_ms), "reason": reason[:160],
            }) + "\n")
    except OSError:
        pass


def _is_timeout_or_transport(exc: Exception) -> bool:
    name = type(exc).__name__.lower()
    return any(k in name for k in ("timeout", "connect", "read", "transport", "network"))


def chat(model: str, messages: List[Dict[str, Any]], *, tag: str = "",
         timeout: Optional[float] = None, **kwargs: Any) -> Dict[str, Any]:
    """Timeout-bounded, telemetered ollama.chat.

    Returns the same response dict as ollama.chat (so call sites keep their
    `reply.get("message")...` handling). Raises ModelUnavailable on a timeout /
    transport stall (a governed, visible defer) instead of hanging. Other errors
    (e.g. a clean usage-limit 429, a parse issue) are recorded and re-raised so
    existing handling still applies.
    """
    import ollama  # noqa: PLC0415

    effective = float(timeout if timeout is not None else DEFAULT_TIMEOUT)
    client = ollama.Client(timeout=effective)
    started = time.time()
    try:
        resp = client.chat(model=model, messages=messages, **kwargs)
    except Exception as exc:  # noqa: BLE001
        dur = (time.time() - started) * 1000.0
        if _is_timeout_or_transport(exc):
            _record(model, tag, "timeout", dur, f"{type(exc).__name__}: {exc}")
            raise ModelUnavailable(model, tag, f"{type(exc).__name__}: {str(exc)[:120]}") from exc
        _record(model, tag, "error", dur, f"{type(exc).__name__}: {exc}")
        raise
    _record(model, tag, "ok", (time.time() - started) * 1000.0)
    return resp


def summarize(date_utc: Optional[str] = None) -> Dict[str, Any]:
    """Aggregate a day's calls by tag and model — the volume breakdown."""
    day = date_utc or time.strftime("%Y%m%d", time.gmtime())
    path = os.path.join(_TELE_DIR, day + ".jsonl")
    by_tag: Counter = Counter()
    by_model: Counter = Counter()
    by_status: Counter = Counter()
    total = 0
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                total += 1
                by_tag[rec.get("tag", "") or "(untagged)"] += 1
                by_model[rec.get("model", "")] += 1
                by_status[rec.get("status", "")] += 1
    return {"date": day, "total": total, "by_tag": dict(by_tag.most_common()),
            "by_model": dict(by_model.most_common()), "by_status": dict(by_status)}


if __name__ == "__main__":
    import sys
    print(json.dumps(summarize(sys.argv[1] if len(sys.argv) > 1 else None), indent=2))
