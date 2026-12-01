import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.providers.base import ProviderError
from app.schemas import PlaygroundRunRequest, PlaygroundRunResponse
from app.services.runner import execute_and_trace, get_default_project, resolve_provider

router = APIRouter(prefix="/api/playground", tags=["Playground"])


@router.post("/run", response_model=PlaygroundRunResponse)
async def run_playground(payload: PlaygroundRunRequest, db: Session = Depends(get_db)):
    project = get_default_project(db)
    provider, provider_name, is_demo = resolve_provider(db, payload.provider_id)

    execution = await execute_and_trace(
        db,
        project_id=project.id,
        provider=provider,
        provider_name=provider_name,
        model_name=payload.model_name,
        system_prompt=payload.system_prompt,
        user_prompt=payload.user_prompt,
        temperature=payload.temperature,
        max_tokens=payload.max_tokens,
        prompt_version_id=payload.prompt_version_id,
        is_demo=is_demo,
        redact_sensitive=payload.redact_sensitive,
        extra_metadata={"source": "playground"},
    )

    return PlaygroundRunResponse(
        execution_id=execution.id,
        trace_id=execution.trace.id,
        request_id=execution.trace.request_id,
        status=execution.status,
        provider_name=execution.provider_name,
        model_name=execution.model_name,
        response_text=execution.response_text,
        input_tokens=execution.input_tokens,
        output_tokens=execution.output_tokens,
        latency_ms=execution.latency_ms,
        estimated_cost_usd=execution.estimated_cost_usd,
        error_type=execution.error_type,
        error_message=execution.error_message,
        is_demo=execution.is_demo,
    )


@router.post("/stream")
async def stream_playground(payload: PlaygroundRunRequest, db: Session = Depends(get_db)):
    provider, _provider_name, _is_demo = resolve_provider(db, payload.provider_id)

    async def event_gen():
        try:
            async for chunk in provider.stream(
                model=payload.model_name,
                system_prompt=payload.system_prompt,
                user_prompt=payload.user_prompt,
                temperature=payload.temperature,
                max_tokens=payload.max_tokens,
            ):
                yield f"data: {json.dumps({'delta': chunk})}\n\n"
            yield "data: [DONE]\n\n"
        except ProviderError as err:
            yield f"data: {json.dumps({'error': err.message, 'error_type': err.error_type})}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'error': str(exc), 'error_type': 'unexpected_error'})}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")
