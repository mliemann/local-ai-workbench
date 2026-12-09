# Local-AI workbench results

Suite: seed 7, 40 tasks, fingerprint `dc08b9a570ec`. Temperature 0.0, 1 repeat(s). Backend OpenAICompatible.
Environment: Windows AMD64, Python 3.12.10, 12 GB consumer GPU.

| Model | Quality | extract | arith | classify | sort | Decode tokens/s | First token (median) | Latency p50 / p90 | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| phi-3-mini-4k-instruct | 0.85 | 1.00 | 1.00 | 0.90 | 0.50 | 168.5 | 0.09 s | 0.39 / 0.56 s | 0 |
| llama-3.2-3b-instruct | 0.72 | 1.00 | 0.20 | 0.70 | 1.00 | 234.8 | 0.06 s | 0.11 / 0.22 s | 0 |
| gemma-3-4b-it | 0.68 | 1.00 | 0.00 | 0.90 | 0.80 | 163.8 | 0.09 s | 0.14 / 0.48 s | 0 |
| qwen3.5-4b | 0.38 | 0.50 | 1.00 | 0.00 | 0.00 | 100.1 | 0.14 s | 4.86 / 9.93 s | 0 |

Quality is the mean score from 0 to 1, checked by script against the expected answer. Decode tokens/s is every token after the first, over the time they took, across all replies.
