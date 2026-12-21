# R8 – Hiệu năng bước tính vùng phục vụ

Máy: Apple M3 Pro, macOS-27.3-arm64-arm-64bit. Python 3.12.16, NumPy 2.5.5, SciPy 1.18.1. Seed 20260401.

## Trước và sau (40 trạm, R = 180 giây)

| phiên bản | ms, trung vị | tăng tốc |
| --- | --- | --- |
| Trước: Dijkstra đầy đủ, mảng NumPy | 1,904.8 (IQR 43.6) | 1× |
| + cắt bán kính R | 89.7 (IQR 0.1) | 21.2× |
| + danh sách kề, gom ô theo nút đường | 41.0 (IQR 4.2) | 46× |

Cả ba phiên bản cho tập phủ trùng khớp từng phần tử.

### cProfile trước tối ưu

```
   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
        1    1.638    1.638    2.311    2.311 benchmarks/bench_r8_routing_perf.py:20(naive)
  2100750    0.512    0.000    0.512    0.000 {built-in method _heapq.heappop}
  2100710    0.153    0.000    0.153    0.000 {built-in method _heapq.heappush}
        1    0.005    0.005    0.005    0.005 {method 'argsort' of 'numpy.ndarray' objects}
        2    0.000    0.000    0.000    0.000 .venv/lib/python3.12/site-packages/numpy/lib/_function_base_impl.py:1414(diff)
        1    0.000    0.000    0.006    0.006 core/src/covercity_core/models.py:62(reverse)
```

### cProfile sau tối ưu

```
   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
       40    0.017    0.000    0.032    0.001 core/src/covercity_core/routing.py:38(distances)
        1    0.011    0.011    0.012    0.012 core/src/covercity_core/routing.py:32(__init__)
    48367    0.007    0.000    0.007    0.000 {built-in method _heapq.heappop}
        1    0.005    0.005    0.005    0.005 {method 'argsort' of 'numpy.ndarray' objects}
    84617    0.005    0.000    0.005    0.000 {method 'get' of 'dict' objects}
    48327    0.003    0.000    0.003    0.000 {built-in method _heapq.heappush}
```

## Hai chiều tính (T4)

306 nút đường có trạm, 5,070 nút đường có ô nhu cầu.

| R (giây) | từ trạm, ms | từ nhu cầu, ms | nhu cầu / trạm |
| --- | --- | --- | --- |
| 60 | 30.2 (IQR 2.1) | 172.7 (IQR 2.6) | 5.7 |
| 180 | 197.6 (IQR 17.0) | 2,246.0 (IQR 80.6) | 11.4 |
| 300 | 861.6 (IQR 303.7) | 11,575.8 (IQR 1,524.8) | 13.4 |

Khi chỉ còn 30 nút nhu cầu (ít hơn 306 nút trạm), từ trạm mất 158.0 (IQR 2.9) ms còn từ nhu cầu mất 28.8 (IQR 2.7) ms.
