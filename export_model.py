"""Saves the trained model to web/model.json, so the page also works with no server.

Run:  python export_model.py     again after any change to the data or the model
"""

import json

from churn import NUMBERS
from server import ALLOWED, HERE, RESULTS, X, X_train, model, sample, y

FILE = HERE / "web" / "model.json"


def export():
    """Everything web/model.js needs to repeat the model's sums."""
    prepare = model["prepare"]
    weights = model["model"].coef_[0].tolist()
    # The average customer after preparation. The reasons are measured from here
    averages = prepare.transform(X_train).mean(axis=0).tolist()
    parts = [{"weight": w, "average": a} for w, a in zip(weights, averages)]

    # The prepared columns come in this order: the numbers, then every answer of every category
    scaler = prepare.named_transformers_["numbers"]
    numbers = {
        column: {"mean": float(mean), "scale": float(scale), **parts.pop(0)}
        for column, mean, scale in zip(NUMBERS, scaler.mean_, scaler.scale_)
    }
    answers = {
        column: {answer: parts.pop(0) for answer in values}
        for column, values in zip(ALLOWED, prepare.named_transformers_["categories"].categories_)
    }

    # Many sample customers share the same reasons, so each text is stored once and rows point to it
    scored = sample()["rows"]
    texts = sorted({r["reason"] for r in scored})
    place = {text: i for i, text in enumerate(texts)}
    return {
        "average": float(y.mean()),
        "customers": len(y),
        "results": RESULTS,
        "columns": list(X.columns),
        "intercept": float(model["model"].intercept_[0]),
        "numbers": numbers,
        "answers": answers,
        "sample": {"reasons": texts, "rows": [[r["id"], r["chance"], place[r["reason"]]] for r in scored]},
    }


if __name__ == "__main__":
    FILE.write_text(json.dumps(export(), separators=(",", ":")), encoding="utf-8")
    print(f"Saved {FILE.name}, {FILE.stat().st_size / 1000:.0f} KB")
