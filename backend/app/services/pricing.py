from sqlalchemy.orm import Session

from app.models import ModelPricingConfig

DEFAULT_PRICING = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "claude-3-5-sonnet": (3.00, 15.00),
    "llama-3.1-70b": (0.59, 0.79),
}


def estimate_cost_usd(db: Session, model_name: str, input_tokens: int, output_tokens: int) -> float:
    """Compute estimated API cost (USD) using configurable pricing metadata."""
    cfg = db.query(ModelPricingConfig).filter(ModelPricingConfig.model_name == model_name).first()
    if cfg:
        in_rate = cfg.input_cost_per_1m
        out_rate = cfg.output_cost_per_1m
    else:
        in_rate, out_rate = DEFAULT_PRICING.get(model_name, (0.50, 1.50))

    cost = (max(0, input_tokens) / 1_000_000.0) * in_rate + (max(0, output_tokens) / 1_000_000.0) * out_rate
    return round(cost, 8)
