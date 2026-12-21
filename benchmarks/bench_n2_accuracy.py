"""N2: đối chứng MILP/nhánh cận với vét cạn; phân bố tỷ số tham lam/tối ưu."""
import numpy as np
from common import SEED, SMOKE, stats, table, write

from covercity_core import CoverageInstance, SolverConfig
from covercity_core.coverage import branch_and_bound, enumerate_all, greedy_budget, greedy_cardinality, greedy_robust
from covercity_core.milp import solve_milp

rng = np.random.default_rng(SEED)
N = 12 if SMOKE else 200


def geometric(nj: int, ni: int = 120) -> CoverageInstance:
    """Ô và trạm rải đều trên hình vuông; trạm phủ theo khoảng cách Euclid."""
    cells, st = rng.random((ni, 2)), rng.random((nj, 2))
    d = np.linalg.norm(cells[:, None] - st[None], axis=2)
    base = rng.pareto(2.0, ni) + 0.1
    w = base * rng.uniform(0.3, 1.7, (3, ni))
    return CoverageInstance.build([np.nonzero(d[:, j] <= rng.uniform(0.12, 0.3))[0].tolist() for j in range(nj)],
                                  w, rng.integers(2, 12, nj).astype(float))


agree = {"milp": 0, "branch_and_bound": 0}
worst = 0.0
ratios: dict[str, list[float]] = {"budget": [], "budget+seed3": [], "cardinality": [], "robust": []}
total = 0
for k in range(N):
    inst = geometric(int(rng.integers(8, 15)) if not SMOKE else 9)
    b = float(rng.uniform(0.2, 0.5) * inst.costs.sum())
    nom, rob = SolverConfig(b), SolverConfig(b, mode="robust")
    card = SolverConfig(1e9, max_stations=int(rng.integers(2, 6)))
    extra = SolverConfig(b, mode="robust", overlap_penalty=float(rng.uniform(1, 20)), double_bonus=0.4)
    opt = {}
    for key, cfg in (("nom", nom), ("rob", rob), ("card", card), ("extra", extra)):
        opt[key] = enumerate_all(inst, cfg).objective
        total += 1
        for name, solver in (("milp", solve_milp), ("branch_and_bound", branch_and_bound)):
            err = abs(solver(inst, cfg).objective - opt[key]) / max(1.0, abs(opt[key]))
            worst = max(worst, err)
            agree[name] += err <= 1e-6
    ratios["budget"].append(greedy_budget(inst, nom).objective / opt["nom"])
    ratios["budget+seed3"].append(greedy_budget(inst, nom, 3).objective / opt["nom"])
    ratios["cardinality"].append(greedy_cardinality(inst, card).objective / opt["card"])
    ratios["robust"].append(greedy_robust(inst, rob).objective / opt["rob"])

bound = {"budget": 1 - np.exp(-0.5), "budget+seed3": 1 - np.exp(-1), "cardinality": 1 - np.exp(-1), "robust": None}
rows = [[k, f"{min(v):.4f}", f"{stats(v)['median']:.4f}", f"{stats(v)['iqr']:.4f}", f"{sum(x > 1 - 1e-9 for x in v)}/{len(v)}",
         "không có" if bound[k] is None else f"{bound[k]:.3f}"] for k, v in ratios.items()]
write("n2_accuracy", "N2 – Đối chứng chính xác", {
    "instances": N, "comparisons": total, "agree": agree, "max_relative_error": worst,
    "ratios": {k: {**stats(v), "min": min(v), "values": v} for k, v in ratios.items()}},
    [f"{N} bộ dữ liệu ngẫu nhiên hình học, |J| từ 8 đến 14, |I| = 120; mỗi bộ thử 4 cấu hình.",
     f"Trùng với vét cạn: MILP {agree['milp']}/{total}, nhánh cận {agree['branch_and_bound']}/{total} "
     f"(sai số tương đối lớn nhất {worst:.1e}, ngưỡng 1e-6).",
     "## Tỷ số tham lam / tối ưu", table(["thuật toán", "nhỏ nhất", "trung vị", "IQR", "đạt tối ưu", "cận lý thuyết"], rows),
     "Các tỷ số này chỉ mô tả phân phối sinh dữ liệu ở trên, không phải bảo đảm cho mọi dữ liệu."])
assert agree["milp"] == agree["branch_and_bound"] == total, "MILP hoặc nhánh cận lệch vét cạn"
