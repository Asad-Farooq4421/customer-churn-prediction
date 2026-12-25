import pandas as pd
from fastapi.testclient import TestClient

import server

client = TestClient(server.app)
CSV = server.HERE / "data/raw/WA_Fn-UseC_-Telco-Customer-Churn.csv"


def test_chance_is_the_models_own():
    chance = client.post("/api/predict", json={}).json()["chance"]
    assert chance == server.model.predict_proba(server.Customer().to_row())[0, 1]


def test_reasons_add_up_to_the_models_score():
    row = server.Customer().to_row()
    average = server.model.decision_function(server.X_train).mean()
    total = server.explain(row).iloc[0].sum() + average
    assert abs(total - server.model.decision_function(row)[0]) < 1e-6


def test_no_internet_switches_off_the_add_ons():
    row = server.Customer(InternetService="No", OnlineSecurity="Yes").to_row()
    assert row.at[0, "OnlineSecurity"] == "No internet service"


def test_a_real_file_works_and_is_sorted():
    rows = client.post("/api/list", content=CSV.read_bytes()).json()["rows"]
    assert len(rows) == 7043
    assert rows == sorted(rows, key=lambda r: -r["chance"])


def test_bad_files_get_a_clear_message():
    table = pd.read_csv(CSV).head(3)
    no_contract = table.drop(columns="Contract").to_csv(index=False)
    assert "Contract" in client.post("/api/list", content=no_contract).json()["detail"]
    wrong_answer = table.assign(Contract="Forever").to_csv(index=False)
    assert "Forever" in client.post("/api/list", content=wrong_answer).json()["detail"]
    wrong_number = table.assign(tenure="old").to_csv(index=False)
    assert "tenure" in client.post("/api/list", content=wrong_number).json()["detail"]
    assert client.post("/api/list", content=b"").status_code == 422
    assert client.post("/api/list", content=b"x" * 5_000_001).status_code == 413


def test_saved_results_match_the_model():
    best = server.RESULTS["models"][0]
    assert abs((server.model.predict(server.X_test) == server.y_test).mean() - best["accuracy"]) < 1e-9
