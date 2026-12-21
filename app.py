from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from src.dashboard_metrics import metrics

OUT = Path(__file__).resolve().parent / "outputs"
COLORS = {"Night": "#173A5E", "Day": "#168B81"}


@st.cache_data
def load_data():
    orders = pd.read_csv(OUT / "dashboard_orders.csv.gz")
    ledger = pd.read_csv(OUT / "store_nights.csv")
    return orders, ledger


def select_orders(orders, city="All", band="All", week="All", group="All", store="All"):
    mask = pd.Series(True, index=orders.index)
    for column, value in [
        ("city", city), ("hour_band", band), ("week", week),
        ("experiment_group", group), ("store_id", store),
    ]:
        if value != "All":
            mask &= orders[column].eq(value)
    return orders.loc[mask]


def fixed_cost(ledger, city="All", band="All", week="All", group="All", store="All"):
    # Allocated order costs are already included in the order table.
    # Only add the cost of store-nights without orders here.
    if band == "Day" or group != "All":
        return 0.0
    mask = pd.Series(True, index=ledger.index)
    for column, value in [("city", city), ("week", week), ("store_id", store)]:
        if value != "All":
            mask &= ledger[column].eq(value)
    return float(ledger.loc[mask, "unallocated_cost"].sum())


def summary(orders, ledger, filters):
    selected = select_orders(orders, **filters)
    return metrics(selected, fixed_cost(ledger, **filters))


def drilldown(selected, ledger, filters, dimension):
    rows = []
    filter_keys = {
        "city": "city", "hour_band": "band", "week": "week",
        "store_id": "store", "experiment_group": "group",
    }
    for value, part in selected.groupby(dimension):
        current = filters.copy()
        if dimension in filter_keys:
            current[filter_keys[dimension]] = value
        extra = fixed_cost(ledger, **current) if dimension in filter_keys else 0
        rows.append({dimension: value, **metrics(part, extra)})
    return pd.DataFrame(rows)


def money(value):
    return "—" if pd.isna(value) else f"₹{value:,.2f}"


def percent(value):
    return "—" if pd.isna(value) else f"{value:.2f}%"


def answer_question(question, orders, ledger, filters, experiment):
    text = question.lower()
    current = filters.copy()
    aliases = {
        "bengaluru": "Bengaluru", "bangalore": "Bengaluru",
        "mumbai": "Mumbai", "hyderabad": "Hyderabad",
        "gurugram": "Gurugram", "gurgaon": "Gurugram",
    }
    for alias, city in aliases.items():
        if alias in text:
            current.update(city=city, store="All")
            break

    if any(word in text for word in ["experiment", "free delivery", "lift"]):
        row = experiment.set_index("metric").loc["night_orders"]
        return (
            f"Free delivery: {row.free_delivery:.4f} vs control: "
            f"{row.control:.4f} night orders per assigned user. "
            f"Relative lift: {row.relative_lift_pct:.2f}%. "
            f"95% CI for the absolute effect: {row.ci_low:.4f} to {row.ci_high:.4f}. "
            "Uses all assigned customers, not just purchasers."
        )

    night = "night" in text
    day = "day" in text
    if night and not day:
        current["band"] = "Night"
    elif day and not night:
        current["band"] = "Day"

    if any(word in text for word in ["margin", "profit", " cm"]):
        key, label, format_value = "cm_per_order", "CM per order", money
    elif "repeat" in text:
        key, label, format_value = "repeat_pct", "Repeat rate", percent
    elif "refund" in text:
        key, label, format_value = "refund_pct", "Refund rate", percent
    elif "on time" in text or "on-time" in text:
        key, label, format_value = "on_time_pct", "On-time rate", percent
    elif "aov" in text or "average order" in text:
        key, label, format_value = "aov", "Average order value", money
    elif "net gmv" in text:
        key, label, format_value = "net_gmv", "Net GMV", money
    elif "gmv" in text:
        key, label, format_value = "gmv", "GMV", money
    elif "order" in text:
        key, label, format_value = "orders", "Delivered orders", lambda x: f"{x:,}"
    else:
        return "Ask about orders, GMV, AOV, margin, refund rate, repeat rate, on-time rate or the experiment."

    if night and day and any(word in text for word in ["compare", "vs", "versus"]):
        values = []
        for band in ["Night", "Day"]:
            result = summary(orders, ledger, dict(current, band=band))
            values.append(f"{band}: {format_value(result[key])}")
        return f"{label} — " + "; ".join(values) + "."

    if any(word in text for word in ["which city", "worst", "lowest", "highest", "best", "rank"]):
        ranking = []
        for city in sorted(orders.city.unique()):
            result = summary(orders, ledger, dict(current, city=city, store="All"))
            if pd.notna(result[key]):
                ranking.append((city, result[key]))
        reverse = not any(word in text for word in ["worst", "lowest", "negative"])
        ranking.sort(key=lambda row: row[1], reverse=reverse)
        return label + " by city: " + "; ".join(
            f"{city}: {format_value(value)}" for city, value in ranking
        ) + "."

    result = summary(orders, ledger, current)
    scope = ", ".join(str(v) for v in current.values() if v != "All") or "all post-launch orders"
    return f"{label}: {format_value(result[key])}. Scope: {scope}."


