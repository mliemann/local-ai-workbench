"""Write a run as results.json (everything), report.md (the table) and report.html (table and chart, one file)."""
from __future__ import annotations

import html
import json
from pathlib import Path

from .style import page
from .tasks import KINDS

# Plain names for the four task kinds; the technical name stays beside each one.
KIND_LABELS = {
    "extract": ("Order notes", "turn a customer's order message into structured data (JSON)"),
    "arith": ("Word problems", "a two-step stock or garden sum with one whole-number answer"),
    "classify": ("Book shelving", "put a short book blurb on the right one of four library shelves"),
    "sort": ("Sorting", "put a list of plant names in alphabetical order"),
}

SYNTHETIC = ("The tasks are made up (synthetic), set in an invented garden-supply shop with a lending library. "
             "Shows the method, not real company or customer figures.")


def _three_parts(m: dict, s: dict, gate) -> list[tuple[str, str]]:
    """The plain-English opening every report carries: what this is, why it matters, what it solves."""
    size = m["suite"]["size"]
    solves = ("It answers which model is good enough for the job before anyone relies on it, "
              "and shows how fast each one is, because a right answer that takes seconds can still be too slow.")
    if gate is not None:
        solves += f" Here a model passes if it scores at least {gate:.2f} with no failed requests."
    return [
        ("What you're looking at",
         f"{len(s)} AI model{'s' if len(s) != 1 else ''} running on one computer, each given the same {size} "
         f"made-up tasks. A script marks every answer right or wrong and times every reply."),
        ("Why it matters",
         "Models are usually picked by trying a few prompts by hand, which no one can check or repeat. "
         "Here every model takes the same test, so the scores compare fairly and anyone can rerun it."),
        ("What it solves", solves),
    ]


def _glossary(gate) -> list[tuple[str, str, str]]:
    """(plain name, technical name, meaning) for every number on the page."""
    rows = [
        ("Score", "quality, 0 to 1",
         "The share of the test the model got right: the average over all tasks, checked by script against the "
         "known answer. 1.00 means every answer was right. Order notes get partial credit per field."),
    ]
    if gate is not None:
        rows.append(("Pass bar", "quality gate",
                     f"The score a model must reach to pass, {gate:.2f} for this run. "
                     "A model with any failed request does not pass."))
    rows += [
        ("Writing speed", "decode tokens/s",
         "How fast the model writes once it has started. A token is a word or part of a word. "
         "Counted over every token after the first, across all replies."),
        ("Wait to start", "first token, median",
         "How long before the answer starts to appear, for a typical reply."),
        ("Reply time", "latency p50 / p90",
         "How long a whole reply takes. p50 is a typical reply (half are quicker), "
         "p90 a slow one (9 in 10 are quicker)."),
        ("Failed requests", "errors", "Questions that got no reply at all, for example a timeout."),
        ("Seed and fingerprint", "suite",
         "The seed is the number the test is generated from. The fingerprint is a short code computed from every "
         "question. Two runs with the same fingerprint asked exactly the same questions."),
    ]
    return rows


def _fmt(v, nd=2, unit=""):
    return "n/a" if v is None else f"{v:.{nd}f}{unit}"


