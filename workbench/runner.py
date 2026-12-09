"""Run one task suite across several models, one model at a time, and summarize quality and speed."""
from __future__ import annotations

import platform
import re
import shlex
import statistics
import subprocess
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from urllib.parse import urlparse

from . import __version__
from .scoring import checks, score_checks
from .tasks import KINDS, Task, suite_fingerprint


@dataclass
class Record:
    model: str
    task_id: str
    kind: str
    repeat: int
    score: float
    ttft_s: float | None
    total_s: float
    completion_tokens: int
    tokens_per_s: float | None
    reply: str
    checks: dict = field(default_factory=dict)
    retries: int = 0
    error: str | None = None


@dataclass
class Run:
    meta: dict
    records: list[Record] = field(default_factory=list)
    skipped: dict = field(default_factory=dict)       # model -> why it was not run
    gate: float | None = None                          # the quality a model needs to pass

    def summary(self) -> dict:
        out = {}
        for model in dict.fromkeys(r.model for r in self.records):
            rs = [r for r in self.records if r.model == model]
            ok = [r for r in rs if r.error is None]
            # Throughput over every reply (tokens after the first, over the time they took): a per-reply median
            # would be ruled by two-token answers, whose decode time is mostly timer noise.
            dec = [(r.completion_tokens - 1, r.total_s - r.ttft_s) for r in ok
                   if r.ttft_s is not None and r.completion_tokens >= 2 and r.total_s > r.ttft_s]
            dec_t = sum(t for _, t in dec)
            tps = sum(n for n, _ in dec) / dec_t if dec and dec_t > 0 else None
            ttft = [r.ttft_s for r in ok if r.ttft_s is not None]
            lat = sorted(r.total_s for r in ok)
            out[model] = {
                "n": len(rs),
                "errors": len(rs) - len(ok),
                "quality": round(statistics.fmean(r.score for r in rs), 4) if rs else 0.0,
                "quality_by_kind": {k: round(statistics.fmean(r.score for r in rs if r.kind == k), 4)
                                    for k in KINDS if any(r.kind == k for r in rs)},
                "decode_tokens_per_s": round(tps, 2) if tps else None,
                "output_tokens": sum(r.completion_tokens for r in ok),
                "median_ttft_s": round(statistics.median(ttft), 3) if ttft else None,
                "p50_latency_s": round(lat[len(lat) // 2], 3) if lat else None,
                "p90_latency_s": round(lat[min(len(lat) - 1, int(len(lat) * 0.9))], 3) if lat else None,
                "failed_checks": dict(Counter(f"{r.kind}.{k}" for r in rs for k, v in r.checks.items() if not v)
                                      .most_common(5)),
                "retries": sum(r.retries for r in rs),
            }
            if self.gate is not None:
                out[model]["passes_gate"] = out[model]["quality"] >= self.gate and not out[model]["errors"]
        return out

    def to_dict(self) -> dict:
        return {"meta": self.meta, "gate": self.gate, "summary": self.summary(), "skipped": self.skipped,
                "records": [asdict(r) for r in self.records]}


_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_PHONE = re.compile(r"\+?\d[\d ().-]{8,}\d")


def redact(text: str) -> str:
    """Mask anything shaped like an email address or phone number in a saved reply. Models invent them."""
    return _PHONE.sub("[phone]", _EMAIL.sub("[email]", text))


def _r(x: float | None) -> float | None:
    """Timings to a tenth of a millisecond: finer digits are timer noise (and look like long ID numbers)."""
    return None if x is None else round(x, 4)


def safe_endpoint(url: str | None) -> str | None:
    """Keep a local endpoint's address in the results; hide any other host (it could be a private machine)."""
    if not url:
        return None
    u = urlparse(url)
    return url if u.hostname in ("localhost", "127.0.0.1", "::1") else f"{u.scheme}://<remote>"


def environment(hardware_label: str | None) -> dict:
    """What a reader needs to judge the speed numbers. No host name, user name or path."""
    return {"os": platform.system(), "os_release": platform.release(), "arch": platform.machine(),
            "python": platform.python_version(), "hardware_label": hardware_label}


def run_guard(cmd: str | None) -> tuple[bool, str]:
    """Run the guard command (for example a resource check). A non-zero exit means: do not start the next model."""
    if not cmd:
        return True, ""
    args = cmd if sys.platform == "win32" else shlex.split(cmd)
    p = subprocess.run(args, capture_output=True, text=True, shell=False)
    return p.returncode == 0, (p.stdout + p.stderr).strip()


def run(backend, models: list[str], tasks: list[Task], *, seed: int, repeats: int = 1, temperature: float | None = 0.0,
        max_tokens: int = 512, warmup: bool = True, guard: str | None = None, loader=None,
        endpoint: str | None = None, hardware_label: str | None = None, per_kind: int | None = None,
        gate: float | None = None, progress=None) -> Run:
    meta = {
        "tool": "local-ai-workbench", "version": __version__,
        "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "suite": {"seed": seed, "per_kind": per_kind, "size": len(tasks), "fingerprint": suite_fingerprint(tasks)},
        "params": {"temperature": temperature, "max_tokens": max_tokens, "repeats": repeats, "warmup": warmup},
        "backend": type(backend).__name__, "endpoint": safe_endpoint(endpoint), "models": models,
        "environment": environment(hardware_label), "guard": bool(guard),
    }
    result = Run(meta, gate=gate)
    for model in models:
        ok, why = run_guard(guard)
        if not ok:
            result.skipped[model] = f"guard refused: {why[-300:]}"
            continue
        if loader:
            try:
                loader.load(model)
            except Exception as e:  # noqa: BLE001 - one bad model must not end the run
                result.skipped[model] = f"load failed: {e}"
                continue
        try:
            if warmup and tasks:
                backend.complete(model, tasks[0], temperature=temperature, seed=seed, max_tokens=16)
            for rep in range(repeats):
                for t in tasks:
                    c = backend.complete(model, t, temperature=temperature, seed=seed, max_tokens=max_tokens)
                    ch = {} if c.error else checks(t, c.text)
                    rec = Record(model, t.id, t.kind, rep, score_checks(t.kind, ch) if ch else 0.0, _r(c.ttft_s),
                                 _r(c.total_s), c.completion_tokens, _r(c.tokens_per_s), redact(c.text), ch,
                                 getattr(c, "retries", 0), c.error)
                    result.records.append(rec)
                    if progress:
                        progress(rec)
        finally:
            if loader:
                loader.unload(model)
    result.meta["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return result


class LmsLoader:
    """Load one model at a time with LM Studio's `lms` CLI, so only one model holds GPU memory during its run."""

    def __init__(self, exe: str = "lms", context_length: int | None = 4096):
        self.exe = exe
        self.context_length = context_length

    def _lms(self, *args: str) -> None:
        p = subprocess.run([self.exe, *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if p.returncode != 0:
            raise RuntimeError((p.stderr or p.stdout).strip()[-300:])

    def load(self, model: str) -> None:
        extra = ["--context-length", str(self.context_length)] if self.context_length else []
        self._lms("load", model, "--yes", "--identifier", model, *extra)

    def unload(self, model: str) -> None:
        try:
            self._lms("unload", model)
        except RuntimeError:
            pass
