import math
import random
import sqlite3
import unittest
from pathlib import Path

import pandas as pd

from app import night_scenario, overview_margin, summary

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
ALL = dict(city="All", band="All", week="All", group="All", store="All")
EXAMPLE = dict(city="Bengaluru", band="Night", week=1,
               group="free_delivery", store="SBEN01")


class DashboardFilterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (OUT / "zippto.sqlite").exists():
            raise RuntimeError("Run python src/prepare.py before dashboard reconciliation tests.")
        cls.conn = sqlite3.connect(OUT / "zippto.sqlite")
        cls.orders = pd.read_csv(OUT / "dashboard_orders.csv.gz")
        cls.ledger = pd.read_csv(OUT / "store_nights.csv")

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def sql_metrics(self, filters):
        keys = {"city": "city", "band": "hour_band", "week": "week",
                "group": "experiment_group", "store": "store_id"}
        clauses = ["since_launch = 1"]
        params = []
        for key, column in keys.items():
            if filters[key] != "All":
                clauses.append(f"{column} = ?")
                params.append(filters[key])
        where = " AND ".join(clauses)

        query = f"""
            WITH filtered AS (SELECT * FROM orders WHERE {where}),
            customer_orders AS (
                SELECT customer_id, COUNT(*) AS n
                FROM filtered GROUP BY customer_id
            )
            SELECT COUNT(*), COALESCE(SUM(gmv), 0),
                   COALESCE(SUM(refund_amount), 0),
                   COALESCE(SUM(contribution_margin), 0),
                   100.0 * AVG(on_time),
                   (SELECT 100.0 * AVG(n >= 2) FROM customer_orders)
            FROM filtered
        """
        n, gmv, refund, cm, on_time, repeat = self.conn.execute(query, params).fetchone()

        # Store-nights without orders have no order-level allocation.
        if filters["band"] != "Day" and filters["group"] == "All":
            clauses = ["1 = 1"]
            params = []
            for key, column in [("city", "city"), ("week", "week"), ("store", "store_id")]:
                if filters[key] != "All":
                    clauses.append(f"{column} = ?")
                    params.append(filters[key])
            cost = self.conn.execute(
                "SELECT COALESCE(SUM(unallocated_cost), 0) FROM store_nights WHERE "
                + " AND ".join(clauses), params
            ).fetchone()[0]
            cm -= cost

        return {
            "orders": n, "gmv": gmv, "net_gmv": gmv - refund, "cm": cm,
            "aov": gmv / n if n else float("nan"),
            "cm_per_order": cm / n if n else float("nan"),
            "repeat_pct": repeat if repeat is not None else float("nan"),
            "on_time_pct": on_time if on_time is not None else float("nan"),
            "refund_pct": 100 * refund / gmv if gmv else float("nan"),
        }

    def test_filtered_metrics_match_sql(self):
        cases = [ALL, EXAMPLE, dict(EXAMPLE, band="Day"), dict(EXAMPLE, group="All"),
                 dict(EXAMPLE, group="control"), dict(EXAMPLE, band="All")]
        cities = sorted(self.orders.city.unique())
        for city in cities:
            for band in ["All", "Night", "Day"]:
                for group in ["All", "free_delivery", "control"]:
                    cases.append(dict(ALL, city=city, band=band, group=group))

        # Fixed seed makes the sampled city/store/week combinations reproducible.
        rng = random.Random(28)
        for _ in range(32):
            city = rng.choice(cities)
            stores = sorted(self.orders.loc[self.orders.city.eq(city), "store_id"].unique())
            cases.append(dict(city=city, store=rng.choice(["All", *stores]),
                              band=rng.choice(["All", "Night", "Day"]),
                              week=rng.choice(["All", *range(1, 9)]),
                              group=rng.choice(["All", "free_delivery", "control"])))
        cases.append(dict(ALL, store="not-a-real-store"))

        for filters in cases:
            actual = summary(self.orders, self.ledger, filters)
            expected = self.sql_metrics(filters)
            for key, value in expected.items():
                with self.subTest(filters=filters, metric=key):
                    if math.isnan(value):
                        self.assertTrue(math.isnan(actual[key]))
                    else:
                        self.assertTrue(math.isclose(actual[key], value,
                                                     rel_tol=1e-9, abs_tol=1e-6))

    def test_margin_comparison_uses_both_hour_bands(self):
        night, city, bands = overview_margin(self.orders, self.ledger, EXAMPLE)
        expected_night = self.sql_metrics(EXAMPLE)
        expected_day = self.sql_metrics(dict(EXAMPLE, band="Day"))
        self.assertEqual(night["orders"], expected_night["orders"])
        self.assertAlmostEqual(city.iloc[0].cm_per_order, expected_night["cm_per_order"])
        self.assertAlmostEqual(
            bands.set_index("hour_band").loc["Night", "cm_per_order"],
            expected_night["cm_per_order"],
        )
        self.assertAlmostEqual(
            bands.set_index("hour_band").loc["Day", "cm_per_order"],
            expected_day["cm_per_order"],
        )

    def test_simulator_covers_full_store_operation(self):
        # The simulator includes both experiment groups, unlike filtered KPIs.
        expected = self.sql_metrics(dict(EXAMPLE, group="All"))
        baseline = night_scenario(self.orders, self.ledger, EXAMPLE)
        self.assertEqual(baseline["orders"], expected["orders"])
        self.assertAlmostEqual(baseline["baseline_cm"], expected["cm"])
        self.assertAlmostEqual(baseline["scenario_per_order"], expected["cm_per_order"])

        fixed = self.conn.execute(
            "SELECT SUM(store_cost) FROM store_nights WHERE store_id = ? AND week = ?",
            (EXAMPLE["store"], EXAMPLE["week"]),
        ).fetchone()[0]
        scenario = night_scenario(self.orders, self.ledger, EXAMPLE, 10, 20)
        expected_cm = expected["cm"] + expected["orders"] * 10 + fixed * 0.20
        self.assertAlmostEqual(scenario["fixed_cost"], fixed)
        self.assertAlmostEqual(scenario["scenario_cm"], expected_cm)
        self.assertAlmostEqual(scenario["scenario_per_order"], expected_cm / expected["orders"])


if __name__ == "__main__":
    unittest.main()
