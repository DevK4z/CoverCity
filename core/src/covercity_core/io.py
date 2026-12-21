"""Nạp/lưu bộ dữ liệu; mọi lỗi định dạng đều thành ``ValidationError`` (R6)."""
from __future__ import annotations

import csv
import json
import zipfile
from pathlib import Path

import numpy as np

from .models import Candidate, Dataset, DemandGrid, FloatArray, RoadNetwork, ValidationError

CELL_COLUMNS = ("id", "lon", "lat", "node", "access_s", "population")
CAND_COLUMNS = ("id", "name", "kind", "lon", "lat", "node", "access_s", "cost")


def save_network(net: RoadNetwork, path: str | Path) -> None:
    np.savez_compressed(path, indptr=net.indptr.astype(np.int32), indices=net.indices.astype(np.int32),
                        weights=net.weights.astype(np.float32), lon=net.lon, lat=net.lat)


def load_network(path: str | Path) -> RoadNetwork:
    try:
        with np.load(path, allow_pickle=False) as z:
            return RoadNetwork(z["indptr"].astype(np.int64), z["indices"].astype(np.int64),
                               z["weights"].astype(np.float64), z["lon"].astype(np.float64),
                               z["lat"].astype(np.float64))
    except ValidationError:
        raise
    except (OSError, KeyError, ValueError, IndexError, zipfile.BadZipFile) as e:
        raise ValidationError(f"Không đọc được mạng đường {Path(path).name}: {e}") from e


def _read_csv(path: Path, required: tuple[str, ...]) -> list[dict[str, str]]:
    try:
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            missing = [c for c in required if c not in (reader.fieldnames or [])]
            if missing:
                raise ValidationError(f"{path.name}: thiếu cột {', '.join(missing)}")
            return list(reader)
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise ValidationError(f"Không đọc được {path.name}: {e}") from e


def _column(rows: list[dict[str, str]], name: str, file: str) -> FloatArray:
    out = np.empty(len(rows), dtype=np.float64)
    for k, row in enumerate(rows):
        try:
            out[k] = float(row[name])
        except (TypeError, ValueError) as e:
            raise ValidationError(f"{file} dòng {k + 2}: cột {name} không phải số ({row[name]!r})") from e
    if not bool(np.all(np.isfinite(out))):
        raise ValidationError(f"{file}: cột {name} có giá trị vô hạn hoặc NaN")
    return out


def load_dataset(folder: str | Path) -> Dataset:
    root = Path(folder)
    try:
        meta = json.loads((root / "meta.json").read_text(encoding="utf-8"))
        names = tuple(meta["scenarios"])
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise ValidationError(f"meta.json không hợp lệ: {e}") from e
    if not names:
        raise ValidationError("meta.json: cần ít nhất một kịch bản")
    net = load_network(root / "network.npz")
    cells = _read_csv(root / "cells.csv", CELL_COLUMNS + names)
    cand = _read_csv(root / "candidates.csv", CAND_COLUMNS)
    if not cells or not cand:
        raise ValidationError("Bộ dữ liệu cần ít nhất một ô nhu cầu và một ứng viên")
    c = {k: _column(cells, k, "cells.csv") for k in CELL_COLUMNS[1:] + names}
    grid = DemandGrid(c["lon"], c["lat"], c["node"].astype(np.int64), c["access_s"], c["population"], names,
                      np.stack([c[s] for s in names]))
    if bool(np.any(grid.weights < 0)):
        raise ValidationError("cells.csv: trọng số nhu cầu âm")
    q = {k: _column(cand, k, "candidates.csv") for k in ("lon", "lat", "node", "access_s", "cost")}
    stations = tuple(
        Candidate(j, r["name"], r["kind"], float(q["lon"][j]), float(q["lat"][j]), int(q["node"][j]),
                  float(q["access_s"][j]), float(q["cost"][j])) for j, r in enumerate(cand))
    return Dataset(net, grid, stations, meta)


def save_dataset(ds: Dataset, folder: str | Path) -> None:
    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    meta = {**ds.meta, "scenarios": ds.meta.get("scenarios", {s: s for s in ds.grid.scenarios})}
    (root / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    save_network(ds.network, root / "network.npz")
    g = ds.grid
    with open(root / "cells.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([*CELL_COLUMNS, *g.scenarios])
        for i in range(len(g)):
            w.writerow([i, g.lon[i], g.lat[i], g.node[i], g.access_s[i], g.population[i], *g.weights[:, i]])
    with open(root / "candidates.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(CAND_COLUMNS)
        for c in ds.candidates:
            w.writerow([c.id, c.name, c.kind, c.lon, c.lat, c.node, c.access_s, c.cost])
