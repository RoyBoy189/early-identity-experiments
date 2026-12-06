from __future__ import annotations

import json
from typing import Any
from urllib import error, request


def post_observed_event_to_producer(
    *,
    producer_url: str,
    user_id: str,
    session_id: str | None,
    event_payload: dict[str, Any],
    metadata: dict[str, Any] | None = None,
    timeout_seconds: float = 5.0,
) -> dict[str, Any]:
    payload = {
        "user_id": user_id,
        "session_id": session_id,
        "event": event_payload,
        "metadata": dict(metadata or {}),
    }
    data = json.dumps(payload).encode("utf-8")
    req = request.Request(
        producer_url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=timeout_seconds) as response:
            body = response.read().decode("utf-8")
            return json.loads(body) if body else {"accepted": True}
    except error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"producer_http_error:{exc.code}:{body}") from exc
    except error.URLError as exc:
        raise RuntimeError(f"producer_connection_error:{exc.reason}") from exc
