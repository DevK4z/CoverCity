import { StrictMode, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, IN_BROWSER, save, type Area, type AreaSummary, type Comparison, type CurvePoint, type Isochrone, type Method, type Query, type Solution, type Solve } from "./api";
import { CompareChart, CurveChart } from "./Charts";
import { duration, int, kindName, minutes, pct, placeName, points } from "./format";
import { COVER, MapView, RAMP, type Layer } from "./MapView";
import "./style.css";

const START: Query = {
  radius_s: 180, budget: 80, max_stations: null, mode: "nominal", nominal_scenario: 0, method: "greedy",
  overlap_penalty: 0, double_bonus: 0, min_double_fraction: 0, time_limit_s: 30,
};
/** Các cách tính đủ nhanh để tự chạy lại mỗi khi đổi thiết lập. */
const QUICK: Method[] = ["greedy", "greedy-cardinality", "enumerate"];
const METHODS: [Method, string, string][] = [
  ["greedy", "Nhanh – tham lam theo hiệu quả chi phí", "Mặc định. Dưới một giây, kèm ước lượng còn cách tối ưu bao xa."],
  ["greedy-cardinality", "Nhanh – tham lam theo số người", "Bỏ qua chênh lệch chi phí khi xếp hạng trạm."],
  ["milp", "Tốt nhất – quy hoạch nguyên (HiGHS)", "Kiểm chứng được là tốt nhất; có thể chạy tới giới hạn thời gian."],
  ["exact", "Tốt nhất – nhánh cận tự cài", "Hợp với khu vực nhỏ; ở quận lớn thường hết giờ."],
  ["enumerate", "Tốt nhất – thử mọi tổ hợp", "Chỉ cho khu vực có tối đa 20 vị trí."],
];
const STOP: Record<string, string> = {
  optimal: "đạt sai số tối ưu", time_limit: "hết thời gian", no_candidate: "không còn trạm nào thêm được",
  local_optimum: "cực trị địa phương", exhausted: "đã duyệt hết", infeasible: "vô nghiệm",
};
const INTRO_KEY = "covercity-intro-seen";
type Tab = "plan" | "compare" | "curve";

const median = (v: number[]) => { const s = [...v].sort((a, b) => a - b); return s[Math.floor(s.length / 2)] ?? 1; };
const sum = (v: number[]) => v.reduce((t, x) => t + x, 0);
const lower = (s: string) => s.charAt(0).toLowerCase() + s.slice(1);
/** Đường cong ngân sách không phụ thuộc ngân sách đang chọn, nên bấm vào biểu đồ không làm mất nó. */
const curveKey = (q: Query) => JSON.stringify({ ...q, budget: 0, max_stations: null, method: "greedy", min_double_fraction: 0 });

