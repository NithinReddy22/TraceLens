def test_prompt_creation_versioning_and_restore(client):
    res = client.post(
        "/api/prompts",
        json={
            "name": "Support Classifier",
            "description": "Classifies support tickets",
            "initial_version": {
                "system_prompt": "Classify the ticket.",
                "user_template": "{{input}}",
                "model_name": "gpt-4o-mini",
                "temperature": 0.2,
                "max_tokens": 128,
                "commit_message": "v1",
            },
        },
    )
    assert res.status_code == 201
    prompt = res.json()
    assert prompt["name"] == "Support Classifier"
    v1_id = prompt["versions"][0]["id"]

    v2_res = client.post(
        f"/api/prompts/{prompt['id']}/versions",
        json={
            "system_prompt": "Classify strictly into billing, bug, or feature.",
            "user_template": "{{input}}",
            "model_name": "gpt-4o",
            "temperature": 0.0,
            "max_tokens": 64,
            "commit_message": "v2 strict",
        },
    )
    assert v2_res.status_code == 201
    assert v2_res.json()["version_number"] == 2

    restore_res = client.post(f"/api/prompts/{prompt['id']}/restore/{v1_id}")
    assert restore_res.status_code == 201
    restored = restore_res.json()
    assert restored["version_number"] == 3
    assert restored["system_prompt"] == "Classify the ticket."
