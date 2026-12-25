"""Compares four models on customers they have not seen, and saves the scores to results.json.

Run:  python train.py
"""

import json
from pathlib import Path

from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, roc_auc_score
from sklearn.svm import SVC
from xgboost import XGBClassifier

from churn import build, load_data, split

MODELS = {
    "Logistic regression": LogisticRegression(max_iter=1000),
    "Support vector machine": SVC(random_state=42),
    "Random forest": RandomForestClassifier(random_state=42),
    "XGBoost": XGBClassifier(random_state=42),
}

X, y = load_data()
X_train, X_test, y_train, y_test = split(X, y)
results = []
for name, model in MODELS.items():
    pipeline = build(X, model).fit(X_train, y_train)
    guess = pipeline.predict(X_test)
    score = pipeline.decision_function(X_test) if name.startswith("Support") else pipeline.predict_proba(X_test)[:, 1]
    stayed_right, false_alarms, missed, caught = confusion_matrix(y_test, guess).ravel()
    results.append(
        {
            "model": name,
            "accuracy": accuracy_score(y_test, guess),
            "auc": round(roc_auc_score(y_test, score), 4),
            "caught": int(caught),
            "missed": int(missed),
            "false_alarms": int(false_alarms),
            "stayed_right": int(stayed_right),
        }
    )
    print(results[-1])

# The app's model again, asked "who should we contact?" with a stricter or looser cut-off each time
chances = build(X).fit(X_train, y_train).predict_proba(X_test)[:, 1]
cutoffs = []
for percent in range(10, 91, 5):
    contact = chances >= percent / 100
    cutoffs.append(
        {"percent": percent, "caught": int((contact & (y_test == 1)).sum()), "false_alarms": int((contact & (y_test == 0)).sum())}
    )

stay_guess = round(1 - y_test.mean(), 4)
Path(__file__).with_name("results.json").write_text(
    json.dumps({"tested_on": len(y_test), "left": int(y_test.sum()), "always_guess_stay": stay_guess, "models": results, "cutoffs": cutoffs}, indent=2) + "\n"
)
print("Always guessing 'stays' would be right", stay_guess)
