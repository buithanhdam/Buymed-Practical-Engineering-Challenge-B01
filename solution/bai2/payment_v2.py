#!/usr/bin/env python3
"""Bài 3 — Buymed Practical Engineering Challenge B01 (phiên bản v2).

Thay đổi so với v1: thêm trường đầu vào bắt buộc `eligible` — tổng giá trị
sản phẩm được áp dụng ưu đãi, số nguyên trong [0, subtotal].

Phần đã thay đổi:
  - Mọi điều kiện và khoản giảm (kể cả trần kết hợp 16%) dùng `eligible`
    thay cho subtotal: giảm tự động khi eligible > 420,000 (9%, tối đa
    70,000); voucher khi eligible >= 665,000; trần tổng 16% của eligible.
  - Miễn phí giao hàng (subtotal >= 930,000) và tổng thanh toán
    (subtotal - giảm + phí) vẫn dựa trên subtotal đầy đủ.
Các quy tắc khác giữ nguyên như v1; khi eligible = subtotal, hành vi v2
trùng khớp v1 (được chứng minh bằng bộ test backward-compat).

Giao diện giữ nguyên v1: đọc mảng JSON (file hoặc stdin), trả mảng JSON;
engine tính giảm và CLI được dùng chung từ payment_v1 để tránh trùng lặp.

Cách chạy:
    python payment_v2.py INPUT.json
    python payment_v2.py < INPUT.json
"""
from __future__ import annotations

from payment_v1 import (
    ERROR_INVALID_INPUT,
    FREE_SHIPPING_THRESHOLD,
    RESULT_KEYS,
    _is_valid_amount,
    compute_discounts,
)


def process_order(order) -> dict:
    """Xử lý một phần tử v2: giống v1 nhưng mọi điều kiện giảm dùng `eligible`."""
    if not isinstance(order, dict):
        return {"id": None, "error": ERROR_INVALID_INPUT}
    order_id = order.get("id")
    if not isinstance(order_id, str):
        return {"id": order_id, "error": ERROR_INVALID_INPUT}
    subtotal = order.get("subtotal")
    shipping = order.get("shipping")
    voucher = order.get("voucher")
    eligible = order.get("eligible")
    if (
        not _is_valid_amount(subtotal)
        or not _is_valid_amount(shipping)
        or not isinstance(voucher, bool)
        or not _is_valid_amount(eligible)
        or eligible > subtotal
    ):
        return {"id": order_id, "error": ERROR_INVALID_INPUT}
    automatic, voucher_discount = compute_discounts(eligible, voucher)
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


def main(argv=None, stdin=None) -> int:
    from payment_v1 import main as run_cli

    return run_cli(argv=argv, stdin=stdin, process=process_orders)


if __name__ == "__main__":
    raise SystemExit(main())
