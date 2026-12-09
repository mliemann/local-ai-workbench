"""Command line: `python -m workbench <command>`.

  run      run the suite across models and write results.json, report.md and report.html
  models   list the models the endpoint serves
  suite    print the suite (or one task) for a seed, with its fingerprint
  compare  check two results files: same suite, and how far quality and speed moved
  view     write an index of every run and open it in the browser
  report   rebuild a run's summary and reports from its results.json (no model is asked again)
"""
from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from pathlib import Path

from . import __version__
from .backends import Mock, OpenAICompatible
from .report import index_page, markdown, write
from .runner import LmsLoader, Record, Run, run
from .scoring import CHECKS, checks, score_checks
from .tasks import KINDS, generate, suite_fingerprint

DEFAULT_ENDPOINT = "http://localhost:1234/v1"   # LM Studio; Ollama is http://localhost:11434/v1


def _check_names(task) -> list[str]:
    """The named checks a reply to this task is graded on (an empty reply runs every check)."""
    return list(CHECKS[task.kind]("", task.expected))


def _temperature(v: str):
    return None if v == "model" else float(v)


def _backend(a):
    return Mock() if a.mock else OpenAICompatible(a.endpoint, a.api_key, allow_remote=a.allow_remote)


def cmd_models(a) -> int:
    for m in _backend(a).models():
        print(m)
    return 0


def cmd_suite(a) -> int:
    tasks = generate(a.seed, a.per_kind, tuple(a.kinds))
    if a.json:
        listing = {"seed": a.seed, "fingerprint": suite_fingerprint(tasks),
                   "tasks": [{"id": t.id, "kind": t.kind, "prompt": t.prompt, "expected": t.expected,
                              "checks": _check_names(t)} for t in tasks]}
        print(json.dumps(listing, indent=2))
        return 0
    print(f"seed {a.seed}, {len(tasks)} tasks, fingerprint {suite_fingerprint(tasks)}")
    if a.show:
        for t in tasks:
            if a.show == "all" or t.id == a.show:
                print(f"\n--- {t.id}\n{t.prompt}\nexpected: {json.dumps(t.expected)}")
    return 0


def cmd_run(a) -> int:
    backend = _backend(a)
    models = a.models or (backend.models() if a.mock else [])
    if not models:
        print("Name the models to run with --models (see `python -m workbench models`).", file=sys.stderr)
        return 2
    tasks = generate(a.seed, a.per_kind, tuple(a.kinds))

    def progress(r):
        mark = "ok " if r.score == 1 else "err" if r.error else f"{r.score:.2f}"
        speed = f"{r.tokens_per_s:6.1f} tok/s" if r.tokens_per_s else "     n/a    "
        print(f"  {r.model:<32} {r.task_id:<14} {mark:>4}  {speed}", flush=True)

    result = run(backend, models, tasks, seed=a.seed, repeats=a.repeats, temperature=a.temperature,
                 max_tokens=a.max_tokens, warmup=not a.no_warmup, guard=a.guard,
                 loader=LmsLoader(context_length=a.context_length) if a.load_with_lms else None,
                 endpoint=None if a.mock else a.endpoint, hardware_label=a.hardware_label, per_kind=a.per_kind,
                 gate=a.gate, progress=None if a.quiet else progress)
    data = result.to_dict()
    paths = write(data, Path(a.out))
    index_page(Path(a.out).parent)
    print("\n" + markdown(data))
    print(f"Wrote {paths['json']}, {paths['md']} and {paths['html']}")
    if not result.records or result.skipped:
        return 1
    if a.gate is not None:
        failed = [m for m, r in data["summary"].items() if not r.get("passes_gate")]
        print(f"Gate {a.gate}: " + ("every model passes" if not failed else f"below the gate: {', '.join(failed)}"))
        return 1 if failed else 0
    return 0


def cmd_compare(a) -> int:
    x, y = (json.loads(Path(p).read_text(encoding="utf-8")) for p in (a.a, a.b))
    same = x["meta"]["suite"]["fingerprint"] == y["meta"]["suite"]["fingerprint"]
    print(f"suite fingerprints {'match' if same else 'DIFFER'}: "
          f"{x['meta']['suite']['fingerprint']} / {y['meta']['suite']['fingerprint']}")
    worst = 0.0
    for model in sorted(set(x["summary"]) & set(y["summary"])):
        qa, qb = x["summary"][model]["quality"], y["summary"][model]["quality"]
        sa, sb = x["summary"][model]["decode_tokens_per_s"], y["summary"][model]["decode_tokens_per_s"]
        worst = max(worst, abs(qa - qb))
        speed = f"{sa} -> {sb} tok/s" if sa and sb else "speed n/a"
        print(f"  {model:<32} quality {qa:.3f} -> {qb:.3f} (delta {qb - qa:+.3f}), {speed}")
    ok = same and worst <= a.tolerance
    print("reproducible within tolerance" if ok else f"NOT reproducible (tolerance {a.tolerance})")
    return 0 if ok else 1


