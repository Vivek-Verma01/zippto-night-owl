from pathlib import Path
import json
import sqlite3
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
OUT = ROOT / "outputs"
LAUNCH = pd.Timestamp("2026-09-28")
END = pd.Timestamp("2026-11-23")
CITY_MAP = {"blr": "Bengaluru", "bangalore": "Bengaluru", "bengaluru": "Bengaluru",
            "bombay": "Mumbai", "mumbai": "Mumbai", "gurgaon": "Gurugram",
            "gurugram": "Gurugram", "hyd": "Hyderabad", "hyderabad": "Hyderabad"}

def prepare(raw=RAW, out=OUT):
    out.mkdir(parents=True, exist_ok=True)
    o = pd.read_csv(raw / "orders.csv")
    stores = pd.read_csv(raw / "stores.csv")
    customers = pd.read_csv(raw / "customers.csv")
    riders = pd.read_csv(raw / "riders.csv")
    assignment = pd.read_csv(raw / "experiment_assignment.csv")
    rider_cost = pd.read_csv(raw / "cost_rider_by_hour.csv")
    costs = json.loads((raw / "cost_sheet.json").read_text())
    for frame, key in [(stores, "store_id"), (customers, "customer_id"), (riders, "rider_id"),
                       (assignment, "customer_id"), (rider_cost, "hour")]:
        assert frame[key].is_unique
    assert set(customers.customer_id) == set(assignment.customer_id)
    audit = {"raw_rows": len(o), "raw_utc_rows": int(o.source_system.eq("legacy_pos").sum()),
             "raw_test_rows": int(o.is_test.sum()), "raw_refund_rows": int(o.status.eq("REFUNDED").sum()),
             "raw_cancelled_rows": int(o.status.eq("CANCELLED").sum()),
             "raw_delivered_rows": int(o.status.eq("DELIVERED").sum()),
             "raw_city_spellings": int(o.city.nunique()),
             "raw_city_rows_changed": int(o.city.ne(o.city.str.strip().str.lower().map(CITY_MAP)).sum()),
             "raw_missing_promo": int(o.promo_code.isna().sum()),
             "raw_missing_delivered_minutes": int(o.delivered_minutes.isna().sum())}
    assert o.source_system.eq("legacy_pos").equals(o.created_at.str.endswith("Z"))
    assert set(o.source_system) == {"app", "legacy_pos"}
    o["raw_clock_hour"] = pd.to_datetime(o.created_at.str.replace("T", " ", regex=False).str.rstrip("Z"),
                                       format="%Y-%m-%d %H:%M:%S").dt.hour
    exact = o.drop_duplicates().copy()
    audit["exact_duplicates"] = len(o) - len(exact)
    audit["after_exact_dedup"] = len(exact)
    exact["city"] = exact.city.str.strip().str.lower().map(CITY_MAP)
    assert exact.city.notna().all()
    exact["created_ist"] = pd.to_datetime(exact.created_at.str.replace("T", " ", regex=False).str.rstrip("Z"),
                                          format="%Y-%m-%d %H:%M:%S") + pd.to_timedelta(
                                              exact.source_system.eq("legacy_pos").astype(int)*330, unit="min")
    audit["utc_night_classification_changed_after_exact_dedup"] = int(
        (exact.source_system.eq("legacy_pos") &
         exact.raw_clock_hour.lt(4).ne(exact.created_ist.dt.hour.lt(4))).sum())
    # Same ID can appear in the app and the legacy POS. Verify agreement first.
    compare = exact.drop(columns=["created_at", "source_system", "raw_clock_hour"])
    conflicting = compare[compare.order_id.duplicated(keep=False)].groupby("order_id").nunique(dropna=False)
    assert not conflicting.gt(1).any().any(), "Conflicting duplicate IDs require review"
    audit["additional_duplicate_ids"] = int(exact.order_id.duplicated().sum())
    o = exact.drop_duplicates("order_id").copy()
    audit["duplicate_rows_removed"] = audit["exact_duplicates"] + audit["additional_duplicate_ids"]
    audit["after_id_dedup"] = len(o)
    audit["test_rows_removed"] = int(o.is_test.sum())
    o = o.loc[~o.is_test].copy()
    audit["after_test_removal"] = len(o)
    audit["cancelled_rows_excluded"] = int(o.status.eq("CANCELLED").sum())
    refund = o.loc[o.status.eq("REFUNDED")].copy()
    assert refund.order_id.str.endswith("-R").all() and refund.gmv.lt(0).all()
    refund["parent_id"] = refund.order_id.str.removesuffix("-R")
    delivered = o.loc[o.status.eq("DELIVERED")].copy()
    audit["refund_rows_linked"] = len(refund)
    audit["orphan_refunds"] = int((~refund.parent_id.isin(delivered.order_id)).sum())
    assert audit["orphan_refunds"] == 0
    check = refund.merge(delivered[["order_id", "customer_id", "store_id", "gmv"]], left_on="parent_id",
                         right_on="order_id", suffixes=("_refund", "_parent"), validate="many_to_one")
    assert check.customer_id_refund.eq(check.customer_id_parent).all()
    assert check.store_id_refund.eq(check.store_id_parent).all()
    refunds = (-refund.groupby("parent_id").gmv.sum()).rename("refund_amount")
    delivered = delivered.join(refunds, on="order_id")
    delivered["refund_amount"] = delivered.refund_amount.fillna(0)
    assert delivered.refund_amount.le(delivered.gmv + 0.001).all()
    delivered = delivered.merge(stores, on="store_id", suffixes=("", "_store"), validate="many_to_one")
    assert delivered.city.eq(delivered.city_store).all()
    delivered = delivered.drop(columns="city_store")
    assert delivered.rider_id.isin(riders.rider_id).all()
    delivered = delivered.merge(assignment[["customer_id", "experiment_group"]], on="customer_id", validate="many_to_one")
    assert len(delivered) == audit["after_test_removal"] - audit["cancelled_rows_excluded"] - len(refund)
    assert delivered.delivered_minutes.notna().all()
    assert delivered.gmv.gt(0).all() and delivered.discount.between(0, delivered.gmv).all()
    assert delivered.created_ist.ge(pd.Timestamp("2026-08-03")).all()
    assert delivered.created_ist.lt(END).all()
    delivered["hour"] = delivered.created_ist.dt.hour
    delivered["hour_band"] = np.where(delivered.hour.lt(4), "Night", "Day")
    delivered["date"] = delivered.created_ist.dt.strftime("%Y-%m-%d")
    delivered["week"] = ((delivered.created_ist.dt.normalize() - LAUNCH).dt.days // 7 + 1)
    delivered["since_launch"] = delivered.created_ist.ge(LAUNCH)
    delivered["on_time"] = delivered.delivered_minutes.le(delivered.promised_minutes)
    delivered["net_gmv"] = delivered.gmv - delivered.refund_amount
    delivered = delivered.merge(rider_cost, on="hour", validate="many_to_one")
    delivered["net_revenue"] = costs["gross_margin_on_goods"] * (delivered.gmv - delivered.discount) + delivered.delivery_fee
    delivered["packaging_cost"] = costs["packaging_cost_per_order"]
    delivered["variable_cm"] = delivered.net_revenue - delivered.rider_cost_per_order - delivered.packaging_cost
    night = delivered.since_launch & delivered.hour_band.eq("Night")
    assert delivered.loc[night, "night_enabled"].all()
    assert not (delivered.hour_band.eq("Night") & ~delivered.since_launch).any()
    # Build the full calendar, not just dates with an order.
    dates = pd.DataFrame({"date": pd.date_range(LAUNCH, END - pd.Timedelta(days=1)).strftime("%Y-%m-%d")})
    ledger = stores[stores.night_enabled][["store_id", "city"]].merge(dates, how="cross")
    ledger = ledger.merge(delivered.loc[night].groupby(["store_id", "date"]).size().rename("orders").reset_index(),
                          on=["store_id", "date"], how="left", validate="one_to_one")
    ledger["orders"] = ledger.orders.fillna(0).astype(int)
    ledger["store_cost"] = costs["night_store_cost_per_store_per_night_inr"]
    ledger["unallocated_cost"] = np.where(ledger.orders.eq(0), ledger.store_cost, 0)
    ledger["cost_per_order"] = ledger.store_cost.div(ledger.orders.replace(0, np.nan)).fillna(0)
    ledger["week"] = ((pd.to_datetime(ledger.date) - LAUNCH).dt.days // 7 + 1)
    delivered = delivered.merge(ledger[["store_id", "date", "cost_per_order"]], on=["store_id", "date"], how="left",
                                validate="many_to_one")
    delivered["night_store_cost"] = delivered.cost_per_order.where(night, 0).fillna(0)
    delivered["contribution_margin"] = delivered.variable_cm - delivered.night_store_cost
    assert np.isclose(delivered.night_store_cost.sum() + ledger.unallocated_cost.sum(), ledger.store_cost.sum())
    audit.update({"clean_delivered_orders": len(delivered), "clean_city_count": int(delivered.city.nunique()),
                  "post_launch_orders": int(delivered.since_launch.sum()), "post_launch_night_orders": int(night.sum()),
                  "enabled_stores": int(stores.night_enabled.sum()), "store_nights": len(ledger),
                  "zero_order_store_nights": int(ledger.orders.eq(0).sum()),
                  "night_store_cost_total": float(ledger.store_cost.sum()),
                  "total_refund_gmv": float(delivered.refund_amount.sum()),
                  "clean_missing_delivered_minutes": int(delivered.delivered_minutes.isna().sum())})
    fields = ["order_id", "customer_id", "store_id", "city", "created_ist", "date", "week", "hour",
              "hour_band", "since_launch", "experiment_group", "gmv", "discount", "delivery_fee", "refund_amount",
              "net_gmv", "promised_minutes", "delivered_minutes", "on_time", "net_revenue", "rider_cost_per_order",
              "packaging_cost", "variable_cm", "night_store_cost", "contribution_margin"]
    delivered = delivered[fields].sort_values(["created_ist", "order_id"]).reset_index(drop=True)
    db = out / "zippto.sqlite"
    with sqlite3.connect(db) as conn:
        delivered.to_sql("orders", conn, if_exists="replace", index=False)
        ledger.to_sql("store_nights", conn, if_exists="replace", index=False)
        assignment.merge(customers, on="customer_id", validate="one_to_one").to_sql("assigned_users", conn, if_exists="replace", index=False)
        pd.DataFrame(list(audit.items()), columns=["metric", "value"]).to_sql("audit", conn, if_exists="replace", index=False)
        conn.execute("CREATE INDEX IF NOT EXISTS order_idx ON orders(since_launch, hour_band, city)")
    (out / "data_quality.json").write_text(json.dumps(audit, indent=2))
    ledger.to_csv(out / "store_nights.csv", index=False)
    return delivered, ledger, audit

if __name__ == "__main__":
    _, _, audit = prepare()
    print(json.dumps(audit, indent=2))
