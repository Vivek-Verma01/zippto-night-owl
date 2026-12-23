"""Reconcile experiment results against the prepared SQLite database.

Run from the repository root after src/prepare.py and src/analyze.py:
    python -m unittest discover -s tests -p "test_experiment.py" -v
"""
import json
import sqlite3
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

OUT = Path(__file__).resolve().parents[1] / "outputs"


class ExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db = OUT / "zippto.sqlite"
        if not db.exists():
            raise FileNotFoundError("Run python src/prepare.py first.")

        with sqlite3.connect(db) as conn:
            # Keep users who never placed an order in the experiment.
            cls.users = pd.read_sql_query("""
                WITH night AS (
                    SELECT customer_id, COUNT(*) AS night_orders,
                           SUM(gmv) AS night_gmv,
                           SUM(contribution_margin) AS night_cm,
                           SUM(variable_cm) AS night_variable_cm
                    FROM orders
                    WHERE since_launch = 1 AND hour_band = 'Night'
                    GROUP BY customer_id
                )
                SELECT a.customer_id, a.city, a.experiment_group,
                       COALESCE(n.night_orders, 0) AS night_orders,
                       COALESCE(n.night_gmv, 0) AS night_gmv,
                       COALESCE(n.night_cm, 0) AS night_cm,
                       COALESCE(n.night_variable_cm, 0) AS night_variable_cm
                FROM assigned_users a
                LEFT JOIN night n ON a.customer_id = n.customer_id
            """, conn)
            cls.pre = pd.read_sql_query("""
                WITH pre AS (
                    SELECT customer_id, COUNT(*) AS pre_orders,
                           SUM(gmv) AS pre_gmv
                    FROM orders WHERE since_launch = 0
                    GROUP BY customer_id
                )
                SELECT a.customer_id, a.experiment_group,
                       COALESCE(p.pre_orders, 0) AS pre_orders,
                       COALESCE(p.pre_gmv, 0) AS pre_gmv
                FROM assigned_users a
                LEFT JOIN pre p ON a.customer_id = p.customer_id
            """, conn)
            cls.fees = pd.read_sql_query("""
                SELECT experiment_group, COUNT(*) AS orders,
                       SUM(CASE WHEN delivery_fee = 0 THEN 1 ELSE 0 END)
                           AS waived
                FROM orders
                WHERE since_launch = 1 AND hour_band = 'Night'
                GROUP BY experiment_group
            """, conn).set_index("experiment_group")
            cls.weekly = pd.read_sql_query("""
                SELECT customer_id, week, COUNT(*) AS orders
                FROM orders
                WHERE since_launch = 1 AND hour_band = 'Night'
                GROUP BY customer_id, week
            """, conn)

        cls.users["conversion"] = cls.users.night_orders.gt(0).astype(int)
        cls.t = cls.users[cls.users.experiment_group.eq("free_delivery")]
        cls.c = cls.users[cls.users.experiment_group.eq("control")]
        cls.report = pd.read_csv(OUT / "experiment_results.csv").set_index("metric")
        cls.balance = json.loads((OUT / "experiment_balance.json").read_text())
        cls.week_report = pd.read_csv(OUT / "experiment_weekly.csv").set_index("week")

    def test_assignment_and_fee_waiver(self):
        self.assertTrue(self.users.customer_id.is_unique)
        self.assertEqual(len(self.users), 42000)
        self.assertEqual(len(self.t), self.balance["free_delivery_users"])
        self.assertEqual(len(self.c), self.balance["control_users"])
        self.assertGreater((self.users.night_orders == 0).sum(), 0)
        self.assertEqual(self.users.night_orders.sum(), self.fees.orders.sum())
        self.assertEqual(self.fees.loc["free_delivery", "waived"],
                         self.fees.loc["free_delivery", "orders"])
        self.assertEqual(self.fees.loc["control", "waived"], 0)

    def test_randomisation_checks(self):
        srm = stats.chisquare([len(self.t), len(self.c)])
        city = pd.crosstab(self.users.city, self.users.experiment_group)
        city_test = stats.chi2_contingency(city)
        self.assertAlmostEqual(srm.pvalue, self.balance["sample_ratio_mismatch_p"])
        self.assertAlmostEqual(city_test.pvalue, self.balance["city_balance_chi_square_p"])

    def test_pre_launch_balance(self):
        self.assertEqual(len(self.pre), len(self.users))
        for metric, key in [("pre_orders", "pre_order_smd"),
                            ("pre_gmv", "pre_gmv_smd")]:
            with self.subTest(metric=metric):
                t = self.pre.loc[self.pre.experiment_group.eq("free_delivery"), metric]
                c = self.pre.loc[self.pre.experiment_group.eq("control"), metric]
                smd = (t.mean() - c.mean()) / np.sqrt((t.var() + c.var()) / 2)
                self.assertAlmostEqual(smd, self.balance[key])
                test = stats.ttest_ind(t, c, equal_var=False)
                row = self.report.loc[metric]
                np.testing.assert_allclose(
                    [t.mean(), c.mean(), t.mean() - c.mean(), test.pvalue],
                    row[["free_delivery", "control", "difference", "p_value"]],
                    rtol=1e-7, atol=1e-10,
                )

    def test_user_level_estimates(self):
        for metric in ["conversion", "night_orders", "night_cm", "night_variable_cm"]:
            with self.subTest(metric=metric):
                t, c = self.t[metric], self.c[metric]
                row = self.report.loc[metric]
                test = stats.ttest_ind(t, c, equal_var=False)
                ci = test.confidence_interval()
                np.testing.assert_allclose(
                    [t.mean(), c.mean(), t.mean() - c.mean(), ci.low, ci.high],
                    row[["free_delivery", "control", "difference", "ci_low", "ci_high"]],
                    rtol=1e-9, atol=1e-10,
                )
                np.testing.assert_allclose(test.pvalue, row.p_value, rtol=1e-7, atol=0)
        lift = 100 * (self.t.night_orders.mean() / self.c.night_orders.mean() - 1)
        self.assertAlmostEqual(lift, self.report.loc["night_orders", "relative_lift_pct"])

    def test_ratio_metrics(self):
        # Use the covariance form of the delta method on user totals.
        def estimate(group, numerator):
            n = group[numerator].to_numpy()
            d = group.night_orders.to_numpy()
            ratio = n.sum() / d.sum()
            cov = np.cov(n, d, ddof=1)
            variance = (cov[0, 0] + ratio**2 * cov[1, 1] -
                        2 * ratio * cov[0, 1]) / (len(group) * d.mean()**2)
            return ratio, variance

        for metric, numerator in [("night_aov", "night_gmv"),
                                  ("night_cm_per_order", "night_cm")]:
            with self.subTest(metric=metric):
                tr, tv = estimate(self.t, numerator)
                cr, cv = estimate(self.c, numerator)
                delta = tr - cr
                se = np.sqrt(tv + cv)
                row = self.report.loc[metric]
                np.testing.assert_allclose(
                    [tr, cr, delta, delta - 1.96 * se, delta + 1.96 * se],
                    row[["free_delivery", "control", "difference", "ci_low", "ci_high"]],
                    rtol=1e-9, atol=1e-10,
                )
                np.testing.assert_allclose(2 * stats.norm.sf(abs(delta / se)),
                                           row.p_value, rtol=1e-7, atol=0)

    def test_weekly_effect_and_novelty(self):
        matrix = self.weekly.pivot(index="customer_id", columns="week", values="orders")
        matrix = matrix.reindex(index=self.users.customer_id, columns=range(1, 9))
        matrix = matrix.fillna(0)
        t = matrix.loc[self.t.customer_id]
        c = matrix.loc[self.c.customer_id]

        for week in range(1, 9):
            with self.subTest(week=week):
                a, b = t[week], c[week]
                test = stats.ttest_ind(a, b, equal_var=False)
                ci = test.confidence_interval()
                row = self.week_report.loc[week]
                np.testing.assert_allclose(
                    [a.mean(), b.mean(), a.mean() - b.mean(), ci.low, ci.high],
                    row[["free_delivery", "control", "difference", "ci_low", "ci_high"]],
                    rtol=1e-9, atol=1e-10,
                )

                np.testing.assert_allclose(test.pvalue, row.p_value, rtol=1e-7, atol=0)
                self.assertAlmostEqual(100 * (a.mean() / b.mean() - 1), row.lift_pct)

        # Compare each user's late-period average with their early-period average.
        def change(group):
            return group[[7, 8]].mean(axis=1) - group[[1, 2]].mean(axis=1)

        a, b = change(t), change(c)
        test = stats.ttest_ind(a, b, equal_var=False)
        ci = test.confidence_interval()
        result = json.loads((OUT / "novelty_test.json").read_text())
        np.testing.assert_allclose(
            [a.mean() - b.mean(), ci.low, ci.high, test.pvalue],
            [result["difference"], result["ci_low"], result["ci_high"], result["p_value"]],
            rtol=1e-7, atol=0,
        )


if __name__ == "__main__":
    unittest.main()
