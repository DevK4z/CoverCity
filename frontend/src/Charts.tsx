import { useState } from "react";
import type { Comparison, CurvePoint } from "./api";
import { int, pct, points } from "./format";

const SERIES = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)"];

export function CompareChart({ data, names }: { data: Comparison; names: string[] }) {
  const rows = names.map((n, s) => ({ n, a: data.nominal.coverage[s]!, b: data.robust.coverage[s]! }));
  const worst = (k: "a" | "b") => rows.reduce((m, r) => Math.min(m, r[k]), 1);
  return (
    <figure className="chart">
      <div className="legend">
        <span><i style={{ background: SERIES[0] }} />Danh định</span>
        <span><i style={{ background: SERIES[1] }} />Bền vững</span>
      </div>
      {rows.map((r) => (
        <div className="bars" key={r.n}>
          <div className="bars-name">{r.n}<small>{points(r.b - r.a)}</small></div>
          {([["Danh định", r.a, "a"], ["Bền vững", r.b, "b"]] as const).map(([label, v, k], i) => (
            <div className="bar" key={label} title={`${r.n} – ${label}: ${pct(v, 2)}`}>
              <div style={{ width: `${v * 82}%`, background: SERIES[i] }} />
              <b>{pct(v)}</b>{v === worst(k) && <em>tồi nhất</em>}
            </div>
          ))}
        </div>
      ))}
    </figure>
  );
}

const W = 380, H = 230, M = { l: 38, r: 12, t: 10, b: 34 };

export function CurveChart({ data, names, budget }: { data: CurvePoint[]; names: string[]; budget: number }) {
  const [at, setAt] = useState<number | null>(null);
  const max = data.at(-1)?.budget || 1;
  const x = (b: number) => M.l + (b / max) * (W - M.l - M.r);
  const y = (v: number) => M.t + (1 - v) * (H - M.t - M.b);
  const p = at === null ? null : data[at]!;
  const move = (e: React.PointerEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const b = (((e.clientX - box.left) / box.width) * W - M.l) / (W - M.l - M.r) * max;
    setAt(data.reduce((best, q, k) => (Math.abs(q.budget - b) < Math.abs(data[best]!.budget - b) ? k : best), 0));
  };
  return (
    <figure className="chart">
      <div className="legend">{names.map((n, s) => <span key={n}><i style={{ background: SERIES[s % 4] }} />{n}</span>)}</div>
      <div className="plot">
        <svg viewBox={`0 0 ${W} ${H}`} onPointerMove={move} onPointerLeave={() => setAt(null)} role="img"
          aria-label="Phần nhu cầu được phủ theo ngân sách; số liệu đầy đủ ở bảng bên dưới">
          {[0, 0.25, 0.5, 0.75, 1].map((v) => (
            <g key={v}><line x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)} className="grid" />
              <text x={M.l - 6} y={y(v) + 4} textAnchor="end">{100 * v}%</text></g>))}
          {[0, 0.25, 0.5, 0.75, 1].map((v) => <text key={v} x={x(v * max)} y={H - 18} textAnchor="middle">{int(v * max)}</text>)}
          <text x={(W + M.l) / 2} y={H - 3} textAnchor="middle">Ngân sách (đơn vị chi phí)</text>
          <line x1={x(budget)} x2={x(budget)} y1={M.t} y2={H - M.b} className="now" />
          <text x={x(budget) + 4} y={H - M.b - 6}>đang chọn</text>
          {names.map((n, s) => <polyline key={n} fill="none" stroke={SERIES[s % 4]} strokeWidth="2" strokeLinejoin="round"
            points={data.map((q) => `${x(q.budget)},${y(q.coverage[s]!)}`).join(" ")} />)}
          {p && <g><line x1={x(p.budget)} x2={x(p.budget)} y1={M.t} y2={H - M.b} className="cross" />
            {names.map((n, s) => <circle key={n} cx={x(p.budget)} cy={y(p.coverage[s]!)} r="4" fill={SERIES[s % 4]} stroke="#fff" strokeWidth="2" />)}</g>}
        </svg>
        {p && <div className="tip" style={{ left: `${(x(p.budget) / W) * 100}%`, transform: `translateX(${p.budget > max / 2 ? "-108%" : "8%"})` }}>
          <b>Ngân sách {int(p.budget)}</b><span>{p.n_stations} trạm</span>
          {names.map((n, s) => <span key={n}><i style={{ background: SERIES[s % 4] }} />{n}: {pct(p.coverage[s]!)}</span>)}</div>}
      </div>
      <details><summary>Xem bảng số liệu</summary>
        <table><thead><tr><th>Ngân sách</th><th>Trạm</th>{names.map((n) => <th key={n}>{n}</th>)}</tr></thead>
          <tbody>{data.map((q) => <tr key={q.budget}><td>{int(q.budget)}</td><td>{q.n_stations}</td>{q.coverage.map((v, s) => <td key={s}>{pct(v)}</td>)}</tr>)}</tbody></table>
      </details>
    </figure>
  );
}
