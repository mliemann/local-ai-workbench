"""Model backends.

`OpenAICompatible` talks to any local server with the OpenAI chat-completions API: LM Studio, Ollama, llama.cpp's
llama-server, vLLM and others, on Windows, Linux or macOS. It streams the reply so it can time the first token.

`Mock` answers from the task's expected value with a fixed, seeded error rate and invented timings. It needs no
GPU and no network, so the tests and the demo run anywhere and always give the same numbers.

Standard library only.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import time
from dataclasses import dataclass
from urllib.parse import urlparse

from .tasks import Task


@dataclass
class Completion:
    text: str
    ttft_s: float | None          # seconds until the first streamed token (reasoning or answer)
    total_s: float                # seconds until the reply finished
    completion_tokens: int        # from the server's usage report when given, else one per streamed chunk
    tokens_from_usage: bool
    error: str | None = None
    retries: int = 0              # connections dropped before the first token and tried again

    @property
    def tokens_per_s(self) -> float | None:
        """Decode speed: tokens after the first one, over the time after the first one."""
        if self.ttft_s is None or self.completion_tokens < 2:
            return None
        gen = self.total_s - self.ttft_s
        return (self.completion_tokens - 1) / gen if gen > 0 else None


LOOPBACK = {"localhost", "127.0.0.1", "::1"}


class RemoteEndpointRefused(ValueError):
    pass


class HTTPStatusError(Exception):
    pass


class OpenAICompatible:
    """Streams chat completions from a local OpenAI-compatible server.

    Loopback only unless `allow_remote`: prompts, replies and any API key stay on this machine by default.
    One kept-alive connection serves every request (opening a new connection per request is slower and, on some
    machines, gets connections dropped). A connection dropped before the first token is reconnected and retried
    (`retries` times, with a short pause that is not counted in the timings); the retry count is reported.
    """

    def __init__(self, base_url: str = "http://localhost:1234/v1", api_key: str | None = None, timeout: float = 300,
                 allow_remote: bool = False, retries: int = 3):
        u = urlparse(base_url)
        if u.hostname not in LOOPBACK and not allow_remote:
            raise RemoteEndpointRefused(f"{base_url} is not on this machine; pass --allow-remote to use it")
        self.base_url = base_url.rstrip("/")
        self._https = u.scheme == "https"
        self._host, self._port = u.hostname, u.port or (443 if self._https else 80)
        self._prefix = u.path.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.retries = retries
        self._conn: http.client.HTTPConnection | None = None

    def _connection(self) -> http.client.HTTPConnection:
        if self._conn is None:
            cls = http.client.HTTPSConnection if self._https else http.client.HTTPConnection
            self._conn = cls(self._host, self._port, timeout=self.timeout)
        return self._conn

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _send(self, method: str, path: str, body: dict | None = None) -> http.client.HTTPResponse:
        headers = {"Content-Type": "application/json", "Accept": "text/event-stream, application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        conn = self._connection()
        conn.request(method, self._prefix + path, body=json.dumps(body).encode() if body is not None else None,
                     headers=headers)
        resp = conn.getresponse()
        if resp.status >= 400:
            detail = resp.read(500).decode("utf-8", errors="replace")
            self.close()
            raise HTTPStatusError(f"HTTP {resp.status}: {detail}")
        return resp

    def models(self) -> list[str]:
        for attempt in range(self.retries + 1):
            try:
                return [m["id"] for m in json.loads(self._send("GET", "/models").read()).get("data", [])]
            except (ConnectionError, http.client.HTTPException, OSError):
                self.close()
                if attempt == self.retries:
                    raise
                time.sleep(0.25 * 2 ** attempt)
        return []

    def complete(self, model: str, task: Task, *, temperature: float | None = 0.0, seed: int = 7,
                 max_tokens: int = 512) -> Completion:
        body = {"model": model, "messages": [{"role": "user", "content": task.prompt}], "seed": seed,
                "max_tokens": max_tokens, "stream": True, "stream_options": {"include_usage": True}}
        if temperature is not None:          # None: the model's own default
            body["temperature"] = temperature
        for attempt in range(self.retries + 1):
            c = self._stream(body)
            c.retries = attempt
            dropped = c.error and c.ttft_s is None and not c.error.startswith("HTTPStatusError")
            if not dropped or attempt == self.retries:
                return c
            time.sleep(0.25 * 2 ** attempt)
        return c

    def _stream(self, body: dict) -> Completion:
        start = time.perf_counter()
        ttft, parts, chunks, usage = None, [], 0, None
        try:
            resp = self._send("POST", "/chat/completions", body)
            while True:
                raw = resp.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    resp.read()                       # finish the body so the connection can be reused
                    break
                event = json.loads(payload)
                usage = event.get("usage") or usage
                for choice in event.get("choices") or []:
                    delta = choice.get("delta") or {}
                    piece = delta.get("content") or ""
                    thought = delta.get("reasoning_content") or delta.get("reasoning") or ""
                    if piece or thought:
                        chunks += 1
                        if ttft is None:
                            ttft = time.perf_counter() - start
                    parts.append(piece)
        except (http.client.HTTPException, HTTPStatusError, TimeoutError, json.JSONDecodeError, OSError) as e:
            self.close()
            return Completion("", ttft, time.perf_counter() - start, chunks, False, error=f"{type(e).__name__}: {e}")
        total = time.perf_counter() - start
        tokens = (usage or {}).get("completion_tokens")
        return Completion("".join(parts), ttft, total, tokens if tokens else chunks, bool(tokens))


def _unit(*parts) -> float:
    """A number in [0, 1) fixed by its inputs: the same on every machine and every run."""
    h = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(h[:8], "big") / 2**64


def _wrong(task: Task) -> str:
    e = task.expected
    if task.kind == "extract":
        return json.dumps({**e, "quantity": e["quantity"] + 1})
    if task.kind == "arith":
        return str(e + 3)
    if task.kind == "classify":
        return {"mystery": "travel", "science": "cooking", "cooking": "science", "travel": "mystery"}[e]
    return ", ".join(reversed(e))


def _right(task: Task) -> str:
    e = task.expected
    if task.kind == "extract":
        return "```json\n" + json.dumps(e) + "\n```"
    if task.kind == "sort":
        return ", ".join(e)
    return str(e)


class Mock:
    """Invented models with a set accuracy per task kind and set speeds. Deterministic; nothing sleeps."""

    PROFILES = {
        "mock-small-fast": {"acc": {"extract": 0.7, "arith": 0.6, "classify": 0.9, "sort": 0.7}, "tps": 140,
                            "ttft": 0.08},
        "mock-mid": {"acc": {"extract": 0.9, "arith": 0.8, "classify": 0.95, "sort": 0.85}, "tps": 75, "ttft": 0.15},
        "mock-large-slow": {"acc": {"extract": 1.0, "arith": 0.95, "classify": 1.0, "sort": 0.95}, "tps": 28,
                            "ttft": 0.4},
    }

    def models(self) -> list[str]:
        return list(self.PROFILES)

    def complete(self, model: str, task: Task, *, temperature: float = 0.0, seed: int = 7,
                 max_tokens: int = 512) -> Completion:
        p = self.PROFILES.get(model)
        if p is None:
            return Completion("", None, 0.0, 0, False, error=f"unknown mock model {model}")
        ok = _unit(model, task.id, seed) < p["acc"][task.kind]
        text = _right(task) if ok else _wrong(task)
        tokens = max(2, len(text) // 4)
        jitter = 0.85 + 0.3 * _unit("t", model, task.id, seed)
        ttft = p["ttft"] * jitter
        return Completion(text, ttft, ttft + (tokens - 1) / (p["tps"] * jitter), tokens, True)
