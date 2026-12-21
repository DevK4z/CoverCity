import { StrictMode, useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, IN_BROWSER, save, type Area, type AreaSummary, type Comparison, type CurvePoint, type Isochrone, type Method, type Query, type Solution, type Solve } from "./api";
import { CompareChart, CurveChart } from "./Charts";
import { duration, int, kindLetter, kindName, minutes, pct, points } from "./format";
import { COVER, MapView, rampColors, type Layer } from "./MapView";
import "./style.css";

const START: Query = {
  radius_s: 180, budget: 80, max_stations: null, mode: "nominal", nominal_scenario: 0, method: "greedy",
  overlap_penalty: 0, double_bonus: 0, min_double_fraction: 0, time_limit_s: 30,
};
const METHODS: [Method, string, string][] = [
  ["greedy", "Tham lam", "Dưới một giây; có cận trên để biết còn cách tối ưu bao xa."],
  ["milp", "MILP (HiGHS)", "Chứng nhận tối ưu; có thể chạy hết giới hạn thời gian."],
  ["greedy-cardinality", "Tham lam theo số lượng", "Bỏ qua chênh lệch chi phí khi xếp hạng trạm."],
  ["exact", "Nhánh cận tự cài", "Chính xác cho khu vực nhỏ; ở quận lớn thường hết giờ."],
  ["enumerate", "Vét cạn", "Chỉ cho khu vực có tối đa 20 ứng viên."],
];
const STATUS: Record<Solve["status"], [string, string]> = {
  optimal: ["✓", "Tối ưu, đã chứng nhận"], feasible: ["≈", "Khả thi, chưa chứng nhận tối ưu"],
  infeasible: ["✕", "Không có phương án khả thi"], unknown: ["?", "Chưa tìm được phương án trong thời gian cho phép"],
};
const STOP: Record<string, string> = {
  optimal: "đạt sai số tối ưu", time_limit: "hết thời gian", no_candidate: "không còn trạm nào thêm được",
  local_optimum: "cực trị địa phương", exhausted: "đã duyệt hết", infeasible: "vô nghiệm",
};
type Tab = "plan" | "compare" | "curve";

