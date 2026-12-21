# R8 – Hiệu năng bước tính vùng phục vụ

Máy: Apple M3 Pro, macOS-27.3-arm64-arm-64bit. Python 3.12.16, NumPy 2.5.5, SciPy 1.18.1. Seed 20260401.

## Trước và sau (40 trạm, R = 180 giây)

| phiên bản | ms, trung vị | tăng tốc |
| --- | --- | --- |
| Trước: Dijkstra đầy đủ, mảng NumPy | 1,851.2 (IQR 25.7) | 1× |
| + cắt bán kính R | 89.6 (IQR 0.3) | 20.7× |
| + danh sách kề, gom ô theo nút đường | 38.6 (IQR 3.2) | 48× |

Cả ba phiên bản cho tập phủ trùng khớp từng phần tử.

### cProfile trước tối ưu

```
   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
        1    1.684    1.684    2.370    2.370 benchmarks/bench_r8_routing_perf.py:20(naive)
  2100750    0.523    0.000    0.523    0.000 {built-in method _heapq.heappop}
  2100710    0.156    0.000    0.156    0.000 {built-in method _heapq.heappush}
        1    0.005    0.005    0.005    0.005 {method 'argsort' of 'numpy.ndarray' objects}
        1    0.000    0.000    0.006    0.006 core/src/covercity_core/models.py:62(reverse)
       40    0.000    0.000    0.000    0.000 {built-in method numpy.array}
```

### cProfile sau tối ưu

```
   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
       40    0.017    0.000    0.032    0.001 core/src/covercity_core/routing.py:38(distances)
        1    0.010    0.010    0.012    0.012 core/src/covercity_core/routing.py:32(__init__)
    48367    0.007    0.000    0.007    0.000 {built-in method _heapq.heappop}
        1    0.005    0.005    0.005    0.005 {method 'argsort' of 'numpy.ndarray' objects}
    84617    0.005    0.000    0.005    0.000 {method 'get' of 'dict' objects}
    48327    0.003    0.000    0.003    0.000 {built-in method _heapq.heappush}
```

## Hai chiều tính (T4)

306 nút đường có trạm, 5,070 nút đường có ô nhu cầu.

| R (giây) | từ trạm, ms | từ nhu cầu, ms | nhu cầu / trạm |
| --- | --- | --- | --- |
| 60 | 29.5 (IQR 2.3) | 169.4 (IQR 1.7) | 5.7 |
| 180 | 184.1 (IQR 3.0) | 2,248.1 (IQR 25.4) | 12.2 |
| 300 | 729.0 (IQR 14.8) | 9,830.7 (IQR 360.5) | 13.5 |

Khi chỉ còn 30 nút nhu cầu (ít hơn 306 nút trạm), từ trạm mất 162.0 (IQR 2.1) ms còn từ nhu cầu mất 30.1 (IQR 2.4) ms.
