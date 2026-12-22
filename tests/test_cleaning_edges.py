"""Small, synthetic fixtures for the order-cleaning pipeline.

Run from the repository root:
    python -m unittest discover -s tests -p "test_cleaning_edges.py" -v

The tests work without downloading the original dataset.
"""
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.prepare import prepare


def write_fixture(raw):
    raw.mkdir(parents=True)
    pd.DataFrame([
        {"store_id": "S1", "city": "Bengaluru", "night_enabled": True}
    ]).to_csv(raw / "stores.csv", index=False)
    pd.DataFrame([
        {"customer_id": "C1", "city": "Bengaluru", "signup_date": "2026-04-01"}
    ]).to_csv(raw / "customers.csv", index=False)
    pd.DataFrame([
        {"rider_id": "R1", "city": "Bengaluru"}
    ]).to_csv(raw / "riders.csv", index=False)
    pd.DataFrame([
        {"customer_id": "C1", "experiment_group": "control",
         "assigned_at": "2026-09-28"}
    ]).to_csv(raw / "experiment_assignment.csv", index=False)
    pd.DataFrame({
        "hour": range(24),
        "rider_cost_per_order": [58 if h < 4 else 35 for h in range(24)],
    }).to_csv(raw / "cost_rider_by_hour.csv", index=False)
    (raw / "cost_sheet.json").write_text(json.dumps({
        "gross_margin_on_goods": 0.22,
        "packaging_cost_per_order": 7,
        "night_store_cost_per_store_per_night_inr": 2300,
    }))

    def order(order_id, timestamp, **changes):
        row = dict(order_id=order_id, customer_id="C1", store_id="S1",
                   rider_id="R1", city="Bengaluru", created_at=timestamp,
                   source_system="app", status="DELIVERED", gmv=100.0,
                   discount=0.0, delivery_fee=25.0, promo_code="",
                   promised_minutes=10, delivered_minutes=10,
                   is_test=False)
        row.update(changes)
        return row

    midnight = order("B", "2026-09-28 00:00:00", gmv=200, discount=10)
    rows = [
        order("A", "2026-09-27 23:59:59"),
        order("B", "2026-09-27T18:30:00Z", city=" Bangalore ",
              source_system="legacy_pos", gmv=200, discount=10),
        midnight,
        midnight.copy(),  # Exact duplicate
        order("C", "2026-09-27T22:29:59Z", source_system="legacy_pos",
              delivered_minutes=11),
        order("D", "2026-09-27T22:30:00Z", source_system="legacy_pos"),
        order("B-R", "2026-09-29 12:00:00", status="REFUNDED",
              gmv=-20, delivery_fee=0, delivered_minutes=None),
        order("T", "2026-09-28 01:00:00", is_test=True),
        order("X", "2026-09-28 02:00:00", status="CANCELLED",
              delivered_minutes=None),
    ]
    pd.DataFrame(rows).to_csv(raw / "orders.csv", index=False)


class CleaningEdgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        root = Path(cls.temp.name)
        write_fixture(root / "raw")
        delivered, cls.ledger, cls.audit = prepare(root / "raw", root / "out")
        cls.orders = delivered.set_index("order_id")

    def test_two_types_of_duplicates(self):
        self.assertEqual(self.audit["raw_rows"], 9)
        self.assertEqual(self.audit["exact_duplicates"], 1)
        self.assertEqual(self.audit["additional_duplicate_ids"], 1)
        self.assertEqual(self.audit["duplicate_rows_removed"], 2)
        self.assertTrue(self.orders.index.is_unique)
        self.assertEqual(self.orders.loc["B", "city"], "Bengaluru")

    def test_launch_and_night_boundaries(self):
        o = self.orders
        self.assertFalse(o.loc["A", "since_launch"])
        self.assertTrue(o.loc["B", "since_launch"])
        self.assertEqual(str(o.loc["B", "created_ist"]), "2026-09-28 00:00:00")
        self.assertEqual(o.loc["B", "hour_band"], "Night")
        self.assertEqual(str(o.loc["C", "created_ist"]), "2026-09-28 03:59:59")
        self.assertEqual(str(o.loc["D", "created_ist"]), "2026-09-28 04:00:00")
        self.assertEqual(o.loc["C", "hour_band"], "Night")
        self.assertEqual(o.loc["D", "hour_band"], "Day")
        self.assertEqual(self.audit["post_launch_orders"], 3)
        self.assertEqual(self.audit["post_launch_night_orders"], 2)

    def test_delivered_only_and_refund_attribution(self):
        self.assertEqual(set(self.orders.index), {"A", "B", "C", "D"})
        self.assertEqual(self.audit["test_rows_removed"], 1)
        self.assertEqual(self.audit["cancelled_rows_excluded"], 1)
        self.assertEqual(self.audit["refund_rows_linked"], 1)
        self.assertEqual(self.audit["orphan_refunds"], 0)
        self.assertAlmostEqual(self.orders.loc["B", "refund_amount"], 20)
        self.assertAlmostEqual(self.orders.loc["B", "net_gmv"], 180)
        self.assertEqual(self.orders.loc["B", "date"], "2026-09-28")

    def test_on_time_includes_exact_promise(self):
        self.assertTrue(self.orders.loc["B", "on_time"])
        self.assertFalse(self.orders.loc["C", "on_time"])

    def test_store_cost_includes_empty_nights(self):
        self.assertEqual(len(self.ledger), 56)
        self.assertEqual(self.audit["zero_order_store_nights"], 55)
        self.assertAlmostEqual(self.ledger.store_cost.sum(), 56 * 2300)
        self.assertAlmostEqual(self.ledger.unallocated_cost.sum(), 55 * 2300)
        self.assertAlmostEqual(self.orders.loc["B", "night_store_cost"], 1150)
        self.assertAlmostEqual(self.orders.loc["C", "night_store_cost"], 1150)
        self.assertAlmostEqual(self.orders.loc["D", "night_store_cost"], 0)
        self.assertAlmostEqual(
            self.orders.night_store_cost.sum() + self.ledger.unallocated_cost.sum(),
            self.ledger.store_cost.sum(),
        )
        # Primary revenue formula from the supplied cost sheet.
        self.assertAlmostEqual(self.orders.loc["B", "net_revenue"], 66.8)
        self.assertAlmostEqual(self.orders.loc["B", "contribution_margin"], -1148.2)

    def test_conflicting_duplicate_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / "raw"
            write_fixture(raw)
            orders = pd.read_csv(raw / "orders.csv")
            duplicate = orders.loc[orders.order_id.eq("B") &
                                   orders.source_system.eq("legacy_pos")].index[0]
            orders.loc[duplicate, "gmv"] = 999
            orders.to_csv(raw / "orders.csv", index=False)
            with self.assertRaisesRegex(AssertionError, "Conflicting duplicate"):
                prepare(raw, root / "out")

    def test_orphan_refund_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / "raw"
            write_fixture(raw)
            orders = pd.read_csv(raw / "orders.csv")
            orders.loc[orders.status.eq("REFUNDED"), "order_id"] = "MISSING-R"
            orders.to_csv(raw / "orders.csv", index=False)
            with self.assertRaises(AssertionError):
                prepare(raw, root / "out")


if __name__ == "__main__":
    unittest.main()
