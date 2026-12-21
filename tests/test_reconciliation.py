import json
import sqlite3
import unittest
from pathlib import Path
import pandas as pd
import numpy as np
from src.dashboard_metrics import metrics

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"outputs"

class Reconciliation(unittest.TestCase):
    def test_funnel(self):
        a=json.loads((OUT/"data_quality.json").read_text())
        self.assertEqual(a["raw_rows"]-a["duplicate_rows_removed"]-a["test_rows_removed"]-
                         a["cancelled_rows_excluded"]-a["refund_rows_linked"],a["clean_delivered_orders"])
        self.assertEqual(a["orphan_refunds"],0)

    def test_sql_matches_dashboard(self):
        o=pd.read_csv(OUT/"dashboard_orders.csv.gz")
        with sqlite3.connect(OUT/"zippto.sqlite") as conn:
            for band in ["Night","Day"]:
                x=o[o.hour_band.eq(band)]
                m=metrics(x)
                query="""SELECT COUNT(*) AS orders, SUM(gmv) AS gmv, AVG(gmv) AS aov,
                    100.0*AVG(on_time) AS on_time_pct, AVG(contribution_margin) AS cm_per_order
                    FROM orders WHERE since_launch=1 AND hour_band=?"""
                sql=pd.read_sql_query(query,conn,params=[band]).iloc[0]
                for key in sql.index:
                    self.assertTrue(np.isclose(sql[key],m[key]),key)
                for city in x.city.unique():
                    city_x=x[x.city.eq(city)]
                    dashboard=metrics(city_x)
                    sql_city=pd.read_sql_query(query.replace("hour_band=?","hour_band=? AND city=?"),conn,params=[band,city]).iloc[0]
                    for key in sql_city.index:
                        self.assertTrue(np.isclose(sql_city[key],dashboard[key]),f"{city} {key}")

    def test_store_cost_and_assignments(self):
        with sqlite3.connect(OUT/"zippto.sqlite") as conn:
            n,cost=conn.execute("SELECT COUNT(*), SUM(store_cost) FROM store_nights").fetchone()
            self.assertEqual(n,16*56)
            self.assertEqual(cost,n*2300)
            allocated=conn.execute("SELECT SUM(night_store_cost) FROM orders").fetchone()[0]
            zero=conn.execute("SELECT SUM(unallocated_cost) FROM store_nights").fetchone()[0]
            self.assertTrue(np.isclose(allocated+zero,cost))
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM assigned_users").fetchone()[0],42000)
            self.assertEqual(conn.execute("SELECT COUNT(*)-COUNT(DISTINCT order_id) FROM orders").fetchone()[0],0)

if __name__=="__main__":
    unittest.main()
