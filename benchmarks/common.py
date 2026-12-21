"""Tiện ích chung: seed, cấu hình máy, trung vị + IQR, ghi JSON/Markdown."""
from __future__ import annotations

import json
import platform
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import scipy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core" / "src"))
DATA = ROOT / "data" / "caugiay"
OUT = ROOT / "benchmarks" / "results"
SEED = 20260401
SMOKE = "--smoke" in sys.argv


def machine() -> dict[str, str]:
    cpu = platform.processor()
    try:
        if sys.platform == "darwin":
            cpu = subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
        else:
            cpu = next(x.split(":")[1].strip() for x in open("/proc/cpuinfo") if x.startswith("model name"))
    except (OSError, StopIteration, subprocess.SubprocessError):
        pass
    return {"cpu": cpu, "os": platform.platform(), "python": platform.python_version(),
            "numpy": np.__version__, "scipy": scipy.__version__}


def stats(xs: list[float]) -> dict[str, float]:
    q1, med, q3 = np.percentile(xs, [25, 50, 75])
    return {"median": float(med), "q1": float(q1), "q3": float(q3), "iqr": float(q3 - q1), "n": len(xs)}


def timed(f: Callable[[], Any], repeats: int) -> tuple[Any, dict[str, float]]:
    out, ts = None, []
    for _ in range(repeats):
        t = time.perf_counter()
        out = f()
        ts.append((time.perf_counter() - t) * 1e3)
    return out, stats(ts)


def ms(s: dict[str, float]) -> str:
    return f"{s['median']:,.1f} (IQR {s['iqr']:,.1f})"


def table(head: list[str], rows: list[list[Any]]) -> str:
    return "\n".join(["| " + " | ".join(map(str, r)) + " |" for r in [head, ["---"] * len(head), *rows]])


def write(name: str, title: str, data: dict[str, Any], sections: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    suffix = "_smoke" if SMOKE else ""
    m = machine()
    (OUT / f"{name}{suffix}.json").write_text(
        json.dumps({"machine": m, "seed": SEED, "smoke": SMOKE, **data}, ensure_ascii=False, indent=1) + "\n")
    env = f"Máy: {m['cpu']}, {m['os']}. Python {m['python']}, NumPy {m['numpy']}, SciPy {m['scipy']}. Seed {SEED}."
    (OUT / f"{name}{suffix}.md").write_text("\n\n".join([f"# {title}", env, *sections]) + "\n")
    print(f"✓ {name}{suffix}")
