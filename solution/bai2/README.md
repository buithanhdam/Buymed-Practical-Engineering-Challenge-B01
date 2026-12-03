# Bài 2 & Bài 3 — Chương trình tính thanh toán (phiên bản v1 và v2)

Hai phiên bản dùng chung engine tính giảm và CLI (`payment_v1.py`), tránh trùng lặp logic; `payment_v2.py` chỉ thêm validation `eligible` và đổi cơ sở tính ưu đãi.

## Cách chạy

Yêu cầu: Python 3.8 trở lên. Chỉ dùng thư viện chuẩn (`json`, `sys`) — **không cần cài thư viện, không cần venv**.

```bash
cd solution/bai2

python payment_v1.py ../../B01/sample_v1.json   # Bài 2 (v1): đọc từ file
python payment_v1.py < ../../B01/sample_v1.json # hoặc stdin (PowerShell: Get-Content file -Raw | python payment_v1.py)
python payment_v1.py demo_input_v1.json         # demo v1 gồm cả phần tử sai

python payment_v2.py ../../B01/sample_v2.json   # Bài 3 (v2): thêm trường eligible
python payment_v2.py demo_input_v2.json         # demo v2 gồm cả phần tử sai

python test_payment_v1.py                       # 27 test cho v1
python test_payment_v2.py                       # 19 test cho v2 (kèm backward-compat)
```

Kết quả chạy thực tế của cả hai phiên bản: `run_result.txt`.

## Quy tắc v1 (Bài 2) — mapping từ DE_BAI.md

| Quy tắc | Cài đặt |
|---|---|
| `subtotal > 420,000` → giảm 9% subtotal, làm tròn xuống, tối đa 70,000 | `min(subtotal*9//100, 70000)` — ngưỡng là **strict `>`** (420,000 không được giảm) |
| `subtotal >= 930,000` → miễn phí giao hàng | xét trên subtotal trước giảm; output `shipping` là **phí sau miễn giảm** (0 nếu miễn) |
| `voucher = true` và cơ sở tính ưu đãi `>= 665,000` → giảm thêm tối đa 68,000 | `voucher_discount = min(68000, max(0, (base*16)//100 − auto))` — trong v1 cơ sở là subtotal |
| Tổng hai khoản giảm ≤ 16% cơ sở tính (làm tròn xuống), ưu tiên auto | auto không bao giờ bị cắt; voucher bị cắt còn `cap16 − auto`, floor về 0 |
| Tổng = subtotal − auto − voucher + shipping (sau miễn giảm) | phép tính số nguyên thuần, không float |

Nhận xét đã kiểm chứng bằng test sweep: voucher chỉ kích hoạt khi base ≥ 665,000 → trần 16% ≥ 106,400 > 70,000 (auto tối đa) → **voucher luôn > 0 khi đủ điều kiện**, chỉ bị cắt dưới 68,000 khi trần 16% chật (vd 665,000 → 46,550; 777,778 → 54,444; từ ~900,000 trở lên được full 68,000).

## Thay đổi ở v2 (Bài 3)

- Thêm trường đầu vào **bắt buộc** `eligible`: số nguyên trong `[0, subtotal]` — sai kiểu/sai phạm vi → `INVALID_INPUT`.
- **Mọi điều kiện và khoản giảm dùng `eligible`**: giảm tự động khi `eligible > 420,000`; voucher khi `eligible >= 665,000`; trần kết hợp 16% tính trên `eligible`.
- **Miễn phí giao hàng (`subtotal >= 930,000`) và tổng thanh toán vẫn dựa trên subtotal đầy đủ** — điểm phân biệt quan trọng với v1 (vd demo E1: eligible = 0 nhưng subtotal 1,000,000 vẫn được free-ship, total 1,000,000).
- Khi `eligible = subtotal`, hành vi v2 **trùng khớp v1** — chứng minh bằng test.

## Validation (dùng chung cho cả hai phiên bản)

