import csv
import io

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Dataset, DatasetTestCase
from app.schemas import DatasetCreate, DatasetOut, TestCaseCreate, TestCaseOut
from app.services.runner import get_default_project

router = APIRouter(prefix="/api/datasets", tags=["Datasets"])


@router.get("", response_model=list[DatasetOut])
def list_datasets(db: Session = Depends(get_db)):
    return (
        db.query(Dataset)
        .options(joinedload(Dataset.test_cases))
        .order_by(Dataset.updated_at.desc())
        .all()
    )


@router.post("", response_model=DatasetOut, status_code=201)
def create_dataset(payload: DatasetCreate, db: Session = Depends(get_db)):
    project = get_default_project(db)
    ds = Dataset(
        project_id=project.id,
        name=payload.name,
        description=payload.description,
        revision=1,
        is_demo=False,
    )
    db.add(ds)
    db.flush()
    for tc in payload.test_cases:
        db.add(DatasetTestCase(
            dataset_id=ds.id,
            input_prompt=tc.input_prompt,
            expected_answer=tc.expected_answer,
            reference_context=tc.reference_context,
            tags=tc.tags,
            expected_json_keys=tc.expected_json_keys,
        ))
    db.commit()
    db.refresh(ds)
    return ds


@router.post("/{dataset_id}/cases", response_model=TestCaseOut, status_code=201)
def add_test_case(dataset_id: str, payload: TestCaseCreate, db: Session = Depends(get_db)):
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    tc = DatasetTestCase(
        dataset_id=dataset_id,
        input_prompt=payload.input_prompt,
        expected_answer=payload.expected_answer,
        reference_context=payload.reference_context,
        tags=payload.tags,
        expected_json_keys=payload.expected_json_keys,
    )
    ds.revision += 1
    db.add(tc)
    db.commit()
    db.refresh(tc)
    return tc


@router.post("/{dataset_id}/import-csv", response_model=DatasetOut)
async def import_csv(dataset_id: str, file: UploadFile = File(...), db: Session = Depends(get_db)):
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")

    raw = (await file.read()).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(raw))
    count = 0
    for row in reader:
        inp = (row.get("input_prompt") or row.get("input") or "").strip()
        if not inp:
            continue
        tags = [t.strip() for t in (row.get("tags") or "").split(",") if t.strip()]
        json_keys = [k.strip() for k in (row.get("expected_json_keys") or "").split(",") if k.strip()]
        db.add(DatasetTestCase(
            dataset_id=dataset_id,
            input_prompt=inp,
            expected_answer=(row.get("expected_answer") or row.get("expected") or "").strip(),
            reference_context=(row.get("reference_context") or row.get("context") or "").strip() or None,
            tags=tags,
            expected_json_keys=json_keys,
        ))
        count += 1
    if count == 0:
        raise HTTPException(status_code=400, detail="No valid rows found in CSV (requires 'input_prompt' column).")
    ds.revision += 1
    db.commit()
    db.refresh(ds)
    return ds


@router.get("/{dataset_id}/export-csv")
def export_csv(dataset_id: str, db: Session = Depends(get_db)):
    ds = db.query(Dataset).options(joinedload(Dataset.test_cases)).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["input_prompt", "expected_answer", "reference_context", "tags", "expected_json_keys"])
    for tc in ds.test_cases:
        writer.writerow([
            tc.input_prompt,
            tc.expected_answer,
            tc.reference_context or "",
            ",".join(tc.tags),
            ",".join(tc.expected_json_keys),
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{ds.name}.csv"'},
    )


@router.delete("/{dataset_id}", status_code=204)
def delete_dataset(dataset_id: str, db: Session = Depends(get_db)):
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    db.delete(ds)
    db.commit()
