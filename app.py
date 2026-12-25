import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from churn import build, load_data, reasons, split

BLUE, CORAL, SOFT, LINE = "#8DB1F2", "#EBA37A", "#B3BDCF", "#3B475F"

NAMES = {
    "SeniorCitizen": "Age 65 or over",
    "tenure": "Time and total paid",
    "MonthlyCharges": "Monthly bill",
    "gender": "Gender",
    "Partner": "Has a partner",
    "Dependents": "Has dependents",
    "PhoneService": "Phone service",
    "MultipleLines": "Phone lines",
    "InternetService": "Internet type",
    "OnlineSecurity": "Online security",
    "OnlineBackup": "Online backup",
    "DeviceProtection": "Device protection",
    "TechSupport": "Tech support",
    "StreamingTV": "TV streaming",
    "StreamingMovies": "Film streaming",
    "Contract": "Contract",
    "PaperlessBilling": "Paperless billing",
    "PaymentMethod": "Payment method",
}

st.set_page_config(page_title="Customer churn prediction", layout="wide")


@st.cache_resource
def get_model():
    X, y = load_data()
    X_train, _, y_train, _ = split(X, y)
    return build(X).fit(X_train, y_train), X_train, y.mean()


@st.cache_data
def get_results():
    return json.loads(Path(__file__).with_name("results.json").read_text())


def plain_chart(figure, height):
    figure.update_layout(
        height=height,
        margin=dict(l=0, r=0, t=8, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=SOFT, size=15),
        showlegend=False,
        bargap=0.35,
    )
    st.plotly_chart(figure, width="stretch", config={"displayModeBar": False, "staticPlot": True})


def customer_form():
    yes_no = ["No", "Yes"]
    st.subheader("The customer")
    left, right = st.columns(2)
    with left:
        contract = st.selectbox("Contract", ["Month-to-month", "One year", "Two year"])
        internet = st.selectbox("Internet type", ["Fiber optic", "DSL", "No"])
        payment = st.selectbox(
            "Payment method",
            ["Electronic check", "Mailed check", "Bank transfer (automatic)", "Credit card (automatic)"],
        )
    with right:
        tenure = st.slider("Months as a customer", 0, 72, 12)
        monthly = st.slider("Monthly bill ($)", 18, 120, 80)
        online = internet != "No"
        security = st.selectbox("Online security", yes_no, disabled=not online)
    with st.expander("More details"):
        a, b = st.columns(2)
        with a:
            support = st.selectbox("Tech support", yes_no, disabled=not online)
            backup = st.selectbox("Online backup", yes_no, disabled=not online)
            protection = st.selectbox("Device protection", yes_no, disabled=not online)
            tv = st.selectbox("TV streaming", yes_no, disabled=not online)
            films = st.selectbox("Film streaming", yes_no, disabled=not online)
            lines = st.selectbox("Phone lines", ["One", "More than one", "No phone service"])
        with b:
            senior = st.selectbox("Age 65 or over", yes_no)
            gender = st.selectbox("Gender", ["Female", "Male"])
            partner = st.selectbox("Has a partner", yes_no)
            dependents = st.selectbox("Has dependents", yes_no)
            paperless = st.selectbox("Paperless billing", ["Yes", "No"])

    def add_on(answer):
        return answer if online else "No internet service"

    return pd.DataFrame(
        [
            {
                "gender": gender,
                "SeniorCitizen": int(senior == "Yes"),
                "Partner": partner,
                "Dependents": dependents,
                "tenure": tenure,
                "PhoneService": "No" if lines == "No phone service" else "Yes",
                "MultipleLines": {"One": "No", "More than one": "Yes"}.get(lines, lines),
                "InternetService": internet,
                "OnlineSecurity": add_on(security),
                "OnlineBackup": add_on(backup),
                "DeviceProtection": add_on(protection),
                "TechSupport": add_on(support),
                "StreamingTV": add_on(tv),
                "StreamingMovies": add_on(films),
                "Contract": contract,
                "PaperlessBilling": paperless,
                "PaymentMethod": payment,
                "MonthlyCharges": monthly,
                "TotalCharges": tenure * monthly,
            }
        ]
    )


def show_prediction(model, X_train, average, customer):
    chance = model.predict_proba(customer)[0, 1]
    st.subheader("The prediction")
    st.metric("Chance of leaving", f"{chance:.0%}")
    st.progress(float(chance))
    st.caption(f"Across all customers in the data, {average:.0%} left.")

    st.markdown("**What moves this customer away from the average**")
    top = reasons(model, X_train, customer)
    # Total paid is just months times the bill, so show it together with time as a customer
    top["tenure"] += top.pop("TotalCharges")
    top = top[top.abs().sort_values(ascending=False).index][:6][::-1]
    figure = go.Figure(
        go.Bar(
            x=top.values,
            y=[NAMES[c] for c in top.index],
            orientation="h",
            marker_color=[CORAL if v > 0 else BLUE for v in top.values],
        )
    )
    figure.update_xaxes(visible=False, zeroline=True)
    figure.add_vline(x=0, line_color=LINE, line_width=2)
    figure.update_yaxes(ticksuffix="  ")
    plain_chart(figure, 270)
    st.caption("Coral pushes towards leaving, blue towards staying. Longer bars matter more.")

    if customer.at[0, "Contract"] == "Month-to-month":
        other = customer.assign(Contract="One year")
        st.info(
            f"A customer with the same details on a one year contract would score "
            f"{model.predict_proba(other)[0, 1]:.0%}. This is a pattern in the data. "
            "It does not prove that changing the contract would keep them."
        )


def show_results(results):
    best = max(results["models"], key=lambda m: m["accuracy"])
    left_total = best["caught"] + best["missed"]
    st.subheader(f"Tested on {results['tested_on']:,} customers the model had never seen")
    a, b, c = st.columns(3)
    a.metric("Right overall", f"{best['accuracy']:.1%}")
    b.metric("Leavers it caught", f"{best['caught']} of {left_total}")
    c.metric("False alarms", best["false_alarms"])
    st.write(
        f"Always guessing that a customer stays would be right {results['always_guess_stay']:.1%} of the time, "
        f"so accuracy alone sounds better than it is. The model still misses {best['missed']} "
        f"of the {left_total} customers who left."
    )
    st.markdown("**Accuracy of the four models compared**")
    models = sorted(results["models"], key=lambda m: m["accuracy"])
    figure = go.Figure(
        go.Bar(
            x=[m["accuracy"] for m in models],
            y=[m["model"] for m in models],
            orientation="h",
            text=[f"{m['accuracy']:.1%}" for m in models],
            textposition="outside",
            cliponaxis=False,
            marker_color=[CORAL if m is best else BLUE for m in models],
        )
    )
    figure.update_xaxes(visible=False, range=[0, 1])
    figure.update_yaxes(ticksuffix="  ")
    plain_chart(figure, 250)
    st.caption(f"{best['model']} did best, so the app uses it. It is also the easiest one to explain.")


st.title("Customer churn prediction")
st.write("Describe a phone and internet customer to see how likely they are to leave, and why.")
model, X_train, average = get_model()
predict, results = st.tabs(["Predict", "How good is it?"])
with predict:
    form, answer = st.columns([1, 1], gap="large")
    with form:
        customer = customer_form()
    with answer:
        show_prediction(model, X_train, average, customer)
with results:
    show_results(get_results())