- `subtotal`, `shipping`: bắt buộc `int` trong `[0, 1.000.000.000]` (bao hai biên); từ chối `boolean`, `float` (kể cả `500000.0`), chuỗi, `null`, thiếu trường. Bẫy Python: `isinstance(True, int)` là `True` → phải loại `bool` **trước** khi check `int`.
- `voucher`: bắt buộc `boolean` (`true`/`false`); số `1`/`0`, chuỗi `"true"`, thiếu trường đều `INVALID_INPUT`.
- Phần tử sai trả `{"id": ..., "error": "INVALID_INPUT"}`; xử lý **mọi** phần tử, một đơn sai không dừng mảng; trường dư bị bỏ qua.

## Giả định đã ghi rõ (đề không nói cụ thể)

1. **`id` bắt buộc string**: `id` thiếu hoặc không phải chuỗi → `INVALID_INPUT`; kết quả trả lại `id` nguyên trạng nếu có (số/kiểu khác) hoặc `null` nếu thiếu, để caller vẫn ghép được phần tử.
2. **Phần tử không phải object** (số, chuỗi, mảng, `null`, boolean) → `{"id": null, "error": "INVALID_INPUT"}`, không làm crash.
3. **Payload không phải mảng JSON** hoặc JSON hỏng → lỗi giao diện: in thông báo ra stderr, exit code 2, không in mảng kết quả. Đề cam kết đầu vào là mảng nên đây là lỗi hợp đồng giao diện, khác với lỗi từng phần tử.
4. **`id` trùng lặp**: đề mô tả `id` là "chuỗi duy nhất" — chương trình **không** ép kiểm tra uniqueness, xử lý từng phần tử độc lập (trả kết quả cho cả hai) vì đề yêu cầu xử lý mọi phần tử.
5. **Toàn bộ phép tính số nguyên** (`*9//100`, `*16//100` — floor đúng như đề yêu cầu "làm tròn xuống"), tránh float `0.09*n` gây sai số (vd `0.09*777778`).
6. **v2 với `eligible > subtotal`** → `INVALID_INPUT` (đề: "eligible bắt buộc là số nguyên từ 0 đến subtotal"); `eligible` thừa kế luôn giới hạn trên 1 tỷ qua ràng buộc `eligible ≤ subtotal`.
7. JSON output in một dòng, `ensure_ascii=False` (giữ nguyên ký tự Unicode trong `id`).

## Đối chiếu kết quả

- **v1**: 27 test — biên ngưỡng 420,000/420,001; cap 9% tại 777,778 (699,999.93 → 69,999 vs 70,000); miễn ship 929,999/930,000; voucher 664,999/665,000; cắt trần 16%; full voucher; biên 0 và 1 tỷ; từng kiểu dữ liệu sai; mảng trộn phần tử sai; hai đường đọc file/stdin; exit code lỗi giao diện.
- **v2**: 19 test — ràng buộc riêng của `eligible` (biên 0 và `= subtotal`, `> subtotal`, âm, sai kiểu, thiếu trường); mọi điều kiện giảm dùng eligible; free-ship và tổng vẫn dùng subtotal; trần 16% trên eligible; **backward-compat**: 108 tổ hợp (18 subtotal × 3 shipping × 2 voucher) chạy song song v1 và v2 với `eligible = subtotal` cho kết quả khớp từng phần tử, cùng test trên `sample_v1.json` thật.
- **Chạy thật**: `sample_v1.json`/`sample_v2.json` (đề cung cấp) và `demo_input_v1.json`/`demo_input_v2.json` (10 + 9 trường hợp gồm cả phần tử sai) — khớp tính tay từng giá trị, xem `run_result.txt`.

## Giới hạn

- Quy tắc giảm giá là hằng số theo đề (không cấu hình; nếu cần sẽ đưa ngưỡng/tỷ lệ vào tham số).
- Input JSON phải là mảng; payload sai dạng bị từ chối ở mức giao diện (exit code 2) thay vì cố phục hồi.
- CLI dùng chung: `payment_v2.py` nạp `payment_v1.py` — hai file cần ở cùng thư mục (như cấu trúc repo này).