def markdown(data: dict) -> str:
    m, s = data["meta"], data["summary"]
    lines = [
        "# Local-AI workbench results", "",
        *[f"**{h}:** {t}\n" for h, t in _three_parts(m, s, data.get("gate"))],
        SYNTHETIC, "",
        "## Run details", "",
        f"Suite: seed {m['suite']['seed']}, {m['suite']['size']} tasks, fingerprint `{m['suite']['fingerprint']}`. "
        f"Temperature {m['params']['temperature']}, {m['params']['repeats']} repeat(s). Backend {m['backend']}.",
        f"Environment: {m['environment']['os']} {m['environment']['arch']}, Python {m['environment']['python']}"
        + (f", {m['environment']['hardware_label']}" if m["environment"].get("hardware_label") else "") + ".", "",
        "| Model | Quality | " + " | ".join(KINDS) + " | Decode tokens/s | First token (median) | Latency p50 / p90 "
        "| Errors |",
        "|---|---:|" + "---:|" * len(KINDS) + "---:|---:|---:|---:|",
    ]
    for model, r in sorted(s.items(), key=lambda kv: -kv[1]["quality"]):
        kinds = " | ".join(_fmt(r["quality_by_kind"].get(k)) for k in KINDS)
        lines.append(f"| {model} | {r['quality']:.2f} | {kinds} | {_fmt(r['decode_tokens_per_s'], 1)} | "
                     f"{_fmt(r['median_ttft_s'], 2, ' s')} | {_fmt(r['p50_latency_s'], 2)} / "
                     f"{_fmt(r['p90_latency_s'], 2)} s | {r['errors']} |")
    for model, why in data.get("skipped", {}).items():
        lines.append(f"\nSkipped {model}: {why}")
    lines += ["", "Task kinds: " + "; ".join(f"{k} ({KIND_LABELS[k][0].lower()}): {KIND_LABELS[k][1]}"
                                           for k in KINDS) + ".",
              "", "## What the numbers mean", ""]
    lines += [f"- **{name}** ({term}): {what}" for name, term, what in _glossary(data.get("gate"))]
    return "\n".join(lines) + "\n"


def _scatter(summary: dict) -> str:
    """Quality (y) against decode speed (x). Every point is labeled with its model, so color carries no identity."""
    pts = [(m, r["decode_tokens_per_s"], r["quality"]) for m, r in summary.items() if r["decode_tokens_per_s"]]
    if not pts:
        return "<p>No speed data to chart.</p>"
    W, H, L, R, T, B = 720, 380, 56, 28, 20, 48
    xmax = max(p[1] for p in pts) * 1.18

    def sx(v):
        return L + (W - L - R) * v / xmax

    def sy(v):
        return T + (H - T - B) * (1 - v)

    grid = []
    for q in (0, 0.25, 0.5, 0.75, 1.0):
        grid.append(f'<line x1="{L}" x2="{W - R}" y1="{sy(q):.1f}" y2="{sy(q):.1f}" class="grid"/>'
                    f'<text x="{L - 8}" y="{sy(q) + 4:.1f}" text-anchor="end" class="tick">{q:.2f}</text>')
    raw = xmax / 5
    step = next(s for s in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 10**9) if s >= raw)
    x = 0
    while x <= xmax:
        grid.append(f'<text x="{sx(x):.1f}" y="{H - B + 18}" text-anchor="middle" class="tick">{x:g}</text>')
        x += step
    dots, placed = [], []
    for name, tps, q in sorted(pts, key=lambda p: (-p[2], p[1])):
        label = html.escape(name)
        anchor = "end" if sx(tps) > W * 0.65 else "start"
        dx = -12 if anchor == "end" else 12
        ly = sy(q) + 4
        while any(abs(ly - y) < 15 and abs(sx(tps) - x) < 160 for x, y in placed):   # keep labels apart
            ly += 15
        placed.append((sx(tps), ly))
        dots.append(f'<g class="pt" tabindex="0"><title>{label}: score {q:.2f}, {tps:.1f} tokens/s</title>'
                    f'<circle cx="{sx(tps):.1f}" cy="{sy(q):.1f}" r="18" fill="transparent"/>'
                    f'<circle cx="{sx(tps):.1f}" cy="{sy(q):.1f}" r="6" class="dot"/>'
                    f'<text x="{sx(tps) + dx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" class="lbl">'
                    f'{label}</text></g>')
    return (f'<svg class="chart" viewBox="0 0 {W} {H}" role="img" aria-label="Score against writing speed, '
            f'one point per model">{"".join(grid)}<line x1="{L}" x2="{W - R}" y1="{sy(0):.1f}" y2="{sy(0):.1f}" '
            f'class="axis"/>{"".join(dots)}<text x="{(W + L) / 2}" y="{H - 8}" text-anchor="middle" class="axt">'
            f'Writing speed, tokens per second (further right is faster)</text><text transform="translate(14 '
            f'{(H - B + T) / 2}) rotate(-90)" text-anchor="middle" class="axt">'
            f'Score, quality 0 to 1 (higher is better)</text></svg>')


def _cell(v):
    if v is None:
        return "<td>n/a</td>"
    return f'<td class="heat" style="--a:{0.06 + 0.42 * v:.2f}"><span>{v:.2f}</span></td>'


