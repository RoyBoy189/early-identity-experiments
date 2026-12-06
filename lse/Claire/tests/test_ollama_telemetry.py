"""Regression tests for Ollama token telemetry and CR availability."""

from __future__ import annotations

import math

import pytest

from claire.integration import OllamaAdapter
from claire.llm_bridge import OllamaBridge, OllamaConfig, parse_ollama_logprobs


def _record(token: str = "OK", logprob: float = -0.1) -> dict:
    return {
        "token": token,
        "logprob": logprob,
        "bytes": list(token.encode("utf-8")),
        "top_logprobs": [
            {"token": token, "logprob": logprob, "bytes": list(token.encode("utf-8"))},
            {"token": "No", "logprob": -2.0, "bytes": [78, 111]},
        ],
    }


class _Response:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self._payload


class _Session:
    def __init__(self, payload: dict) -> None:
        self.payload = payload
        self.calls: list[tuple[str, dict]] = []

    def post(self, url: str, *, json: dict, timeout: int) -> _Response:
        self.calls.append((url, json))
        return _Response(self.payload)


def test_chat_requests_top_level_logprobs() -> None:
    session = _Session({
        "model": "test",
        "message": {"content": "OK"},
        "logprobs": [_record()],
    })
    bridge = OllamaBridge(OllamaConfig(
        model="test", use_generate_fallback=False, top_logprobs=2
    ))
    bridge._session = session

    result = bridge.chat("reply with OK")

    payload = session.calls[0][1]
    assert payload["logprobs"] is True
    assert payload["top_logprobs"] == 2
    assert "logprobs" not in payload["options"]
    assert result.logprobs == [-0.1]
    assert result.top_logprobs_seq == [[-0.1, -2.0]]
    assert result.tokens == ["OK"]


def test_generate_requests_top_level_logprobs(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict = {}

    def fake_post(url: str, *, json: dict, timeout: int) -> _Response:
        captured.update(json)
        return _Response({"response": "OK", "logprobs": [_record()]})

    import requests

    monkeypatch.setattr(requests, "post", fake_post)
    result = OllamaAdapter(model="test").generate("reply with OK", top_k=2)

    assert captured["logprobs"] is True
    assert captured["top_logprobs"] == 2
    assert "logprobs" not in captured["options"]
    assert result.logprobs == [-0.1]
    assert result.top_logprobs_seq == [[-0.1, -2.0]]


@pytest.mark.parametrize("bad", [0.1, math.nan, math.inf, -math.inf, "-0.1", False])
def test_invalid_token_logprobs_are_unavailable(bad: object) -> None:
    logprobs, top, tokens = parse_ollama_logprobs({"logprobs": [_record(logprob=bad)]})
    assert logprobs is None
    assert top is None
    assert tokens is None


def test_missing_or_empty_logprobs_are_unavailable() -> None:
    assert parse_ollama_logprobs({}) == (None, None, None)
    assert parse_ollama_logprobs({"logprobs": []}) == (None, None, None)


def test_bad_topk_disables_sds_but_preserves_cr() -> None:
    record = _record()
    record["top_logprobs"] = [{"token": "OK", "logprob": math.nan}]
    logprobs, top, tokens = parse_ollama_logprobs({"logprobs": [record]})
    assert logprobs == [-0.1]
    assert top is None
    assert tokens == ["OK"]
