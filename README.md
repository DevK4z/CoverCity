# CoverCity

**Dùng thử: https://devk4z.github.io/CoverCity/**

Chọn vị trí đặt trạm dịch vụ đô thị sao cho nhiều người tới được một trạm trong thời gian $R$ nhất, dưới ngân sách $B$, kể cả khi nhu cầu thay đổi theo kịch bản. Ca nghiên cứu là **trạm sạc xe điện ở khu vực quận Cầu Giấy cũ, Hà Nội**: 6.180 ô nhu cầu, 318 vị trí ứng viên, mạng đường 50.938 nút.

Đề tài 40, học phần Toán rời rạc, Trường Đại học Việt Nhật, ĐHQGHN.

## Chạy nhanh

Cần Python ≥ 3.11 và Node ≥ 22.

```bash
./run.sh            # cài đặt lần đầu, build giao diện, mở http://localhost:8000
```

Hoặc bằng Docker: `docker build -f api/Dockerfile -t covercity . && docker run -p 8000:8000 covercity`.

Dữ liệu đã đóng gói sẵn. Khi không có mạng, bản đồ chỉ thiếu ảnh nền OpenStreetMap; các chức năng khác vẫn chạy. Tài liệu API ở `/docs`. Muốn thử nạp khu vực khác, dùng `data/examples/khu-vuc-mau.json`.

## Triển khai

