# Buymed Practical Engineering Challenge — B01 (Bài nộp)

Trạng thái: **hoàn thành đầy đủ cả 3 bài** (Bài 1 ETL, Bài 2 phiên bản v1, Bài 3 phiên bản v2). Toàn bộ code chỉ dùng thư viện chuẩn Python 3.8+ — không cần cài đặt hay venv. Dữ liệu giả lập theo đề, không chứa thông tin cá nhân hay bí mật.

## Cấu trúc bài nộp — mapping theo yêu cầu "Nộp bài" trong `B01/DE_BAI.md`

| Yêu cầu của đề | Vị trí trong repo |
|---|---|
| `clean.csv`, `excluded.csv`, `summary.json` | `solution/bai1/output/` |
| Mã nguồn phiên bản v1 và v2 | `solution/bai2/payment_v1.py`, `solution/bai2/payment_v2.py` |
| Bộ kiểm thử | `solution/bai1/test_clean_orders.py` (24 test), `solution/bai2/test_payment_v1.py` (27 test), `solution/bai2/test_payment_v2.py` (19 test) |
| README hướng dẫn chạy cả hai phiên bản | `solution/bai2/README.md` (v1+v2) — ngoài ra `solution/bai1/README.md` cho Bài 1 |
| Kết quả chạy thực tế | `solution/bai1/run_result.txt`, `solution/bai2/run_result.txt` |
| Ghi chú giả định/giới hạn | mục "Giả định đã ghi rõ" và "Giới hạn" trong README của từng bài |
| Cách sử dụng AI | mục "Cách sử dụng AI" dưới đây |
| Cách kiểm tra kết quả | mục "Cách kiểm tra kết quả" dưới đây |
| Dữ liệu đề bài gốc (đầu vào) | `B01/` — giữ nguyên, không sửa |

## Chạy nhanh

```bash
# Bài 1 — ETL làm sạch orders.csv
cd solution/bai1
python clean_orders.py ../../B01/orders.csv
python test_clean_orders.py

# Bài 2 & 3 — tính thanh toán v1 và v2
cd ../bai2
python payment_v1.py ../../B01/sample_v1.json
python payment_v2.py ../../B01/sample_v2.json
python test_payment_v1.py
python test_payment_v2.py
```

Chi tiết lệnh (stdin, thư mục output, demo input có phần tử sai) xem README của từng bài.

## Tóm tắt kết quả

- **Bài 1**: 50 dòng dữ liệu → 20 hợp lệ, 30 bị loại (STATUS 22, DUPLICATE 5, MISSING_AMOUNT 1, NEGATIVE_AMOUNT 1, CURRENCY 1); doanh thu đúng **10,146,100 VND**; khách cao nhất **C07 (2,086,100)** — chỉ đúng khi quy đổi USD (21 USD → 506,100). Báo cáo nháp `report.txt` sai ở 5 điểm, đã phân tích và tái tạo được con số sai 22,120,142 (= cộng thô cột amount) trong `solution/bai1/README.md`.
- **Bài 2 (v1)**: engine giảm giá theo đúng ngưỡng strict/không-strict, cap 70,000, voucher 68,000 với trần kết hợp 16%, miễn phí ship ≥ 930,000; xử lý từng phần tử độc lập, sai trả `INVALID_INPUT`.
- **Bài 3 (v2)**: thêm `eligible` — mọi điều kiện/trần giảm tính trên `eligible`; free-ship và tổng vẫn trên full subtotal; khi `eligible = subtotal` hành vi trùng khớp v1 (test 108 tổ hợp song song v1↔v2).

## Cách kiểm tra kết quả

- **Bài 1**: script tự kiểm 7 bất biến sau mỗi lần chạy (tổng valid + excluded = tổng dòng; Σ revenue = summary = Σ by-customer; reason hợp lệ; không loại trùng dòng; order_id clean không trùng) — tất cả PASS trong `run_result.txt`. Bộ test 24 case tái tạo đúng kết quả thật kèm spot-check từng dòng bị loại; độc lập hơn, con số 22,120,142 của báo cáo nháp được tái tạo đúng bằng "cộng thô cột amount" để xác nhận phương pháp sai.
- **Bài 2**: sweep bất biến ~214,000 tổ hợp (`0 ≤ auto ≤ 70,000`, `0 ≤ voucher ≤ 68,000`, `auto + voucher ≤ floor(16%×base)`, voucher > 0 khi đủ điều kiện, total ≥ 0) + test biên từng phía của mọi ngưỡng.
- **Bài 3**: 108 tổ hợp backward-compat (`eligible = subtotal` → v2 ≡ v1 từng phần tử) + test chứng minh free-ship/tổng vẫn dùng full subtotal khi eligible nhỏ.
- **Tái hiện**: chạy lại các lệnh ghi trong `run_result.txt` của từng bài; output mẫu khớp tính tay từng giá trị (ghi chú kèm trong run_result).

## Giả định/giới hạn chính (chi tiết trong README từng bài)

- Bài 1: amount không phải số nguyên hợp lệ → `MISSING_AMOUNT` (enum reason không có mục riêng); chuẩn hoá trim + hoa/thường cho status/currency; "giữ dòng đầu" là tuyệt đối; số dòng = dòng vật lý (header = 1); output CSV giữ nguyên giá trị ID từ input — lưu ý CSV injection khi mở bằng Excel.
- Bài 2/3: `id` bắt buộc string; phần tử không phải object → `INVALID_INPUT` với `id: null`; payload không phải mảng → lỗi giao diện (stderr, exit code 2); không ép uniqueness `id`; toàn bộ phép tính số nguyên (floor đúng "làm tròn xuống").
- Tổng quát: dữ liệu đầu vào được giả định lớn hơn dữ liệu mẫu khi chấm — Bài 1 xử lý streaming (tổng hợp in-memory do khử trùng lặp), Bài 2/3 là hàm thuần O(1) mỗi phần tử.

## Cách sử dụng AI

Code, bộ kiểm thử và tài liệu được soạn thảo với sự hỗ trợ của AI agent lập trình (Kilo). Quy trình đảm bảo chất lượng: mọi quy tắc được map trực tiếp từ đề; kết quả được kiểm chứng bằng bộ test tự động, chạy thực tế có lưu output, đối chiếu tay từng giá trị biên, và một lượt review độc lập (phát hiện và đã xử lý: ghi chú CSV injection, chỉnh wording "streaming"). Người nộp đã đọc, chạy lại và có thể giải thích từng phần trong buổi trao đổi.

## Ghi chú nộp bài

- Nộp bằng **repository** (phương án "ZIP hoặc repository" theo đề) — toàn bộ bài nộp là repo này, xem trực tiếp trên git hosting.
- `B01/` là dữ liệu đề bài gốc, giữ nguyên trạng thái để đối chiếu; mọi phần làm bài nằm trong `solution/`.
