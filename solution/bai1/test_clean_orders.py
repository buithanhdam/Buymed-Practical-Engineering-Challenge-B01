"""Kiểm thử tự động cho Bài 1 — chạy: python test_clean_orders.py"""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from clean_orders import (
    USD_TO_VND,
    parse_amount,
    read_records,
    reconcile,
    transform,
    write_clean_csv,
    write_excluded_csv,
    write_summary_json,
)

OFFICIAL_CSV = Path(__file__).resolve().parents[2] / "B01" / "orders.csv"


def records(rows, start_row=2):
    return [(start_row + i, row) for i, row in enumerate(rows)]


class ParseAmountTests(unittest.TestCase):
    def test_empty_is_missing(self):
        self.assertEqual(parse_amount(""), (None, "MISSING_AMOUNT"))
        self.assertEqual(parse_amount("   "), (None, "MISSING_AMOUNT"))

    def test_non_integer_text_is_missing(self):
        for raw in ("500.5", "abc", "1_000", "1,000"):
            self.assertEqual(parse_amount(raw), (None, "MISSING_AMOUNT"))

    def test_negative_is_rejected(self):
        self.assertEqual(parse_amount("-100"), (None, "NEGATIVE_AMOUNT"))

    def test_zero_and_positive_integers_are_valid(self):
        self.assertEqual(parse_amount("0"), (0, None))
        self.assertEqual(parse_amount("540000"), (540000, None))
        self.assertEqual(parse_amount("+21"), (21, None))


class TransformRuleTests(unittest.TestCase):
    def test_only_completed_counts_and_case_normalized(self):
        rows = [
            ("O1", "C1", "PENDING", "100", "VND"),
            ("O2", "C1", "CANCELLED", "100", "VND"),
            ("O3", "C1", "REFUNDED", "100", "VND"),
            ("O4", "C1", "", "100", "VND"),
            ("O5", "C1", "completed", "100", "VND"),
        ]
        valid, excluded, summary, _ = transform(records(rows))
        self.assertEqual([v[0] for v in valid], ["O5"])
        self.assertEqual([e[2] for e in excluded], ["STATUS"] * 4)
        self.assertEqual(summary["valid_orders"], 1)

    def test_zero_amount_is_valid(self):
        valid, _, summary, _ = transform(records([("O1", "C1", "COMPLETED", "0", "VND")]))
        self.assertEqual(valid, [("O1", "C1", 0)])
        self.assertEqual(summary["revenue_vnd"], 0)
        self.assertEqual(summary["revenue_by_customer"], {"C1": 0})

    def test_currency_normalized_and_usd_converted(self):
        valid, _, _, _ = transform(records([("O1", "C1", "COMPLETED", "21", "usd")]))
        self.assertEqual(valid, [("O1", "C1", 21 * USD_TO_VND)])

    def test_unsupported_currency_excluded(self):
        _, excluded, _, _ = transform(records([("O1", "C1", "COMPLETED", "200", "EUR")]))
        self.assertEqual(excluded, [(2, "O1", "CURRENCY")])

    def test_negative_amount_excluded(self):
        _, excluded, _, _ = transform(records([("O1", "C1", "COMPLETED", "-100", "VND")]))
        self.assertEqual(excluded, [(2, "O1", "NEGATIVE_AMOUNT")])

    def test_priority_duplicate_over_all_other_reasons(self):
        rows = [
            ("O1", "C1", "COMPLETED", "10", "VND"),
            ("O1", "C1", "PENDING", "", "EUR"),
        ]
        _, excluded, _, _ = transform(records(rows))
        self.assertEqual(excluded, [(3, "O1", "DUPLICATE")])

    def test_first_occurrence_wins_even_if_invalid(self):
        rows = [
            ("O1", "C1", "COMPLETED", "", "VND"),
            ("O1", "C1", "COMPLETED", "500", "VND"),
        ]
        valid, excluded, summary, _ = transform(records(rows))
        self.assertEqual(valid, [])
        self.assertEqual(excluded, [(2, "O1", "MISSING_AMOUNT"), (3, "O1", "DUPLICATE")])
        self.assertEqual(summary["revenue_by_customer"], {})

    def test_customer_without_valid_orders_absent_from_summary(self):
        rows = [
            ("O1", "C1", "CANCELLED", "100", "VND"),
            ("O2", "C2", "COMPLETED", "100", "VND"),
        ]
        _, _, summary, _ = transform(records(rows))
        self.assertEqual(list(summary["revenue_by_customer"]), ["C2"])

    def test_whitespace_is_stripped(self):
        rows = [
            (" O1 ", " C1 ", " COMPLETED ", " 100 ", " VND "),
            ("O1", "C1", "COMPLETED", "100", "VND"),
        ]
        valid, excluded, _, _ = transform(records(rows))
        self.assertEqual(valid, [("O1", "C1", 100)])
        self.assertEqual(excluded, [(3, "O1", "DUPLICATE")])

    def test_reconciliation_invariants_hold(self):
        rows = [
            ("O1", "C2", "COMPLETED", "100", "VND"),
            ("O2", "C1", "COMPLETED", "200", "VND"),
            ("O3", "C1", "PENDING", "300", "VND"),
        ]
        valid, excluded, summary, stats = transform(records(rows))
        self.assertEqual(list(summary["revenue_by_customer"]), ["C1", "C2"])
        self.assertTrue(all(ok for _, ok in reconcile(valid, excluded, summary, stats["total_data_rows"])))


