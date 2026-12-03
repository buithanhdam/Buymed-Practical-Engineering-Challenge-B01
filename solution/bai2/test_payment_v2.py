"""Kiểm thử tự động cho Bài 3 (v2) — chạy: python test_payment_v2.py"""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import payment_v1
from payment_v2 import main, process_order, process_orders

SAMPLE_V1 = Path(__file__).resolve().parents[2] / "B01" / "sample_v1.json"
SAMPLE_V2 = Path(__file__).resolve().parents[2] / "B01" / "sample_v2.json"


def make_order(**overrides):
    order = {"id": "X", "subtotal": 0, "shipping": 0, "voucher": False, "eligible": 0}
    order.update(overrides)
    return order


class EligibleValidationTests(unittest.TestCase):
    def assert_invalid(self, order):
        result = process_order(order)
        self.assertEqual(result, {"id": order.get("id"), "error": "INVALID_INPUT"})

    def test_eligible_boundaries_are_valid(self):
        result = process_order(make_order(id="B", eligible=0))
        self.assertEqual(result["total"], 0)
        result = process_order(make_order(id="B", subtotal=500000, eligible=500000))
        self.assertNotIn("error", result)

    def test_eligible_above_subtotal_is_invalid(self):
        self.assert_invalid(make_order(id="B", subtotal=500000, eligible=500001))
        self.assert_invalid(make_order(id="B", subtotal=0, eligible=1))

    def test_eligible_negative_is_invalid(self):
        self.assert_invalid(make_order(id="B", eligible=-1))

    def test_eligible_wrong_types_are_invalid(self):
        for bad in (None, True, False, 100000.0, 100000.5, "100000"):
            self.assert_invalid(make_order(id="B", eligible=bad))

    def test_missing_eligible_is_invalid(self):
        self.assert_invalid({"id": "B", "subtotal": 500000, "shipping": 0, "voucher": False})

    def test_other_field_validation_still_applies(self):
        self.assert_invalid(make_order(id="B", voucher=1, eligible=0))
        self.assert_invalid(make_order(id="B", subtotal="500000", eligible=0))


class EligibleRuleTests(unittest.TestCase):
    def test_discount_conditions_use_eligible_not_subtotal(self):
        result = process_order(make_order(id="R", subtotal=1000000, eligible=400000, voucher=False))
        self.assertEqual(result["automatic_discount"], 0)
        result = process_order(make_order(id="R", subtotal=500000, eligible=420001, voucher=False))
        self.assertEqual(result["automatic_discount"], 37800)
        self.assertEqual(result["total"], 500000 - 37800)

    def test_voucher_eligibility_uses_eligible(self):
        result = process_order(
            make_order(id="R", subtotal=900000, shipping=0, voucher=True, eligible=664999)
        )
        self.assertEqual(result["voucher_discount"], 0)
        result = process_order(
            make_order(id="R", subtotal=700000, shipping=25000, voucher=True, eligible=665000)
        )
        self.assertEqual(result["automatic_discount"], 59850)
        self.assertEqual(result["voucher_discount"], 46550)
        self.assertEqual(result["total"], 700000 - 59850 - 46550 + 25000)

    def test_combined_cap_uses_eligible(self):
        result = process_order(
            make_order(id="R", subtotal=1000000, shipping=0, voucher=True, eligible=777778)
        )
        self.assertEqual(result["automatic_discount"], 70000)
        self.assertEqual(result["voucher_discount"], 54444)
        self.assertEqual(result["total"], 1000000 - 70000 - 54444)

    def test_free_shipping_still_uses_full_subtotal(self):
        result = process_order(
            make_order(id="R", subtotal=930000, shipping=12345, voucher=False, eligible=0)
        )
        self.assertEqual(result["shipping"], 0)
        self.assertEqual(result["total"], 930000)

    def test_total_uses_full_subtotal(self):
        result = process_order(
            make_order(id="R", subtotal=1000000, shipping=50000, voucher=True, eligible=700000)
        )
        self.assertEqual(result["automatic_discount"], 63000)
        self.assertEqual(result["voucher_discount"], 49000)
        self.assertEqual(result["shipping"], 0)
        self.assertEqual(result["total"], 1000000 - 112000)

    def test_no_discount_leak_when_eligible_below_thresholds(self):
        result = process_order(
            make_order(id="R", subtotal=1000000, shipping=50000, voucher=True, eligible=0)
        )
        self.assertEqual(result, {"id": "R", "automatic_discount": 0, "voucher_discount": 0,
                                  "shipping": 0, "total": 1000000})


