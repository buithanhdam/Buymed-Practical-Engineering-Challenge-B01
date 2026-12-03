#!/usr/bin/env python3
"""Bài 1 — Buymed Practical Engineering Challenge B01.

ETL làm sạch orders.csv theo quy tắc trong DE_BAI.md, xuất ra:
  - clean.csv    : order_id, customer_id, revenue_vnd (chỉ đơn hợp lệ)
  - excluded.csv : row (số dòng vật lý trong CSV, header = dòng 1), order_id, reason
  - summary.json : valid_orders, revenue_vnd, revenue_by_customer

Quy tắc: đọc theo thứ tự dòng; order_id trùng giữ dòng đầu tiên; chỉ tính
COMPLETED; số tiền phải là số nguyên không âm (không bỏ qua giá trị 0); chỉ
hỗ trợ VND và USD (1 USD = 24,100 VND); không tự điền dữ liệu thiếu; ưu tiên
lý do loại: DUPLICATE > STATUS > MISSING_AMOUNT > NEGATIVE_AMOUNT > CURRENCY.

Chỉ dùng thư viện chuẩn Python (không cần cài thêm, không cần venv). Đọc
streaming từng dòng; tổng hợp in-memory (giữ set order_id đã gặp để khử
trùng lặp) rồi ghi file một lần — bộ nhớ tăng tuyến tính theo số dòng.

Cách chạy:
    python clean_orders.py INPUT_CSV [-o OUT_DIR]
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

USD_TO_VND = 24_100
SUPPORTED_CURRENCIES = ("VND", "USD")
REASONS = ("DUPLICATE", "STATUS", "MISSING_AMOUNT", "NEGATIVE_AMOUNT", "CURRENCY")
REQUIRED_COLUMNS = ("order_id", "customer_id", "status", "amount", "currency")
_INT_PATTERN = re.compile(r"^[+-]?[0-9]+$")


def parse_amount(raw: str) -> tuple[int | None, str | None]:
    text = (raw or "").strip()
    if not text:
        return None, "MISSING_AMOUNT"
    if not _INT_PATTERN.match(text):
        return None, "MISSING_AMOUNT"
    value = int(text)
    if value < 0:
        return None, "NEGATIVE_AMOUNT"
    return value, None


def read_records(path: str | Path):
    """Sinh (số_dòng_vật_lý, (order_id, customer_id, status, amount, currency))."""
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if header is None:
            raise ValueError("Tệp rỗng: thiếu dòng header.")
        header = [name.strip() for name in header]
        missing = [col for col in REQUIRED_COLUMNS if col not in header]
        if missing:
            raise ValueError("Thiếu cột bắt buộc trong header: " + ", ".join(missing))
        col_index = {name: i for i, name in enumerate(header)}
        width = len(header)
        prev_line = reader.line_num
        for record in reader:
            row_no = prev_line + 1
            prev_line = reader.line_num
            if not record or all(not cell.strip() for cell in record):
                continue
            cells = record + [""] * (width - len(record))
            yield row_no, tuple(cells[col_index[col]] for col in REQUIRED_COLUMNS)


def transform(records):
    """Xử lý từng dòng, trả về (valid_rows, excluded_rows, summary, stats)."""
    seen_order_ids: set[str] = set()
    valid_rows: list[tuple[str, str, int]] = []
    excluded_rows: list[tuple[int, str, str]] = []
    revenue_by_customer: dict[str, int] = defaultdict(int)
    reason_counter: Counter = Counter()
    total_revenue = 0
    total_data_rows = 0

    for row_no, (order_id, customer_id, status, amount, currency) in records:
        total_data_rows += 1
        order_id = order_id.strip()
        customer_id = customer_id.strip()
        reason = None
        if order_id in seen_order_ids:
            reason = "DUPLICATE"
        else:
            seen_order_ids.add(order_id)
            status_norm = status.strip().upper()
            if status_norm != "COMPLETED":
                reason = "STATUS"
            else:
                value, amount_reason = parse_amount(amount)
                if amount_reason is not None:
                    reason = amount_reason
                else:
                    currency_norm = currency.strip().upper()
                    if currency_norm not in SUPPORTED_CURRENCIES:
                        reason = "CURRENCY"
                    else:
                        revenue = value * USD_TO_VND if currency_norm == "USD" else value
                        valid_rows.append((order_id, customer_id, revenue))
                        revenue_by_customer[customer_id] += revenue
                        total_revenue += revenue
        if reason is not None:
            excluded_rows.append((row_no, order_id, reason))
            reason_counter[reason] += 1

    summary = {
        "valid_orders": len(valid_rows),
        "revenue_vnd": total_revenue,
        "revenue_by_customer": {
            customer: revenue_by_customer[customer]
            for customer in sorted(revenue_by_customer)
        },
    }
    stats = {
        "total_data_rows": total_data_rows,
        "excluded_by_reason": {
            reason: reason_counter[reason] for reason in REASONS if reason_counter[reason]
        },
    }
    return valid_rows, excluded_rows, summary, stats


def write_clean_csv(path: Path, valid_rows) -> None:
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["order_id", "customer_id", "revenue_vnd"])
        writer.writerows(valid_rows)


def write_excluded_csv(path: Path, excluded_rows) -> None:
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["row", "order_id", "reason"])
        writer.writerows(excluded_rows)


def write_summary_json(path: Path, summary: dict) -> None:
    with open(path, "w", encoding="utf-8", newline="") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def reconcile(valid_rows, excluded_rows, summary: dict, total_data_rows: int):
    """Các bất biến dùng để đối chiếu kết quả đầu ra."""
    return [
        ("valid + excluded bằng tổng số dòng dữ liệu",
         len(valid_rows) + len(excluded_rows) == total_data_rows),
        ("Số dòng trong clean.csv bằng summary.valid_orders",
         len(valid_rows) == summary["valid_orders"]),
        ("Tổng revenue_vnd trong clean.csv bằng summary.revenue_vnd",
         sum(row[2] for row in valid_rows) == summary["revenue_vnd"]),
        ("Tổng revenue_by_customer bằng summary.revenue_vnd",
         sum(summary["revenue_by_customer"].values()) == summary["revenue_vnd"]),
        ("Mọi reason trong excluded.csv thuộc danh mục cho phép",
         all(reason in REASONS for _, _, reason in excluded_rows)),
        ("Mỗi dòng dữ liệu chỉ bị loại tối đa một lần",
         len({row_no for row_no, _, _ in excluded_rows}) == len(excluded_rows)),
        ("order_id trong clean.csv không trùng",
         len({order_id for order_id, _, _ in valid_rows}) == len(valid_rows)),
    ]


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description="Bài 1: làm sạch orders.csv, xuất clean/excluded/summary."
    )
    parser.add_argument("input_csv", help="Đường dẫn tệp orders.csv đầu vào")
    parser.add_argument(
        "-o", "--out-dir",
        default=str(Path(__file__).resolve().parent / "output"),
        help="Thư mục xuất kết quả (mặc định: <thư mục script>/output)",
    )
    args = parser.parse_args(argv)

    valid_rows, excluded_rows, summary, stats = transform(read_records(args.input_csv))

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    clean_path = out_dir / "clean.csv"
    excluded_path = out_dir / "excluded.csv"
    summary_path = out_dir / "summary.json"
    write_clean_csv(clean_path, valid_rows)
    write_excluded_csv(excluded_path, excluded_rows)
    write_summary_json(summary_path, summary)

    checks = reconcile(valid_rows, excluded_rows, summary, stats["total_data_rows"])
    if summary["revenue_by_customer"]:
        top_customer, top_revenue = max(
            summary["revenue_by_customer"].items(), key=lambda item: item[1]
        )
    else:
        top_customer, top_revenue = None, 0
    reason_text = ", ".join(
        f"{reason}: {count}" for reason, count in stats["excluded_by_reason"].items()
    ) or "không có"

    print(f"Tổng dòng dữ liệu : {stats['total_data_rows']}")
    print(f"Hợp lệ            : {summary['valid_orders']}")
    print(f"Bị loại           : {len(excluded_rows)} ({reason_text})")
    print(f"Doanh thu (VND)   : {summary['revenue_vnd']:,}")
    if top_customer is not None:
        print(f"Khách top         : {top_customer} ({top_revenue:,} VND)")
    for name, ok in checks:
        print(("[PASS] " if ok else "[FAIL] ") + name)
    print(f"Đã ghi: {clean_path}")
    print(f"        {excluded_path}")
    print(f"        {summary_path}")
    return 1 if any(not ok for _, ok in checks) else 0


if __name__ == "__main__":
    raise SystemExit(main())
