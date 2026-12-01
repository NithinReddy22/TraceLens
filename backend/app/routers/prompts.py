from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Prompt, PromptVersion
from app.schemas import PromptCreate, PromptOut, PromptVersionCreate, PromptVersionOut
from app.services.runner import get_default_project

router = APIRouter(prefix="/api/prompts", tags=["Prompts"])


@router.get("", response_model=list[PromptOut])
def list_prompts(db: Session = Depends(get_db)):
    return (
        db.query(Prompt)
        .options(joinedload(Prompt.versions))
        .order_by(Prompt.updated_at.desc())
        .all()
    )


@router.post("", response_model=PromptOut, status_code=201)
def create_prompt(payload: PromptCreate, db: Session = Depends(get_db)):
    project = get_default_project(db)
    prompt = Prompt(
        project_id=project.id,
        name=payload.name,
        description=payload.description,
        is_demo=False,
    )
    db.add(prompt)
    db.flush()
    v = PromptVersion(
        prompt_id=prompt.id,
        version_number=1,
        system_prompt=payload.initial_version.system_prompt,
        user_template=payload.initial_version.user_template,
        model_name=payload.initial_version.model_name,
        temperature=payload.initial_version.temperature,
        max_tokens=payload.initial_version.max_tokens,
        commit_message=payload.initial_version.commit_message or "Initial version",
    )
    db.add(v)
    db.commit()
    db.refresh(prompt)
    return prompt


@router.post("/{prompt_id}/versions", response_model=PromptVersionOut, status_code=201)
def create_prompt_version(prompt_id: str, payload: PromptVersionCreate, db: Session = Depends(get_db)):
    prompt = db.query(Prompt).filter(Prompt.id == prompt_id).first()
    if not prompt:
        raise HTTPException(status_code=404, detail="Prompt not found")

    latest = (
        db.query(PromptVersion)
        .filter(PromptVersion.prompt_id == prompt_id)
        .order_by(PromptVersion.version_number.desc())
        .first()
    )
    next_num = (latest.version_number + 1) if latest else 1
    version = PromptVersion(
        prompt_id=prompt_id,
        version_number=next_num,
        system_prompt=payload.system_prompt,
        user_template=payload.user_template,
        model_name=payload.model_name,
        temperature=payload.temperature,
        max_tokens=payload.max_tokens,
        commit_message=payload.commit_message or f"Version {next_num}",
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return version


@router.post("/{prompt_id}/restore/{version_id}", response_model=PromptVersionOut, status_code=201)
def restore_prompt_version(prompt_id: str, version_id: str, db: Session = Depends(get_db)):
    source = (
        db.query(PromptVersion)
        .filter(PromptVersion.id == version_id, PromptVersion.prompt_id == prompt_id)
        .first()
    )
    if not source:
        raise HTTPException(status_code=404, detail="Prompt version not found")

    latest = (
        db.query(PromptVersion)
        .filter(PromptVersion.prompt_id == prompt_id)
        .order_by(PromptVersion.version_number.desc())
        .first()
    )
    next_num = (latest.version_number + 1) if latest else 1
    restored = PromptVersion(
        prompt_id=prompt_id,
        version_number=next_num,
        system_prompt=source.system_prompt,
        user_template=source.user_template,
        model_name=source.model_name,
        temperature=source.temperature,
        max_tokens=source.max_tokens,
        commit_message=f"Restored from v{source.version_number}",
    )
    db.add(restored)
    db.commit()
    db.refresh(restored)
    return restored


@router.delete("/{prompt_id}", status_code=204)
def delete_prompt(prompt_id: str, db: Session = Depends(get_db)):
    prompt = db.query(Prompt).filter(Prompt.id == prompt_id).first()
    if not prompt:
        raise HTTPException(status_code=404, detail="Prompt not found")
    db.delete(prompt)
    db.commit()