**GitHub Pages (đang dùng).** Không có máy chủ: `pages.yml` đóng gói `core/` và `api/` rồi chạy nguyên mã Python đó trong Web Worker bằng [Pyodide](https://pyodide.org). `api/tests/test_local.py` kiểm tra lối gọi này trùng REST API. Khu vực tự nạp không rời khỏi máy người dùng. Lần mở đầu cần tải Python, NumPy, SciPy từ jsDelivr; xuất PDF tải thêm ReportLab từ PyPI.

**Render (tùy chọn, có máy chủ).** [`render.yaml`](render.yaml) chạy toàn bộ ứng dụng trên gói miễn phí của Render: **New → Blueprint**, chọn repo này, **Apply**. Mỗi lần push lên `main`, bản mới được triển khai sau khi CI xanh.

Máy chủ giải tối đa hai bài cùng lúc, quá tải thì trả mã 503. Khu vực tự nạp chỉ mở được bằng mã ngẫu nhiên của nó, và mất khi máy chủ khởi động lại. Đã thử với 512 MB RAM và 0,5 CPU: bộ nhớ khoảng 300 MB, MILP chậm hơn rõ rệt.

## Kết quả chính

Với $R$ = 3 phút, phần nhu cầu được phủ ở **kịch bản tồi nhất** (MILP, mọi nghiệm đều được chứng nhận tối ưu với gap ≤ 0,01%):

| Ngân sách | Số trạm | Nghiệm danh định | Nghiệm bền vững | Cái giá ở ngày thường |
| --- | --- | --- | --- | --- |
| 40 | 5 | 51,35% | 51,45% | −2,33 điểm |
| 60 | 8 | 62,60% | 65,86% | −0,56 điểm |
| 80 | 10 | 73,07% | 74,48% | −1,02 điểm |
| 100 | 12 | 80,43% | 81,41% | −1,60 điểm |

- **Bền vững có lợi, nhưng tùy ngân sách.** Lợi nhất ở $B$ = 60 (+3,26 điểm, đổi lấy 0,56 điểm ngày thường); ở $B$ = 40 gần như không đáng (+0,10 điểm, mất 2,33 điểm).
- **Tham lam đủ nhanh để tương tác.** Đạt 96–99,8% giá trị tối ưu trong dưới 0,1 giây; MILP mất từ 0,6 đến 67 giây.
- **Mất một trạm.** Với 12 trạm, mất trạm trọng yếu nhất làm mục tiêu giảm 16,1%; trung vị là 6,0%.

- **Độ chính xác (N2).** MILP và nhánh cận tự cài trùng vét cạn ở 800/800 phép thử. Tham lam có ngân sách đạt trung vị 1,00 và tệ nhất 0,68 lần tối ưu trên 200 bộ dữ liệu; cận lý thuyết là 0,393.
- **Hiệu năng (R8).** Cắt bán kính và đổi cấu trúc dữ liệu làm bước tính vùng phục vụ nhanh hơn 46 lần (1.905 ms xuống 41 ms cho 40 trạm) với kết quả trùng khớp.
- **Kiểm thử (R3).** Độ phủ của lõi trên 99% (đã tính nhánh). Mutation testing trên `coverage.py`: phát hiện **894/995 mutant (89,8%)**.

Số liệu đầy đủ, cấu hình máy, trung vị và IQR nằm trong [`benchmarks/results/`](benchmarks/results/). Các kết quả này chỉ có giá trị trong phạm vi nêu ở [phần M5](docs/chung-minh.md#m5-phạm-vi-kết-luận): chi phí trạm, tốc độ đường và trọng số kịch bản là **giả định**, xem [`data/SOURCES.md`](data/SOURCES.md).

## Cấu trúc

| Thư mục | Nội dung |
| --- | --- |
| `core/` | Thư viện lõi: Dijkstra có giới hạn, tham lam, nhánh cận, MILP, phân tích |
| `api/` | Dịch vụ FastAPI, xuất PDF/CSV, Dockerfile |
| `frontend/` | React, TypeScript, Leaflet |
| `lean/` | Chứng minh hình thức Lean 4, không cần Mathlib |
| `docs/chung-minh.md` | Chứng minh T1–T4 và phạm vi kết luận |
| `benchmarks/` | Thực nghiệm N1, N2, R8 |
| `data/` | Bộ dữ liệu đóng gói và nguồn gốc |

## Đối chiếu yêu cầu

| Mã | Nơi đáp ứng |
| --- | --- |
| F1, F2 | Chọn/nạp khu vực, vùng phục vụ và isochrone: `routing.py`, bản đồ |
| F3 | Tô ô đã phủ, phủ kép, chưa phục vụ |
| F4 | Tab “Kịch bản”: `compare_nominal_robust` |
| F5 | Tab “Ngân sách”, nút “Xuất báo cáo PDF”: `report.py` |
| T1–T4 | `docs/chung-minh.md` |
| N1, N2 | `bench_n1_district.py`, `bench_n2_accuracy.py` |
| N3, M5 | Mục M5 trong tài liệu chứng minh; hiện trong giao diện và PDF |
| M1, M3 | Mục 0 và T3 của tài liệu chứng minh |
| M2 | `core/tests/test_properties.py` |
| M4 | `SolveResult` trong `models.py`; LB luôn được tính lại độc lập với bộ giải |
| M6 | `lean/`, 0 `sorry` |
| R1 | Lõi tự cài; `scripts/check_rules.py` cấm thư viện đồ thị. HiGHS chỉ dùng để giải MILP |
| R2, R4 | Ba lớp `core/`, `api/`, `frontend/`; mypy strict và `tsc` |
| R3, R8, R9 | `core/tests/`, `bench_r8_routing_perf.py`, `.github/workflows/ci.yml` |
| R5 | `data/SOURCES.md` |
| R6, R7 | Dữ liệu hỏng trả lỗi có thông báo (`io.py`, API 422); `run.sh`, Docker |
| Mở rộng | Đánh giá mất một trạm: `outage_impact` |

## Kiểm thử và tái lập

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e "./core[dev]" -e "./api[dev]"

(cd core && pytest --cov --cov-fail-under=85 && mypy)
(cd api && pytest && mypy)
(cd lean && lake build)                  # in tiên đề của từng định lý
python scripts/check_rules.py
./benchmarks/run_all.sh                  # khoảng 10 phút; thêm --smoke để chạy nhanh
```

Mutation testing:

```bash
cd core && mutmut run --max-children 5
python ../scripts/recheck_timeouts.py ket-qua.json
```

Bước thứ hai là cần thiết. Mutmut ghi 115 mutant là “timeout”, nhưng chạy lại cho thấy đa số thật ra **sống sót**: chúng phải chạy hết bộ test nên vượt giới hạn thời gian. Tính cả nhóm này là “đã phát hiện” sẽ cho con số sai là 99,8%. Phần lớn mutant còn sống khác bản gốc ở kiểu dữ liệu, thứ tự duyệt hoặc dấu bằng đúng tại ngưỡng dung sai; danh sách ở `benchmarks/results/mutation_coverage.json`.

## Hạn chế đã biết

- Tham lam có gap tự báo cáo lớn (23–33% trong bảng N1) vì cận trên của nó lỏng; dùng MILP khi cần chứng nhận.
- MILP có phủ kép bắt buộc hoặc phạt chồng lấn lớn có thể chạy hết giới hạn thời gian: sau 120 giây còn gap 0,8% ($\rho$ = 20%) và 6,2% ($\lambda$ = 50.000). Khi đó kết quả ghi rõ “chưa chứng nhận tối ưu” kèm gap.
- Nhánh cận tự cài chỉ thực tế ở khu vực nhỏ.
- Chưa làm mô hình $p$-median (mục mở rộng tùy chọn).
