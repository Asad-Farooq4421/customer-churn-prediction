"""The website: serves the page in web/ and answers its questions with the churn model.

web/model.js repeats these answers for the page without a server, so change both together.

Run:  uvicorn server:app --reload     then open http://127.0.0.1:8000
"""

import io
import json
import mimetypes
from pathlib import Path
from typing import Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from churn import NUMBERS, build, load_data, reasons, split

# Some Windows computers label this file type wrongly, and browsers then refuse to run it
mimetypes.add_type("text/javascript", ".js")

HERE = Path(__file__).parent
MAX_FILE = 5_000_000  # bytes
ADD_ONS = ["OnlineSecurity", "OnlineBackup", "DeviceProtection", "TechSupport", "StreamingTV", "StreamingMovies"]

# The model is quick to train, so it is built fresh each time the website starts
X, y = load_data()
X_train, X_test, y_train, y_test = split(X, y)
model = build(X).fit(X_train, y_train)
RESULTS = json.loads((HERE / "results.json").read_text())
ALLOWED = {c: set(X[c].unique()) for c in X.columns if c not in NUMBERS}

app = FastAPI(title="Customer churn prediction")
YesNo = Literal["Yes", "No"]


class Customer(BaseModel):
    """What the form sends. Answers that cannot apply are tidied up in to_row()."""

    gender: Literal["Female", "Male"] = "Female"
    SeniorCitizen: YesNo = "No"
    Partner: YesNo = "No"
    Dependents: YesNo = "No"
    tenure: int = Field(12, ge=0, le=72)
    MultipleLines: Literal["No", "Yes", "No phone service"] = "No"
    InternetService: Literal["Fiber optic", "DSL", "No"] = "Fiber optic"
    OnlineSecurity: YesNo = "No"
    OnlineBackup: YesNo = "No"
    DeviceProtection: YesNo = "No"
    TechSupport: YesNo = "No"
    StreamingTV: YesNo = "No"
    StreamingMovies: YesNo = "No"
    Contract: Literal["Month-to-month", "One year", "Two year"] = "Month-to-month"
    PaperlessBilling: YesNo = "Yes"
    PaymentMethod: Literal[
        "Electronic check", "Mailed check", "Bank transfer (automatic)", "Credit card (automatic)"
    ] = "Electronic check"
    MonthlyCharges: float = Field(80, ge=18, le=120)

    def to_row(self):
        row = self.model_dump()
        row["SeniorCitizen"] = int(self.SeniorCitizen == "Yes")
        row["PhoneService"] = "No" if self.MultipleLines == "No phone service" else "Yes"
        row["TotalCharges"] = self.tenure * self.MonthlyCharges
        if self.InternetService == "No":
            row.update({name: "No internet service" for name in ADD_ONS})
        return pd.DataFrame([row])[X.columns]


def in_words(column, row):
    """Say one detail of a customer the way a person would."""
    value = row[column]
    has = {"Yes": "Has ", "No": "No ", "No internet service": "No "}
    names = {
        "OnlineSecurity": "online security",
        "OnlineBackup": "online backup",
        "DeviceProtection": "device protection",
        "TechSupport": "tech support",
        "StreamingTV": "TV streaming",
        "StreamingMovies": "film streaming",
        "Partner": "partner",
        "Dependents": "dependents",
        "PhoneService": "phone service",
        "PaperlessBilling": "paperless billing",
    }
    if column in names:
        return has[value] + names[column]
    return {
        "tenure": "1 month as a customer" if row["tenure"] == 1 else f"{int(row['tenure'])} months as a customer",
        "MonthlyCharges": f"${row['MonthlyCharges']:.0f} monthly bill",
        "SeniorCitizen": "Aged 65 or over" if value == 1 else "Under 65",
        "Contract": f"{value} contract",
        "InternetService": {"No": "No internet service", "Fiber optic": "Fibre internet"}.get(value, "DSL internet"),
        "PaymentMethod": f"Pays by {row['PaymentMethod'].lower()}",
        "MultipleLines": {"Yes": "More than one phone line", "No": "One phone line"}.get(value, value),
        "gender": value,
    }[column]


def explain(customers):
    """The model's reasons, with total paid added to time as a customer because one follows from the other."""
    parts = reasons(model, X_train, customers)
    parts["tenure"] += parts.pop("TotalCharges")
    return parts


