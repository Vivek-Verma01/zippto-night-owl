from pathlib import Path
import json
import re
import sqlite3
import numpy as np
import pandas as pd
from scipy import stats
from prepare import ROOT, OUT, LAUNCH, END

QUESTIONS = [
    "Delivered orders after cleaning", "Ranked net GMV by city", "Night share of orders (%)",
    "AOV by hour band", "On-time percentage by hour band", "CM per order by hour band",
    "City with lowest night CM per order", "Night repeat rate", "Refund rate by hour band",
    "Duplicate rows removed", "Raw rows with UTC stamps", "Night orders per assigned user and lift"
]

def question_answers(conn):
    sql = (ROOT / "sql/questions.sql").read_text()
    chunks = re.split(r"^-- Q(\d+)\s*$", sql, flags=re.M)
    answer = []
    for number, query in zip(chunks[1::2], chunks[2::2]):
        q = int(number)
        result = pd.read_sql_query(query.strip(), conn)
        def format_value(value):
            if isinstance(value, (float, np.floating)):
                return f"{value:,.6f}".rstrip("0").rstrip(".")
            if isinstance(value, (int, np.integer)):
                return f"{value:,}"
            return str(value)
        formatted = ["; ".join(f"{col}: {format_value(row[col])}" for col in result.columns)
                     for _, row in result.iterrows()]
        answer.append({"question": f"Q{q}", "description": QUESTIONS[q-1],
                       "answer": " | ".join(formatted), "query": query.strip()})
    pd.DataFrame(answer).to_csv(OUT / "answer_table.csv", index=False)
    lines = ["# Business questions and queries", ""]
    for row in answer:
        lines.extend([f"## {row['question']}. {row['description']}", "",
                      row["answer"].replace(" | ", "\n\n"), "", "```sql", row["query"], "```", ""])
    (OUT / "answer_table.md").write_text("\n".join(lines))
    return answer

def economics(o, ledger):
    rows = []
    for city, current in [("All cities", o)] + list(o.groupby("city")):
        for band, d in current.groupby("hour_band"):
            l = ledger if city == "All cities" else ledger[ledger.city.eq(city)]
            fixed = l.store_cost.sum() if band == "Night" else 0
            n = len(d)
            rows.append(dict(city=city, hour_band=band, orders=n, gmv=d.gmv.sum(),
                             discounts=d.discount.sum(), fees=d.delivery_fee.sum(),
                             refunds=d.refund_amount.sum(), net_gmv=d.net_gmv.sum(),
                             net_revenue=d.net_revenue.sum(), rider_cost=d.rider_cost_per_order.sum(),
                             packaging_cost=d.packaging_cost.sum(), store_cost=fixed,
                             cm=d.variable_cm.sum()-fixed, cm_per_order=(d.variable_cm.sum()-fixed)/n,
                             cm_per_order_refund_adjusted=(d.variable_cm.sum()-fixed-0.22*d.refund_amount.sum())/n,
                             aov=d.gmv.mean(), on_time_pct=100*d.on_time.mean()))
    result = pd.DataFrame(rows)
    result.to_csv(OUT / "unit_economics.csv", index=False)
    return result

def mean_diff(t, c):
    # Welch difference in means; users, not orders, are independent units.
    t, c = np.asarray(t, dtype=float), np.asarray(c, dtype=float)
    effect = t.mean() - c.mean()
    vt, vc = t.var(ddof=1)/len(t), c.var(ddof=1)/len(c)
    se = np.sqrt(vt + vc)
    if se == 0:
        return effect, effect, effect, 1.0 if effect == 0 else 0.0
    df = (vt+vc)**2/(vt**2/(len(t)-1)+vc**2/(len(c)-1))
    width = stats.t.ppf(.975, df)*se
    return effect, effect-width, effect+width, 2*stats.t.sf(abs(effect/se), df)

