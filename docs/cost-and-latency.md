# Cost and Latency Methodology

## Latency
- Measured end-to-end around the provider HTTP call using `time.perf_counter()` in milliseconds.
- Overview analytics compute **Average**, **P50 (median)**, and **P95** latency across persisted `ModelExecution` rows.
- When retries occur on transient errors (429/5xx/timeout), `attempts` is recorded in the trace span while only a single `ModelExecution` row is persisted (preventing duplicate execution records).

## Estimated Cost
- Cost is **always labelled as estimated** (`estimated_cost_usd`).
- Calculated from `input_tokens` and `output_tokens` using `ModelPricingConfig` rows in the database (configurable in Settings independently of historical execution records).
- If a model is not in `ModelPricingConfig`, fallback rates in `services/pricing.py` are used.
- Failed calls record `$0.00` estimated cost.
