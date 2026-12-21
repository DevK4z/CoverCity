"""N1: ca nghiên cứu khu vực quận Cầu Giấy cũ."""
from dataclasses import replace

from common import DATA, SMOKE, ms, stats, table, timed, write

from covercity_core import SolverConfig
from covercity_core.analysis import (budget_curve, compare_nominal_robust, coverage_fractions, outage_impact, solve)
from covercity_core.coverage import evaluate
from covercity_core.io import load_dataset
from covercity_core.routing import build_instance

ds = load_dataset(DATA)
names = [ds.meta["scenarios"][s] for s in ds.grid.scenarios]
R = 180.0
LIMIT = 5.0 if SMOKE else 120.0
REP = 2 if SMOKE else 9
inst = build_instance(ds, R)
total = float(inst.weights[0].sum())


def pct(v):
    return "–" if v is None else f"{100 * v:.2f}%"


def row(r):
    return [len(r.selected_stations), f"{r.total_cost:.0f}", r.status, *(
        "–" if v is None else f"{v:,.0f}" for v in (r.lb, r.ub)), pct(r.gap), f"{r.runtime_ms:,.0f}"]


HEAD = ["trạm", "chi phí", "trạng thái", "LB", "UB", "gap", "ms"]
data = {"n_cells": len(ds.grid), "n_candidates": len(ds.candidates), "radius_s": R, "time_limit_s": LIMIT}
sections = [f"|I| = {len(ds.grid):,}, |J| = {len(ds.candidates)}, mạng đường {ds.network.n_nodes:,} nút và "
            f"{len(ds.network.indices):,} cung. R = {R:.0f} giây, giới hạn MILP {LIMIT:.0f} giây. "
            f"Trần bao phủ khi mở mọi trạm: {pct(min(coverage_fractions(inst, range(inst.n_stations), SolverConfig(1e9))))} "
            "(kịch bản tồi nhất)."]

# 1. Danh định và bền vững, chứng nhận bằng MILP
rows, cov_rows, comps = [], [], []
for b in ([40] if SMOKE else [40, 60, 80, 100]):
    c = compare_nominal_robust(inst, SolverConfig(b, time_limit_s=LIMIT, mip_gap=1e-4), "milp")
    for label, r, cov in (("danh định", c.nominal, c.nominal_coverage), ("bền vững", c.robust, c.robust_coverage)):
        rows.append([b, label, *row(r)])
        cov_rows.append([b, label, *map(pct, cov), pct(min(cov))])
    comps.append({"budget": b, "nominal": c.nominal.to_dict(), "robust": c.robust.to_dict(),
                  "nominal_coverage": c.nominal_coverage, "robust_coverage": c.robust_coverage,
                  "worst_case_gain": c.worst_case_gain, "price_of_robustness": c.price_of_robustness})
data["nominal_vs_robust"] = comps
sections += ["## Danh định và bền vững (MILP)", table(["B", "nghiệm", *HEAD], rows),
             "Phần nhu cầu được phủ trong từng kịch bản:", table(["B", "nghiệm", *names, "tồi nhất"], cov_rows)]

# 2. Tham lam: thời gian và chất lượng so với MILP
rows, greedy = [], []
for c in comps:
    for mode in ("nominal", "robust"):
        cfg = SolverConfig(c["budget"], mode=mode)
        r, t = timed(lambda: solve(inst, cfg, "greedy"), REP)
        best, ub = c[mode]["lb"], c[mode]["ub"]
        rows.append([c["budget"], mode, r.solver_info, f"{r.lb:,.0f}", f"{r.lb / best:.4f}", f"{r.lb / ub:.4f}", pct(r.gap), ms(t)])
        greedy.append({"budget": c["budget"], "mode": mode, "lb": r.lb, "ratio_to_milp_lb": r.lb / best,
                       "certified_ratio": r.lb / ub, "own_gap": r.gap, "ms": t})
data["greedy"] = greedy
sections += ["## Tham lam so với MILP", "Cột “đã chứng nhận” chia cho UB của MILP nên là cận dưới của tỷ số thật.",
             table(["B", "chế độ", "thuật toán", "giá trị", "/ LB MILP", "đã chứng nhận", "gap tự báo cáo", "ms, trung vị"], rows)]

# 3. Đường cong ngân sách
budgets = [0, 40, 80] if SMOKE else [0, 20, 40, 60, 80, 100, 120, 160, 200, 260]
pts = budget_curve(inst, SolverConfig(0, mode="robust"), budgets, "greedy")
data["budget_curve"] = [{"budget": p.budget, "n_stations": p.n_stations, "coverage": p.coverage, "gap": p.result.gap} for p in pts]
sections += ["## Đường cong ngân sách (tham lam bền vững)",
             table(["B", "trạm", *names, "tồi nhất"], [[p.budget, p.n_stations, *map(pct, p.coverage), pct(min(p.coverage))] for p in pts])]

# 4. Phủ kép và phạt chồng lấn
rows, variants = [], []
base = SolverConfig(80, time_limit_s=LIMIT, mip_gap=1e-4)
for label, cfg in [("gốc", base), ("β = 0,3", replace(base, double_bonus=0.3)),
                   ("ρ = 20%", replace(base, min_double_fraction=0.2)),
                   ("λ = 5.000", replace(base, overlap_penalty=5e3)), ("λ = 50.000", replace(base, overlap_penalty=5e4))]:
    methods = ["milp"] if cfg.min_double_fraction else ["greedy", "milp"]
    for m in methods:
        if SMOKE and m == "milp" and cfg is not base:
            continue
        r = solve(inst, cfg, m)
        ev = evaluate(inst, r.selected_stations, replace(cfg, overlap_penalty=1.0))
        rows.append([label, m, *row(r), pct(ev.covered[0] / total), pct(ev.double[0] / total), f"{ev.overlap:.3f}"])
        variants.append({"variant": label, "method": m, "result": r.to_dict(), "covered": ev.covered[0] / total,
                         "double": ev.double[0] / total, "jaccard_sum": ev.overlap})
data["variants"] = variants
sections += ["## Phủ kép và phạt chồng lấn (B = 80, ngày thường)",
             table(["biến thể", "thuật toán", *HEAD, "phủ", "phủ kép", "Σ Jaccard"], rows)]

# 5. Mở rộng: mất một trạm
sel = comps[-1]["robust"]["selected_stations"]
cfg = SolverConfig(comps[-1]["budget"], mode="robust")
full = evaluate(inst, sel, cfg).objective
drops = [1 - v / full for _, v in outage_impact(inst, sel, cfg)]
data["outage"] = {"selected": sel, "relative_drop": drops, "summary": stats(drops)}
sections += ["## Mất một trạm (mở rộng)", f"Với nghiệm bền vững B = {comps[-1]['budget']}: mất trạm trọng yếu nhất làm mục tiêu "
             f"giảm {pct(drops[0])}; trung vị trên mọi trạm {pct(stats(drops)['median'])}."]
write("n1_district", "N1 – Ca nghiên cứu khu vực quận Cầu Giấy cũ, Hà Nội", data, sections)