function App() {
  const [areas, setAreas] = useState<AreaSummary[]>([]);
  const [area, setArea] = useState<Area | null>(null);
  const [q, setQ] = useState<Query>(START);
  const [ran, setRan] = useState<Query | null>(null);
  const [solution, setSolution] = useState<Solution | null>(null);
  const [comparison, setComparison] = useState<{ key: string; data: Comparison } | null>(null);
  const [curve, setCurve] = useState<{ key: string; data: CurvePoint[] } | null>(null);
  const [iso, setIso] = useState<Isochrone | null>(null);
  const [focus, setFocus] = useState<number | null>(null);
  const [tab, setTab] = useState<Tab>("plan");
  const [layer, setLayer] = useState<Layer>("coverage");
  const [scenario, setScenario] = useState(0);
  const [showCandidates, setShowCandidates] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [computing, setComputing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [intro, setIntro] = useState(() => { try { return !localStorage.getItem(INTRO_KEY); } catch { return false; } });
  const job = useRef<AbortController | null>(null);
  const current = useRef<string | null>(null);
  const auto = useRef<{ running: boolean; next: [string, Query] | null }>({ running: false, next: null });

  const apply = useCallback((r: Solution, query: Query) => {
    setSolution(r); setRan(query);
    setFocus((f) => (f !== null && r.result.selected_stations.includes(f) ? f : null));
    if (query.mode === "nominal") setScenario(query.nominal_scenario);
    else if (r.coverage.length) setScenario(r.coverage.indexOf(Math.min(...r.coverage)));
  }, []);

  /** Tác vụ bấm tay (cách tính tốt nhất, so sánh, đường cong, xuất tệp): hiện hộp chờ có nút hủy. */
  const run = useCallback(async (label: string, work: (s: AbortSignal) => Promise<void>) => {
    job.current?.abort();
    const c = new AbortController();
    job.current = c;
    setBusy(label); setError(null);
    try { await work(c.signal); } catch (e) { if (!c.signal.aborted) setError(e instanceof Error ? e.message : String(e)); }
    finally { if (job.current === c) setBusy(null); }
  }, []);

  /** Tự tính lại khi đổi thiết lập. Không hủy giữa chừng (bản trình duyệt phải dựng lại Python), chỉ giữ yêu cầu mới nhất. */
  const autoRun = useCallback(async (id: string, query: Query) => {
    const a = auto.current;
    a.next = [id, query];
    if (a.running) return;
    a.running = true; setComputing(true);
    while (a.next) {
      const [aid, aq] = a.next;
      a.next = null;
      try {
        const r = await api.optimize(aid, aq);
        if (!a.next && current.current === aid) { apply(r, aq); setError(null); }
      } catch (e) { if (!a.next) setError(e instanceof Error ? e.message : String(e)); }
    }
    a.running = false; setComputing(false);
  }, [apply]);

  const open = useCallback((id: string) => run("Đang nạp khu vực", async (s) => {
    const a = await api.area(id, s);
    if (s.aborted) return;
    const query = { ...START, budget: a.id.startsWith("custom") ? Math.round(sum(a.candidates.map((c) => c.cost)) / 3) : START.budget };
    current.current = a.id;
    setArea(a); setQ(query); setRan(null); setSolution(null); setComparison(null); setCurve(null); setFocus(null); setScenario(0); setTab("plan");
    const r = await api.optimize(id, query, s);
    if (!s.aborted) apply(r, query);
  }), [run, apply]);

  useEffect(() => {
    api.areas().then((l) => { setAreas(l); if (l[0]) void open(l[0].id); }, (e: Error) => setError(e.message));
  }, [open]);

  const quick = QUICK.includes(q.method);
  const greedyBlocked = q.min_double_fraction > 0 && q.method.startsWith("greedy");
  const valid = Number.isFinite(q.budget) && q.budget >= 0 && !greedyBlocked;
  const stale = ran !== null && JSON.stringify(ran) !== JSON.stringify(q);
  useEffect(() => {
    if (!area || !stale || !quick || !valid) return;
    const h = setTimeout(() => void autoRun(area.id, q), 550);
    return () => clearTimeout(h);
  }, [area, stale, quick, valid, q, autoRun]);

  const areaId = area?.id, radius = ran?.radius_s ?? q.radius_s;
  useEffect(() => {
    setIso(null);
    if (!areaId || focus === null) return;
    const c = new AbortController();
    api.isochrone(areaId, [focus], radius, c.signal).then((r) => { if (!c.signal.aborted) setIso(r); }, () => undefined);
    return () => c.abort();
  }, [areaId, focus, radius]);

  const costs = useMemo(() => area?.candidates.map((c) => c.cost) ?? [1], [area]);
  const typical = median(costs);
  const ranKey = ran ? JSON.stringify(ran) : "";

  /** Mở tab nào thì tính phần của tab đó, và tính lại khi kết quả chính đổi. */
  const needCompare = useCallback(() => {
    if (!area || !ran) return;
    void run("Đang so sánh các thời điểm", async (s) => { const r = await api.compare(area.id, ran, s); if (!s.aborted) setComparison({ key: JSON.stringify(ran), data: r }); });
  }, [area, ran, run]);
  const needCurve = useCallback(() => {
    if (!area || !ran) return;
    void run("Đang thử nhiều mức ngân sách", async (s) => {
      const top = Math.max(ran.budget * 2, typical * 4);
      const r = await api.curve(area.id, { ...ran, method: "greedy", min_double_fraction: 0 }, Array.from({ length: 17 }, (_, k) => Math.round((top * k) / 16)), s);
      if (!s.aborted) setCurve({ key: curveKey(ran), data: r });
    });
  }, [area, ran, run, typical]);
  const idle = !busy && !computing && !(stale && quick);
  const tried = useRef({ compare: "", curve: "" });
  useEffect(() => {
    if (!idle || tab !== "compare" || comparison?.key === ranKey || tried.current.compare === ranKey) return;
    tried.current.compare = ranKey; needCompare();
  }, [idle, tab, comparison, ranKey, needCompare]);
  useEffect(() => {
    const k = ran ? curveKey(ran) : "";
    if (!idle || tab !== "curve" || !ran || curve?.key === k || tried.current.curve === k) return;
    tried.current.curve = k; needCurve();
  }, [idle, tab, curve, ran, needCurve]);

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
  const closeIntro = useCallback(() => { setIntro(false); try { localStorage.setItem(INTRO_KEY, "1"); } catch { /* chế độ riêng tư */ } }, []);

  if (!area) return (
    <main className="empty">
      <Logo />
      {error ? <><p role="alert">{error}</p><button className="primary" onClick={() => location.reload()}>Thử lại</button></>
        : <><p><span className="spin dark" /> Đang nạp bản đồ…</p>{IN_BROWSER && <p className="hint">Lần đầu cần tải bộ tính toán về trình duyệt, thường mất 10–60 giây tùy đường truyền.</p>}</>}
    </main>);

  const names = Object.values(area.scenarios);
  const service = lower(area.service);
  const budgetMax = Math.max(q.budget || 0, Math.ceil(Math.min(sum(costs), 40 * typical) / 10) * 10);
  const solveExact = () => {
    const query = { ...q, method: QUICK.includes(q.method) ? "milp" as const : q.method };
    setQ(query);
    void run("Đang tìm phương án tốt nhất", async (s) => { const r = await api.optimize(area.id, query, s); if (!s.aborted) apply(r, query); });
  };
  const waiting = (retry: () => void) => busy || computing || (stale && quick) ? <p className="hint"><span className="spin dark" /> Đang tính…</p>
    : <button className="secondary" onClick={retry}>Tính phần này</button>;

  return (
    <div className="app">
      <header className="top">
        <Logo />
        <p className="tagline">Chọn chỗ đặt <b>{service}</b> để nhiều người nhất tới được trong vài phút</p>
        <button className="ghost" onClick={() => setIntro(true)}>Hướng dẫn</button>
      </header>

      <aside className="setup" aria-label="Thiết lập">
        <section className="area-box">
          <label>Khu vực
            <select value={area.id} onChange={(e) => void open(e.target.value)}>
              {areas.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></label>
          <p className="hint">{int(area.population)} dân · {int(area.n_candidates)} vị trí có thể đặt trạm</p>
          <label className="file">Dùng dữ liệu khu vực của bạn (JSON)
            <input type="file" accept=".json,application/json" onChange={(e) => { void upload(e.target.files?.[0]); e.target.value = ""; }} /></label>
        </section>

        <Step n={1} title="Người dân đi tối đa bao lâu?">
          <div className="big-value">{minutes(q.radius_s)}</div>
          <input type="range" aria-label="Thời gian đi tối đa" min={60} max={600} step={30} value={q.radius_s} onChange={(e) => set("radius_s", +e.target.value)} />
          <div className="scale"><span>1 phút</span><span>10 phút</span></div>
          <p className="hint">Tính theo đường phố thật, từ chỗ ở tới trạm.</p>
        </Step>

        <Step n={2} title="Ngân sách bao nhiêu?">
          <div className="budget">
            <input type="number" aria-label="Ngân sách (nhập số)" min={0} step={5} value={Number.isFinite(q.budget) ? q.budget : ""}
              onChange={(e) => set("budget", e.target.value === "" ? NaN : +e.target.value)} />
            <span>đơn vị chi phí</span>
          </div>
          <input type="range" aria-label="Ngân sách" min={0} max={budgetMax} step={5} value={Number.isFinite(q.budget) ? q.budget : 0} onChange={(e) => set("budget", +e.target.value)} />
          <p className="hint">Mỗi trạm tốn {int(Math.min(...costs))}–{int(Math.max(...costs))}, nên đủ cho khoảng <b>{int(Math.floor((q.budget || 0) / typical))} trạm</b>.</p>
        </Step>

        <Step n={3} title="Ưu tiên lúc nào?">
          <div className="cards" role="radiogroup" aria-label="Ưu tiên">
            <label className={q.mode === "nominal" ? "on" : ""}>
              <input type="radio" name="mode" checked={q.mode === "nominal"} onChange={() => set("mode", "nominal")} />
              <b>Một thời điểm</b><span>Phục vụ nhiều nhất vào</span>
              <select aria-label="Thời điểm ưu tiên" value={q.nominal_scenario} onChange={(e) => setQ((o) => ({ ...o, mode: "nominal", nominal_scenario: +e.target.value }))}>
                {names.map((n, s) => <option key={n} value={s}>{lower(n)}</option>)}</select>
            </label>
            <label className={q.mode === "robust" ? "on" : ""}>
              <input type="radio" name="mode" checked={q.mode === "robust"} onChange={() => set("mode", "robust")} />
              <b>Mọi thời điểm</b><span>Không để lúc nào bị bỏ rơi: nâng thời điểm kém nhất lên cao nhất có thể.</span>
            </label>
          </div>
        </Step>

        <Step n={4} title="Cách tính">
          <div className="segments" role="radiogroup" aria-label="Cách tính">
            <label><input type="radio" name="speed" checked={quick} onChange={() => set("method", "greedy")} /><span>Nhanh<small>tự cập nhật</small></span></label>
            <label><input type="radio" name="speed" checked={!quick} onChange={() => set("method", "milp")} /><span>Tốt nhất<small>bấm để chạy, ≤ {q.time_limit_s} giây</small></span></label>
          </div>
        </Step>

        <details className="advanced">
          <summary>Tùy chọn nâng cao</summary>
          <label>Thuật toán
            <select value={q.method} onChange={(e) => set("method", e.target.value as Method)}>
              {METHODS.filter(([m]) => m !== "enumerate" || area.n_candidates <= 20).map(([m, t]) => <option key={m} value={m}>{t}</option>)}</select></label>
          <p className="hint">{METHODS.find(([m]) => m === q.method)?.[2]}</p>
          {!quick && <label>Giới hạn thời gian <output>{q.time_limit_s} giây</output>
            <input type="range" min={5} max={120} step={5} value={q.time_limit_s} onChange={(e) => set("time_limit_s", +e.target.value)} /></label>}
          <label>Số trạm tối đa
            <input type="number" min={0} placeholder="Không giới hạn" value={q.max_stations ?? ""} onChange={(e) => set("max_stations", e.target.value === "" ? null : +e.target.value)} /></label>
          <label>Thưởng cho chỗ có trạm dự phòng (β) <output>{q.double_bonus.toLocaleString("vi-VN")}</output>
            <input type="range" min={0} max={1} step={0.1} value={q.double_bonus} onChange={(e) => set("double_bonus", +e.target.value)} /></label>
          <p className="hint">0: chỉ cần tới được 1 trạm. 1: trạm thứ hai quý ngang trạm đầu.</p>
          <label>Bắt buộc có 2 trạm cho ít nhất <output>{pct(q.min_double_fraction)} nhu cầu</output>
            <input type="range" min={0} max={0.5} step={0.05} value={q.min_double_fraction} onChange={(e) => set("min_double_fraction", +e.target.value)} /></label>
          <label>Phạt hai trạm phục vụ trùng nhau (λ, số người)
            <input type="number" min={0} step={1000} value={q.overlap_penalty} onChange={(e) => set("overlap_penalty", +e.target.value)} /></label>
          {greedyBlocked && <p className="note" role="alert">Yêu cầu bắt buộc 2 trạm chỉ giải được bằng cách tính “Tốt nhất”.{" "}
            <button type="button" className="link" onClick={() => set("method", "milp")}>Chuyển sang</button></p>}
        </details>

        <div className="setup-foot">
          {quick ? <p className="hint">{computing || (stale && valid) ? <><span className="spin dark" /> Đang tính lại…</> : "✓ Kết quả tự cập nhật khi bạn đổi thiết lập."}</p>
            : <button className="primary" disabled={busy !== null || !valid} onClick={solveExact}>{stale || !ran ? "Tìm phương án tốt nhất" : "Tính lại"}</button>}
        </div>
      </aside>

      <main className="stage">
        <MapView {...{ area, scenario, layer, solution, isochrone: iso, radius, focus, showCandidates }} onFocus={setFocus} />
        <div className="map-tools">
          <div className="segments" role="radiogroup" aria-label="Lớp bản đồ">
            {([["coverage", "Ai đã được phục vụ"], ["demand", "Nơi cần trạm"]] as const).map(([v, t]) => (
              <label key={v}><input type="radio" name="layer" checked={layer === v} onChange={() => setLayer(v)} /><span>{t}</span></label>))}
          </div>
          <label className="chip">Thời điểm
            <select value={scenario} onChange={(e) => setScenario(+e.target.value)}>
              {names.map((n, s) => <option key={n} value={s}>{n}</option>)}</select></label>
          <label className="chip"><input type="checkbox" checked={showCandidates} onChange={(e) => setShowCandidates(e.target.checked)} />Vị trí có thể đặt ({int(area.n_candidates)})</label>
        </div>
        <Legend layer={layer} focus={focus !== null} radius={radius} candidates={showCandidates} />
        {busy && <Busy label={busy} onCancel={() => job.current?.abort()} />}
      </main>

      <aside className="results" aria-label="Kết quả">
        <nav role="tablist">
          {([["plan", "Kết quả"], ["compare", "Theo thời điểm"], ["curve", "Theo ngân sách"]] as const).map(([t, n]) => (
            <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}>{n}</button>))}
        </nav>
        {error && <p className="note" role="alert">{error}</p>}
        {stale && !quick && !busy && <p className="note">Thiết lập đã đổi. Bấm “Tìm phương án tốt nhất” để cập nhật kết quả bên dưới.</p>}
        <div className={`panel ${computing ? "dim" : ""}`} role="tabpanel">
          {tab === "plan" && (solution && ran ? <Plan {...{ area, names, ran, focus, service }} s={solution} onFocus={setFocus} onExact={solveExact} canExact={!busy} /> : waiting(solveExact))}
          {tab === "compare" && (comparison && ran ? <Compare c={comparison.data} names={names} ran={ran} onRobust={() => set("mode", "robust")} /> : waiting(needCompare))}
          {tab === "curve" && (curve && ran ? <>
            <h2>Thêm ngân sách thì phục vụ thêm bao nhiêu?</h2>
            <p className="hint">Mỗi đường là một thời điểm. <b>Bấm vào biểu đồ để chọn mức ngân sách đó.</b></p>
            <CurveChart data={curve.data} names={names} budget={q.budget} onPick={(b) => { set("budget", b); setTab("plan"); }} />
            <p className="hint">Tính bằng cách nhanh, nên là mức đạt được chứ chưa chắc là mức cao nhất.</p></> : waiting(needCurve))}
        </div>
        {solution && ran && <footer>
          <span>Tải về</span>
          <button className="secondary" disabled={busy !== null} onClick={() => void run("Đang lập báo cáo PDF", () => api.download(area.id, "report.pdf", ran, "bao-cao-covercity.pdf"))}>Báo cáo PDF</button>
          <button className="secondary" disabled={busy !== null} onClick={() => void run("Đang xuất CSV", () => api.download(area.id, "export.csv", ran, "covercity.csv"))}>CSV</button>
          <button className="secondary" onClick={() => save(new Blob([JSON.stringify({ area: area.id, query: ran, ...solution }, null, 1)], { type: "application/json" }), "covercity.json")}>JSON</button>
        </footer>}
      </aside>
      {intro && <Intro service={service} onClose={closeIntro} />}
    </div>
  );
}

const Logo = () => (
  <div className="logo"><svg viewBox="0 0 32 32" aria-hidden="true"><circle cx="16" cy="16" r="14" fill="#b6d5f8" /><circle cx="16" cy="16" r="8.5" fill="#519ced" /><circle cx="16" cy="16" r="3.5" fill="#16303f" /></svg><b>CoverCity</b></div>);

function Step({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return <section className="step"><h2><span className="num">{n}</span>{title}</h2>{children}</section>;
}

function Intro({ service, onClose }: { service: string; onClose: () => void }) {
  const ok = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    ok.current?.focus();
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    addEventListener("keydown", esc);
    return () => removeEventListener("keydown", esc);
  }, [onClose]);
  return (
    <div className="overlay" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="intro-title">
        <h2 id="intro-title">CoverCity giúp gì cho bạn?</h2>
        <p>Bạn có một khoản tiền để xây <b>{service}</b>. Đặt ở đâu để nhiều người nhất tới được trạm chỉ trong vài phút? CoverCity chọn giúp từ hàng trăm vị trí có thể đặt, dựa trên mạng đường và dân số thật.</p>
        <ol>
          <li><b>Chỉnh 4 bước bên trái:</b> thời gian đi tối đa, ngân sách, thời điểm cần ưu tiên, cách tính. Kết quả tự cập nhật.</li>
          <li><b>Xem bản đồ:</b> ô <i className="sw" style={{ background: COVER.once }} /> xanh đã tới được trạm, ô <i className="sw" style={{ background: COVER.none }} /> cam thì chưa. Số trên ghim là thứ tự trạm.</li>
          <li><b>Đọc kết quả bên phải:</b> bao nhiêu người được phục vụ, danh sách trạm, mức độ chắc chắn. Bấm một trạm để xem đường tới nó.</li>
        </ol>
        <button ref={ok} className="primary" onClick={onClose}>Bắt đầu</button>
      </div>
    </div>);
}

