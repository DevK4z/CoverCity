#!/usr/bin/env bash
# Chạy lại toàn bộ thực nghiệm. Thêm --smoke để kiểm tra nhanh (dùng trong CI).
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python}"
for f in bench_n2_accuracy.py bench_r8_routing_perf.py bench_n1_district.py; do "$PY" "$f" "$@"; done
