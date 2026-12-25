import json

import numpy as np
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


def test_the_browser_copy_matches_the_model():
    """Fails when the model has changed but export_model.py was not run again."""
    saved = json.loads((server.HERE / "web/model.json").read_text(encoding="utf-8"))
    total = saved["intercept"]
    for column, n in saved["numbers"].items():
        total += (server.X_test[column] - n["mean"]) / n["scale"] * n["weight"]
    for column, answers in saved["answers"].items():
        total += server.X_test[column].map({answer: a["weight"] for answer, a in answers.items()})
    assert np.abs(1 / (1 + np.exp(-total)) - server.chance_of(server.X_test)).max() < 1e-6

    # The average must be right too, because the reasons are measured from it
    prepared = server.model["prepare"].transform(server.X_train).mean(axis=0)
    parts = [*saved["numbers"].values(), *(a for answers in saved["answers"].values() for a in answers.values())]
    assert np.abs(prepared - [p["average"] for p in parts]).max() < 1e-6
    assert saved["results"] == server.RESULTS

    chances = {i: chance for i, chance, _ in saved["sample"]["rows"]}
    rows = client.get("/api/sample").json()["rows"]
    assert len(chances) == len(rows)
    assert all(abs(chances[r["id"]] - r["chance"]) < 2e-4 for r in rows)  # both are rounded to 4 places