class BackwardCompatTests(unittest.TestCase):
    COMPAT_SUBTOTALS = (0, 1, 419999, 420000, 420001, 437500, 500000, 664999, 665000,
                        700000, 777777, 777778, 900000, 929999, 930000, 1000000,
                        5000000, payment_v1.MAX_AMOUNT)

    def test_v2_equals_v1_when_eligible_equals_subtotal(self):
        for subtotal in self.COMPAT_SUBTOTALS:
            for shipping in (0, 12345, 30000):
                for voucher in (False, True):
                    v1_order = {"id": "C", "subtotal": subtotal, "shipping": shipping,
                                "voucher": voucher}
                    v2_order = dict(v1_order, eligible=subtotal)
                    self.assertEqual(
                        payment_v1.process_order(v1_order),
                        process_order(v2_order),
                        msg=f"subtotal={subtotal} shipping={shipping} voucher={voucher}",
                    )

    @unittest.skipUnless(SAMPLE_V1.exists(), "không tìm thấy B01/sample_v1.json")
    def test_sample_v1_orders_match_v1(self):
        with open(SAMPLE_V1, encoding="utf-8") as handle:
            orders = json.load(handle)
        for order in orders:
            self.assertEqual(
                payment_v1.process_order(order),
                process_order(dict(order, eligible=order["subtotal"])),
                msg=order["id"],
            )


class InterfaceTests(unittest.TestCase):
    def run_main(self, payload_text, stdin=False):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            if stdin:
                code = main([], stdin=io.StringIO(payload_text))
            else:
                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / "input.json"
                    path.write_text(payload_text, encoding="utf-8")
                    code = main([str(path)])
        return code, out.getvalue(), err.getvalue()

    def test_mixed_array_processes_every_element(self):
        payload = json.dumps([
            make_order(id="ok1", subtotal=1000000, shipping=50000, voucher=True, eligible=700000),
            {"id": "bad1", "subtotal": 500000, "shipping": 0, "voucher": False, "eligible": 600000},
            make_order(id="ok2", subtotal=0, shipping=30000, voucher=False, eligible=0),
        ])
        code, out, _ = self.run_main(payload)
        self.assertEqual(code, 0)
        results = json.loads(out)
        self.assertEqual([r["id"] for r in results], ["ok1", "bad1", "ok2"])
        self.assertEqual(results[0]["total"], 888000)
        self.assertEqual(results[1], {"id": "bad1", "error": "INVALID_INPUT"})
        self.assertEqual(results[2]["total"], 30000)

    def test_reads_from_stdin(self):
        code, out, _ = self.run_main(json.dumps([make_order(id="S1")]), stdin=True)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)[0]["id"], "S1")

    def test_invalid_json_returns_exit_code_2(self):
        code, _, err = self.run_main("{not json")
        self.assertEqual(code, 2)
        self.assertTrue(err.strip())

    def test_non_array_payload_returns_exit_code_2(self):
        for text in ('{"a": 1}', "42", "null"):
            code, _, _ = self.run_main(text)
            self.assertEqual(code, 2, msg=text)

    @unittest.skipUnless(SAMPLE_V2.exists(), "không tìm thấy B01/sample_v2.json")
    def test_sample_v2_expected_outputs(self):
        with open(SAMPLE_V2, encoding="utf-8") as handle:
            payload = json.load(handle)
        results = process_orders(payload)
        self.assertEqual(results, [
            {"id": "S1", "automatic_discount": 0, "voucher_discount": 0, "shipping": 30000, "total": 30000},
            {"id": "S2", "automatic_discount": 0, "voucher_discount": 0, "shipping": 30000, "total": 30000},
            {"id": "S3", "automatic_discount": 0, "voucher_discount": 0, "shipping": 30000, "total": 30001},
        ])


if __name__ == "__main__":
    unittest.main(verbosity=2)
