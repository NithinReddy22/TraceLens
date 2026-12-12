# TraceLens Async Worker & Recovery Benchmarks

## Methodology
Benchmarks are executed via `python -m benchmarks.benchmark_eval_worker` against a file-backed SQLite database using `LatencySimulatedProvider` (`50 ms` simulated LLM call latency per case) across `N = 40` test cases.

Each test case executes:
1. Async provider generation (`50 ms` simulated network/LLM latency)
2. Deterministic evaluation (`exact_match`, `keyword_coverage`, `completeness_score`, `deterministic_score`)
3. Persistent `ModelExecution`, `ExecutionTrace`, and `EvaluationResult` writes with incremental run progress and worker lease heartbeat renewal.

## Throughput & Latency Scaling (`N = 40`, `50 ms` simulated LLM latency)

| Execution Mode | Concurrency | Wall Time (ms) | Throughput (cases/sec) | Speedup vs Seq | P50 Case (ms) | P95 Case (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Sequential baseline | 1 | 2824.15 | 14.16 | 1.00x | 53.96 | 63.83 |
| Async worker | 4 | 1159.49 | 34.50 | 2.44x | 78.89 | 100.17 |
| Async worker | 8 | 744.51 | 53.73 | 3.79x | 94.82 | 132.42 |
| Async worker | 16 | 528.13 | 75.74 | 5.35x | 115.00 | 189.83 |

## Crash Recovery & Idempotency Benchmark
Simulated a mid-run worker crash after `20 / 40` test cases were checkpointed and committed, leaving the `EvaluationJob` in `running` state with an expired lease:
- **Reclaimed & resumed from checkpoint:** `20` pre-completed cases skipped
- **Remaining cases executed (`c = 8`):** `20` cases
- **Recovery wall time:** `458.80 ms`
- **Final persisted `EvaluationResult` rows:** `40` (`0` duplicates, enforced by `uq_eval_result_run_case`)
