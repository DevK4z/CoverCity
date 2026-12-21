# Nguồn dữ liệu

Ngày truy cập của mọi nguồn: **21/12/2026**.

| Dữ liệu | Nguồn | Giấy phép | Phiên bản |
| --- | --- | --- | --- |
| Mạng đường, điểm công cộng, ranh giới phường | [OpenStreetMap](https://www.openstreetmap.org/copyright), bản trích Việt Nam của [Geofabrik](https://download.geofabrik.de/asia/vietnam.html) | [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) | `vietnam-261220.osm.pbf` |
| Dân số dạng lưới 100 m, năm 2025, constrained | [WorldPop](https://www.worldpop.org) R2025A | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | `vnm_pop_2025_CN_100m_R2025A_v1.tif` |

SHA-256 của tệp gốc:

```
1ae6ec75ef57335f0f4115c0d43e47e2a0c4c6e5f445f5958905c7729a384033  vietnam-261220.osm.pbf
21f403884d5a2d3a0961f75ef66dea51c43fcc9e2e99d4e43cbcceafd6774540  vnm_pop_2025_CN_100m_R2025A_v1.tif
```

Ghi công bắt buộc: © OpenStreetMap contributors; WorldPop (CC BY 4.0). `network.npz`, `candidates.csv` và `boundary.geojson` là cơ sở dữ liệu dẫn xuất từ OSM nên được phân phối theo ODbL. Font DejaVu trong `api/` có giấy phép riêng đi kèm (`LICENSE_DEJAVU`).

## Địa bàn

Từ 01/07/2025 Hà Nội không còn cấp quận (Nghị quyết 1656/NQ-UBTVQH15 sắp xếp lại các phường, xã). Bộ dữ liệu lấy hợp của ba phường **Cầu Giấy, Nghĩa Đô, Yên Hòa** (quan hệ OSM 19335053, 19335054, 19335052), rộng 12,53 km². Vùng này **xấp xỉ** chứ không trùng quận Cầu Giấy cũ: các phường mới nhận thêm một phần của Mỹ Đình 1, Mỹ Đình 2, Cổ Nhuế 1, Xuân La, Xuân Tảo.

## Các bước xử lý (`scripts/build_dataset.py`)

1. **Mạng đường.** Lấy mọi đường xe chạy được trong khung bao cộng 1,5 km, để đường ngoài ranh giới vẫn dùng được. Tôn trọng đường một chiều, giữ thành phần liên thông mạnh lớn nhất: 50.938 nút, 100.857 cung.
2. **Ô nhu cầu.** 1.545 pixel WorldPop có dân, chia 2×2 thành **6.180 ô** khoảng 50 m, dân số chia đều. Tổng 294.106 người.
3. **Ứng viên.** **318 vị trí** từ OSM thuộc 14 loại, bỏ điểm cùng loại cách nhau dưới 40 m.

## Giả định của mô hình (không phải dữ liệu đo)

| Giả định | Giá trị | Nơi khai báo |
| --- | --- | --- |
| Tốc độ theo cấp đường | 12–60 km/h, tĩnh | `speed_kmh` trong `meta.json` |
| Tốc độ tiếp cận từ ô/trạm tới đường | 10 km/h | `access_kmh` |
| Chi phí trạm | điểm cơ sở 5–12 theo loại, cộng 0–4 theo mật độ dân quanh đó; **đơn vị tương đối, không phải tiền** | `base_cost` |
| Kịch bản | giữ nguyên tổng nhu cầu, chuyển 35% (ngày thường), 35% (cuối tuần), 45% (giờ cao điểm) theo mật độ điểm hút, nhân Gauss 300 m | `scenario_alpha`, `kernel_m` |

Các trạm sạc có sẵn trong OSM được coi là vị trí ứng viên như mọi loại khác, không được tính là đã phục vụ. Độ đầy đủ của điểm OSM chưa được kiểm tra ngoài thực địa.

## Dựng lại

Kết quả đã đóng gói trong `data/caugiay/` nên không cần mạng để chạy phần mềm. Muốn cập nhật:

```bash
pip install osmium rasterio shapely scipy
./scripts/fetch_raw.sh raw/          # khoảng 410 MB
python scripts/build_dataset.py --pbf raw/vietnam.osm.pbf --pop raw/pop2025.tif
```

Geofabrik chỉ giữ bản theo ngày trong thời gian ngắn; dùng bản mới hơn sẽ cho số liệu khác đôi chút.
