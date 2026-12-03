"""Kiểm thử tự động cho Bài 2 v1 — chạy: python test_payment_v1.py"""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from payment_v1 import (
    AUTO_DISCOUNT_CAP,
    FREE_SHIPPING_THRESHOLD,
    MAX_AMOUNT,
    RESULT_KEYS,
    VOUCHER_CAP,
    compute_discounts,
    main,
    process_order,
    process_orders,
)

OFFICIAL_SAMPLE = Path(__file__).resolve().parents[2] / "B01" / "sample_v1.json"


def make_order(**overrides):
    order = {"id": "X", "subtotal": 0, "shipping": 0, "voucher": False}
    order.update(overrides)
    return order


class ValidationTests(unittest.TestCase):
    def assert_invalid(self, order):
        result = process_order(order)
        self.assertEqual(result, {"id": order.get("id") if isinstance(order, dict) else None,
                                  "error": "INVALID_INPUT"})
        return result

    def test_valid_range_boundaries(self):
        result = process_order(make_order(id="B", subtotal=0, shipping=0, voucher=False))
        self.assertEqual(result, {"id": "B", "automatic_discount": 0, "voucher_discount": 0,
                                  "shipping": 0, "total": 0})
        result = process_order(make_order(id="B", subtotal=MAX_AMOUNT, shipping=0, voucher=False))
        self.assertEqual(result["automatic_discount"], AUTO_DISCOUNT_CAP)
        self.assertEqual(result["shipping"], 0)
        self.assertEqual(result["total"], MAX_AMOUNT - AUTO_DISCOUNT_CAP)

    def test_rejects_out_of_range(self):
        for value in (-1, MAX_AMOUNT + 1):
            self.assert_invalid(make_order(id="B", subtotal=value))
            self.assert_invalid(make_order(id="B", shipping=value))

    def test_rejects_boolean_amounts(self):
        self.assert_invalid(make_order(id="B", subtotal=True))
        self.assert_invalid(make_order(id="B", subtotal=False))
        self.assert_invalid(make_order(id="B", shipping=True))

    def test_rejects_float_string_null_amounts(self):
        for bad in (500000.0, 500000.5, "500000", None):
            self.assert_invalid(make_order(id="B", subtotal=bad))
            self.assert_invalid(make_order(id="B", shipping=bad))

    def test_rejects_missing_amount_fields(self):
        self.assert_invalid({"id": "B", "shipping": 1000, "voucher": False})
        self.assert_invalid({"id": "B", "subtotal": 1000, "voucher": False})

    def test_voucher_must_be_boolean(self):
        for bad in (None, 1, 0, "true", "false", 1.0):
            self.assert_invalid(make_order(id="B", voucher=bad))

    def test_missing_voucher_is_invalid(self):
        self.assert_invalid({"id": "B", "subtotal": 500000, "shipping": 0})

    def test_id_must_be_string(self):
        result = self.assert_invalid(make_order(id=42))
        self.assertEqual(result["id"], 42)
        self.assert_invalid({"subtotal": 0, "shipping": 0, "voucher": False})

    def test_extra_fields_are_ignored(self):
        result = process_order(make_order(id="B", extra="ignored", foo=123))
        self.assertNotIn("error", result)

    def test_non_object_element_returns_error_without_id(self):
        for element in (42, "text", None, [], True):
            self.assertEqual(process_order(element), {"id": None, "error": "INVALID_INPUT"})


