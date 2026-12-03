# Bài 1 — Kiểm tra và sửa báo cáo doanh thu

## Cách chạy

Yêu cầu: Python 3.8 trở lên. Chỉ dùng thư viện chuẩn (`csv`, `json`, `argparse`, `re`) — **không cần cài thư viện nào, không cần venv**.

```bash
cd solution/bai1
python clean_orders.py ../../B01/orders.csv          # chạy ETL, xuất vào ./output
python clean_orders.py ../../B01/orders.csv -o out2  # hoặc chỉ định thư mục khác
python test_clean_orders.py                          # chạy bộ test tự động (24 test)
```

Đầu ra: `output/clean.csv`, `output/excluded.csv`, `output/summary.json`. Kết quả chạy thực tế được lưu tại `run_result.txt`.

## Quy tắc đã cài đặt (mapping từ DE_BAI.md)

1. Đọc theo thứ tự dòng; `order_id` trùng giữ dòng **đầu tiên**.
2. Chỉ tính trạng thái `COMPLETED`.
3. Số tiền phải là **số nguyên không âm**; giá trị `0` vẫn hợp lệ và được tính.
4. Chỉ hỗ trợ `VND` và `USD`; quy đổi `1 USD = 24,100 VND` (nhân chính xác, không cần làm tròn vì amount là số nguyên).
5. Không tự điền dữ liệu thiếu — dòng thiếu số tiền bị loại.
6. Khi một dòng dính nhiều lỗi, chọn lý do theo thứ tự ưu tiên: `DUPLICATE > STATUS > MISSING_AMOUNT > NEGATIVE_AMOUNT > CURRENCY`.

## Giả định đã ghi rõ (đề không nói cụ thể)

1. **Amount không hợp lệ không thuộc enum reason**: số thập phân (`500.5`), chữ (`abc`), dấu gạch dưới (`1_000`), dấu phẩy ngăn cách nghìn (`1,000`) không phải "số nguyên không âm" nhưng danh mục reason không có mục tương ứng → map về `MISSING_AMOUNT` (đơn vị gần nhất: "thiếu số tiền dùng được"). Dữ liệu hiện tại không phát sinh trường hợp này.
2. **Chuẩn hoá trường văn bản**: trim khoảng trắng ở mọi cột; `status`/`currency` so sánh không phân biệt hoa/thường (`completed` ≡ `COMPLETED`). `order_id`/`customer_id` chỉ trim, giữ nguyên chữ hoa/thường.
3. **`+100` được chấp nhận** là số nguyên 100; `-100` bị loại `NEGATIVE_AMOUNT`.
4. **"Giữ dòng đầu" là tuyệt đối**: nếu dòng đầu của một `order_id` bị invalid (vd thiếu amount), các dòng sau của cùng `order_id` vẫn bị loại `DUPLICATE` và không thay thế bằng dòng sau (không tự điền dữ liệu thiếu).
5. **Số dòng là dòng vật lý trong tệp** (header = dòng 1). Dòng trống (chỉ có dấu phẩy/khoảng trắng) bị bỏ qua và không tính là dòng dữ liệu. Logic đánh số theo vị trí bắt đầu của record nên vẫn đúng nếu dữ liệu lớn có field chứa newline trong ngoặc kép.
6. **Encoding**: đọc UTF-8 (tự bỏ BOM nếu có).
7. Header thiếu cột bắt buộc → dừng với lỗi rõ ràng (schema validation), không âm thầm xử lý sai.

## Kết quả thực tế (trên `B01/orders.csv`)

| Chỉ số | Giá trị |
|---|---|
| Tổng dòng dữ liệu | 50 |
| Hợp lệ | **20** |
| Bị loại | **30** |
| Doanh thu VND | **10,146,100** |
| Khách doanh thu cao nhất | **C07 = 2,086,100 VND** |

Chi tiết bị loại: `STATUS` 22 — `DUPLICATE` 5 (dòng 18, 23, 29, 44, 47) — `MISSING_AMOUNT` 1 (dòng 4, O012) — `NEGATIVE_AMOUNT` 1 (dòng 48, O018 = −100) — `CURRENCY` 1 (dòng 50, O024 = EUR).

Lưu ý bẫy dữ liệu: C07 chỉ đứng đầu khi **quy đổi USD đúng** — đơn O006 `21 USD → 506,100 VND`. Nếu quên quy đổi, C02 (1,940,000) sẽ bị kết luận sai là khách top.

