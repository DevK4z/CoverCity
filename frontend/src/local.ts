import type { Job } from "./py.worker";

interface Pending { job: Job; resolve: (r: Response) => void; reject: (e: Error) => void }
type Answer = { n: number; error: string } | { n: number; status: number; type: string; bytes: Uint8Array<ArrayBuffer> };

let worker: Worker | null = null;
let count = 0;
const pending = new Map<number, Pending>();
/** Khu vực đã nạp, để dựng lại sau khi khởi động lại worker. */
const uploads = new Map<string, string>();

function start(): Worker {
  const w = new Worker(new URL("./py.worker.ts", import.meta.url), { type: "module" });
  w.onmessage = (e: MessageEvent<Answer>) => {
    const p = pending.get(e.data.n);
    if (!p) return;
    pending.delete(e.data.n);
    if ("error" in e.data) p.reject(new Error(`Bộ tính toán trong trình duyệt gặp lỗi: ${e.data.error}`));
    else p.resolve(new Response(e.data.bytes, { status: e.data.status, headers: { "Content-Type": e.data.type } }));
  };
  w.onerror = () => {
    for (const p of pending.values()) p.reject(new Error("Không khởi động được bộ tính toán. Tải lại trang để thử lại."));
    pending.clear();
    w.terminate();
    if (worker === w) worker = null;
  };
  for (const [id, body] of uploads) w.postMessage({ n: -1, path: "/areas", body, id } satisfies Job);
  return w;
}

/** Python không ngắt giữa chừng được, nên hủy một bài nặng nghĩa là dựng lại worker. */
function cancel(n: number) {
  const p = pending.get(n);
  if (!p) return;
  pending.delete(n);
  if (!/\/(optimize|compare|curve|report\.pdf|export\.csv)$/.test(p.job.path)) return;
  worker?.terminate();
  worker = start();
  for (const q of pending.values()) worker.postMessage(q.job);
}

export async function localRequest(path: string, body?: unknown, signal?: AbortSignal): Promise<Response> {
  signal?.throwIfAborted();
  worker ??= start();
  const n = ++count;
  const text = body === undefined ? undefined : JSON.stringify(body);
  const id = path === "/areas" && text ? `custom-${crypto.randomUUID()}` : undefined;
  const r = await new Promise<Response>((resolve, reject) => {
    const job: Job = { n, path, body: text, id };
    pending.set(n, { job, resolve, reject });
    signal?.addEventListener("abort", () => { cancel(n); reject(new DOMException("Đã hủy", "AbortError")); }, { once: true });
    worker!.postMessage(job);
  });
  if (r.ok) { if (id && text) uploads.set(id, text); return r; }
  const detail: unknown = await r.json().then((d: { detail?: unknown }) => d.detail);
  if (typeof detail === "string") throw new Error(detail);
  const first = Array.isArray(detail) ? (detail[0] as { loc: unknown[]; msg: string }) : null;
  throw new Error(first ? `Dữ liệu không hợp lệ ở ${first.loc.slice(1).join(" → ")}: ${first.msg}` : `Lỗi ${r.status}.`);
}
