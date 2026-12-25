# Customer churn prediction

A website that estimates how likely a phone and internet customer is to leave, shows why, and tests what might change it.

![The page for one customer, showing a 58% chance of leaving and the reasons](docs/screenshot.png)

- **One customer:** describe a customer, see the chance of leaving and the reasons, and try changes such as a longer contract.
- **Customer list:** upload a CSV file to rank customers by risk, then download the result. A sample is built in.
- **How good is it?** Four models compared, and a slider that shows the trade-off between finding leavers and bothering people who would have stayed.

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

You need Python 3.11 or newer.

    pip install -r requirements.txt
    uvicorn server:app --reload

Then open http://127.0.0.1:8000

To compare the four models again, or to run the tests:

    pip install -r requirements-dev.txt
    python train.py
    python -m pytest

## How it works

| File | What it does |
|---|---|
| `churn.py` | Loads the data, keeps 20% aside for testing, and builds the model |
| `train.py` | Compares four models on that 20% and saves the scores to `results.json` |
| `server.py` | The website's engine, built with FastAPI. It trains the model when it starts |
| `web/` | The page itself: plain HTML, CSS and JavaScript |
| `tests/` | Checks the predictions, the reasons and the file upload |

Logistic regression adds up one part per customer detail, so the reasons on screen are the model's real sums, not an estimate.

## Put it online

`render.yaml` is ready for the free plan on [Render](https://render.com): choose New, then Blueprint, and pick this repository.

## Limits

- The data is from one company at one moment, so it may not fit another business.
- Uploaded files are read in memory and not saved, but do not upload real customer names or contact details.
- The reasons and the "what if" results are patterns in the data. They do not prove what makes people leave, or that a change would keep them.
- The notebooks show my first version, which reached 79.6% to 79.7%. Some of its data preparation steps were not saved, so `train.py` replaces it.