## Đối chiếu kết quả (reconciliation)

Script tự kiểm 7 bất biến sau khi chạy, tất cả PASS (xem `run_result.txt`):

1. `valid + excluded = tổng số dòng dữ liệu` (20 + 30 = 50)
2. Số dòng `clean.csv` = `summary.valid_orders`
3. Tổng cột `revenue_vnd` trong `clean.csv` = `summary.revenue_vnd`
4. Tổng `revenue_by_customer` = `summary.revenue_vnd`
5. Mọi `reason` thuộc danh mục cho phép
6. Mỗi dòng dữ liệu chỉ bị loại tối đa một lần
7. `order_id` trong `clean.csv` không trùng

Kiểm chứng độc lập: bộ test (`test_clean_orders.py`) tái tạo đúng kết quả trên dữ liệu thật (20/30/10,146,100/C07) kèm spot-check từng dòng bị loại; riêng số 22,120,142 trong báo cáo nháp được tái tạo đúng bằng "cộng thô cột amount" (xem dưới) — xác nhận được phương pháp sai của báo cáo gốc.

## Sai sót trong `report.txt` (báo cáo nháp)

1. **"số dòng = 50" sai ngữ nghĩa**: 50 là tổng số dòng dữ liệu, không phải số đơn hợp lệ. Số đúng = 20.
2. **"doanh thu = 22,120,142 VND (cộng trực tiếp cột amount)" sai phương pháp và sai số**: cộng thô toàn bộ cột amount — bao gồm cả đơn không COMPLETED, 5 dòng trùng lặp, số âm −100, và lấy USD/EUR theo mạo giá — đúng phải **10,146,100 VND** sau lọc trạng thái, khử trùng lặp, quy đổi USD và loại dòng không hợp lệ.
3. **"khách có doanh thu cao nhất là khách có lợi nhuận cao nhất" sai**: dữ liệu không có chi phí; doanh thu ≠ lợi nhuận. Khách doanh thu cao nhất là **C07 (2,086,100)** — và kể cả điều này cũng chỉ đúng khi đã quy đổi USD.
4. **"cấp toàn bộ ngân sách ưu đãi cho khách hàng đó" vô căn cứ**: quyết định phân bổ ngân sách cần thêm biên lợi nhuận, tần suất mua, giá trị vòng đời khách (LTV) và cân nhắc rủi ro tập trung doanh thu vào một khách.
5. **Không nêu phương pháp, tỷ giá, cách xử lý trùng/trạng thái** → con số không tái tạo được, không có bước đối chiếu.

## Có xác định được lợi nhuận và phân bổ ngân sách không?

**Không.** `orders.csv` chỉ có doanh thu theo đơn. Để tính lợi nhuận và phân bổ ngân sách cần thêm:

- Giá vốn hàng bán (COGS) theo đơn/sản phẩm, biên lợi nhuận theo danh mục.
- Khuyến mãi/chiết khấu thực tế đã áp dụng cho từng đơn.
- Phí giao hàng và phí thanh toán/cổng thanh toán.
- Số tiền hoàn thực tế của các đơn `REFUNDED` (hiện chỉ biết trạng thái, không biết mất bao nhiêu).
- Chi phí marketing/chi phí thu hút khách hàng (CAC) theo từng khách.
- Thời điểm mua hàng (recency/frequency) để phân tích RFM thay vì chỉ tổng doanh thu.

## Giới hạn

- Kết quả phụ thuộc tỷ giá cố định 24,100 VND/USD theo đề; thực tế cần tỷ giá theo ngày giao dịch.
- Duplicate được đề giả định giống hệt nhau; logic vẫn đúng khi bản sao khác nội dung (giữ dòng đầu bất kể).
- Đọc streaming từng dòng với độ phức tạo O(n); bước tổng hợp in-memory vì khử trùng lặp buộc phải giữ set `order_id` đã gặp — bộ nhớ tăng tuyến tính theo số dòng, vẫn dùng ổn cho tập dữ liệu lớn hơn nhiều so với 50 dòng hiện có.
- Output CSV giữ nguyên giá trị `order_id`/`customer_id` từ input (theo yêu cầu không sửa dữ liệu); nếu dữ liệu chứa ô bắt đầu bằng `=`, `+`, `-`, `@`, Excel có thể evaluate như formula khi mở file kết quả (CSV injection) — lưu ý khi mở outputs bằng spreadsheet.
