"""The look shared by every page the workbench writes: modern with an Art Deco edge.

Ivory and ink in light mode, deco night and ivory in dark mode, champagne-gold hairlines and stepped-corner frames,
Josefin Sans headings (SIL OFL 1.1, bundled in assets/ with its licence). Gold is decoration only and never carries
text. Pages follow the system theme and offer a toggle. Everything is inlined, so a report is one portable file.
"""
from __future__ import annotations

import base64
from functools import cache
from importlib import resources

TOKENS = {  # name: (light, dark)
    "background": ("#F6F1E7", "#0E1726"),
    "surface": ("#FBF8F1", "#16213A"),
    "text": ("#141A26", "#F3EDE0"),
    "text-secondary": ("#4A4F5C", "#C9C2B3"),
    "accent": ("#7A5C14", "#E0C27A"),
    "accent-2": ("#1F6F5C", "#4FA88C"),
    "on-accent": ("#F6F1E7", "#0E1726"),
    "ornament": ("#C9A24A", "#D4B060"),
    "separator": ("#8A7440", "#8C7A52"),
}


@cache
def _font() -> str:
    data = resources.files("workbench").joinpath("assets/josefin-sans-latin-wght.woff2").read_bytes()
    return base64.b64encode(data).decode()


def _vars(i: int) -> str:
    return " ".join(f"--{k}:{v[i]};" for k, v in TOKENS.items())