def ratio_diff(t, c, numerator, denominator="night_orders"):
    # Delta method on user totals, including zero-order assigned users.
    def estimate(g):
        num, den = g[numerator].to_numpy(), g[denominator].to_numpy()
        ratio = num.sum()/den.sum()
        influence = (num-ratio*den)/den.mean()
        return ratio, influence.var(ddof=1)/len(g)
    tr, tv = estimate(t)
    cr, cv = estimate(c)
    diff = tr-cr
    se = np.sqrt(tv+cv)
    return tr, cr, diff, diff-1.96*se, diff+1.96*se, 2*stats.norm.sf(abs(diff/se))

def experiment(o, assigned, pre):
    night = o[o.hour_band.eq("Night")]
    aggregate = night.groupby("customer_id").agg(night_orders=("order_id", "size"),
        night_gmv=("gmv","sum"), night_cm=("contribution_margin","sum"),
        night_variable_cm=("variable_cm","sum"))
    u = assigned.merge(aggregate, on="customer_id", how="left")
    cols = list(aggregate.columns)
    u[cols] = u[cols].fillna(0)
    u["conversion"] = u.night_orders.gt(0).astype(int)
    u["pre_orders"] = u.customer_id.map(pre.groupby("customer_id").size()).fillna(0)
    u["pre_gmv"] = u.customer_id.map(pre.groupby("customer_id").gmv.sum()).fillna(0)
    u["day_orders"] = u.customer_id.map(o[o.hour_band.eq("Day")].groupby("customer_id").size()).fillna(0)
    t, c = [u[u.experiment_group.eq(g)] for g in ["free_delivery", "control"]]
    rows = []
    for metric in ["conversion","night_orders","night_cm","night_variable_cm","pre_orders","pre_gmv","day_orders"]:
        d, lo, hi, p = mean_diff(t[metric], c[metric])
        rows.append(dict(metric=metric, free_delivery=t[metric].mean(), control=c[metric].mean(),
                         difference=d, ci_low=lo, ci_high=hi, p_value=p,
                         relative_lift_pct=100*d/c[metric].mean() if c[metric].mean()>0 else np.nan))
    for metric, numerator in [("night_aov","night_gmv"),("night_cm_per_order","night_cm")]:
        tr, cr, d, lo, hi, p = ratio_diff(t,c,numerator)
        rows.append(dict(metric=metric, free_delivery=tr, control=cr, difference=d, ci_low=lo,ci_high=hi,p_value=p,
                         relative_lift_pct=100*d/cr if cr > 0 else np.nan))
    results = pd.DataFrame(rows)
    results.to_csv(OUT / "experiment_results.csv", index=False)
    city = pd.crosstab(u.city, u.experiment_group)
    city.to_csv(OUT / "experiment_balance_city.csv")
    chi = stats.chi2_contingency(city)
    srm = stats.chisquare([len(t), len(c)])
    balance = {"free_delivery_users": len(t), "control_users": len(c),
               "sample_ratio_mismatch_p": float(srm.pvalue),
               "city_balance_chi_square_p": float(chi.pvalue),
               "pre_order_smd": float((t.pre_orders.mean()-c.pre_orders.mean()) /
                np.sqrt((t.pre_orders.var()+c.pre_orders.var())/2)),
               "pre_gmv_smd": float((t.pre_gmv.mean()-c.pre_gmv.mean()) /
                np.sqrt((t.pre_gmv.var()+c.pre_gmv.var())/2))}
    (OUT / "experiment_balance.json").write_text(json.dumps(balance, indent=2))
    weekly = []
    matrix = u[["customer_id","experiment_group"]].copy()
    for week in range(1,9):
        counts = night[night.week.eq(week)].groupby("customer_id").size()
        matrix[f"w{week}"] = matrix.customer_id.map(counts).fillna(0)
        tt, cc = [matrix.loc[matrix.experiment_group.eq(g), f"w{week}"] for g in ["free_delivery","control"]]
        d, lo, hi, p = mean_diff(tt,cc)
        weekly.append(dict(week=week,free_delivery=tt.mean(),control=cc.mean(),difference=d,ci_low=lo,ci_high=hi,p_value=p,
                           lift_pct=100*d/cc.mean()))
    pd.DataFrame(weekly).to_csv(OUT / "experiment_weekly.csv", index=False)
    # Compare change in treatment effect, first two vs last two weeks, preserving same users.
    matrix["change_late_minus_early"] = (matrix.w7+matrix.w8-matrix.w1-matrix.w2)/2
    tt, cc = [matrix.loc[matrix.experiment_group.eq(g), "change_late_minus_early"] for g in ["free_delivery","control"]]
    d, lo, hi, p = mean_diff(tt,cc)
    (OUT / "novelty_test.json").write_text(json.dumps(dict(difference=d,ci_low=lo,ci_high=hi,p_value=p),indent=2))
    # Observational bonus: compare per-user day demand, including baseline differences.
    u["night_user"] = u.conversion.astype(bool)
    bonus = u.groupby("night_user").agg(users=("customer_id","size"), pre_day_orders=("pre_orders","mean"),
               post_day_orders=("day_orders","mean")).reset_index()
    bonus["change_day_orders"] = bonus.post_day_orders - bonus.pre_day_orders
    bonus.to_csv(OUT / "day_behavior.csv", index=False)
    return results, balance, weekly

