"""An independent raw-file reconciliation of every business answer.

Uses the standard library, not the cleaning or analysis modules. Store master
city is used as the canonical city, timestamps are converted with timezone
aware datetime, and the full fixed-cost calendar is rebuilt independently.
"""
import csv
import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "outputs"
IST = timezone(timedelta(hours=5, minutes=30))
LAUNCH = datetime(2026, 9, 28, tzinfo=IST)
END = datetime(2026, 11, 23, tzinfo=IST)


def rows(name):
    with (RAW / name).open(newline="", encoding="utf-8") as file:
        yield from csv.DictReader(file)


def main():
    stores = {r["store_id"]: r for r in rows("stores.csv")}
    rates = {int(r["hour"]): float(r["rider_cost_per_order"]) for r in rows("cost_rider_by_hour.csv")}
    users = {r["customer_id"]: r["experiment_group"] for r in rows("experiment_assignment.csv")}
    cost = json.loads((RAW / "cost_sheet.json").read_text())
    unique = {}
    raw_count = utc_count = 0
    for r in rows("orders.csv"):
        raw_count += 1
        utc_count += r["created_at"].endswith("Z")
        unique.setdefault(r["order_id"], r)
    clean = {k: r for k,r in unique.items() if r["is_test"].lower() != "true"}
    refunds = defaultdict(float)
    for k, r in clean.items():
        if r["status"] == "REFUNDED":
            refunds[k.removesuffix("-R")] -= float(r["gmv"])
    delivered = [r for r in clean.values() if r["status"] == "DELIVERED"]
    post, night_users, arm_counts = [], Counter(), Counter()
    for r in delivered:
        stamp = datetime.fromisoformat(r["created_at"].replace("Z", "+00:00"))
        stamp = stamp.astimezone(IST) if stamp.tzinfo else stamp.replace(tzinfo=IST)
        if not LAUNCH <= stamp < END:
            continue
        city = stores[r["store_id"]]["city"]
        band = "Night" if stamp.hour < 4 else "Day"
        gmv = float(r["gmv"])
        refund = refunds[r["order_id"]]
        cm = cost["gross_margin_on_goods"] * (gmv-float(r["discount"])) + float(r["delivery_fee"]) - rates[stamp.hour] - cost["packaging_cost_per_order"]
        post.append((city,band,gmv,refund,float(r["delivered_minutes"])<=float(r["promised_minutes"]),cm))
        if band == "Night":
            night_users[r["customer_id"]] += 1
            arm_counts[users[r["customer_id"]]] += 1
    by_city_net = defaultdict(float)
    for city,band,gmv,refund,on_time,cm in post:
        by_city_net[city] += gmv-refund
    night_cost_city = Counter()
    for store in stores.values():
        if store["night_enabled"].lower()=="true":
            night_cost_city[store["city"]] += (END-LAUNCH).days * cost["night_store_cost_per_store_per_night_inr"]
    band_data = {band:[r for r in post if r[1]==band] for band in ("Day","Night")}
    aov = {b:sum(r[2] for r in d)/len(d) for b,d in band_data.items()}
    on_time = {b:100*sum(r[4] for r in d)/len(d) for b,d in band_data.items()}
    cms = {b:(sum(r[5] for r in d)-(sum(night_cost_city.values()) if b=="Night" else 0))/len(d) for b,d in band_data.items()}
    refund_rate = {b:100*sum(r[3] for r in d)/sum(r[2] for r in d) for b,d in band_data.items()}
    city_cm = {}
    for city in by_city_net:
        nights = [r for r in band_data["Night"] if r[0]==city]
        city_cm[city] = (sum(r[5] for r in nights)-night_cost_city[city])/len(nights)
    worst=min(city_cm,key=city_cm.get)
    repeat=sum(n>=2 for n in night_users.values())
    assigned=Counter(users.values())
    arm_freq={arm:arm_counts[arm]/assigned[arm] for arm in assigned}
    expected = {
        1:[(len(delivered),)],
        2:[(i,c,v) for i,(c,v) in enumerate(sorted(by_city_net.items(),key=lambda t:-t[1]),1)],
        3:[(100*len(band_data["Night"])/len(post),)],
        4:list(aov.items()), 5:list(on_time.items()), 6:list(cms.items()),
        7:[(worst,city_cm[worst])],
        8:[(len(night_users),repeat,100*repeat/len(night_users))],
        9:list(refund_rate.items()), 10:[(raw_count-len(unique),)], 11:[(utc_count,)],
        12:[(a,assigned[a],arm_counts[a],arm_freq[a],100*(arm_freq[a]/arm_freq["control"]-1)) for a in sorted(assigned)]
    }
    sql=(ROOT/"sql/questions.sql").read_text()
    chunks=re.split(r"^-- Q(\d+)\s*$",sql,flags=re.M)
    results=[]
    with sqlite3.connect(OUT/"zippto.sqlite") as db:
        for num,query in zip(chunks[1::2],chunks[2::2]):
            q=int(num)
            actual=db.execute(query.strip()).fetchall()
            reference=expected[q]
            assert len(actual)==len(reference),f"Q{q} row count"
            for a,b in zip(actual,reference):
                assert len(a)==len(b),f"Q{q} column count"
                for x,y in zip(a,b):
                    if isinstance(y,(int,float)):
                        assert math.isclose(x,y,rel_tol=1e-7,abs_tol=1e-5),(q,x,y)
                    else:
                        assert x==y,(q,x,y)
            results.append({"question":f"Q{q}","result":"PASS","sql_rows":len(actual)})
    (OUT/"independent_verification.json").write_text(json.dumps({"checks":results,"raw_rows":raw_count,"method":"Independent standard-library CSV, timezone and arithmetic reconstruction of all 12 SQL answers."},indent=2))
    print("PASS: all 12 business answers independently reconciled.")

if __name__ == "__main__":
    main()