class FileLevelTests(unittest.TestCase):
    def run_etl_text(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "orders.csv"
            source.write_text(text, encoding="utf-8")
            return transform(read_records(source))

    def test_row_numbering_header_is_line_one(self):
        text = (
            "order_id,customer_id,status,amount,currency\n"
            "O1,C1,COMPLETED,10,VND\n"
            "O2,C1,PENDING,10,VND\n"
            "O3,C2,COMPLETED,20,USD\n"
            "O4,C2,COMPLETED,-1,VND\n"
            "O1,C1,COMPLETED,10,VND\n"
        )
        valid, excluded, summary, _ = self.run_etl_text(text)
        self.assertEqual(valid, [("O1", "C1", 10), ("O3", "C2", 20 * USD_TO_VND)])
        self.assertEqual(
            excluded,
            [(3, "O2", "STATUS"), (5, "O4", "NEGATIVE_AMOUNT"), (6, "O1", "DUPLICATE")],
        )
        self.assertEqual(summary["revenue_vnd"], 10 + 20 * USD_TO_VND)

    def test_blank_line_skipped_and_physical_numbering_kept(self):
        text = (
            "order_id,customer_id,status,amount,currency\n"
            "O1,C1,COMPLETED,10,VND\n"
            "\n"
            "O2,C1,PENDING,10,VND\n"
        )
        _, excluded, _, stats = self.run_etl_text(text)
        self.assertEqual(excluded, [(4, "O2", "STATUS")])
        self.assertEqual(stats["total_data_rows"], 2)

    def test_missing_required_column_raises(self):
        text = "order_id,customer_id\nO1,C1\n"
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "orders.csv"
            source.write_text(text, encoding="utf-8")
            with self.assertRaises(ValueError):
                list(read_records(source))

    def test_writers_produce_expected_content(self):
        valid = [("O1", "C1", 21 * USD_TO_VND)]
        excluded = [(2, "O2", "STATUS")]
        summary = {
            "valid_orders": 1,
            "revenue_vnd": 21 * USD_TO_VND,
            "revenue_by_customer": {"C1": 21 * USD_TO_VND},
        }
        with tempfile.TemporaryDirectory() as tmp:
            clean_path = Path(tmp) / "clean.csv"
            excluded_path = Path(tmp) / "excluded.csv"
            summary_path = Path(tmp) / "summary.json"
            write_clean_csv(clean_path, valid)
            write_excluded_csv(excluded_path, excluded)
            write_summary_json(summary_path, summary)
            with open(clean_path, encoding="utf-8", newline="") as handle:
                clean_rows = list(csv.reader(handle))
            self.assertEqual(clean_rows[0], ["order_id", "customer_id", "revenue_vnd"])
            self.assertEqual(clean_rows[1], ["O1", "C1", str(21 * USD_TO_VND)])
            with open(excluded_path, encoding="utf-8", newline="") as handle:
                excluded_rows = list(csv.reader(handle))
            self.assertEqual(excluded_rows[0], ["row", "order_id", "reason"])
            self.assertEqual(excluded_rows[1], ["2", "O2", "STATUS"])
            with open(summary_path, encoding="utf-8") as handle:
                self.assertEqual(json.load(handle), summary)


@unittest.skipUnless(OFFICIAL_CSV.exists(), "không tìm thấy B01/orders.csv")
class OfficialDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.valid, cls.excluded, cls.summary, cls.stats = transform(read_records(OFFICIAL_CSV))

    def test_counts(self):
        self.assertEqual(self.stats["total_data_rows"], 50)
        self.assertEqual(self.summary["valid_orders"], 20)
        self.assertEqual(len(self.excluded), 30)

    def test_excluded_by_reason(self):
        self.assertEqual(
            self.stats["excluded_by_reason"],
            {
                "DUPLICATE": 5,
                "STATUS": 22,
                "MISSING_AMOUNT": 1,
                "NEGATIVE_AMOUNT": 1,
                "CURRENCY": 1,
            },
        )

    def test_revenue_and_top_customer(self):
        self.assertEqual(
            self.summary["revenue_by_customer"],
            {
                "C01": 1780000,
                "C02": 1940000,
                "C03": 1540000,
                "C04": 960000,
                "C05": 860000,
                "C06": 980000,
                "C07": 2086100,
            },
        )
        self.assertEqual(self.summary["revenue_vnd"], 10146100)
        top_customer, top_revenue = max(
            self.summary["revenue_by_customer"].items(), key=lambda item: item[1]
        )
        self.assertEqual((top_customer, top_revenue), ("C07", 2086100))

    def test_spot_check_excluded_rows(self):
        by_row = {row_no: (order_id, reason) for row_no, order_id, reason in self.excluded}
        self.assertEqual(by_row[4], ("O012", "MISSING_AMOUNT"))
        self.assertEqual(by_row[18], ("O012", "DUPLICATE"))
        self.assertEqual(by_row[23], ("O030", "DUPLICATE"))
        self.assertEqual(by_row[44], ("O006", "DUPLICATE"))
        self.assertEqual(by_row[48], ("O018", "NEGATIVE_AMOUNT"))
        self.assertEqual(by_row[49], ("O011", "STATUS"))
        self.assertEqual(by_row[50], ("O024", "CURRENCY"))

    def test_usd_and_zero_orders_in_clean(self):
        revenue_by_order = {order_id: revenue for order_id, _, revenue in self.valid}
        self.assertEqual(revenue_by_order["O006"], 21 * USD_TO_VND)
        self.assertEqual(revenue_by_order["O030"], 0)

    def test_reconciliation_passes(self):
        checks = reconcile(self.valid, self.excluded, self.summary, self.stats["total_data_rows"])
        failed = [name for name, ok in checks if not ok]
        self.assertFalse(failed, failed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
