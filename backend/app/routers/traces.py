from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import ExecutionTrace, ModelExecution
from app.schemas import TraceOut

router = APIRouter(prefix="/api/traces", tags=["Observability"])


@router.get("", response_model=list[TraceOut])
def list_traces(
    model: str | None = Query(default=None),
    status: str | None = Query(default=None),
    min_latency_ms: float | None = Query(default=None),
    max_latency_ms: float | None = Query(default=None),
    q: str | None = Query(default=None),
    include_demo: bool = Query(default=True),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    query = (
        db.query(ExecutionTrace)
        .join(ModelExecution, ExecutionTrace.execution_id == ModelExecution.id)
        .options(joinedload(ExecutionTrace.execution))
    )
    if model:
        query = query.filter(ModelExecution.model_name == model)
    if status:
        query = query.filter(ModelExecution.status == status)
    if min_latency_ms is not None:
        query = query.filter(ModelExecution.latency_ms >= min_latency_ms)
    if max_latency_ms is not None:
        query = query.filter(ModelExecution.latency_ms <= max_latency_ms)
    if not include_demo:
        query = query.filter(ModelExecution.is_demo.is_(False))
    if q:
        like = f"%{q}%"
        query = query.filter(
            (ExecutionTrace.request_id.ilike(like))
            | (ModelExecution.user_prompt.ilike(like))
            | (ModelExecution.response_text.ilike(like))
            | (ModelExecution.error_message.ilike(like))
        )

    return query.order_by(ExecutionTrace.created_at.desc()).limit(limit).all()


@router.get("/{trace_id}", response_model=TraceOut)
def get_trace(trace_id: str, db: Session = Depends(get_db)):
    trace = (
        db.query(ExecutionTrace)
        .options(joinedload(ExecutionTrace.execution))
        .filter(ExecutionTrace.id == trace_id)
        .first()
    )
    if not trace:
        raise HTTPException(status_code=404, detail="Trace not found")
    return trace
