# Local-AI workbench results

**What you're looking at:** 4 AI models running on one computer, each given the same 40 made-up tasks. A script marks every answer right or wrong and times every reply.

**Why it matters:** Models are usually picked by trying a few prompts by hand, which no one can check or repeat. Here every model takes the same test, so the scores compare fairly and anyone can rerun it.

**What it solves:** It answers which model is good enough for the job before anyone relies on it, and shows how fast each one is, because a right answer that takes seconds can still be too slow. Here a model passes if it scores at least 0.80 with no failed requests.

The tasks are made up (synthetic), set in an invented garden-supply shop with a lending library. Shows the method, not real company or customer figures.

## Run details

Suite: seed 7, 40 tasks, fingerprint `3e1637a08e30`. Temperature 0.0, 1 repeat(s). Backend OpenAICompatible.
Environment: Windows AMD64, Python 3.12.10, 12 GB consumer GPU.

| Model | Quality | extract | arith | classify | sort | Decode tokens/s | First token (median) | Latency p50 / p90 | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| phi-3-mini-4k-instruct | 0.90 | 1.00 | 0.90 | 1.00 | 0.70 | 139.9 | 0.09 s | 0.33 / 1.06 s | 0 |
| llama-3.2-3b-instruct | 0.74 | 0.97 | 0.00 | 1.00 | 1.00 | 173.2 | 0.07 s | 0.14 / 0.28 s | 0 |
| gemma-3-4b-it | 0.70 | 1.00 | 0.10 | 1.00 | 0.70 | 128.2 | 0.10 s | 0.17 / 0.63 s | 0 |
| qwen3.5-4b | 0.42 | 0.68 | 1.00 | 0.00 | 0.00 | 85.3 | 0.15 s | 5.48 / 12.05 s | 0 |

Task kinds: extract (order notes): turn a customer's order message into structured data (JSON); arith (word problems): a two-step stock or garden sum with one whole-number answer; classify (book shelving): put a short book blurb on the right one of four library shelves; sort (sorting): put a list of plant names in alphabetical order.

## What the numbers mean

- **Score** (quality, 0 to 1): The share of the test the model got right: the average over all tasks, checked by script against the known answer. 1.00 means every answer was right. Order notes get partial credit per field.
- **Pass bar** (quality gate): The score a model must reach to pass, 0.80 for this run. A model with any failed request does not pass.
- **Writing speed** (decode tokens/s): How fast the model writes once it has started. A token is a word or part of a word. Counted over every token after the first, across all replies.
- **Wait to start** (first token, median): How long before the answer starts to appear, for a typical reply.
- **Reply time** (latency p50 / p90): How long a whole reply takes. p50 is a typical reply (half are quicker), p90 a slow one (9 in 10 are quicker).
- **Failed requests** (errors): Questions that got no reply at all, for example a timeout.
- **Seed and fingerprint** (suite): The seed is the number the test is generated from. The fingerprint is a short code computed from every question. Two runs with the same fingerprint asked exactly the same questions.
