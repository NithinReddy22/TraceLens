from app.services.pricing import estimate_cost_usd


def test_configurable_pricing_and_trace_persistence(client, db_session):
    # Upsert custom pricing
    pr = client.post(
        "/api/settings/pricing",
        json={
            "model_name": "custom-model-x",
            "provider_name": "openai_compatible",
            "input_cost_per_1m": 2.0,
            "output_cost_per_1m": 6.0,
        },
    )
    assert pr.status_code == 200
    cost = estimate_cost_usd(db_session, "custom-model-x", 500_000, 250_000)
    assert cost == 2.5

    # Execute playground -> persists execution + trace
    run = client.post(
        "/api/playground/run",
        json={
            "model_name": "custom-model-x",
            "system_prompt": "Be concise.",
            "user_prompt": "Explain refund policy",
            "temperature": 0.1,
            "max_tokens": 128,
        },
    )
    assert run.status_code == 200
    data = run.json()
    assert data["status"] == "success"
    assert data["trace_id"]

    # Inspect trace
    trace = client.get(f"/api/traces/{data['trace_id']}")
    assert trace.status_code == 200
    assert trace.json()["request_id"] == data["request_id"]

    # Verify provider API key is never leaked in settings response
    prov = client.post(
        "/api/settings/providers",
        json={
            "name": "Secure OpenAI",
            "provider_type": "openai_compatible",
            "base_url": "https://api.openai.com/v1",
            "api_key": "sk-secret-test-key-1234567890",
            "default_model": "gpt-4o-mini",
            "available_models": ["gpt-4o-mini"],
            "is_active": True,
        },
    )
    assert prov.status_code == 201
    assert "sk-secret-test-key-1234567890" not in prov.text
    assert prov.json()["masked_api_key"].startswith("sk-s")