function Busy({ label, onCancel }: { label: string; onCancel: () => void }) {
  const [t, setT] = useState(0);
  useEffect(() => { setT(0); const h = setInterval(() => setT((v) => v + 1), 1000); return () => clearInterval(h); }, [label]);
  return <div className="busy" role="status"><span className="spin" />{label}…{t > 1 && ` ${t} giây`}<button className="link" onClick={onCancel}>Hủy</button></div>;
}

function Legend({ layer, focus, radius, candidates }: { layer: Layer; focus: boolean; radius: number; candidates: boolean }) {
  return (
    <details className="map-legend" open={!matchMedia("(max-width: 720px)").matches}>
      <summary>Chú giải</summary>
      {layer === "coverage" ? <ul>
        <li><i style={{ background: COVER.twice }} />Tới được từ 2 trạm trở lên</li>
        <li><i style={{ background: COVER.once }} />Tới được 1 trạm</li>
        <li><i style={{ background: COVER.none }} />Chưa tới được trạm nào trong {minutes(radius)}</li></ul>
        : <div className="ramp"><span>Ít</span>{RAMP.map((c) => <i key={c} style={{ background: c }} />)}<span>Nhiều người cần trạm</span></div>}
      <ul>
        <li><span className="pin-sample">1</span>Trạm đề xuất, đánh số như danh sách</li>
        {candidates && <li><span className="dot-sample" />Vị trí có thể đặt, chưa chọn</li>}
        {focus && <li><span className="line-sample" />Đường tới được trạm đang chọn</li>}
      </ul>
    </details>);
}

