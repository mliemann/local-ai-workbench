# Local-AI workbench results

Suite: seed 7, 40 tasks, fingerprint `3e1637a08e30`. Temperature 0.0, 1 repeat(s). Backend OpenAICompatible.
Environment: Windows AMD64, Python 3.12.10, 12 GB consumer GPU.

| Model | Quality | extract | arith | classify | sort | Decode tokens/s | First token (median) | Latency p50 / p90 | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| phi-3-mini-4k-instruct | 0.90 | 1.00 | 0.90 | 1.00 | 0.70 | 139.0 | 0.11 s | 0.34 / 1.08 s | 0 |
| llama-3.2-3b-instruct | 0.74 | 0.97 | 0.00 | 1.00 | 1.00 | 188.1 | 0.06 s | 0.14 / 0.28 s | 0 |
| gemma-3-4b-it | 0.70 | 1.00 | 0.10 | 1.00 | 0.70 | 141.2 | 0.09 s | 0.16 / 0.56 s | 0 |
| qwen3.5-4b | 0.42 | 0.68 | 1.00 | 0.00 | 0.00 | 83.7 | 0.15 s | 5.47 / 12.66 s | 0 |

Quality is the mean score from 0 to 1, checked by script against the expected answer. Decode tokens/s is every token after the first, over the time they took, across all replies.
