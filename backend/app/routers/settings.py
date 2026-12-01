from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ModelPricingConfig, ProviderConfig
from app.schemas import PricingOut, PricingUpsert, ProviderCreate, ProviderOut
from app.security import decrypt_api_key, encrypt_api_key, mask_api_key

router = APIRouter(prefix="/api/settings", tags=["Settings"])


def _to_provider_out(p: ProviderConfig) -> ProviderOut:
    plain = decrypt_api_key(p.encrypted_api_key)
    return ProviderOut(
        id=p.id,
        name=p.name,
        provider_type=p.provider_type,
        base_url=p.base_url,
        masked_api_key=mask_api_key(plain),
        has_api_key=bool(plain),
        default_model=p.default_model,
        available_models=p.available_models,
        is_active=p.is_active,
        created_at=p.created_at,
    )


@router.get("/providers", response_model=list[ProviderOut])
def list_providers(db: Session = Depends(get_db)):
    rows = db.query(ProviderConfig).order_by(ProviderConfig.created_at.asc()).all()
    return [_to_provider_out(r) for r in rows]


@router.post("/providers", response_model=ProviderOut, status_code=201)
def create_provider(payload: ProviderCreate, db: Session = Depends(get_db)):
    existing = db.query(ProviderConfig).filter(ProviderConfig.name == payload.name).first()
    if existing:
        existing.provider_type = payload.provider_type
        existing.base_url = payload.base_url
        if payload.api_key:
            existing.encrypted_api_key = encrypt_api_key(payload.api_key)
        existing.default_model = payload.default_model
        existing.available_models = payload.available_models
        existing.is_active = payload.is_active
        db.commit()
        db.refresh(existing)
        return _to_provider_out(existing)

    cfg = ProviderConfig(
        name=payload.name,
        provider_type=payload.provider_type,
        base_url=payload.base_url,
        encrypted_api_key=encrypt_api_key(payload.api_key),
        default_model=payload.default_model,
        available_models=payload.available_models,
        is_active=payload.is_active,
    )
    db.add(cfg)
    db.commit()
    db.refresh(cfg)
    return _to_provider_out(cfg)


@router.delete("/providers/{provider_id}", status_code=204)
def delete_provider(provider_id: str, db: Session = Depends(get_db)):
    cfg = db.query(ProviderConfig).filter(ProviderConfig.id == provider_id).first()
    if not cfg:
        raise HTTPException(status_code=404, detail="Provider not found")
    db.delete(cfg)
    db.commit()


@router.get("/pricing", response_model=list[PricingOut])
def list_pricing(db: Session = Depends(get_db)):
    return db.query(ModelPricingConfig).order_by(ModelPricingConfig.model_name.asc()).all()


@router.post("/pricing", response_model=PricingOut)
def upsert_pricing(payload: PricingUpsert, db: Session = Depends(get_db)):
    cfg = db.query(ModelPricingConfig).filter(ModelPricingConfig.model_name == payload.model_name).first()
    if cfg:
        cfg.provider_name = payload.provider_name
        cfg.input_cost_per_1m = payload.input_cost_per_1m
        cfg.output_cost_per_1m = payload.output_cost_per_1m
    else:
        cfg = ModelPricingConfig(
            model_name=payload.model_name,
            provider_name=payload.provider_name,
            input_cost_per_1m=payload.input_cost_per_1m,
            output_cost_per_1m=payload.output_cost_per_1m,
        )
        db.add(cfg)
    db.commit()
    db.refresh(cfg)
    return cfg