def cmd_report(a) -> int:
    folder = Path(a.folder)
    data = json.loads((folder / "results.json").read_text(encoding="utf-8"))
    records = [Record(**rec) for rec in data["records"]]
    if a.rescore:   # grade the saved replies again with today's checks (same suite: rebuilt from its seed and size)
        suite = data["meta"]["suite"]
        tasks = {t.id: t for t in generate(suite["seed"], suite["per_kind"])}
        if suite_fingerprint(list(tasks.values())) != suite["fingerprint"]:
            print("This version of the suite generator no longer builds the run's suite; can't rescore.",
                  file=sys.stderr)
            return 1
        for rec in records:
            if rec.error is None:
                rec.checks = checks(tasks[rec.task_id], rec.reply)
                rec.score = score_checks(rec.kind, rec.checks)
    r = Run(data["meta"], records, data.get("skipped", {}), a.gate if a.gate is not None else data.get("gate"))
    paths = write(r.to_dict(), folder)
    index_page(folder.parent)
    print(f"Rebuilt {paths['md']} and {paths['html']}")
    return 0


def cmd_view(a) -> int:
    root = Path(a.results)
    if not root.is_dir():
        print(f"No results folder at {root}. Run `python -m workbench run --mock` first.", file=sys.stderr)
        return 2
    out = index_page(root)
    print(f"Wrote {out}")
    if not a.no_open:
        webbrowser.open(out.resolve().as_uri())
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="workbench", description="Run one synthetic task suite across local models and "
                                "score quality and speed.")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, suite=True):
        sp.add_argument("--endpoint", default=DEFAULT_ENDPOINT, help=f"OpenAI-compatible base URL "
                        f"(default {DEFAULT_ENDPOINT})")
        sp.add_argument("--api-key", default=None, help="only if your local server wants one")
        sp.add_argument("--mock", action="store_true", help="use the built-in mock models (no GPU, no server)")
        sp.add_argument("--allow-remote", action="store_true", help="allow an endpoint that is not on this machine "
                        "(prompts and any API key then leave it)")
        if suite:
            sp.add_argument("--seed", type=int, default=7)
            sp.add_argument("--per-kind", type=int, default=10, help="tasks of each kind (default 10)")
            sp.add_argument("--kinds", nargs="+", default=list(KINDS), choices=KINDS)

    sp = sub.add_parser("run", help="run the suite across models")
    common(sp)
    sp.add_argument("--models", nargs="+", help="model ids as the server names them")
    sp.add_argument("--repeats", "--trials", type=int, default=1, help="ask every task this many times")
    sp.add_argument("--temperature", type=_temperature, default=0.0, help='a number, or "model" for its default')
    sp.add_argument("--gate", type=float, help="quality (0 to 1) each model must reach; exit 1 if one does not")
    sp.add_argument("--max-tokens", type=int, default=512)
    sp.add_argument("--no-warmup", action="store_true")
    sp.add_argument("--guard", help="command run before each model; a non-zero exit skips that model "
                    "(for example a resource check)")
    sp.add_argument("--load-with-lms", action="store_true", help="load and unload each model with LM Studio's lms")
    sp.add_argument("--context-length", type=int, default=4096)
    sp.add_argument("--hardware-label", help='free text for the report, e.g. "12 GB consumer GPU"')
    sp.add_argument("--out", default="results/latest")
    sp.add_argument("--quiet", action="store_true")
    sp.set_defaults(fn=cmd_run)

    sp = sub.add_parser("models", help="list the endpoint's models")
    common(sp, suite=False)
    sp.set_defaults(fn=cmd_models)

    sp = sub.add_parser("suite", help="print the suite for a seed")
    common(sp)
    sp.add_argument("--show", help='a task id, or "all"')
    sp.add_argument("--json", action="store_true", help="every task, its expected answer and its checks, as JSON")
    sp.set_defaults(fn=cmd_suite)

    sp = sub.add_parser("report", help="rebuild a run's reports from its results.json")
    sp.add_argument("folder")
    sp.add_argument("--gate", type=float)
    sp.add_argument("--rescore", action="store_true", help="grade the saved replies again with the current checks")
    sp.set_defaults(fn=cmd_report)

    sp = sub.add_parser("view", help="index every run and open it in the browser")
    sp.add_argument("results", nargs="?", default="results")
    sp.add_argument("--no-open", action="store_true")
    sp.set_defaults(fn=cmd_view)

    sp = sub.add_parser("compare", help="compare two results.json files")
    sp.add_argument("a")
    sp.add_argument("b")
    sp.add_argument("--tolerance", type=float, default=0.05, help="largest quality change still called the same")
    sp.set_defaults(fn=cmd_compare)
    return p


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    return a.fn(a)
