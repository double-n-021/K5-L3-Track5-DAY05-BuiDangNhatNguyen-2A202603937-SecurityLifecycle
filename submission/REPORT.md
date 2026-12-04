# Báo cáo công bố orders

Trả lời năm câu R7 bằng kết quả của chính lần chạy đã nộp. Mỗi câu 3–6 câu văn, toàn báo cáo tối đa 2 trang. Nêu số đo hoặc ID, đường dẫn và cơ chế tạo kết quả.

Giữ các tiêu đề và viết câu trả lời ngay dưới dòng nguồn số liệu.

## R1 · Chất lượng và đối soát

Trên dữ liệu tích hợp, từng chiều có bao nhiêu đơn vị lỗi và action nào được áp dụng? Rule nào dùng `WARN` thay cho `HOLD`, và điều gì xảy ra nếu đổi mức? Vì sao Gold so theo nhóm? Dẫn chênh lệch O-1042.

Nguồn số liệu: `results/quality.json` (khóa `integration`), `results/integration.json`, `results/gate.json` (`hold.order_diffs`).

Trên tập tích hợp gồm `4.262` envelope (`results/integration.json`, `results/quality.json`), sáu chiều chất lượng ghi nhận: `Q01` lỗi `32/4.054` (`HOLD`), `Q02` lỗi `8/2.000` (`HOLD`), `Q03` lỗi `9/4.252` (`QUARANTINE`), `Q04` lỗi `27/4.252` (`QUARANTINE`), `Q05` lỗi `162/4.090` (`WARN`), và `Q06` lỗi `60/4.252` đạt `98,59%` (`PASS` vì đạt ngưỡng `>= 95%`, kèm `late_receipt_notice = WARN`). `Q05` và `Q06` dùng `WARN` thay cho `HOLD` vì replay trùng khóa và bản tin đến muộn thuộc nhiễu vận hành và được Silver khử trùng an toàn; nếu đổi lên `HOLD`, toàn bộ lô tích hợp (với `150` bản ghi replay) sẽ bị chặn công bố liên tục. Gold đối soát theo nhóm `(cutoff_utc, order_date_utc, region, currency)` thay vì tổng tiền toàn lô để ngăn sai lệch dương ở một nhóm bù trừ với sai lệch âm ở nhóm khác. Trong `results/gate.json` (`hold.order_diffs`), ứng viên ngây thơ cộng lặp `O-1042` thành `480.000` VND trong khi Silver giữ đúng `240.000` VND, nên cổng đối soát trả `HOLD` (`GROUP_MISMATCH`) và giữ nguyên con trỏ `gold-prev`.

## R2 · Nguồn đối chứng

Chỉ ra một đơn cụ thể bị Q01 bắt nhưng qua Q04. Vì sao validity chưa đủ để bảo đảm accuracy và hệ thật cần nguồn đối chứng gì?

Nguồn số liệu: `results/quarantine.jsonl` (dòng `rule_id` = `Q01`), `data/integration/order_events.jsonl` (đọc dòng theo `raw_ref`), `data/integration/payments_ledger.csv`.

Trong `results/quarantine.jsonl`, dòng `Q01` (`code = ACCURACY_MISMATCH`, `ingest_id = orders:0:816`, `raw_ref = order_events.jsonl#L817`, `run_id = ecdb7c50-584e-5ea2-90b8-f0f0f1323726`) ghi nhận đơn `O-00141` (`source_seq = 2`, `customer_id = C-0141`, `status = paid`, `amount_vnd = 261500`). Bản ghi này vượt qua `Q04` (validity) vì `amount_vnd = 261500` là số nguyên không âm và `status = paid` hợp lệ trong tập enum, nhưng bị `Q01` bắt do lệch `500` VND so với giá trị `261000` VND tại khóa `(O-00141, 2)` trong `data/integration/payments_ledger.csv`. Điều này cho thấy validity chỉ kiểm tra kiểu, định dạng và miền giá trị cục bộ trên từng bản ghi chứ không phát hiện được sai lệch nghiệp vụ so với thực tế giao dịch. Trong hệ thống thật, pipeline cần đối chứng với các system of record độc lập như sổ cái thanh toán hoặc đối soát cổng thanh toán/ngân hàng (đối chiếu số tiền) và hệ thống giao nhận tại `cutoff_utc` (đối chiếu trạng thái).

## R3 · Hợp đồng và RACI

Giải thích ba kết quả bằng reason trong JUnit. Đề xuất version, thời gian giữ song song hai cột và người duyệt khi đổi `status` sang `order_status`. Ghi một dòng RACI từ ownership, có đúng một A. Nếu làm S2, đối chiếu với datacontract-cli.

Nguồn số liệu: `results/ci/results.xml`, `results/ci/summary.json`, `contracts/ownership.yaml`.