def chance_of(customers):
    return model.predict_proba(customers)[:, 1]


@app.get("/api/info")
def info():
    return {"average": float(y.mean()), "customers": len(y), "results": RESULTS}


@app.post("/api/predict")
def predict(customer: Customer):
    row = customer.to_row()
    chance = float(chance_of(row)[0])
    parts = explain(row).iloc[0]
    top = parts[parts.abs().sort_values(ascending=False).index][:6]

    # Ask the model about the same customer with one thing changed
    options = [
        ("One year contract", {"Contract": "One year"}),
        ("Two year contract", {"Contract": "Two year"}),
        ("Add online security", {"OnlineSecurity": "Yes"}),
        ("Add tech support", {"TechSupport": "Yes"}),
        ("Pay by card automatically", {"PaymentMethod": "Credit card (automatic)"}),
    ]
    now, what_if = customer.model_dump(), []
    for label, change in options:
        if customer.InternetService == "No" and set(change) & set(ADD_ONS):
            continue
        if customer.Contract == "Two year" and "Contract" in change:
            continue
        changed = customer.model_copy(update=change)
        if changed.model_dump() != now:
            what_if.append({"label": label, "change": change, "chance": float(chance_of(changed.to_row())[0])})
    what_if = sorted((w for w in what_if if w["chance"] < chance), key=lambda w: w["chance"])

    return {
        "chance": chance,
        "reasons": [{"text": in_words(c, row.iloc[0]), "push": float(v)} for c, v in top.items()],
        "what_if": what_if,
    }


def score_list(customers, ids):
    """Score many customers, highest chance first, each with its two strongest reasons to leave."""
    rows = []
    for number, chance, (_, parts), (_, row) in zip(
        ids, chance_of(customers), explain(customers).iterrows(), customers.iterrows()
    ):
        top = parts[parts > 0].nlargest(2).index
        why = ", ".join(in_words(c, row) for c in top) or "Nothing stands out"
        rows.append({"id": str(number), "chance": round(float(chance), 4), "reason": why})
    return {"rows": sorted(rows, key=lambda r: -r["chance"])}


@app.get("/api/sample")
def sample():
    """The customers kept aside for testing, so the model has never seen them."""
    raw_ids = pd.read_csv(HERE / "data/raw/WA_Fn-UseC_-Telco-Customer-Churn.csv", usecols=["customerID"])["customerID"]
    return score_list(X_test, raw_ids.loc[X_test.index])


@app.post("/api/list")
async def customer_list(request: Request):
    body = bytearray()
    async for piece in request.stream():
        body += piece
        if len(body) > MAX_FILE:
            raise HTTPException(413, "This file is larger than 5 MB. Split it into smaller files and try again.")
    try:
        # Everything is read as text first, so an ID such as 007 keeps its zeros
        table = pd.read_csv(io.BytesIO(bytes(body)), dtype=str, keep_default_na=False, index_col=False)
    except Exception as error:
        raise HTTPException(422, "This file could not be read. Save it as a CSV file and try again.") from error
    if table.empty:
        raise HTTPException(422, "This file has no customers in it.")
    missing = [c for c in X.columns if c not in table.columns]
    if missing:
        raise HTTPException(422, "These columns are missing: " + ", ".join(missing) + ".")

    customers = table[X.columns].copy()
    for column in NUMBERS:
        blank_is_zero = customers[column].astype(str).str.strip().replace("", "0" if column == "TotalCharges" else "x")
        customers[column] = pd.to_numeric(blank_is_zero, errors="coerce")
        customers[column] = customers[column].replace([float("inf"), float("-inf")], float("nan"))
        if customers[column].isna().any():
            row = customers.index[customers[column].isna()][0] + 2  # line 1 of the file is the header
            raise HTTPException(422, f"Line {row} needs a number in the column {column}.")
    for column, allowed in ALLOWED.items():
        unknown = set(customers[column].astype(str)) - allowed
        if unknown:
            raise HTTPException(
                422, f"The column {column} has an answer the model does not know: “{sorted(unknown)[0][:40]}”. "
                f"It can be: {', '.join(sorted(allowed))}."
            )
    ids = table["customerID"] if "customerID" in table.columns else [f"Line {i + 2}" for i in table.index]
    return score_list(customers, ids)


app.mount("/", StaticFiles(directory=HERE / "web", html=True), name="web")
