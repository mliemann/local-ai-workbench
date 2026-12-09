"""Write a run as results.json (everything), report.md (the table) and report.html (table and chart, one file)."""
from __future__ import annotations

import html
import json
from pathlib import Path

from .style import page
from .tasks import KINDS


def _fmt(v, nd=2, unit=""):
    return "n/a" if v is None else f"{v:.{nd}f}{unit}"


def markdown(data: dict) -> str:
    m, s = data["meta"], data["summary"]
    lines = [
        "# Local-AI workbench results", "",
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
    lines += ["", "Quality is the mean score from 0 to 1, checked by script against the expected answer. "
              "Decode tokens/s is every token after the first, over the time they took, across all replies."]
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
        dots.append(f'<g class="pt" tabindex="0"><title>{label}: quality {q:.2f}, {tps:.1f} tokens/s</title>'
                    f'<circle cx="{sx(tps):.1f}" cy="{sy(q):.1f}" r="18" fill="transparent"/>'
                    f'<circle cx="{sx(tps):.1f}" cy="{sy(q):.1f}" r="6" class="dot"/>'
                    f'<text x="{sx(tps) + dx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" class="lbl">'
                    f'{label}</text></g>')
    return (f'<svg class="chart" viewBox="0 0 {W} {H}" role="img" aria-label="Quality against tokens per second, '
            f'one point per model">{"".join(grid)}<line x1="{L}" x2="{W - R}" y1="{sy(0):.1f}" y2="{sy(0):.1f}" '
            f'class="axis"/>{"".join(dots)}<text x="{(W + L) / 2}" y="{H - 8}" text-anchor="middle" class="axt">'
            f'Decode tokens per second (further right is faster)</text><text transform="translate(14 '
            f'{(H - B + T) / 2}) rotate(-90)" text-anchor="middle" class="axt">Quality (0 to 1)</text></svg>')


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
    tiles = [(f"{best_q[1]['quality']:.2f}", f"best quality, {html.escape(best_q[0])}")]
    if best_s:
        tiles.append((f"{best_s[1]['decode_tokens_per_s']:.0f}", f"tokens/s, fastest, {html.escape(best_s[0])}"))
    tiles.append((str(len(s)), f"models, {m['suite']['size']} tasks each"))
    if gate is not None:
        passed = sum(1 for r in s.values() if r.get("passes_gate"))
        tiles.append((f"{passed} / {len(s)}", f"pass the {gate:.2f} quality gate"))
    return '<ul class="tiles">' + "".join(f'<li class="frame tile"><p class="metric">{a}</p><p class="what">{b}</p>'
                                          f"</li>" for a, b in tiles) + "</ul>"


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
    gate_head = "<th>Gate</th>" if gate is not None else ""
    temp = m["params"]["temperature"]
    body = f"""
<section class="head">
<p class="kicker">Benchmark report</p>
<h1>Which local model fits the job?</h1>
<p class="lead">The same {m['suite']['size']} synthetic tasks for every model, scored by script.
Seed {m['suite']['seed']}, suite fingerprint <code>{m['suite']['fingerprint']}</code>,
temperature {"the model's default" if temp is None else temp}, {m['params']['repeats']} trial(s).
{html.escape(env['os'])} {html.escape(env['arch'])}, Python {html.escape(env['python'])}{hw}.</p>
</section>
{_tiles(m, s, gate)}
<h2>Quality against speed</h2>
<div class="frame">{_scatter(s)}</div>
<h2>Scores by task kind</h2>
<div class="scroll"><table><thead><tr><th>Model</th><th>Quality</th>{"".join(f"<th>{k}</th>" for k in KINDS)}
<th>Tokens/s</th><th>First token</th><th>Latency p50 / p90</th><th>Errors</th>{gate_head}</tr></thead>
<tbody>{"".join(rows)}</tbody></table></div>
{f"<h2>Most-missed checks</h2><ul>{''.join(misses)}</ul>" if misses else ""}
{f"<h2>Skipped</h2><ul>{skipped}</ul>" if skipped else ""}
<p class="note">Quality is the mean score from 0 to 1, each reply checked by script against its expected answer
(order notes get partial credit per field). Decode tokens/s is every token after the first, over the time they
took, across all replies; first token is the time to the first streamed token, after one warm-up request per model.
Every reply is in results.json.</p>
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