def forecast(post):
    # Weekly data has 8 observations; compare simple methods with rolling-origin errors.
    actual = post[post.hour_band.eq("Night")].groupby("week").size().reindex(range(1,9),fill_value=0)
    def predict(y, horizon, method):
        if method == "last_week": return np.repeat(y[-1], horizon)
        if method == "mean_last_3": return np.repeat(np.mean(y[-3:]), horizon)
        fit = np.polyfit(np.arange(len(y)), y, 1)
        return np.maximum(0, np.polyval(fit, np.arange(len(y),len(y)+horizon)))
    scores = []
    for method in ["last_week", "mean_last_3", "linear_trend"]:
        errors = [actual.iloc[k]-predict(actual.iloc[:k].to_numpy(),1,method)[0] for k in range(3,8)]
        scores.append({"method":method,"mae":float(np.mean(np.abs(errors))),"max_abs_error":float(np.max(np.abs(errors)))})
    scores = pd.DataFrame(scores).sort_values("mae")
    scores.to_csv(OUT / "forecast_validation.csv",index=False)
    model=scores.iloc[0]
    pred=predict(actual.to_numpy(),4,model.method)
    output=pd.DataFrame({"week":range(9,13),"forecast_orders":np.round(pred).astype(int),
        "scenario_low":np.maximum(0,np.round(pred-model.max_abs_error)).astype(int),
        "scenario_high":np.round(pred+model.max_abs_error).astype(int)})
    output.to_csv(OUT/"forecast.csv",index=False)
    actual.rename("night_orders").to_csv(OUT/"weekly_night_orders.csv")
    return output

def main():
    with sqlite3.connect(OUT/"zippto.sqlite") as conn:
        answers=question_answers(conn)
        orders=pd.read_sql_query("SELECT * FROM orders",conn)
        ledger=pd.read_sql_query("SELECT * FROM store_nights",conn)
        assigned=pd.read_sql_query("SELECT * FROM assigned_users",conn)
    post=orders[orders.since_launch.eq(1)].copy()
    pre=orders[orders.since_launch.eq(0)].copy()
    econ=economics(post,ledger)
    exp,balance,weekly=experiment(post,assigned,pre)
    forecast(post)
    # Portable analytical data; no raw records, timestamps, order IDs, rider IDs, or personal attributes.
    # Customer codes remain necessary for exact repeat-rate calculations; remap to numeric IDs.
    cols=["customer_id","store_id","city","date","week","hour","hour_band","experiment_group","gmv","discount",
          "delivery_fee","refund_amount","net_revenue","rider_cost_per_order","packaging_cost","night_store_cost","on_time"]
    app=post[cols].copy()
    app["customer_id"]=pd.factorize(app.customer_id,sort=True)[0]
    app.to_csv(OUT/"dashboard_orders.csv.gz",index=False,compression="gzip")
    print(pd.DataFrame(answers)[["question","answer"]].to_string(index=False))
    print(econ[["city","hour_band","orders","cm","cm_per_order"]].to_string(index=False))
    print(exp.to_string(index=False))
    print(balance)
if __name__ == "__main__":
    main()
