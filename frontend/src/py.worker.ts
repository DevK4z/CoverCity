/// <reference lib="webworker" />
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
const REPORTLAB = "reportlab==5.1.3";

interface Py {
  loadPackage(names: string[]): Promise<unknown>;
  unpackArchive(data: ArrayBuffer, format: string, opts: { extractDir: string }): void;
  runPython(code: string): unknown;
  runPythonAsync(code: string): Promise<unknown>;
}
interface Reply { toJs(): [number, string, Uint8Array]; destroy(): void }
type Call = (path: string, body?: string, id?: string) => Reply;
export interface Job { n: number; path: string; body?: string; id?: string }

async function boot(): Promise<{ py: Py; call: Call }> {
  const mod = (await import(/* @vite-ignore */ `${PYODIDE}pyodide.mjs`)) as { loadPyodide(o: { indexURL: string }): Promise<Py> };
  const [py, zip] = await Promise.all([
    mod.loadPyodide({ indexURL: PYODIDE }),
    fetch(new URL(/* @vite-ignore */ "../covercity.zip", self.location.href)).then((r) => {
      if (!r.ok) throw new Error(`Không tải được dữ liệu (${r.status}).`);
      return r.arrayBuffer();
    }),
  ]);
  await py.loadPackage(["numpy", "scipy", "pydantic", "micropip"]);
  py.unpackArchive(zip, "zip", { extractDir: "/app" });
  const call = py.runPython(`
import sys
sys.path.insert(0, "/app")
from covercity_api.local import LocalApi
LocalApi("/app/data").call`) as Call;
  return { py, call };
}

const ready = boot();
ready.catch(() => undefined);
let pdf: Promise<unknown> | null = null;

async function handle({ n, path, body, id }: Job) {
  try {
    const { py, call } = await ready;
    if (path.endsWith("/report.pdf")) {
      // deps=False: ReportLab khai báo Pillow mới hơn bản của Pyodide, nhưng báo cáo không dùng ảnh.
      pdf ??= py.loadPackage(["pillow", "charset-normalizer"]).then(() =>
        py.runPythonAsync(`import micropip\nawait micropip.install("${REPORTLAB}", deps=False)`));
      try { await pdf; } catch (e) { pdf = null; throw e; }
    }
    const r = call(path, body, id);
    const [status, type, bytes] = r.toJs();
    r.destroy();
    self.postMessage({ n, status, type, bytes });
  } catch (e) {
    self.postMessage({ n, error: e instanceof Error ? e.message.trim().split("\n").at(-1) : String(e) });
  }
}

let queue = Promise.resolve();
self.onmessage = (e: MessageEvent<Job>) => { queue = queue.then(() => handle(e.data)); };