def css() -> str:
    return f"""
@font-face {{ font-family:"Josefin Sans"; src:url(data:font/woff2;base64,{_font()}) format("woff2");
  font-weight:100 700; font-display:swap; }}
:root {{ {_vars(0)} color-scheme:light; --font-display:"Josefin Sans", ui-sans-serif, system-ui, sans-serif;
  --font-body:system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; --page:72rem;
  --gutter:clamp(1rem, 4vw, 2.5rem); --s:14px; --h:7px; }}
@media (prefers-color-scheme: dark) {{ :root:where(:not([data-theme="light"])) {{ {_vars(1)} color-scheme:dark; }} }}
:root[data-theme="dark"] {{ {_vars(1)} color-scheme:dark; }}
*, *::before, *::after {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--background); color:var(--text); font:1.0625rem/1.6 var(--font-body); }}
h1, h2, h3 {{ font-family:var(--font-display); font-weight:600; line-height:1.15; margin:0 0 .5em; }}
h1 {{ font-size:clamp(1.9rem, 1.3rem + 2.4vw, 3rem); letter-spacing:.01em; }}
h2 {{ font-size:1rem; letter-spacing:.14em; text-transform:uppercase; margin-top:2.5rem; }}
a {{ color:var(--accent); text-underline-offset:.2em; }}
:focus-visible {{ outline:3px solid var(--accent-2); outline-offset:3px; }}
header.top, main, footer {{ max-width:var(--page); margin:0 auto; padding:0 var(--gutter); }}
header.top {{ display:flex; align-items:center; justify-content:space-between; min-height:4rem; }}
.brand {{ display:inline-flex; align-items:center; gap:.6rem; font-family:var(--font-display); font-weight:600;
  letter-spacing:.14em; text-transform:uppercase; color:var(--text); text-decoration:none; }}
.brand svg {{ width:1.8rem; height:1.8rem; }} .brand .f {{ fill:none; stroke:var(--ornament); stroke-width:1.5; }}
.brand .d {{ fill:var(--accent); }}
.rule {{ height:1px; background:var(--ornament); max-width:var(--page); margin:0 auto; }}
.toggle {{ width:44px; height:44px; border:1px solid var(--separator); background:transparent; color:var(--text);
  cursor:pointer; font:inherit; }}
.lead {{ color:var(--text-secondary); max-width:46rem; font-size:1.1rem; }}
.head {{ padding:2.5rem 0 .5rem; }}
.kicker {{ font-family:var(--font-display); letter-spacing:.16em; text-transform:uppercase; color:var(--accent-2);
  font-size:.85rem; margin:0 0 .5rem; }}
.frame {{ --w:1px;
  --o: var(--s) 0, calc(100% - var(--s)) 0, calc(100% - var(--s)) var(--h), calc(100% - var(--h)) var(--h),
  calc(100% - var(--h)) var(--s), 100% var(--s), 100% calc(100% - var(--s)),
  calc(100% - var(--h)) calc(100% - var(--s)), calc(100% - var(--h)) calc(100% - var(--h)),
  calc(100% - var(--s)) calc(100% - var(--h)), calc(100% - var(--s)) 100%, var(--s) 100%,
  var(--s) calc(100% - var(--h)), var(--h) calc(100% - var(--h)), var(--h) calc(100% - var(--s)),
  0 calc(100% - var(--s)), 0 var(--s), var(--h) var(--s), var(--h) var(--h), var(--s) var(--h);
  --i: calc(var(--s) + var(--w)) var(--w), calc(100% - var(--s) - var(--w)) var(--w),
  calc(100% - var(--s) - var(--w)) calc(var(--h) + var(--w)), calc(100% - var(--h) - var(--w)) calc(var(--h) + var(--w)),
  calc(100% - var(--h) - var(--w)) calc(var(--s) + var(--w)), calc(100% - var(--w)) calc(var(--s) + var(--w)),
  calc(100% - var(--w)) calc(100% - var(--s) - var(--w)),
  calc(100% - var(--h) - var(--w)) calc(100% - var(--s) - var(--w)),
  calc(100% - var(--h) - var(--w)) calc(100% - var(--h) - var(--w)),
  calc(100% - var(--s) - var(--w)) calc(100% - var(--h) - var(--w)), calc(100% - var(--s) - var(--w)) calc(100% - var(--w)),
  calc(var(--s) + var(--w)) calc(100% - var(--w)), calc(var(--s) + var(--w)) calc(100% - var(--h) - var(--w)),
  calc(var(--h) + var(--w)) calc(100% - var(--h) - var(--w)), calc(var(--h) + var(--w)) calc(100% - var(--s) - var(--w)),
  var(--w) calc(100% - var(--s) - var(--w)), var(--w) calc(var(--s) + var(--w)),
  calc(var(--h) + var(--w)) calc(var(--s) + var(--w)), calc(var(--h) + var(--w)) calc(var(--h) + var(--w)),
  calc(var(--s) + var(--w)) calc(var(--h) + var(--w));
  position:relative; padding:1.25rem 1.5rem; background:var(--surface); clip-path:polygon(var(--o)); }}
.frame::before {{ content:""; position:absolute; inset:0; background:var(--ornament); pointer-events:none;
  clip-path:polygon(evenodd, var(--o), var(--s) 0, var(--i), calc(var(--s) + var(--w)) var(--w)); }}
.tiles {{ display:grid; gap:1rem; grid-template-columns:repeat(auto-fit, minmax(min(100%, 13rem), 1fr));
  margin:1.5rem 0; padding:0; list-style:none; }}
.metric {{ font-family:var(--font-display); font-weight:600; font-size:clamp(1.8rem, 1.5rem + 1.2vw, 2.4rem);
  line-height:1.1; color:var(--accent); margin:0 0 .2rem; }}
.tile p {{ margin:0; }} .tile .what {{ color:var(--text-secondary); font-size:.95rem; }}
.scroll {{ overflow-x:auto; }}
table {{ border-collapse:collapse; width:100%; font-variant-numeric:tabular-nums; font-size:.95rem; }}
th, td {{ padding:.5rem .55rem; border-bottom:1px solid var(--separator); text-align:right; white-space:nowrap; }}
th[scope=row], thead th:first-child {{ text-align:left; }}
thead th {{ font-family:var(--font-display); font-weight:600; letter-spacing:.08em; text-transform:uppercase;
  font-size:.78rem; color:var(--text-secondary); }}
td.heat {{ position:relative; }}
td.heat span {{ position:relative; }}
td.heat::before {{ content:""; position:absolute; inset:3px; background:var(--accent-2); opacity:var(--a); }}
.pass {{ color:var(--accent-2); font-weight:600; }} .fail {{ color:var(--accent); font-weight:600; }}
svg.chart {{ width:100%; height:auto; display:block; }}
.chart .grid {{ stroke:var(--separator); stroke-opacity:.35; }} .chart .axis {{ stroke:var(--separator); }}
.chart .tick, .chart .axt {{ fill:var(--text-secondary); font-size:12px; font-family:var(--font-body); }}
.chart .lbl {{ fill:var(--text); font-size:13px; font-family:var(--font-body); }}
.chart .dot {{ fill:var(--accent-2); stroke:var(--surface); stroke-width:2; }}
.chart .pt:hover .dot, .chart .pt:focus .dot {{ r:8; }}
.note {{ color:var(--text-secondary); font-size:.92rem; }}
.parts {{ display:grid; gap:1rem; grid-template-columns:repeat(auto-fit, minmax(min(100%, 18rem), 1fr));
  margin:1rem 0; }}
.parts h3 {{ font-size:1.05rem; color:var(--accent-2); margin:0 0 .35rem; }} .parts p {{ margin:0; }}
thead th {{ white-space:normal; vertical-align:bottom; }}
.term {{ display:block; font-family:var(--font-body); font-weight:400; font-size:.72rem; letter-spacing:.02em;
  text-transform:none; color:var(--text-secondary); }}
dl.terms {{ display:grid; grid-template-columns:minmax(10rem, 15rem) 1fr; gap:.5rem 1.25rem; margin:0; }}
dl.terms dt {{ font-weight:600; }} dl.terms dd {{ margin:0; color:var(--text-secondary); }}
@media (max-width:40rem) {{ dl.terms {{ grid-template-columns:1fr; gap:.15rem; }} dl.terms dd {{ margin-bottom:.6rem; }} }}
footer {{ padding:2rem var(--gutter) 3rem; color:var(--text-secondary); font-size:.9rem; }}
code {{ font-size:.92em; }}
@media print {{ .toggle {{ display:none; }} }}
"""


