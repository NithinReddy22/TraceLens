# TraceLens Async Worker, Scale, Cost-Tracking & Recovery Benchmarks

## Methodology
Benchmarks are executed via `python -m benchmarks.benchmark_eval_worker` against a file-backed SQLite database across **repeated runs (`repeats = 3`)** on **`N = 200` test cases** (`25 ms` simulated LLM latency per case), plus a **40-case `OpenAICompatibleProvider` HTTP + 10% transient `429` retry benchmark**.

## Larger-Workload Throughput & Cost Scaling (`N = 200`, `repeats = 3`, `25 ms` latency)

| Execution Mode | Concurrency | Wall Time Mean ± Std (ms) | Throughput Mean ± Std (cases/s) | Speedup | P50 / P95 Case (ms) | Tokens / Est. Cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Sequential baseline | 1 | `8747.49 ± 692.17` | `22.96 ± 1.90` | `1.00x` | `30.84` / `41.53` | `33,000` / `$0.0090` |
| Async worker | 4 | `2752.12 ± 253.77` | `73.07 ± 6.46` | `3.18x` | `35.36` / `48.79` | `33,000` / `$0.0090` |
| Async worker | 8 | `1499.20 ± 71.84` | `133.61 ± 6.32` | `5.83x` | `42.87` / `63.51` | `33,000` / `$0.0090` |
| Async worker | 16 | `1309.24 ± 53.35` | `152.93 ± 6.14` | `6.68x` | `76.34` / `98.82` | `33,000` / `$0.0090` |

## Crash Recovery & Idempotency Benchmark (`N = 200`)
Simulated a mid-run worker crash after `100 / 200` test cases were checkpointed and committed, leaving `EvaluationJob` in `running` state with an expired lease:
- **Reclaimed & resumed from checkpoint:** `100` pre-completed cases skipped
- **Remaining cases executed (`c = 8`):** `100` cases (`16,500` resumed tokens, `$0.0045` incremental cost)
- **Recovery wall time:** `896.97 ms`
- **Final persisted `EvaluationResult` rows:** `200` (`0` duplicates, enforced by `uq_eval_result_run_case`)

## OpenAI-Compatible HTTP + Retry + Cost-Tracking Benchmark (`N = 40`, `c = 8`)
Exercises the full `OpenAICompatibleProvider` JSON parsing, `usage` token accounting, pricing calculation, and backoff retry loop over `httpx.MockTransport` with `10%` injected HTTP `429` rate-limit responses:
- **Completion:** `40 / 40` cases completed (`0` failed after retries)
- **Wall time / Throughput:** `852.27 ms` (`46.93 cases/s`)
- **Tokens & Tracked Spend:** `5,800` tokens (`$0.0015`)
