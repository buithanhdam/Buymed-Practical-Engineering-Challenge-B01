#!/usr/bin/env python3
"""Bài 2 — Buymed Practical Engineering Challenge B01 (phiên bản v1).

Tính thanh toán theo quy tắc (đơn vị VND, toàn bộ phép tính số nguyên,
không dùng float để tránh sai số làm tròn):

  - subtotal > 420,000      : giảm tự động 9% subtotal (làm tròn xuống),
                              tối đa 70,000; không giảm trên phí giao hàng.
  - subtotal >= 930,000     : miễn phí giao hàng (xét trên subtotal trước giảm).
  - voucher = true và cơ sở tính ưu đãi >= 665,000 : giảm thêm tối đa 68,000;
                              tổng hai khoản giảm không vượt 16% cơ sở tính
                              (làm tròn xuống), ưu tiên giảm tự động, phần
                              voucher bị cắt nếu vượt trần; trong v1 cơ sở
                              tính ưu đãi là subtotal.
  - subtotal, shipping      : bắt buộc số nguyên trong [0, 1.000.000.000],
                              không nhận boolean/chuỗi/null/số thập phân.
  - voucher                 : bắt buộc boolean.
  - Tổng                    = subtotal - automatic_discount - voucher_discount
                              + shipping (phí sau miễn giảm).

Giao diện: đọc một mảng JSON từ file đầu vào (argv[1]) hoặc stdin, in ra một
mảng JSON. Mỗi phần tử hợp lệ trả id, automatic_discount, voucher_discount,
shipping, total; phần tử sai trả chỉ id và error=INVALID_INPUT. Xử lý mọi
phần tử, một đơn sai không dừng mảng.

Cách chạy:
    python payment_v1.py INPUT.json
    python payment_v1.py < INPUT.json
"""
from __future__ import annotations

import json
import sys

MIN_AMOUNT = 0
MAX_AMOUNT = 1_000_000_000
AUTO_DISCOUNT_THRESHOLD = 420_000
AUTO_DISCOUNT_RATE_NUM, AUTO_DISCOUNT_RATE_DEN = 9, 100
AUTO_DISCOUNT_CAP = 70_000
FREE_SHIPPING_THRESHOLD = 930_000
VOUCHER_THRESHOLD = 665_000
VOUCHER_CAP = 68_000
COMBINED_CAP_RATE_NUM, COMBINED_CAP_RATE_DEN = 16, 100
ERROR_INVALID_INPUT = "INVALID_INPUT"
RESULT_KEYS = ("id", "automatic_discount", "voucher_discount", "shipping", "total")


def _is_valid_amount(value) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and MIN_AMOUNT <= value <= MAX_AMOUNT
    )


def compute_discounts(subtotal: int, voucher: bool) -> tuple[int, int]:
    """Trả về (automatic_discount, voucher_discount) theo quy tắc v1."""
    if subtotal > AUTO_DISCOUNT_THRESHOLD:
        automatic = min(
            subtotal * AUTO_DISCOUNT_RATE_NUM // AUTO_DISCOUNT_RATE_DEN,
            AUTO_DISCOUNT_CAP,
        )
    else:
        automatic = 0
    voucher_discount = 0
    if voucher and subtotal >= VOUCHER_THRESHOLD:
        combined_cap = subtotal * COMBINED_CAP_RATE_NUM // COMBINED_CAP_RATE_DEN
        voucher_discount = min(VOUCHER_CAP, max(0, combined_cap - automatic))
    return automatic, voucher_discount


def process_order(order) -> dict:
    """Xử lý một phần tử đầu vào, trả về kết quả hợp lệ hoặc INVALID_INPUT."""
    if not isinstance(order, dict):
        return {"id": None, "error": ERROR_INVALID_INPUT}
    order_id = order.get("id")
    if not isinstance(order_id, str):
        return {"id": order_id, "error": ERROR_INVALID_INPUT}
    subtotal = order.get("subtotal")
    shipping = order.get("shipping")
    voucher = order.get("voucher")
    if (
        not _is_valid_amount(subtotal)
        or not _is_valid_amount(shipping)
        or not isinstance(voucher, bool)
    ):
        return {"id": order_id, "error": ERROR_INVALID_INPUT}
    automatic, voucher_discount = compute_discounts(subtotal, voucher)
    shipping_out = 0 if subtotal >= FREE_SHIPPING_THRESHOLD else shipping
    total = subtotal - automatic - voucher_discount + shipping_out
    return {
        "id": order_id,
        "automatic_discount": automatic,
        "voucher_discount": voucher_discount,
        "shipping": shipping_out,
        "total": total,
    }


def process_orders(orders: list) -> list:
    """Xử lý mọi phần tử; một phần tử sai không dừng mảng."""
    return [process_order(order) for order in orders]


def main(argv=None, stdin=None, process=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = sys.argv[1:] if argv is None else argv
    input_stream = sys.stdin if stdin is None else stdin
    processor = process_orders if process is None else process
    try:
        if args:
            with open(args[0], "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        else:
            payload = json.load(input_stream)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        print(f"Lỗi đọc đầu vào: {exc}", file=sys.stderr)
        return 2
    if not isinstance(payload, list):
        print("Đầu vào phải là một mảng JSON các đơn hàng.", file=sys.stderr)
        return 2
    print(json.dumps(processor(payload), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
