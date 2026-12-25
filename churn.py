"""Loads the customer data and builds the churn model. Used by both train.py and server.py."""

from pathlib import Path

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

DATA = Path(__file__).parent / "data" / "raw" / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
NUMBERS = ["SeniorCitizen", "tenure", "MonthlyCharges", "TotalCharges"]


def load_data():
    """Return the customer details (X) and whether each customer left (y, 1 = left)."""
    data = pd.read_csv(DATA)
    # Eleven brand new customers have a blank total because they have not been billed yet
    data["TotalCharges"] = pd.to_numeric(data["TotalCharges"], errors="coerce").fillna(0)
    return data.drop(columns=["customerID", "Churn"]), (data["Churn"] == "Yes").astype(int)


def split(X, y):
    """Keep 20% of customers aside to test on. The model never sees them while training."""
    return train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)


def build(X, model=None):
    """Scale the numbers, turn the categories into columns, then fit the model on the result."""
    categories = [c for c in X.columns if c not in NUMBERS]
    prepare = ColumnTransformer(
        [
            ("numbers", StandardScaler(), NUMBERS),
            ("categories", OneHotEncoder(handle_unknown="ignore", sparse_output=False), categories),
        ]
    )
    return Pipeline([("prepare", prepare), ("model", LogisticRegression(max_iter=1000) if model is None else model)])


def reasons(pipeline, X_train, customers):
    """How much each detail moves each customer's score away from the average customer.

    Returns one row per customer and one column per detail. Above zero pushes towards
    leaving, below zero towards staying. This is exact for logistic regression, because
    its score is a plain sum of one part per input column.
    """
    prepare, model = pipeline["prepare"], pipeline["model"]
    parts = (prepare.transform(customers) - prepare.transform(X_train).mean(axis=0)) * model.coef_[0]
    source = []
    for name, _, columns in prepare.transformers_:
        if name == "numbers":
            source += columns
        elif name == "categories":
            for column, values in zip(columns, prepare.named_transformers_[name].categories_):
                source += [column] * len(values)
    return pd.DataFrame(parts, columns=source, index=customers.index).T.groupby(level=0).sum().T
