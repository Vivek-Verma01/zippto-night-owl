from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.dashboard_metrics import metrics

OUT = Path(__file__).resolve().parent / "outputs"
COLORS = {"Night": "#345C92", "Day": "#189E89"}
PROFIT = "#168363"
LOSS = "#C83C50"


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
    return "—" if pd.isna(value) else f"{'−' if value < 0 else ''}₹{abs(value):,.2f}"


def percent(value):
    return "—" if pd.isna(value) else f"{value:.2f}%"



def margin_color(value):
    return LOSS if value < 0 else PROFIT


def night_scenario(orders, ledger, filters, fee_increase=0, cost_reduction=0):
    # Compare the full night operation, not just one experiment group.
    scope = dict(filters, band="Night", group="All")
    night = select_orders(orders, **scope)
    baseline = summary(orders, ledger, scope)
    fixed = float(night.night_store_cost.sum()) + fixed_cost(ledger, **scope)
    fee_gain = fee_increase * len(night)
    saving = fixed * cost_reduction / 100
    scenario_cm = baseline["cm"] + fee_gain + saving
    return {
        "orders": len(night), "baseline_cm": baseline["cm"],
        "baseline_per_order": baseline["cm_per_order"], "fixed_cost": fixed,
        "fee_gain": fee_gain, "cost_saving": saving, "scenario_cm": scenario_cm,
        "scenario_per_order": scenario_cm / len(night) if len(night) else float("nan"),
        "break_even_fee": max(0, -(baseline["cm"] + saving) / len(night)) if len(night) else float("nan"),
    }


def margin_bridge(selected, extra_cost=0):
    return [
        ("Merchandise margin", 0.22 * (selected.gmv.sum() - selected.discount.sum())),
        ("Delivery fees", selected.delivery_fee.sum()),
        ("Rider cost", -selected.rider_cost_per_order.sum()),
        ("Packaging", -selected.packaging_cost.sum()),
        ("Night store cost", -selected.night_store_cost.sum() - extra_cost),
    ]


def style_chart(fig, height=310):
    # Keep the native Streamlit theme so charts follow light/dark mode.
    fig.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=12, r=18, t=38 if fig.layout.title.text else 8, b=40 if fig.layout.showlegend is False else 66),
        title=dict(font=dict(size=15), x=0.02),
        legend=dict(orientation="h", y=-0.23, title_text=""),
    )
    fig.update_xaxes(automargin=True)
    fig.update_yaxes(automargin=True)
    return fig


def show_chart(fig, height=310):
    st.plotly_chart(style_chart(fig, height), use_container_width=True,
                    theme="streamlit", config={"displayModeBar": False})


def margin_bar(table, label, title=None):
    table = table.dropna(subset=["cm_per_order"]).sort_values("cm_per_order")
    fig = go.Figure(go.Bar(
        x=table.cm_per_order, y=table[label], orientation="h",
        marker_color=[margin_color(v) for v in table.cm_per_order],
        marker_line_width=0,
        text=[money(v) for v in table.cm_per_order], textposition="outside",
        cliponaxis=False,
        hovertemplate="%{y}: ₹%{x:,.2f}<extra></extra>",
    ))
    if not table.empty:
        low = min(0.0, float(table.cm_per_order.min()))
        high = max(0.0, float(table.cm_per_order.max()))
        padding = max(6.0, (high - low) * .25)
        fig.update_xaxes(range=[low - padding, high + padding])
    fig.update_layout(title=title, xaxis_title="Contribution margin (₹ / order)",
                      yaxis_title=None, showlegend=False, bargap=.42)
    fig.add_vline(x=0, line_color="#A6B1BC", line_width=1)
    return fig



def band_margin_chart(table):
    table = (table.dropna(subset=["cm_per_order"])
             .set_index("hour_band").reindex(["Night", "Day"])
             .dropna(subset=["cm_per_order"]).reset_index())
    fig = go.Figure(go.Bar(
        x=table.hour_band, y=table.cm_per_order,
        marker_color=[margin_color(v) for v in table.cm_per_order],
        text=[money(v) for v in table.cm_per_order],
        textposition="outside", cliponaxis=False,
        hovertemplate="%{x}: ₹%{y:,.2f}<extra></extra>",
        width=.58,
    ))
    if not table.empty:
        low = min(0.0, float(table.cm_per_order.min()))
        high = max(0.0, float(table.cm_per_order.max()))
        pad = max(8.0, (high - low) * .18)
        fig.update_yaxes(range=[low - pad, high + pad])
    fig.update_layout(xaxis_title=None, yaxis_title="Margin (₹ / order)", showlegend=False)
    fig.add_hline(y=0, line_color="#A6B1BC", line_width=1)
    return fig