function Plan({ area, s, names, ran, focus, service, onFocus, onExact, canExact }: {
  area: Area; s: Solution; names: string[]; ran: Query; focus: number | null; service: string;
  onFocus: (j: number | null) => void; onExact: () => void; canExact: boolean;
}) {
  const r = s.result;
  const [all, setAll] = useState(false);
  const LIMIT = 8;
  if (r.objective === null) return (
    <div className="headline-empty"><h2>Không tìm được phương án nào</h2>
      <p>Thử tăng ngân sách, tăng thời gian đi tối đa, hoặc giảm yêu cầu bắt buộc 2 trạm trong “Tùy chọn nâng cao”.</p></div>);
  const worst = s.coverage.indexOf(Math.min(...s.coverage));
  const shown = ran.mode === "robust" ? worst : ran.nominal_scenario;
  const people = s.coverage[shown]! * sum(area.weights[shown] ?? []);
  const loss = new Map(s.outage.map(([j, v]) => [j, 1 - v / Math.max(1e-9, r.objective!)]));
  const key = s.outage[0];
  const list = all ? r.selected_stations : r.selected_stations.slice(0, LIMIT);
  return (<>
    <div className="headline">
      <strong>{pct(s.coverage[shown]!)}</strong>
      <p>nhu cầu tới được {service} trong <b>{minutes(ran.radius_s)}</b> vào {lower(names[shown] ?? "")}{ran.mode === "robust" && " (thời điểm kém nhất)"}, tức khoảng <b>{int(people)} người</b>.</p>
      <div className="meter" aria-hidden="true"><div style={{ width: `${100 * s.coverage[shown]!}%` }} /></div>
      <p className="hint">{r.selected_stations.length} trạm · dùng {int(r.total_cost)} / {int(ran.budget)} ngân sách</p>
    </div>

    <Quality r={r} onExact={onExact} canExact={canExact} />

    {names.length > 1 && <div className="by-time">
      <h3>Theo thời điểm</h3>
      {names.map((n, k) => (
        <div className="trow" key={n} title={`${n}: ${pct(s.coverage[k]!, 2)}`}>
          <span>{n}</span>
          <div className="track"><div style={{ width: `${100 * s.coverage[k]!}%` }} /></div>
          <b>{pct(s.coverage[k]!)}</b><em>{k === worst ? "thấp nhất" : ""}</em>
        </div>))}
    </div>}

    {r.selected_stations.length > 0 && <div>
      <h3>Các trạm đề xuất <small>bấm để xem trên bản đồ</small></h3>
      <ol className="stations">{list.map((j, k) => { const c = area.candidates[j]!; const l = loss.get(j); return (
        <li key={j}><button aria-pressed={focus === j} onClick={() => onFocus(focus === j ? null : j)}>
          <b className="badge">{k + 1}</b>
          <span>{placeName(c.name)}<small>{kindName(c.kind)} · chi phí {int(c.cost)}</small></span>
          {l !== undefined && <span className="loss" title="Phần nhu cầu bị mất nếu trạm này ngừng hoạt động">−{pct(l)}<small>nếu đóng</small></span>}
        </button></li>); })}</ol>
      {r.selected_stations.length > LIMIT && <button className="link more" onClick={() => setAll(!all)}>{all ? "Thu gọn" : `Xem thêm ${r.selected_stations.length - LIMIT} trạm`}</button>}
      {key && <p className="hint">Trạm quan trọng nhất là <b>{placeName(area.candidates[key[0]]!.name)}</b>: nếu trạm này ngừng hoạt động, số người được phục vụ giảm {pct(1 - key[1] / Math.max(1e-9, r.objective))}.</p>}
    </div>}

    <details className="fine"><summary>Chi tiết kỹ thuật</summary>
      <dl>
        <div><dt>Giá trị đạt được (LB)</dt><dd>{int(r.lb)}</dd></div><div><dt>Không thể vượt quá (UB)</dt><dd>{int(r.ub)}</dd></div>
        <div><dt>Khoảng cách tới tối ưu</dt><dd>{pct(r.gap, 2)}</dd></div><div><dt>Thời gian tính</dt><dd>{duration(r.runtime_ms)}</dd></div>
      </dl>
      <p className="hint">{r.solver_info}. Dừng vì {STOP[r.stop_reason] ?? r.stop_reason}.{r.guarantee && r.guarantee !== "optimal" && ` Bảo đảm lý thuyết: ít nhất ${r.guarantee === "1-1/e" ? "63% (1 − 1/e)" : "39% (1 − 1/√e)"} giá trị tối ưu.`}</p>
    </details>
    <details className="fine"><summary>Lưu ý khi dùng kết quả</summary><ul>
      <li>“Tốt nhất” là tốt nhất theo dữ liệu, thời gian đi và thời điểm đang chọn, không tự suy rộng sang điều kiện khác.</li>
      <li>Thời gian đi là ước lượng theo cấp đường, không phải số đo giao thông thực.</li>
      <li>Dân số là ước lượng theo lưới; chi phí trạm và hệ số từng thời điểm là giả định, cần thay bằng số liệu khảo sát trước khi đầu tư.</li></ul></details>
  </>);
}

