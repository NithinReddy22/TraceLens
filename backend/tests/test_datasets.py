def test_dataset_crud_and_csv_roundtrip(client):
    res = client.post(
        "/api/datasets",
        json={
            "name": "QA Suite",
            "description": "Test suite",
            "test_cases": [
                {
                    "input_prompt": "What is the refund window?",
                    "expected_answer": "5-7 business days",
                    "reference_context": "Refunds take 5-7 business days.",
                    "tags": ["billing"],
                }
            ],
        },
    )
    assert res.status_code == 201
    ds = res.json()
    assert ds["revision"] == 1
    assert len(ds["test_cases"]) == 1

    # Add manual test case increments revision
    tc_res = client.post(
        f"/api/datasets/{ds['id']}/cases",
        json={"input_prompt": "How to handle 429?", "expected_answer": "exponential backoff"},
    )
    assert tc_res.status_code == 201

    # CSV import
    csv_bytes = b"input_prompt,expected_answer,tags\nExtract JSON,{\"status\":\"ok\"},json\n"
    imp_res = client.post(
        f"/api/datasets/{ds['id']}/import-csv",
        files={"file": ("cases.csv", csv_bytes, "text/csv")},
    )
    assert imp_res.status_code == 200
    assert imp_res.json()["revision"] == 3
    assert len(imp_res.json()["test_cases"]) == 3

    # CSV export
    exp_res = client.get(f"/api/datasets/{ds['id']}/export-csv")
    assert exp_res.status_code == 200
    assert "What is the refund window?" in exp_res.text
