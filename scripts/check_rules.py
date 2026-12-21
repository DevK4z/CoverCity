"""Kiểm tra tĩnh cho CI: R1 (không dùng thư viện đồ thị trong lõi) và M6 (không sorry)."""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BANNED = {"networkx", "osmnx", "igraph", "graph_tool", "ortools", "pulp", "sklearn"}
bad = []
for f in (ROOT / "core" / "src").rglob("*.py"):
    for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
        names = [a.name for a in n.names] if isinstance(n, ast.Import) else \
            [n.module or ""] if isinstance(n, ast.ImportFrom) else []
        bad += [f"{f.name}:{n.lineno}: import {m}" for m in names
                if m.split(".")[0] in BANNED or m.startswith("scipy.sparse.csgraph")]
for f in (ROOT / "lean").glob("CoverCity/*.lean"):
    text = re.sub(r"/-.*?-/|--[^\n]*", "", f.read_text(encoding="utf-8"), flags=re.S)
    bad += [f"{f.name}: {w}" for w in re.findall(r"\b(sorry|admit|native_decide|axiom)\b", text)]
print("\n".join(bad) or "Đạt: lõi không import thư viện cấm, Lean không có sorry/admit/axiom.")
sys.exit(bool(bad))
