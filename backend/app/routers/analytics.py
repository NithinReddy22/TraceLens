import math
from collections import defaultdict

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import EvaluationRun, ModelExecution

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(sorted_vals[lo], 2)
    return round(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (idx - lo), 2)


@router.get("/overview")
def get_analytics_overview(include_demo: bool = Query(default=True), db: Session = Depends(get_db)):
    q = db.query(ModelExecution)
    if not include_demo:
        q = q.filter(ModelExecution.is_demo.is_(False))
    executions = q.all()

    total_calls = len(executions)
    success_calls = sum(1 for e in executions if e.status == "success")
    failed_calls = total_calls - success_calls
    demo_calls = sum(1 for e in executions if e.is_demo)
    live_calls = total_calls - demo_calls

    latencies = sorted(e.latency_ms for e in executions if e.latency_ms > 0)
    avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    p50_latency = _percentile(latencies, 50)
    p95_latency = _percentile(latencies, 95)

    total_input_tokens = sum(e.input_tokens for e in executions)
    total_output_tokens = sum(e.output_tokens for e in executions)
    total_spend = round(sum(e.estimated_cost_usd for e in executions), 6)

    by_model: dict[str, dict] = defaultdict(lambda: {
        "model_name": "",
        "calls": 0,
        "failed": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "estimated_cost_usd": 0.0,
        "avg_latency_ms": 0.0,
        "_lat_sum": 0.0,
    })
    for e in executions:
        m = by_model[e.model_name]
        m["model_name"] = e.model_name
        m["calls"] += 1
        if e.status != "success":
            m["failed"] += 1
        m["input_tokens"] += e.input_tokens
        m["output_tokens"] += e.output_tokens
        m["estimated_cost_usd"] = round(m["estimated_cost_usd"] + e.estimated_cost_usd, 6)
        m["_lat_sum"] += e.latency_ms

    model_breakdown = []
    for m in by_model.values():
        m["avg_latency_ms"] = round(m["_lat_sum"] / m["calls"], 2) if m["calls"] else 0.0
        del m["_lat_sum"]
        model_breakdown.append(m)

    eval_q = db.query(EvaluationRun)
    if not include_demo:
        eval_q = eval_q.filter(EvaluationRun.is_demo.is_(False))
    eval_runs = eval_q.all()

    return {
        "total_calls": total_calls,
        "success_calls": success_calls,
        "failed_calls": failed_calls,
        "success_rate": round((success_calls / total_calls) * 100, 2) if total_calls else 0.0,
        "failure_rate": round((failed_calls / total_calls) * 100, 2) if total_calls else 0.0,
        "demo_calls": demo_calls,
        "live_calls": live_calls,
        "total_estimated_spend_usd": total_spend,
        "avg_latency_ms": avg_latency,
        "p50_latency_ms": p50_latency,
        "p95_latency_ms": p95_latency,
        "total_input_tokens": total_input_tokens,
        "total_output_tokens": total_output_tokens,
        "total_tokens": total_input_tokens + total_output_tokens,
        "total_eval_runs": len(eval_runs),
        "model_breakdown": model_breakdown,
    }
