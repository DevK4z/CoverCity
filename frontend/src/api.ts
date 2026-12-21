export type Mode = "nominal" | "robust";
export type Method = "greedy" | "greedy-cardinality" | "milp" | "exact" | "enumerate";

export interface AreaSummary {
  id: string; name: string; service: string; n_cells: number; n_candidates: number;
  n_nodes: number; n_arcs: number; population: number; scenarios: Record<string, string>;
}
export interface Candidate { id: number; name: string; kind: string; lon: number; lat: number; cost: number }
export interface Area extends AreaSummary {
  candidates: Candidate[]; cell_lon: number[]; cell_lat: number[]; cell_size: [number, number];
  weights: number[][]; boundary: GeoJSON.Feature | null;
}
export interface Solve {
  status: "optimal" | "feasible" | "infeasible" | "unknown"; selected_stations: number[];
  objective: number | null; lb: number | null; ub: number | null; gap: number | null;
  runtime_ms: number; solver_info: string; stop_reason: string; total_cost: number; guarantee: string | null;
}
export interface Solution {
  result: Solve; scenarios: string[]; coverage: number[]; double_coverage: number[];
  cover_count: number[]; outage: [number, number][];
}
export interface Comparison {
  scenarios: string[]; nominal: Solution; robust: Solution; worst_case_gain: number; price_of_robustness: number;
}
export interface CurvePoint { budget: number; n_stations: number; coverage: number[]; result: Solve }
export interface Isochrone { segments: [number, number, number, number, number][]; cells: number[] }

export interface Query {
  radius_s: number; budget: number; max_stations: number | null; mode: Mode; nominal_scenario: number;
  method: Method; overlap_penalty: number; double_bonus: number; min_double_fraction: number; time_limit_s: number;
}

/** Bản GitHub Pages không có máy chủ: cùng mã Python chạy trong Web Worker (Pyodide). */
export const IN_BROWSER = import.meta.env.VITE_IN_BROWSER === "1";

async function request(path: string, body?: unknown, signal?: AbortSignal): Promise<Response> {
  if (IN_BROWSER) return (await import("./local")).localRequest(path, body, signal);
  let r: Response;
  try {
    r = await fetch(`/api${path}`, body === undefined ? { signal } : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new Error("Không kết nối được máy chủ CoverCity. Kiểm tra API đang chạy rồi thử lại.");
  }
  if (!r.ok) {
    const detail: unknown = await r.json().then((d: { detail?: unknown }) => d.detail, () => null);
    if (typeof detail === "string") throw new Error(detail);
    if (Array.isArray(detail)) {
      const first = detail[0] as { loc?: unknown[]; msg?: string } | undefined;
      throw new Error(`Dữ liệu không hợp lệ ở ${first?.loc?.slice(1).join(" → ") ?? "?"}: ${first?.msg ?? ""}`);
    }
    throw new Error(`Máy chủ báo lỗi ${r.status}.`);
  }
  return r;
}

const json = async <T,>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> =>
  (await (await request(path, body, signal)).json()) as T;

export const api = {
  areas: () => json<AreaSummary[]>("/areas"),
  addArea: (a: unknown) => json<AreaSummary>("/areas", a),
  area: (id: string, s?: AbortSignal) => json<Area>(`/areas/${id}`, undefined, s),
  optimize: (id: string, q: Query, s?: AbortSignal) => json<Solution>(`/areas/${id}/optimize`, q, s),
  compare: (id: string, q: Query, s?: AbortSignal) => json<Comparison>(`/areas/${id}/compare`, q, s),
  curve: (id: string, q: Query, budgets: number[], s?: AbortSignal) =>
    json<CurvePoint[]>(`/areas/${id}/curve`, { ...q, budgets }, s),
  isochrone: (id: string, stations: number[], radius_s: number, s?: AbortSignal) =>
    json<Isochrone>(`/areas/${id}/isochrone`, { stations, radius_s }, s),
  download: async (id: string, kind: "report.pdf" | "export.csv", q: Query, filename: string) => {
    save(await (await request(`/areas/${id}/${kind}`, q)).blob(), filename);
  },
};

export function save(blob: Blob, filename: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10_000);
}