def overview_margin(orders, ledger, filters):
    # The comparison deliberately includes both hour bands.
    scope = dict(filters, band="All")
    comparison = select_orders(orders, **scope)
    night_scope = dict(scope, band="Night")
    night = select_orders(orders, **night_scope)
    return (
        summary(orders, ledger, night_scope),
        drilldown(night, ledger, night_scope, "city"),
        drilldown(comparison, ledger, scope, "hour_band"),
    )


def kpi_card(column, label, value, color=None):
    with column.container(border=True):
        st.caption(label)
        if color:
            st.markdown(f"## :{color}[{value}]")
        else:
            st.markdown(f"## {value}")


def reset_filters():
    for key in ("city_filter", "week_filter", "group_filter", "store_filter"):
        st.session_state[key] = "All"
    st.session_state["band_filter"] = "Night"


def simulator_panel(orders, ledger, filters):
    with st.container(border=True):
        st.subheader("Pricing & cost simulator", anchor=False)
        controls, results = st.columns([1.65, 1], gap="large")
        with controls:
            fee = st.slider("Delivery fee increase (₹ / night order)", 0, 40, 0, 1)
            reduction = st.slider("Night store cost reduction (%)", 0, 50, 0, 5)
        scenario = night_scenario(orders, ledger, filters, fee, reduction)
        with results:
            if scenario["orders"]:
                base = scenario["baseline_per_order"]
                proposed = scenario["scenario_per_order"]
                color = "red" if base < 0 else "green"
                st.caption("Current night margin")
                st.markdown(f"## :{color}[{money(base)} / order]")
                st.metric("Scenario margin / order", money(proposed),
                          delta=money(proposed - base))
                st.caption(f"Scenario total CM: {money(scenario['scenario_cm'])} · "
                           f"Break-even fee increase: {money(scenario['break_even_fee'])}/order")
            else:
                st.info("No night orders match this city, week and store.")
        st.caption("Uses city, week and store filters, including both experiment groups. "
                   "Assumes order volume and other costs stay constant; not a causal pricing estimate.")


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

    st.sidebar.header("Filters", anchor=False)
    city = st.sidebar.selectbox(
        "City", ["All", *sorted(orders.city.unique())],
        format_func=lambda v: "All cities" if v == "All" else v, key="city_filter",
    )
    band = st.sidebar.selectbox(
        "Hour band", ["All", "Night", "Day"], index=1, key="band_filter",
        format_func=lambda v: "All hours" if v == "All" else v,
    )
    week = st.sidebar.selectbox(
        "Week", ["All", *range(1, 9)], key="week_filter",
        format_func=lambda v: "All weeks" if v == "All" else f"Week {v}",
    )
    group = st.sidebar.selectbox(
        "Experiment", ["All", "control", "free_delivery"], key="group_filter",
        format_func=lambda v: "All groups" if v == "All" else v.replace("_", " ").title(),
    )
    city_orders = select_orders(orders, city=city)
    store_options = ["All", *sorted(city_orders.store_id.unique())]
    if st.session_state.get("store_filter", "All") not in store_options:
        st.session_state.store_filter = "All"
    store = st.sidebar.selectbox("Store", store_options, key="store_filter",
                                format_func=lambda v: "All stores" if v == "All" else v)
    st.sidebar.button("Reset filters", on_click=reset_filters, use_container_width=True)
    filters = dict(city=city, band=band, week=week, group=group, store=store)
    selected = select_orders(orders, **filters)
    result = summary(orders, ledger, filters)

    brand, navigation = st.columns([1.8, 5.8], vertical_alignment="center")
    brand.subheader("Zippto Night Owl", anchor=False)
    pages = ["Overview", "Unit economics", "Experiment", "Forecast", "Ask the data"]
    with navigation:
        page = st.segmented_control("Section", pages, default="Overview",
                                    label_visibility="collapsed", key="section") or "Overview"
    st.divider()

    if page == "Overview":
        title = {"Night": "Night delivery performance",
                 "Day": "Day delivery performance", "All": "Delivery performance"}[band]
        st.title(title, anchor=False)
        st.caption("28 Sep – 22 Nov 2026 · IST")
        profit_color = "red" if result["cm"] < 0 else "green"
        kpis = st.columns(6)
        kpi_card(kpis[0], "Orders", f"{result['orders']:,}")
        kpi_card(kpis[1], "GMV", f"₹{result['gmv'] / 100000:,.2f}L")
        kpi_card(kpis[2], "AOV", money(result["aov"]))
        kpi_card(kpis[3], "Margin / order", money(result["cm_per_order"]),
                 profit_color if result["orders"] else None)
        kpi_card(kpis[4], "Repeat rate", percent(result["repeat_pct"]))
        kpi_card(kpis[5], "On-time", percent(result["on_time_pct"]))

        night_result, city_margin, band_margin = overview_margin(orders, ledger, filters)
        if night_result["orders"]:
            night_status = "Overnight contribution loss" if night_result["cm"] < 0 else "Overnight contribution"
            night_color = "red" if night_result["cm"] < 0 else "green"
            st.markdown(f":{night_color}[**{night_status}: {money(night_result['cm'])}**]"
                        f" · {night_result['orders']:,} night orders")
        else:
            st.caption("No overnight orders for this city, week, group and store selection.")
        a, b = st.columns([1.2, 1])
        with a:
            st.subheader("Night contribution margin by city", anchor=False)
            if city_margin.empty:
                st.info("No night orders to display.")
            else:
                show_chart(margin_bar(city_margin, "city"), 240)
        with b:
            st.subheader("Night vs day margin", anchor=False)
            if band_margin.empty:
                st.info("No orders to compare.")
            else:
                show_chart(band_margin_chart(band_margin), 240)

        st.caption("Margin charts include both hour bands; other filters apply. "
                   "Repeat rate = customers with at least two orders in the selected slice.")
        simulator_panel(orders, ledger, filters)
        st.caption(f"Selected contribution: {money(result['cm'])} across {result['orders']:,} delivered orders.")

        if selected.empty:
            st.info("No orders match the current hour-band and other filters.")
        else:
            st.subheader("Order trends", anchor=False)
            a, b = st.columns(2)
            by_week = selected.groupby(["week", "hour_band"], as_index=False).size()
            by_city = selected.groupby(["city", "hour_band"], as_index=False).size()
            with a:
                show_chart(px.line(
                    by_week, x="week", y="size", color="hour_band", markers=True,
                    title="Weekly delivered orders", color_discrete_map=COLORS,
                    labels={"size": "Orders", "week": "Launch week", "hour_band": "Hour band"},
                ))
            with b:
                show_chart(px.bar(
                    by_city, x="city", y="size", color="hour_band", barmode="group",
                    title="Orders by city", color_discrete_map=COLORS,
                    labels={"size": "Orders", "city": "City", "hour_band": "Hour band"},
                ))

            st.subheader("Drilldown", anchor=False)
            dimension = st.selectbox(
                "Drill down by", ["city", "store_id", "hour", "week", "hour_band", "experiment_group"]
            )
            detail = drilldown(selected, ledger, filters, dimension)
            st.dataframe(detail.round(2), hide_index=True, use_container_width=True)
            st.download_button(
                "Download filtered metrics", detail.to_csv(index=False),
                file_name="zippto_filtered_metrics.csv", mime="text/csv",
            )

    elif page == "Unit economics":
        st.subheader("Contribution margin", anchor=False)
        bridge = pd.DataFrame({
            "Component": ["Gross GMV", "Discounts", "Delivery fees", "Net revenue",
                          "Rider cost", "Packaging", "Night store cost", "Contribution margin"],
            "INR": [selected.gmv.sum(), -selected.discount.sum(), selected.delivery_fee.sum(),
                    selected.net_revenue.sum(), -selected.rider_cost_per_order.sum(),
                    -selected.packaging_cost.sum(),
                    -selected.night_store_cost.sum() - fixed_cost(ledger, **filters),
                    result["cm"]],
        })
        steps = margin_bridge(selected, fixed_cost(ledger, **filters))
        waterfall = go.Figure(go.Waterfall(
            x=[label for label, _ in steps] + ["Contribution margin"],
            y=[value for _, value in steps] + [0],
            measure=["relative"] * len(steps) + ["total"],
            increasing={"marker": {"color": PROFIT}},
            decreasing={"marker": {"color": LOSS}},
            totals={"marker": {"color": margin_color(result["cm"])}},
            connector={"line": {"color": "#9CA3AF"}},
            hovertemplate="%{x}: ₹%{y:,.2f}<extra></extra>",
        ))
        waterfall.update_layout(title="Revenue to contribution margin", yaxis_title="₹",
                                height=390, showlegend=False)
        with st.container():
            show_chart(waterfall, 390)
        with st.expander("Financial breakdown"):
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
            with st.container():
                show_chart(px.bar(
                    economics, x="city", y="cm_per_order", color="hour_band",
                    barmode="group", color_discrete_map=COLORS, title="CM per order by city",
                    labels={"cm_per_order": "CM / order (₹)", "city": "City", "hour_band": "Hour band"},
                ), 350)
            st.dataframe(economics.round(2), hide_index=True, use_container_width=True)
            adjusted = (result["cm"] - .22 * selected.refund_amount.sum()) / len(selected)
            st.caption(f"Refund-adjusted sensitivity: {money(adjusted)} CM per order.")

            hourly = selected.assign(cm=selected.net_revenue - selected.rider_cost_per_order
                                     - selected.packaging_cost - selected.night_store_cost)
            heat = hourly.pivot_table(index="city", columns="hour", values="cm", aggfunc="mean")
            heat = heat.reindex(columns=range(24))
            scale = max(1.0, float(heat.abs().max().max()))
            heatmap = go.Figure(go.Heatmap(
                x=[f"{hour:02d}:00" for hour in heat.columns],
                y=heat.index.tolist(), z=heat.to_numpy(), zmin=-scale, zmax=scale,
                colorscale=[[0, LOSS], [.5, "#F4F5F5"], [1, PROFIT]],
                colorbar={"title": "₹ / order"},
                hovertemplate="%{y} · %{x}<br>CM/order: ₹%{z:.2f}<extra></extra>",
            ))
            heatmap.update_layout(title="Hourly profitability by city (IST)", height=300,
                                  xaxis_title="Order hour", yaxis_title=None)
            with st.container():
                show_chart(heatmap, 330)
            st.caption("Hourly values use allocated store costs. A store-night with no orders "
                       "has no hourly allocation; its cost remains in night totals.")

        simulator_panel(orders, ledger, filters)

    elif page == "Experiment":
        st.subheader("Randomized free-delivery experiment")
        st.caption("Full experiment: 42,000 assigned customers, including non-buyers. "
                   "Independent of the order filters.")
        outcomes = experiment.loc[~experiment.metric.isin(["pre_orders", "pre_gmv"])].copy()
        st.dataframe(outcomes.round(5), hide_index=True, use_container_width=True)
        with st.container():
            show_chart(px.line(
                weekly, x="week", y="lift_pct", markers=True,
                title="Night order frequency lift by week",
                labels={"lift_pct": "Relative lift (%)", "week": "Launch week"},
            ), 330)
        effects = go.Figure(go.Scatter(
            x=weekly.week, y=weekly.difference, mode="lines+markers",
            error_y=dict(type="data", symmetric=False,
                         array=weekly.ci_high - weekly.difference,
                         arrayminus=weekly.difference - weekly.ci_low),
            marker_color=COLORS["Night"],
            hovertemplate="Week %{x}<br>Difference: %{y:.4f}<extra></extra>",
        ))
        effects.add_hline(y=0, line_dash="dash", line_color="#808080")
        effects.update_layout(title="Weekly absolute frequency effect (95% CI)",
                              xaxis_title="Launch week", yaxis_title="Extra orders per assigned user",
                              height=340)
        with st.container():
            show_chart(effects, 340)
        st.caption("Weekly effects are exploratory. The relative lift declines to approximately "
                   "zero by week 8; the last two weekly confidence intervals include zero.")

    elif page == "Forecast":
        st.subheader("Four-week night demand forecast")
        actual = pd.read_csv(OUT / "weekly_night_orders.csv")
        prediction = pd.read_csv(OUT / "forecast.csv")
        chart = pd.concat([
            actual.rename(columns={"night_orders": "orders"}).assign(series="Observed"),
            prediction.rename(columns={"forecast_orders": "orders"}).assign(series="Forecast"),
        ], ignore_index=True)
        with st.container():
            show_chart(px.line(
                chart, x="week", y="orders", color="series", markers=True,
                title="Observed and forecast night orders",
                labels={"week": "Week", "orders": "Night orders", "series": "Series"},
            ), 350)
        st.dataframe(prediction, hide_index=True, use_container_width=True)
        st.caption("Scenario range is based on forecast error, not a statistical prediction interval.")
        st.subheader("Day ordering behavior")
        behavior = pd.read_csv(OUT / "day_behavior.csv")
        st.dataframe(behavior.round(3), hide_index=True, use_container_width=True)
        st.caption("Observational comparison; it does not establish a causal habit effect.")

    elif page == "Ask the data":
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