def _tiles(m: dict, s: dict, gate) -> str:
    if not s:
        return ""
    best_q = max(s.items(), key=lambda kv: kv[1]["quality"])
    fast = [kv for kv in s.items() if kv[1]["decode_tokens_per_s"]]
    best_s = max(fast, key=lambda kv: kv[1]["decode_tokens_per_s"]) if fast else None
    tiles = [(f"{best_q[1]['quality']:.2f}", f"best score (quality), {html.escape(best_q[0])}")]
    if best_s:
        tiles.append((f"{best_s[1]['decode_tokens_per_s']:.0f}",
                      f"tokens/s, fastest writer, {html.escape(best_s[0])}"))
    tiles.append((str(len(s)), f"models, {m['suite']['size']} tasks each"))
    if gate is not None:
        passed = sum(1 for r in s.values() if r.get("passes_gate"))
        tiles.append((f"{passed} / {len(s)}", f"reach the {gate:.2f} pass bar (quality gate)"))
    return '<ul class="tiles">' + "".join(f'<li class="frame tile"><p class="metric">{a}</p><p class="what">{b}</p>'
                                          f"</li>" for a, b in tiles) + "</ul>"


def _term(t: str) -> str:
    """The technical name, kept in small text under a plain column label."""
    return f'<span class="term">{html.escape(t)}</span>'


def html_report(data: dict) -> str:
    m, s, gate = data["meta"], data["summary"], data.get("gate")
    rows = []
    for model, r in sorted(s.items(), key=lambda kv: -kv[1]["quality"]):
        verdict = ""
        if gate is not None:
            verdict = '<td class="pass">pass</td>' if r.get("passes_gate") else '<td class="fail">below</td>'
        rows.append(f"<tr><th scope='row'>{html.escape(model)}</th><td>{r['quality']:.2f}</td>"
                    + "".join(_cell(r["quality_by_kind"].get(k)) for k in KINDS)
                    + f"<td>{_fmt(r['decode_tokens_per_s'], 1)}</td><td>{_fmt(r['median_ttft_s'], 2, ' s')}</td>"
                    f"<td>{_fmt(r['p50_latency_s'], 2)} / {_fmt(r['p90_latency_s'], 2)} s</td>"
                    f"<td>{r['errors']}</td>{verdict}</tr>")
    misses = []
    for model, r in sorted(s.items(), key=lambda kv: -kv[1]["quality"]):
        fc = r.get("failed_checks") or {}
        if fc:
            misses.append(f"<li><strong>{html.escape(model)}</strong>: "
                          + ", ".join(f"{html.escape(k)} ({n})" for k, n in fc.items()) + "</li>")
    skipped = "".join(f"<li>{html.escape(k)}: {html.escape(v)}</li>" for k, v in data.get("skipped", {}).items())
    env = m["environment"]
    hw = f", {html.escape(env['hardware_label'])}" if env.get("hardware_label") else ""
    gate_head = (f"<th title='The score a model must reach to pass'>Pass bar{_term('gate')}</th>"
                 if gate is not None else "")
    temp = m["params"]["temperature"]
    temp_txt = ("the model's default" if temp is None
                else f"{temp} (how much randomness the model may use; 0 means none)")
    parts = "".join(f'<div class="frame"><h3>{h}</h3><p>{html.escape(t)}</p></div>'
                    for h, t in _three_parts(m, s, gate))
    kind_heads = "".join(f"<th title='{html.escape(KIND_LABELS[k][1][0].upper() + KIND_LABELS[k][1][1:], quote=True)}'>"
                         f"{KIND_LABELS[k][0]}{_term(k)}</th>" for k in KINDS)
    kinds_plain = "; ".join(f"<strong>{KIND_LABELS[k][0].lower()}</strong>: {html.escape(KIND_LABELS[k][1])}"
                            for k in KINDS)
    terms = "".join(f"<dt>{name} <span class=\"term\">{term}</span></dt><dd>{what}</dd>"
                    for name, term, what in _glossary(gate))
    body = f"""
<section class="head">
<p class="kicker">Benchmark report</p>
<h1>Which local AI model is good enough for the job?</h1>
<p class="lead">The same {m['suite']['size']} made-up tasks for every model, scored by a script for right answers
and for speed. Anyone can rerun the test and check the result.</p>
</section>
<section class="parts" aria-label="About this report">{parts}</section>
<p class="note">{SYNTHETIC}</p>
{_tiles(m, s, gate)}
<h2>Score against speed</h2>
<p class="note">Each dot is one model. Higher means more answers right, further right means it writes faster.
The top right is best.</p>
<div class="frame">{_scatter(s)}</div>
<h2>Scores by type of task</h2>
<p class="note">One row per model, best score first. The four task types: {kinds_plain}.
Shading is darker for higher scores.</p>
<div class="scroll"><table><thead><tr><th>Model</th>
<th title="Share of the test answered right, 0 to 1">Score{_term('quality')}</th>{kind_heads}
<th title="How fast it writes once started">Writing speed{_term('tokens/s')}</th>
<th title="Typical wait before the answer starts">Wait to start{_term('first token')}</th>
<th title="Typical and slow time for a whole reply">Reply time{_term('latency p50 / p90')}</th>
<th title="Questions that got no reply">Failed{_term('errors')}</th>{gate_head}</tr></thead>
<tbody>{"".join(rows)}</tbody></table></div>
{f"<h2>Where models went wrong</h2><p class='note'>The checks each model failed most often, as task type and "
 f"check name, with how many times.</p><ul>{''.join(misses)}</ul>" if misses else ""}
{f"<h2>Skipped models</h2><p class='note'>Models that were not run, and why.</p><ul>{skipped}</ul>"
 if skipped else ""}
<h2>What the numbers mean</h2>
<dl class="terms">{terms}</dl>
<p class="note">Run details: seed {m['suite']['seed']}, suite fingerprint <code>{m['suite']['fingerprint']}</code>,
temperature {temp_txt}, {m['params']['repeats']} trial(s), one warm-up request per model before timing.
{html.escape(env['os'])} {html.escape(env['arch'])}, Python {html.escape(env['python'])}{hw}.
Every reply and every check is in results.json.</p>
"""
    return page("Local-AI workbench results", body)