class DiscountRuleTests(unittest.TestCase):
    def test_no_discount_at_or_below_420k(self):
        self.assertEqual(compute_discounts(420000, False), (0, 0))
        self.assertEqual(compute_discounts(419999, False), (0, 0))
        self.assertEqual(compute_discounts(0, False), (0, 0))

    def test_nine_percent_floored_just_above_threshold(self):
        self.assertEqual(compute_discounts(420001, False), (37800, 0))
        self.assertEqual(compute_discounts(500000, False), (45000, 0))

    def test_automatic_cap_engages_at_777778(self):
        self.assertEqual(compute_discounts(777777, False), (69999, 0))
        self.assertEqual(compute_discounts(777778, False), (70000, 0))
        self.assertEqual(compute_discounts(1000000, False), (70000, 0))
        self.assertEqual(compute_discounts(MAX_AMOUNT, False), (AUTO_DISCOUNT_CAP, 0))

    def test_voucher_requires_true_and_base_at_least_665k(self):
        self.assertEqual(compute_discounts(900000, False), (70000, 0))
        self.assertEqual(compute_discounts(664999, True), (59849, 0))

    def test_voucher_clipped_by_combined_cap(self):
        automatic, voucher = compute_discounts(665000, True)
        self.assertEqual((automatic, voucher), (59850, 46550))
        self.assertEqual(automatic + voucher, 665000 * 16 // 100)
        automatic, voucher = compute_discounts(777778, True)
        self.assertEqual((automatic, voucher), (70000, 54444))
        self.assertEqual(automatic + voucher, 777778 * 16 // 100)

    def test_voucher_reaches_full_face_value_when_room_allows(self):
        self.assertEqual(compute_discounts(900000, True), (70000, VOUCHER_CAP))

    def test_output_shipping_is_post_waiver_fee(self):
        result = process_order(make_order(id="S", subtotal=929999, shipping=12345, voucher=True))
        self.assertEqual(result["shipping"], 12345)
        self.assertEqual(result["total"], 929999 - 138000 + 12345)
        result = process_order(make_order(id="S", subtotal=930000, shipping=12345, voucher=False))
        self.assertEqual(result["shipping"], 0)
        self.assertEqual(result["total"], 930000 - 70000)

    def test_free_shipping_uses_full_pre_discount_subtotal(self):
        result = process_order(make_order(id="S", subtotal=950000, shipping=30000, voucher=True))
        self.assertEqual((result["automatic_discount"], result["voucher_discount"]), (70000, 68000))
        self.assertEqual(result["shipping"], 0)
        self.assertEqual(result["total"], 950000 - 138000)

    def test_extreme_valid_order(self):
        result = process_order(make_order(id="S", subtotal=MAX_AMOUNT, shipping=999, voucher=True))
        self.assertEqual(result["automatic_discount"], AUTO_DISCOUNT_CAP)
        self.assertEqual(result["voucher_discount"], VOUCHER_CAP)
        self.assertEqual(result["shipping"], 0)
        self.assertEqual(result["total"], MAX_AMOUNT - 138000)

    def test_result_key_order_matches_spec(self):
        result = process_order(make_order(id="S", subtotal=500000, shipping=0, voucher=False))
        self.assertEqual(tuple(result.keys()), RESULT_KEYS)


class CombinedCapInvariantTests(unittest.TestCase):
    def test_invariants_across_sweep(self):
        special = (419999, 420000, 420001, 664999, 665000, 777777, 777778,
                   929999, 930000, 1000000, 2000000, MAX_AMOUNT)
        for subtotal in list(range(0, 1500001, 7)) + list(special):
            for voucher in (False, True):
                automatic, voucher_discount = compute_discounts(subtotal, voucher)
                self.assertGreaterEqual(automatic, 0)
                self.assertLessEqual(automatic, AUTO_DISCOUNT_CAP)
                self.assertGreaterEqual(voucher_discount, 0)
                self.assertLessEqual(voucher_discount, VOUCHER_CAP)
                if voucher_discount > 0:
                    self.assertLessEqual(
                        automatic + voucher_discount, subtotal * 16 // 100,
                        msg=f"subtotal={subtotal}",
                    )
                if subtotal >= 665000 and voucher:
                    self.assertGreater(voucher_discount, 0, msg=f"subtotal={subtotal}")
                if subtotal > 420000:
                    self.assertGreater(automatic, 0, msg=f"subtotal={subtotal}")
                total = subtotal - automatic - voucher_discount
                self.assertGreaterEqual(total, 0, msg=f"subtotal={subtotal}")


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
            make_order(id="ok1", subtotal=700000, shipping=25000, voucher=True),
            {"id": "bad1", "subtotal": "500000", "shipping": 0, "voucher": False},
            make_order(id="ok2", subtotal=0, shipping=30000, voucher=True),
        ])
        code, out, _ = self.run_main(payload)
        self.assertEqual(code, 0)
        results = json.loads(out)
        self.assertEqual([r["id"] for r in results], ["ok1", "bad1", "ok2"])
        self.assertEqual(results[0]["total"], 613000)
        self.assertEqual(results[1], {"id": "bad1", "error": "INVALID_INPUT"})
        self.assertEqual(results[2]["total"], 30000)

    def test_reads_from_stdin(self):
        code, out, _ = self.run_main(json.dumps([make_order(id="S1")]), stdin=True)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)[0]["total"], 0)

    def test_invalid_json_returns_exit_code_2(self):
        code, _, err = self.run_main("{not json")
        self.assertEqual(code, 2)
        self.assertTrue(err.strip())

    def test_non_array_payload_returns_exit_code_2(self):
        for text in ('{"a": 1}', "42", '"text"', "null"):
            code, _, err = self.run_main(text)
            self.assertEqual(code, 2, msg=text)
            self.assertTrue(err.strip(), msg=text)

    def test_missing_file_returns_exit_code_2(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["Z:/khong-ton-tai/input.json"])
        self.assertEqual(code, 2)
        self.assertTrue(err.getvalue().strip())


class OfficialSampleTests(unittest.TestCase):
    @unittest.skipUnless(OFFICIAL_SAMPLE.exists(), "không tìm thấy B01/sample_v1.json")
    def test_sample_v1_expected_outputs(self):
        with open(OFFICIAL_SAMPLE, encoding="utf-8") as handle:
            payload = json.load(handle)
        results = process_orders(payload)
        self.assertEqual(results, [
            {"id": "S1", "automatic_discount": 0, "voucher_discount": 0, "shipping": 30000, "total": 30000},
            {"id": "S2", "automatic_discount": 0, "voucher_discount": 0, "shipping": 30000, "total": 30000},
            {"id": "S3", "automatic_discount": 0, "voucher_discount": 0, "shipping": 30000, "total": 30001},
        ])


if __name__ == "__main__":
    unittest.main(verbosity=2)