BRAND = ('<a class="brand" href="{home}"><svg viewBox="0 0 32 32" aria-hidden="true"><path class="f" '
         'd="M6 2h20v4h4v20h-4v4H6v-4H2V6h4z"/><path class="d" d="M16 9l7 7-7 7-7-7z"/></svg>'
         'Local-AI workbench</a>')

TOGGLE_JS = """<script>
(() => { const b = document.querySelector('.toggle'); if (!b) return; const r = document.documentElement;
  const dark = () => r.dataset.theme ? r.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  const show = () => { b.textContent = dark() ? '\\u2600' : '\\u263E';
    b.setAttribute('aria-label', dark() ? 'Switch to light mode' : 'Switch to dark mode'); };
  b.addEventListener('click', () => { r.dataset.theme = dark() ? 'light' : 'dark'; show(); }); show(); })();
</script>"""


def page(title: str, body: str, home: str = "#") -> str:
    from html import escape
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title><style>{css()}</style></head><body>
<header class="top">{BRAND.format(home=home)}<button class="toggle" type="button" aria-label="Switch theme">
</button></header><div class="rule"></div>
<main>{body}</main>
<div class="rule"></div>
<footer>Made with <a href="https://github.com/mliemann/local-ai-workbench">local-ai-workbench</a>.  <!-- privacy-scan: allow (public repo link) -->
Synthetic tasks, scored by script. Part of the work at <a href="https://marlonliemann.com">marlonliemann.com</a>.</footer>
{TOGGLE_JS}
</body></html>
"""
