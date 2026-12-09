# Local-AI workbench

Run one synthetic task suite across the local models on your machine and score each one for **quality** and
**speed**, the same way on Windows, Linux and macOS. Standard-library Python, no data files, nothing leaves the
machine.

Built by [Marlon Liemann](https://marlonliemann.com) as one of a set of small, finished examples of governed AI work. <!-- privacy-scan: allow (public author credit) -->

![Benchmark report: four local models, quality against decode speed](docs/report-light.png)

**Live demo:** [the recorded benchmark report](https://mliemann.github.io/local-ai-workbench/) (and [the repeat run](https://mliemann.github.io/local-ai-workbench/repeat/)). <!-- privacy-scan: allow (public demo URL) -->

<sub>The same report in dark mode: [docs/report-dark.png](docs/report-dark.png).</sub>

## The problem

"Which local model should we use for this?" usually gets answered by feel: someone tries two prompts in a chat
window and picks the one that seemed smarter. That answer can't be checked, can't be repeated on another machine,
and says nothing about speed, which is often what decides whether a local model is usable at all.

## What it does

- **Generates the test instead of shipping one.** A seeded generator builds the suite around one invented small
  business, a garden-supply shop with a lending library: customer order messages to turn into JSON (from the shop's
  price list), two-step stock and garden word problems, book blurbs to put on the right shelf, and plant names to
  sort. Every item has an answer a script can check. The same seed gives the same suite everywhere, and a
  fingerprint (a hash of the whole suite) proves it.
- **Asks every model the same questions** through the OpenAI-compatible API that LM Studio, Ollama, llama.cpp's
  server and vLLM all speak: temperature 0, a fixed seed, one warm-up request per model, one kept-alive connection.
- **Grades check by check.** Each reply gets named checks (`valid_json`, `quantity`, `one_shelf`, `answer` ...), so
  the report says what went wrong, not only how much. Order notes get partial credit per field; the rest need the
  right answer. A `<think>` block is ignored; wrong content is not.
- **Measures speed from the stream:** time to first token, decode throughput (every token after the first over the
  time it took, across all replies) and latency p50 and p90.
- **Has guardrails built in.** Local endpoints only unless you pass `--allow-remote`. One model loaded at a time
  (`--load-with-lms`). A `--guard` command runs before each model, and if it fails (say, the machine is busy) that
  model is skipped and the report says why. Anything shaped like an email address or phone number in a saved reply
  is masked. A `--gate` sets the quality a model must reach, and the run exits non-zero if one falls short, so it
  can sit in CI.
- **Writes a report people can read:** `report.html` (one file, works offline, light and dark), `report.md`, and
  `results.json` with every reply and every check. `workbench view` indexes all runs on the machine.
- **Checks reproducibility:** `workbench compare` confirms two runs asked the same questions and that quality moved
  less than a tolerance.

## Example results

Four small models on a 12 GB consumer GPU, through LM Studio, seed 7, 40 tasks each, gate 0.80.
The full report is in [docs/example-run](docs/example-run/report.md).

| Model | Quality | extract | arith | classify | sort | Decode tokens/s | First token (median) | Latency p50 / p90 | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| phi-3-mini-4k-instruct | 0.90 | 1.00 | 0.90 | 1.00 | 0.70 | 139.0 | 0.11 s | 0.34 / 1.08 s | 0 |
| llama-3.2-3b-instruct | 0.74 | 0.97 | 0.00 | 1.00 | 1.00 | 188.1 | 0.06 s | 0.14 / 0.28 s | 0 |
| gemma-3-4b-it | 0.70 | 1.00 | 0.10 | 1.00 | 0.70 | 141.2 | 0.09 s | 0.16 / 0.56 s | 0 |
| qwen3.5-4b | 0.42 | 0.68 | 1.00 | 0.00 | 0.00 | 83.7 | 0.15 s | 5.47 / 12.66 s | 0 |

What the run shows:

- **No model wins on both axes.** The fastest model (Llama 3.2 3B) answers in about a tenth of a second but gets
  none of the ten word problems right. Phi-3 mini is the only one over the 0.80 gate.
- **"Small model" says little about speed.** Qwen 3.5 4B writes out its reasoning before answering, unasked. That
  makes it the best at arithmetic and the worst at following the format, and its median reply takes about 5.5
  seconds against 0.1 to 0.4 for the others.
- **The checks explain the score.** Gemma 3 4B reads every order message correctly but gets nine of ten word
  problems wrong: it answers instantly with a plausible number and never works the two steps.
- **The same suite run twice gives the same quality**, compared with `workbench compare` (see
  [docs/example-run](docs/example-run/)).

These are four models on one machine on one day: a demonstration of the method, not a ranking to quote.

## How to run it

Python 3.10 or newer, nothing to install for a first look:

```sh
python -m workbench run --mock            # three invented models: no GPU, no server
python -m workbench view                  # open the report index in your browser
```

Against your own local models, start a server (LM Studio's is `http://localhost:1234/v1`, Ollama's is
`http://localhost:11434/v1`), then:

```sh
python -m workbench models                                   # what the server offers
python -m workbench run --models <model-a> <model-b> --gate 0.8 --out results/today
python -m workbench run --endpoint http://localhost:11434/v1 --models <model-a>
python -m workbench run --load-with-lms --models <model-a> <model-b>   # LM Studio loads one at a time
python -m workbench compare results/today/results.json results/again/results.json
python -m workbench suite --show arith-000                   # read one task and its expected answer
python -m workbench suite --json                             # every task, its answer and its checks
python -m workbench report results/today --gate 0.9          # rebuild a report without asking any model again
```

Useful options: `--seed`, `--per-kind` (suite size), `--trials`, `--kinds extract arith`, `--temperature model`
(the model's own default), `--max-tokens`, `--guard "<command>"`, `--hardware-label "12 GB GPU"`. Results go to
`results/`, which git ignores. The saved results record the OS, CPU architecture, Python version and your hardware
label, never a host name, user name or path.

## What it shows about the method

- **Decide the check before the work.** The suite, the scoring rules and the gate exist before any model is asked
  anything, so the answer can't drift toward the model someone already liked.
- **Synthetic, generated, seeded data.** No data file is copied from anywhere; the generator and the seed are the
  data. Anyone can rebuild the exact suite and get the same fingerprint.
- **Measure what decides the choice.** A quality score alone hides a model that takes seconds per answer; a speed
  number alone rewards a model that answers fast and wrong. The chart puts both on one page.
- **Governance is part of the run, not a document beside it.** Local by default, one model at a time, a guard
  between models, masked output, errors recorded as errors, and a gate that can fail a build.

## Tests and checks

```sh
python -m pip install -e ".[dev]"
python -m pytest            # 82 tests: generator, checks, streaming client against a fake server, runner, CLI,
                            # report look, privacy scan
python -m ruff check .
python tools/privacy_scan.py
```

The tests need no GPU and no network: the client is tested against a small local fake server, the runner against
the built-in mock models. CI runs them on Linux (Python 3.10 and 3.12), Windows and macOS, then a mock run behind a
gate and a privacy scan of the whole history.

The repository carries its own privacy guard: `tools/privacy_scan.py` blocks secrets, contact details, home-folder
paths and a personal terms list (kept outside the repo) from commits and pushes. Install the hooks once per clone
with `python tools/install_git_hooks.py`.

This public copy only ever receives fast-forwards of the private working repository's main, through
`tools/publish_release.py`. It first checks that the tree is clean and current, runs the full-history privacy scan
and checks every commit's identity, and it never force-pushes.

## License

MIT, see [LICENSE](LICENSE). The report's heading font is Josefin Sans, under the SIL Open Font License 1.1
([workbench/assets/OFL-JosefinSans.txt](workbench/assets/OFL-JosefinSans.txt)).