function Quality({ r, onExact, canExact }: { r: Solve; onExact: () => void; canExact: boolean }) {
  if (r.status === "optimal") return (
    <p className="quality good"><b aria-hidden="true">✓</b><span><strong>Phương án tốt nhất, đã kiểm chứng.</strong> Không cách chọn nào trong ngân sách này phục vụ được nhiều hơn.</span></p>);
  const gap = r.gap;
  return (
    <div className="quality maybe"><b aria-hidden="true">≈</b><span>
      <strong>{gap !== null && gap < 0.0005 ? "Gần như chắc chắn là tốt nhất." : `Có thể còn tốt hơn, nhưng không quá ${pct(gap)}.`}</strong>{" "}
      {r.stop_reason === "time_limit" ? "Đã hết thời gian trước khi kiểm chứng xong." : "Cách tính nhanh chưa kiểm chứng được."}{" "}
      <button className="link" disabled={!canExact} onClick={onExact}>{r.stop_reason === "time_limit" ? "Chạy lại" : "Kiểm chứng bằng cách tính “Tốt nhất”"}</button></span></div>);
}

function Compare({ c, names, ran, onRobust }: { c: Comparison; names: string[]; ran: Query; onRobust: () => void }) {
  if (c.nominal.result.objective === null || c.robust.result.objective === null) return <p>Một trong hai cách ưu tiên không có phương án khả thi, nên chưa so sánh được.</p>;
  const certified = c.nominal.result.status === "optimal" && c.robust.result.status === "optimal";
  const gain = c.worst_case_gain, price = c.price_of_robustness;
  const one = lower(names[ran.nominal_scenario] ?? "");
  const labels: [string, string] = [`Ưu tiên ${one}`, "Ưu tiên mọi thời điểm"];
  return (<>
    <h2>{gain > 0.0005 ? `Ưu tiên mọi thời điểm giúp lúc kém nhất tăng ${points(gain).slice(1)}`
      : gain < -0.0005 ? "Ưu tiên mọi thời điểm chưa giúp thêm cho lúc kém nhất" : "Hai cách ưu tiên ngang nhau ở lúc kém nhất"}</h2>
    <p className="hint">Đổi lại, vào {one} mức phục vụ {price > 0.0005 ? `giảm ${points(price).slice(1)}` : price < -0.0005 ? `tăng ${points(-price).slice(1)}` : "không đổi"}.
      {!certified && " Ít nhất một phương án chưa được kiểm chứng là tốt nhất, nên chênh lệch này có thể đổi khi dùng cách tính “Tốt nhất”."}</p>
    <CompareChart data={c} names={names} labels={labels} />
    {ran.mode === "nominal" && gain > 0.0005 && <button className="secondary" onClick={onRobust}>Chuyển sang “Ưu tiên mọi thời điểm”</button>}
    <details className="fine"><summary>Chi tiết kỹ thuật</summary>
      <table><thead><tr><th></th><th>{labels[0]}</th><th>{labels[1]}</th></tr></thead><tbody>
        {([["Số trạm", (r) => int(r.selected_stations.length)], ["Chi phí", (r) => int(r.total_cost)], ["LB", (r) => int(r.lb)], ["UB", (r) => int(r.ub)],
          ["Khoảng cách", (r) => pct(r.gap, 2)], ["Thời gian", (r) => duration(r.runtime_ms)]] as [string, (r: Solve) => string][])
          .map(([t, f]) => <tr key={t}><th scope="row">{t}</th><td>{f(c.nominal.result)}</td><td>{f(c.robust.result)}</td></tr>)}</tbody></table>
    </details>
  </>);
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