def write(data: dict, out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {"json": out_dir / "results.json", "md": out_dir / "report.md", "html": out_dir / "report.html"}
    paths["json"].write_text(json.dumps(data, indent=2), encoding="utf-8")
    paths["md"].write_text(markdown(data), encoding="utf-8")
    paths["html"].write_text(html_report(data), encoding="utf-8")
    return paths


def index_page(root: Path) -> Path:
    """results/index.html: every run under `root`, newest first, linked to its report."""
    runs = []
    for f in sorted(root.glob("*/results.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        s = d.get("summary", {})
        best = max(s.items(), key=lambda kv: kv[1]["quality"]) if s else None
        label = f"{html.escape(best[0])} ({best[1]['quality']:.2f})" if best else "n/a"
        runs.append((d["meta"].get("started", ""), f.parent.name, d, label))
    rows = "".join(
        f"<tr><th scope='row'><a href='{html.escape(name)}/report.html'>{html.escape(name)}</a></th>"
        f"<td>{html.escape(started[:16].replace('T', ' '))}</td><td>{len(d.get('summary', {}))}</td>"
        f"<td>{d['meta']['suite']['size']}</td><td><code>{d['meta']['suite']['fingerprint']}</code></td>"
        f"<td>{label}</td></tr>"
        for started, name, d, label in sorted(runs, key=lambda r: r[0], reverse=True))
    body = f"""<section class="head"><p class="kicker">Runs on this machine</p><h1>Benchmark runs</h1>
<p class="lead">Every run in this folder. Runs with the same suite fingerprint asked exactly the same questions and
can be compared with <code>python -m workbench compare</code>.</p></section>
<div class="scroll"><table><thead><tr><th>Run</th><th>Started</th><th>Models</th><th>Tasks</th><th>Suite</th>
<th>Best quality</th></tr></thead><tbody>{rows or "<tr><td colspan=6>No runs yet.</td></tr>"}</tbody></table></div>"""
    out = root / "index.html"
    out.write_text(page("Local-AI workbench runs", body, home="index.html"), encoding="utf-8")
    return out
