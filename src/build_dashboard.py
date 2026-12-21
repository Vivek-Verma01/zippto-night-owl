"""Build the self-contained, interactive dashboard from the verified outputs."""
import base64
import csv
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"outputs"
DASH = ROOT/"dashboard"

def data(name):
    with (OUT/name).open(newline="", encoding="utf-8") as f:
        result = []
        for raw in csv.DictReader(f):
            row={}
            for k,v in raw.items():
                if v in ("True","False"):
                    row[k] = v == "True"
                elif not v:
                    row[k] = None
                else:
                    try:
                        row[k] = float(v)
                        if row[k].is_integer(): row[k] = int(row[k])
                    except ValueError:
                        row[k] = v
            result.append(row)
    return result

def build():
    source=OUT/"dashboard_orders.csv.gz"
    with gzip.open(source,"rt",newline="",encoding="utf-8") as f:
        reader=csv.reader(f)
        header=next(reader)
        assert header==["customer_id","store_id","city","date","week","hour","hour_band","experiment_group",
                        "gmv","discount","delivery_fee","refund_amount","net_revenue","rider_cost_per_order",
                        "packaging_cost","night_store_cost","on_time"]
        records=list(reader)
        assert all(len(r)==17 and all("," not in v and "\n" not in v for v in r) for r in records)
    meta={"expectedRows":len(records),"cities":sorted({r[2] for r in records}),"ledger":data("store_nights.csv"),
          "experiment":data("experiment_results.csv"),"weekly":data("experiment_weekly.csv"),
          "actual":data("weekly_night_orders.csv"),"forecast":data("forecast.csv"),"behavior":data("day_behavior.csv")}
    template=(DASH/"template.html").read_text()
    result=template.replace("__ORDER_DATA__",base64.b64encode(source.read_bytes()).decode()).replace("__METADATA__",json.dumps(meta,separators=(",",":"),allow_nan=False))
    (DASH/"zippto_dashboard.html").write_text(result)
    print(f"Dashboard built for {len(records):,} orders.")

if __name__=="__main__":
    build()