function App() {
  const [areas, setAreas] = useState<AreaSummary[]>([]);
  const [area, setArea] = useState<Area | null>(null);
  const [q, setQ] = useState<Query>(START);
  const [ran, setRan] = useState<Query | null>(null);
  const [solution, setSolution] = useState<Solution | null>(null);
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [curve, setCurve] = useState<CurvePoint[] | null>(null);
  const [iso, setIso] = useState<Isochrone | null>(null);
  const [focus, setFocus] = useState<number | null>(null);
  const [tab, setTab] = useState<Tab>("plan");
  const [layer, setLayer] = useState<Layer>("coverage");
  const [scenario, setScenario] = useState(0);
  const [showCandidates, setShowCandidates] = useState(true);
  const [showIso, setShowIso] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const job = useRef<AbortController | null>(null);

  /** Chạy một tác vụ; tác vụ mới hủy tác vụ cũ để kết quả trễ không ghi đè. */
  const run = useCallback(async (label: string, work: (s: AbortSignal) => Promise<void>) => {
    job.current?.abort();
    const c = new AbortController();
    job.current = c;
    setBusy(label);
    setError(null);
    try {
      await work(c.signal);
    } catch (e) {
      if (!c.signal.aborted) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (job.current === c) setBusy(null);
    }
  }, []);

  const optimize = useCallback((id: string, query: Query) => run("Đang tối ưu", async (s) => {
    const r = await api.optimize(id, query, s);
    if (s.aborted) return;
    setSolution(r); setRan(query); setComparison(null); setCurve(null); setFocus(null); setTab("plan");
  }), [run]);

  const open = useCallback((id: string) => run("Đang nạp khu vực", async (s) => {
    const a = await api.area(id, s);
    if (s.aborted) return;
    const query = { ...START, budget: a.id.startsWith("custom") ? Math.round(a.candidates.reduce((t, c) => t + c.cost, 0) / 3) : START.budget };
    setArea(a); setQ(query); setSolution(null); setComparison(null); setCurve(null); setFocus(null); setScenario(0); setTab("plan");
    const r = await api.optimize(id, query, s);
    if (!s.aborted) { setSolution(r); setRan(query); }
  }), [run]);

  useEffect(() => {
    api.areas().then((l) => { setAreas(l); if (l[0]) void open(l[0].id); }, (e: Error) => setError(e.message));
  }, [open]);

  const areaId = area?.id, radius = ran?.radius_s ?? q.radius_s;
  useEffect(() => {
    setIso(null);
    const stations = focus !== null ? [focus] : solution?.result.selected_stations ?? [];
    if (!areaId || !showIso || !stations.length) return;
    const c = new AbortController();
    api.isochrone(areaId, stations, radius, c.signal).then((r) => { if (!c.signal.aborted) setIso(r); },
      (e: Error) => { if (!c.signal.aborted) setError(e.message); });
    return () => c.abort();
  }, [areaId, solution, focus, radius, showIso]);

  const set = <K extends keyof Query>(k: K, v: Query[K]) => setQ((o) => ({ ...o, [k]: v }));
  const upload = async (f: File | undefined) => {
    if (!f) return;
    await run("Đang nạp tệp", async () => {
      let body: unknown;
      try { body = JSON.parse(await f.text()); } catch { throw new Error(`${f.name} không phải JSON hợp lệ.`); }
      const a = await api.addArea(body);
      setAreas((l) => [...l, a]);
      setTimeout(() => void open(a.id));
    });
  };

  if (!area) return (
    <main className="empty">
      <h1>CoverCity</h1>
      {error ? <><p role="alert">{error}</p><button className="primary" onClick={() => location.reload()}>Thử lại</button></> : <><p>Đang nạp bản đồ…</p>{IN_BROWSER && <p className="hint">Lần đầu cần tải bộ tính toán Python về trình duyệt, có thể mất khoảng một phút tùy đường truyền.</p>}</>}
    </main>);

  const names = Object.values(area.scenarios);
  const stale = ran !== null && JSON.stringify(ran) !== JSON.stringify(q);
  const greedyBlocked = q.min_double_fraction > 0 && q.method.startsWith("greedy");
  const needCompare = () => { setTab("compare"); if (!comparison && ran) void run("Đang so sánh hai chế độ", async (s) => { const r = await api.compare(area.id, ran, s); if (!s.aborted) setComparison(r); }); };
  const needCurve = () => {
    setTab("curve");
    if (!curve && ran) void run("Đang tính đường cong", async (s) => {
      const top = Math.max(ran.budget * 2, 1);
      const r = await api.curve(area.id, { ...ran, method: "greedy", min_double_fraction: 0 }, Array.from({ length: 17 }, (_, k) => (top * k) / 16), s);
      if (!s.aborted) setCurve(r);
    });
  };
  const pdf = () => ran && void run("Đang lập báo cáo PDF", () => api.download(area.id, "report.pdf", ran, "bao-cao-covercity.pdf"));

  return (
    <div className="app">
      <aside className="setup">
        <header><h1>CoverCity</h1><p>{area.service}</p></header>
        <form onSubmit={(e) => { e.preventDefault(); void optimize(area.id, q); }}>
          <section>
            <h2>Khu vực</h2>
            <label>Địa bàn
              <select value={area.id} onChange={(e) => void open(e.target.value)}>
                {areas.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
              </select></label>
            <p className="hint">{int(area.population)} dân, {int(area.n_cells)} ô nhu cầu, {int(area.n_candidates)} vị trí ứng viên.</p>
            <label className="file">Nạp khu vực khác (JSON)
              <input type="file" accept=".json,application/json" onChange={(e) => { void upload(e.target.files?.[0]); e.target.value = ""; }} /></label>
            <label>Thời gian đi lại tối đa <output>{minutes(q.radius_s)}</output>
              <input type="range" min={60} max={600} step={30} value={q.radius_s} onChange={(e) => set("radius_s", +e.target.value)} /></label>
          </section>
          <section>
            <h2>Mục tiêu</h2>
            <div className="segments" role="radiogroup" aria-label="Chế độ tối ưu">
              {([["nominal", "Danh định"], ["robust", "Bền vững"]] as const).map(([v, t]) => (
                <label key={v}><input type="radio" name="mode" checked={q.mode === v} onChange={() => set("mode", v)} /><span>{t}</span></label>))}
            </div>
            {q.mode === "nominal" ? (
              <label>Tối ưu cho kịch bản
                <select value={q.nominal_scenario} onChange={(e) => set("nominal_scenario", +e.target.value)}>
                  {names.map((n, s) => <option key={n} value={s}>{n}</option>)}</select></label>
            ) : <p className="hint">Tối đa hóa bao phủ ở kịch bản tồi nhất trong {names.length} kịch bản.</p>}
            <div className="pair">
              <label>Ngân sách<input type="number" required min={0} step="any" value={q.budget} onChange={(e) => set("budget", +e.target.value)} /></label>
              <label>Số trạm tối đa<input type="number" min={0} placeholder="Bất kỳ" value={q.max_stations ?? ""}
                onChange={(e) => set("max_stations", e.target.value === "" ? null : +e.target.value)} /></label>
            </div>
            <details>
              <summary>Phủ kép và chồng lấn</summary>
              <label>Điểm thưởng khi ô có từ 2 trạm (β) <output>{q.double_bonus.toLocaleString("vi-VN")}</output>
                <input type="range" min={0} max={1} step={0.1} value={q.double_bonus} onChange={(e) => set("double_bonus", +e.target.value)} /></label>
              <label>Nhu cầu bắt buộc phủ kép <output>{pct(q.min_double_fraction)}</output>
                <input type="range" min={0} max={0.5} step={0.05} value={q.min_double_fraction} onChange={(e) => set("min_double_fraction", +e.target.value)} /></label>
              <label>Phạt hai trạm trùng vùng phục vụ (λ, người)
                <input type="number" min={0} step={1000} value={q.overlap_penalty} onChange={(e) => set("overlap_penalty", +e.target.value)} /></label>
            </details>
          </section>
          <section>
            <h2>Thuật toán</h2>
            <select aria-label="Thuật toán" value={q.method} onChange={(e) => set("method", e.target.value as Method)}>
              {METHODS.filter(([m]) => m !== "enumerate" || area.n_candidates <= 20).map(([m, t]) => <option key={m} value={m}>{t}</option>)}</select>
            <p className="hint">{METHODS.find(([m]) => m === q.method)?.[2]}</p>
            {(q.method === "milp" || q.method === "exact") && (
              <label>Giới hạn thời gian <output>{q.time_limit_s} giây</output>
                <input type="range" min={5} max={120} step={5} value={q.time_limit_s} onChange={(e) => set("time_limit_s", +e.target.value)} /></label>)}
            {greedyBlocked && <p className="note" role="alert">Mức phủ kép bắt buộc chỉ giải được bằng MILP hoặc nhánh cận. <button type="button" className="link" onClick={() => set("method", "milp")}>Dùng MILP</button></p>}
          </section>
          <button className="primary" disabled={busy !== null || greedyBlocked}>Tối ưu vị trí</button>
        </form>
      </aside>

      <main className="stage">
        <MapView {...{ area, scenario, layer, solution, isochrone: iso, radius, focus, showCandidates }} onFocus={setFocus} />
        <div className="map-tools">
          <div className="segments">
            {([["coverage", "Bao phủ"], ["demand", "Nhu cầu"]] as const).map(([v, t]) => (
              <label key={v}><input type="radio" name="layer" checked={layer === v} onChange={() => setLayer(v)} /><span>{t}</span></label>))}
          </div>
          <select aria-label="Kịch bản hiển thị" value={scenario} onChange={(e) => setScenario(+e.target.value)}>
            {names.map((n, s) => <option key={n} value={s}>{n}</option>)}</select>
          <label className="check"><input type="checkbox" checked={showIso} onChange={(e) => setShowIso(e.target.checked)} />Đường tới được</label>
          <label className="check"><input type="checkbox" checked={showCandidates} onChange={(e) => setShowCandidates(e.target.checked)} />Ứng viên</label>
        </div>
        <Legend layer={layer} radius={radius} iso={showIso} area={area} />
        {busy && <Busy label={busy} onCancel={() => job.current?.abort()} />}
      </main>

      <aside className="results">
        <nav role="tablist">
          {([["plan", "Phương án", () => setTab("plan")], ["compare", "Kịch bản", needCompare], ["curve", "Ngân sách", needCurve]] as const).map(([t, n, go]) => (
            <button key={t} role="tab" aria-selected={tab === t} onClick={go}>{n}</button>))}
        </nav>
        {error && <p className="note" role="alert">{error}</p>}
        {stale && !busy && <p className="note">Kết quả bên dưới ứng với thiết lập trước. Bấm “Tối ưu vị trí” để cập nhật.</p>}
        <div className="panel" role="tabpanel">
          {tab === "plan" && solution && ran && <Plan area={area} s={solution} names={names} ran={ran} focus={focus} onFocus={setFocus} />}
          {tab === "compare" && (comparison ? <Compare c={comparison} names={names} nominal={ran!.nominal_scenario} milp={ran!.method === "milp"} />
            : !busy && <button className="secondary" onClick={needCompare}>So sánh danh định và bền vững</button>)}
          {tab === "curve" && (curve ? <>
            <h2>Thêm ngân sách thì phủ thêm được bao nhiêu?</h2>
            <CurveChart data={curve} names={names} budget={ran!.budget} />
            <p className="hint">Tính bằng thuật toán tham lam ở chế độ {ran!.mode === "robust" ? "bền vững" : "danh định"}, nên là mức đạt được chứ không phải mức tối đa.</p></>
            : !busy && <button className="secondary" onClick={needCurve}>Tính đường cong ngân sách</button>)}
        </div>
        {solution && ran && <footer>
          <button className="primary" disabled={busy !== null} onClick={pdf}>Xuất báo cáo PDF</button>
          <button className="secondary" disabled={busy !== null} onClick={() => void run("Đang xuất CSV", () => api.download(area.id, "export.csv", ran, "covercity.csv"))}>CSV</button>
          <button className="secondary" onClick={() => save(new Blob([JSON.stringify({ area: area.id, query: ran, ...solution }, null, 1)], { type: "application/json" }), "covercity.json")}>JSON</button>
        </footer>}
      </aside>
    </div>
  );
}

function Busy({ label, onCancel }: { label: string; onCancel: () => void }) {
  const [t, setT] = useState(0);
  useEffect(() => { setT(0); const h = setInterval(() => setT((v) => v + 1), 1000); return () => clearInterval(h); }, [label]);
  return <div className="busy" role="status"><span className="spin" />{label}{t > 1 && `, ${t} giây`}<button className="link" onClick={onCancel}>Hủy</button></div>;
}

function Legend({ layer, radius, iso, area }: { layer: Layer; radius: number; iso: boolean; area: Area }) {
  const kinds = [...new Set(area.candidates.map((c) => c.kind))];
  return (
    <details className="map-legend" open>
      <summary>Chú giải</summary>
      {layer === "coverage" ? <ul>
        <li><i style={{ background: COVER.once, opacity: 0.8 }} />Phủ bởi 1 trạm</li><li><i style={{ background: COVER.twice, opacity: 0.8 }} />Phủ kép (từ 2 trạm)</li>
        <li><i style={{ background: COVER.none, opacity: 0.4 }} />Chưa được phục vụ</li></ul>
        : <div className="ramp"><span>Ít</span>{rampColors.map((c) => <i key={c} style={{ background: c }} />)}<span>Nhiều nhu cầu</span></div>}
      {iso && <p>Nét càng đậm càng gần trạm (tối đa {minutes(radius)}).</p>}
      <details><summary>Loại vị trí</summary><ul className="kinds">{kinds.map((k) => <li key={k}><b>{kindLetter(k)}</b>{kindName(k)}</li>)}</ul></details>
    </details>);
}

function Plan({ area, s, names, ran, focus, onFocus }: { area: Area; s: Solution; names: string[]; ran: Query; focus: number | null; onFocus: (j: number | null) => void }) {
  const r = s.result;
  const ok = r.objective !== null;
  const shown = ran.mode === "robust" ? s.coverage.indexOf(Math.min(...s.coverage)) : ran.nominal_scenario;
  const worst = s.outage[0];
  return (<>
    {ok ? <div className="headline"><strong>{pct(s.coverage[shown]!)}</strong>
      <p>nhu cầu được phục vụ trong {minutes(ran.radius_s)}, kịch bản {names[shown]?.toLowerCase()}{ran.mode === "robust" && " (tồi nhất)"}.
        Dùng {r.selected_stations.length} trạm, chi phí {int(r.total_cost)}/{int(ran.budget)}.</p></div>
      : <p className="headline-empty">Nới ngân sách, tăng thời gian đi lại hoặc giảm mức phủ kép bắt buộc rồi chạy lại.</p>}
    <p className={`status ${r.status}`}><b>{STATUS[r.status][0]}</b>{STATUS[r.status][1]}</p>
    <dl>
      <div><dt>Cận dưới (LB)</dt><dd>{int(r.lb)}</dd></div><div><dt>Cận trên (UB)</dt><dd>{int(r.ub)}</dd></div>
      <div><dt>Khoảng cách</dt><dd>{pct(r.gap, 2)}</dd></div><div><dt>Thời gian giải</dt><dd>{duration(r.runtime_ms)}</dd></div>
    </dl>
    <p className="hint">{r.solver_info}. Dừng vì {STOP[r.stop_reason] ?? r.stop_reason}.{r.guarantee && r.guarantee !== "optimal" && ` Bảo đảm lý thuyết: ít nhất ${r.guarantee === "1-1/e" ? "63% (1 − 1/e)" : "39% (1 − 1/√e)"} giá trị tối ưu.`}</p>
    {ok && r.selected_stations.length > 0 && <>
      <h2>Trạm được chọn</h2>
      <ol className="stations">{r.selected_stations.map((j) => { const c = area.candidates[j]!; return (
        <li key={j}><button aria-pressed={focus === j} onClick={() => onFocus(focus === j ? null : j)}>
          <b className="badge">{kindLetter(c.kind)}</b><span>{c.name}<small>{kindName(c.kind)}</small></span><span>{int(c.cost)}</span></button></li>); })}</ol>
      {worst && <p className="hint">Trạm trọng yếu nhất là {area.candidates[worst[0]]!.name}: nếu ngừng hoạt động, mục tiêu giảm {pct(1 - worst[1] / Math.max(1e-9, r.objective!))}.</p>}
    </>}
    <details className="scope"><summary>Phạm vi kết luận</summary><ul>
      <li>“Tối ưu” là tối ưu của mô hình với dữ liệu, bán kính và kịch bản đang chọn, không suy rộng sang kịch bản khác.</li>
      <li>Thời gian đi lại là ước lượng tĩnh theo cấp đường, không phải số đo giao thông thực.</li>
      <li>Dân số là ước lượng lưới; chi phí trạm và trọng số kịch bản là giả định, cần thay bằng số liệu khảo sát trước khi đầu tư.</li></ul></details>
  </>);
}

function Compare({ c, names, nominal, milp }: { c: Comparison; names: string[]; nominal: number; milp: boolean }) {
  if (c.nominal.result.objective === null || c.robust.result.objective === null) return <p>Một trong hai chế độ không có phương án khả thi, nên chưa so sánh được.</p>;
  const certified = c.nominal.result.status === "optimal" && c.robust.result.status === "optimal";
  const gain = c.worst_case_gain, price = c.price_of_robustness;
  return (<>
    <h2>{gain > 0.0005 ? `Nghiệm bền vững nâng kịch bản tồi nhất thêm ${points(gain).slice(1)}`
      : gain < -0.0005 ? "Nghiệm bền vững tìm được chưa tốt hơn nghiệm danh định" : "Hai nghiệm ngang nhau ở kịch bản tồi nhất"}</h2>
    <p className="hint">Ở kịch bản {names[nominal]?.toLowerCase()}, mức phủ {price > 0.0005 ? `giảm ${points(price).slice(1)}` : price < -0.0005 ? `tăng ${points(-price).slice(1)}` : "không đổi"} so với nghiệm danh định.
      {!certified && ` Ít nhất một nghiệm chưa được chứng nhận tối ưu, nên con số này có thể còn thay đổi. ${milp ? "Tăng giới hạn thời gian" : "Dùng MILP"} để so sánh chắc chắn hơn.`}</p>
    <CompareChart data={c} names={names} />
    <table><thead><tr><th></th><th>Danh định</th><th>Bền vững</th></tr></thead><tbody>
      {([["Số trạm", (r) => int(r.selected_stations.length)], ["Chi phí", (r) => int(r.total_cost)], ["LB", (r) => int(r.lb)], ["UB", (r) => int(r.ub)],
        ["Khoảng cách", (r) => pct(r.gap, 2)], ["Thời gian", (r) => duration(r.runtime_ms)]] as [string, (r: Solve) => string][])
        .map(([t, f]) => <tr key={t}><th scope="row">{t}</th><td>{f(c.nominal.result)}</td><td>{f(c.robust.result)}</td></tr>)}</tbody></table>
  </>);
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