def main():
    st.set_page_config(page_title="Zippto | Night Owl", page_icon="🌙", layout="wide")
    orders, ledger = load_data()
    experiment = pd.read_csv(OUT / "experiment_results.csv")
    weekly = pd.read_csv(OUT / "experiment_weekly.csv")

    st.title("Zippto | Night Owl")
    st.caption("28 September – 22 November 2026 · IST · Delivered orders")

    st.sidebar.header("Filters")
    city = st.sidebar.selectbox("City", ["All", *sorted(orders.city.unique())])
    band = st.sidebar.selectbox("Hour band", ["All", "Night", "Day"])
    week = st.sidebar.selectbox("Launch week", ["All", *range(1, 9)])
    group = st.sidebar.selectbox(
        "Experiment group", ["All", "control", "free_delivery"],
        format_func=lambda value: value.replace("_", " ").title(),
    )
    city_orders = select_orders(orders, city=city)
    store = st.sidebar.selectbox("Store", ["All", *sorted(city_orders.store_id.unique())])
    filters = dict(city=city, band=band, week=week, group=group, store=store)
    selected = select_orders(orders, **filters)
    result = summary(orders, ledger, filters)

    kpis = st.columns(6)
    kpis[0].metric("Delivered orders", f"{result['orders']:,}")
    kpis[1].metric("GMV", f"₹{result['gmv'] / 100000:,.2f}L")
    kpis[2].metric("AOV", money(result["aov"]))
    kpis[3].metric("CM / order", money(result["cm_per_order"]))
    kpis[4].metric("Repeat rate", percent(result["repeat_pct"]))
    kpis[5].metric("On-time", percent(result["on_time_pct"]))
    st.caption("Repeat rate is the share of customers with at least two orders in the selected slice.")

    overview, finance, testing, forecast, chat = st.tabs(
        ["Overview", "Unit economics", "Experiment", "Forecast & behavior", "Ask the data"]
    )

    with overview:
        if selected.empty:
            st.info("No orders match these filters.")
        else:
            a, b = st.columns(2)
            by_week = selected.groupby(["week", "hour_band"], as_index=False).size()
            a.plotly_chart(px.line(
                by_week, x="week", y="size", color="hour_band", markers=True,
                title="Weekly delivered orders", color_discrete_map=COLORS,
                labels={"size": "Orders", "week": "Launch week", "hour_band": "Hour band"},
            ), use_container_width=True)
            by_city = selected.groupby(["city", "hour_band"], as_index=False).size()
            b.plotly_chart(px.bar(
                by_city, x="city", y="size", color="hour_band", barmode="group",
                title="Orders by city", color_discrete_map=COLORS,
                labels={"size": "Orders", "city": "City", "hour_band": "Hour band"},
            ), use_container_width=True)

            dimension = st.selectbox(
                "Drill down by", ["city", "store_id", "hour", "week", "hour_band", "experiment_group"]
            )
            detail = drilldown(selected, ledger, filters, dimension)
            st.dataframe(detail.round(2), hide_index=True, use_container_width=True)
            st.download_button(
                "Download filtered metrics", detail.to_csv(index=False),
                file_name="zippto_filtered_metrics.csv", mime="text/csv",
            )

    with finance:
        st.subheader("Contribution margin")
        bridge = pd.DataFrame({
            "Component": ["Gross GMV", "Discounts", "Delivery fees", "Net revenue",
                          "Rider cost", "Packaging", "Night store cost", "Contribution margin"],
            "INR": [selected.gmv.sum(), -selected.discount.sum(), selected.delivery_fee.sum(),
                    selected.net_revenue.sum(), -selected.rider_cost_per_order.sum(),
                    -selected.packaging_cost.sum(),
                    -selected.night_store_cost.sum() - fixed_cost(ledger, **filters),
                    result["cm"]],
        })
        st.dataframe(bridge.round(2), hide_index=True, use_container_width=True)
        st.caption("Net revenue = 22% of (GMV − discounts) + delivery fee. "
                   "Night store cost uses the full store-night calendar.")
        if not selected.empty:
            rows = []
            for (c, h), part in selected.groupby(["city", "hour_band"]):
                current = dict(filters, city=c, band=h)
                row = metrics(part, fixed_cost(ledger, **current))
                rows.append({"city": c, "hour_band": h, **row})
            economics = pd.DataFrame(rows)
            st.plotly_chart(px.bar(
                economics, x="city", y="cm_per_order", color="hour_band",
                barmode="group", color_discrete_map=COLORS, title="CM per order by city",
                labels={"cm_per_order": "CM / order (₹)", "city": "City", "hour_band": "Hour band"},
            ), use_container_width=True)
            st.dataframe(economics.round(2), hide_index=True, use_container_width=True)
            adjusted = (result["cm"] - .22 * selected.refund_amount.sum()) / len(selected)
            st.caption(f"Refund-adjusted sensitivity: {money(adjusted)} CM per order.")

    with testing:
        st.subheader("Randomized free-delivery experiment")
        st.caption("Full experiment: 42,000 assigned customers, including non-buyers. "
                   "Independent of the order filters.")
        outcomes = experiment.loc[~experiment.metric.isin(["pre_orders", "pre_gmv"])].copy()
        st.dataframe(outcomes.round(5), hide_index=True, use_container_width=True)
        st.plotly_chart(px.line(
            weekly, x="week", y="lift_pct", markers=True,
            title="Night order frequency lift by week",
            labels={"lift_pct": "Relative lift (%)", "week": "Launch week"},
        ), use_container_width=True)
        st.caption("Weekly effects are exploratory. Frequency lift declines to approximately zero by week 8.")

    with forecast:
        st.subheader("Four-week night demand forecast")
        actual = pd.read_csv(OUT / "weekly_night_orders.csv")
        prediction = pd.read_csv(OUT / "forecast.csv")
        chart = pd.concat([
            actual.rename(columns={"night_orders": "orders"}).assign(series="Observed"),
            prediction.rename(columns={"forecast_orders": "orders"}).assign(series="Forecast"),
        ], ignore_index=True)
        st.plotly_chart(px.line(
            chart, x="week", y="orders", color="series", markers=True,
            title="Observed and forecast night orders",
            labels={"week": "Week", "orders": "Night orders", "series": "Series"},
        ), use_container_width=True)
        st.dataframe(prediction, hide_index=True, use_container_width=True)
        st.caption("Scenario range is based on forecast error, not a statistical prediction interval.")
        st.subheader("Day ordering behavior")
        behavior = pd.read_csv(OUT / "day_behavior.csv")
        st.dataframe(behavior.round(3), hide_index=True, use_container_width=True)
        st.caption("Observational comparison; it does not establish a causal habit effect.")

    with chat:
        st.subheader("Ask the data")
        st.caption("Rule-based metric assistant. Questions use live data and the active filters.")
        st.write("Try: Which city has the worst night margin? · Compare day and night AOV · What was the experiment lift?")
        question = st.text_input("Question", placeholder="What is the night repeat rate in Mumbai?")
        if st.button("Ask"):
            if question.strip():
                st.info(answer_question(question, orders, ledger, filters, experiment))
            else:
                st.warning("Enter a question.")


if __name__ == "__main__":
    main()
