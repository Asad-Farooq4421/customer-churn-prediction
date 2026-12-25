# Customer churn prediction

An app that estimates how likely a phone and internet customer is to leave, and shows which details push the estimate up or down.

## Results

Tested on 1,409 customers the model had never seen, from the public IBM Telco dataset of 7,043 customers.

| Model | Accuracy | Leavers caught (of 374) | False alarms |
|---|---|---|---|
| **Logistic regression** | **80.6%** | **209** | **109** |
| Support vector machine | 79.1% | 181 | 101 |
| Random forest | 78.6% | 182 | 109 |
| XGBoost | 77.6% | 194 | 135 |

Always guessing "stays" would be right 73.5% of the time, so accuracy alone sounds better than it is. The model misses 165 of the 374 customers who left.

## Run it

    pip install -r requirements.txt
    streamlit run app.py

`python train.py` compares the four models again and saves the scores to `results.json`.

## How it works

- `churn.py` loads the data, keeps 20% aside for testing, and builds the model.
- `train.py` compares four models on that 20%.
- `app.py` is the screen. It trains the model when it starts, which takes about a second.

Logistic regression adds up one part per customer detail, so the reasons on screen are the model's real sums, not an estimate.

## Limits

- The data is from one company at one moment, so it may not fit another business.
- The reasons are patterns in the data. They do not prove what makes people leave.
- The notebooks show my first version, which reached 79.6% to 79.7%. Some of its data preparation steps were not saved, so `train.py` replaces it.