Theo `results/ci/results.xml` và `results/ci/summary.json`, ba ca kiểm CI cho kết quả: `minor_rename` bị `BLOCK` (`BREAKING_REQUIRES_MAJOR`, `fixture_check = SKIPPED`) do đổi `status` thành `order_status` sinh ra đồng thời `REMOVE` và `ADD` nhưng chỉ tăng minor; `major_unapproved` bị `BLOCK` (`MISSING_CONSUMER_APPROVAL`, `SKIPPED`) do thiếu phê duyệt gắn đúng SHA-256 tệp candidate của đủ ba consumer bắt buộc; còn `major_approved` đạt `PASS` (`MIGRATION_VERIFIED`, `PASS`) khi tăng major, đủ phê duyệt hợp lệ và qua fixture. Để đổi `status` sang `order_status` an toàn, cần nâng hợp đồng từ `1.4.0` lên `2.0.0`, duy trì song song hai cột qua ánh xạ migration tối thiểu 14–30 ngày để các consumer chuyển đổi, và yêu cầu `orders_owner` ký duyệt sau khi tham vấn `revenue_dashboard`, `cancel_training_set` và `orders_agent`. Bảng RACI trong `contracts/ownership.yaml` quy định đúng một vai trò chịu trách nhiệm giải trình cho thay đổi hợp đồng: `orders_owner: A`, `orders_steward: R`, `platform_custodian: R`, `privacy_officer: C` (cùng ba consumer giữ `C`).

## R4 · Lineage và độ phủ

Nêu run ID thật của `normalize_orders` và đường tới `serving.orders_agent/order_status`. Coverage 2/3 cho phép kết luận gì về view và cần sự kiện nào để xác nhận?

Nguồn số liệu: `results/lineage/deck/events.jsonl`, `results/lineage/deck/impact.json`, `results/lineage/full/impact.json`.

Trong `results/lineage/deck/events.jsonl`, lần chạy `normalize_orders` mang `runId = 7924f02e-8cad-5692-bb04-7b3993fccb16` với input `bronze.order_events` gắn facet `datasetVersion = delta:14`. Đường truyền cột tới view đích trong `results/lineage/deck/impact.json` đi qua `source.orders/status` -> `bronze.order_events/after.status` -> `silver.orders/status` -> `serving.orders_agent/order_status`. Độ phủ `coverage = 2/3` ở ca `deck` xác nhận chắc chắn tác động từ Bronze (`from_bronze["serving.orders_agent/order_status"] = CONFIRMED_IMPACT`), nhưng từ `source.orders/status` mới chỉ kết luận được `POSSIBLE_IMPACT` vì cạnh đầu tiên chưa có sự kiện quan sát. Để nâng thành `CONFIRMED_IMPACT` với độ phủ `3/3` như trong `results/lineage/full/impact.json`, cần bổ sung cặp RunEvent `START` và `COMPLETE` của job `ingest_orders` có facet `columnLineage` ánh xạ `source.orders/status` sang `bronze.order_events/after.status`.

## R5 · Quyền đọc và lưu giữ

Đối chiếu một allow và một deny theo request ID. Nêu một ca detector báo nhầm hoặc bỏ sót, hoặc ghi rõ kết quả quan sát nếu không có lỗi. Nhãn hợp đồng bảo vệ gì khi detector bỏ sót? Dựa trên Luật 91/2025/QH15 và Nghị định 356/2025/NĐ-CP, trường nào cần bảo vệ, view đáp ứng đến đâu và đề xuất giữ quarantine bao lâu? Dẫn điều khoản theo [LEGAL_NOTES](../docs/LEGAL_NOTES.md).

Nguồn số liệu: `results/audit.jsonl`, `results/access.json`, `results/pii.json` (`errors`), `docs/LEGAL_NOTES.md`.

Theo `results/audit.jsonl` và `results/access.json`, yêu cầu `req-01` (`agent_north`, `read`, `orders_agent`, vùng `NORTH`) được `ALLOW` với `reason = ALLOW_REGION`, chạy đúng `1` lượt SQL trả về đơn `O-1042` đã che `masked_email = n***@orders.invalid` và `[PHONE]` trong `delivery_note`; ngược lại `req-03` (`agent_north` yêu cầu vùng `SOUTH`) bị `DENY` (`REGION_DENIED`) với `0` lượt SQL và `row_count = 0`. Trên tập kiểm công khai (`results/pii.json`), detector đạt `precision = 1.0`, `recall = 1.0` (`tp = 78`, `fp = 0`, `fn = 0`, `errors = []`); ngay cả khi detector bỏ sót PII tự do, nhãn `restricted`/`internal` trong `contracts/customers.odcs.yaml` kết hợp projection thu hẹp của view `serving.orders_agent` và lọc vùng tại PDP vẫn chặn agent đọc bảng gốc. Căn cứ Luật 91/2025/QH15 (Điều 2 khoản 1, 11; Điều 3 khoản 2–4; Điều 14 khoản 1, 3) và Nghị định 356/2025/NĐ-CP (Điều 3 khoản 1, 7, 11; Điều 9 khoản 2 điểm b–c), các trường `full_name`, `email`, `phone`, `national_id` cùng `customer_id` (khả năng liên kết cá nhân) cần bảo vệ; view `serving.orders_agent` bỏ cột định danh trực tiếp, che email, thay span ghi chú và lọc vùng, song dữ liệu đã che kèm `order_id` vẫn là dữ liệu giả danh có khả năng liên kết nên vẫn buộc kiểm quyền và ghi audit. Theo `docs/LEGAL_NOTES.md`, dữ liệu `quarantine` nên giữ tối đa 30 ngày để đối soát/phát lại rồi xóa hủy an toàn khi hết mục đích, trừ trường hợp có legal hold phê duyệt hoặc hồ sơ vi phạm (giữ tối thiểu 5 năm theo Điều 29 Nghị định 356/2025/NĐ-CP).
