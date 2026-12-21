#!/usr/bin/env bash
# Tải dữ liệu gốc. Lỗi mạng không ảnh hưởng phần mềm: data/caugiay đã đóng gói sẵn.
set -euo pipefail
OUT="${1:-raw}"; mkdir -p "$OUT"
get() { curl -fL --retry 4 --retry-delay 5 -C - -o "$OUT/$1" "$2" || { echo "Không tải được $2. Vẫn dùng được bộ dữ liệu đóng gói trong data/caugiay." >&2; exit 1; }; }
get vietnam.osm.pbf https://download.geofabrik.de/asia/vietnam-latest.osm.pbf
get pop2025.tif https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2025/VNM/v1/100m/constrained/vnm_pop_2025_CN_100m_R2025A_v1.tif
