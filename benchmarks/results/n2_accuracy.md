# N2 – Đối chứng chính xác

Máy: Apple M3 Pro, macOS-27.3-arm64-arm-64bit. Python 3.12.16, NumPy 2.5.5, SciPy 1.18.1. Seed 20260401.

200 bộ dữ liệu ngẫu nhiên hình học, |J| từ 8 đến 14, |I| = 120; mỗi bộ thử 4 cấu hình.

Trùng với vét cạn: MILP 800/800, nhánh cận 800/800 (sai số tương đối lớn nhất 0.0e+00, ngưỡng 1e-6).

## Tỷ số tham lam / tối ưu

| thuật toán | nhỏ nhất | trung vị | IQR | đạt tối ưu | cận lý thuyết |
| --- | --- | --- | --- | --- | --- |
| budget | 0.6776 | 1.0000 | 0.0196 | 113/200 | 0.393 |
| budget+seed3 | 0.9929 | 1.0000 | 0.0000 | 199/200 | 0.632 |
| cardinality | 0.9292 | 1.0000 | 0.0000 | 176/200 | 0.632 |
| robust | 0.9288 | 1.0000 | 0.0000 | 187/200 | không có |

Các tỷ số này chỉ mô tả phân phối sinh dữ liệu ở trên, không phải bảo đảm cho mọi dữ liệu.
