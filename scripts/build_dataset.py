"""Dựng bộ dữ liệu ca nghiên cứu từ OSM (Geofabrik) và WorldPop.

Chỉ cần chạy lại khi muốn cập nhật dữ liệu: kết quả đã đóng gói sẵn trong
``data/caugiay``. Script này được phép dùng thư viện GIS; ``covercity_core``
thì không.

    python scripts/build_dataset.py --pbf vietnam.osm.pbf --pop pop2025.tif
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np
import osmium
import rasterio
import shapely
import shapely.wkb
from rasterio.mask import mask

# Xấp xỉ quận Cầu Giấy cũ: ba phường sau sắp xếp 01/07/2025 (xem data/SOURCES.md).
WARDS = {19335052: "Yên Hòa", 19335053: "Cầu Giấy", 19335054: "Nghĩa Đô"}
BUFFER_M = 1500.0  # đường ngoài ranh giới vẫn được dùng để đi lại
LAT0 = 21.03
M_LAT = 111_320.0
M_LON = M_LAT * math.cos(math.radians(LAT0))
ACCESS_KMH = 10.0  # tốc độ từ tâm ô / cổng trạm tới nút đường gần nhất

# Tốc độ đô thị giả định (km/h): tĩnh, không đo từ dữ liệu giao thông.
SPEED = {
    "motorway": 60, "trunk": 40, "primary": 30, "secondary": 26, "tertiary": 23,
    "unclassified": 18, "residential": 15, "living_street": 12, "service": 12,
}
# Loại điểm -> chi phí tương đối giả định (đơn vị chi phí, KHÔNG phải tiền thật).
BASE_COST = {
    "parking": 6, "fuel": 8, "charging_station": 5, "marketplace": 9, "mall": 12,
    "supermarket": 10, "school": 9, "university": 9, "hospital": 11, "clinic": 9,
    "community_centre": 7, "townhall": 8, "park": 7, "sports_centre": 8, "bus_station": 8,
}
KIND_VI = {
    "parking": "Bãi đỗ xe",
    "fuel": "Trạm xăng",
    "charging_station": "Trạm sạc",
    "marketplace": "Chợ",
    "mall": "Trung tâm thương mại",
    "supermarket": "Siêu thị",
    "school": "Trường học",
    "university": "Đại học, cao đẳng",
    "hospital": "Bệnh viện",
    "clinic": "Phòng khám",
    "community_centre": "Nhà văn hóa",
    "townhall": "Trụ sở phường",
    "park": "Công viên",
    "sports_centre": "Trung tâm thể thao",
    "bus_station": "Bến xe",
}
# Mô hình kịch bản: phần alpha của nhu cầu dịch chuyển theo mật độ điểm hút.
SCENARIOS = {
    "ngay_thuong": (0.35, {"office", "university", "school", "bank", "townhall", "hospital"}),
    "cuoi_tuan": (0.35, {"mall", "supermarket", "marketplace", "park", "restaurant", "cafe",
                         "sports_centre", "cinema", "place_of_worship"}),
    "gio_cao_diem": (0.45, {"__main_road__"}),
}
KERNEL_M = 300.0


def xy(lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    return np.column_stack([np.asarray(lon) * M_LON, np.asarray(lat) * M_LAT])


def poi_kind(tags: dict[str, str]) -> str | None:
    if tags.get("office"):
        return "office"
    for key in ("amenity", "shop", "leisure"):
        if tags.get(key):
            return "university" if tags[key] == "college" else tags[key]
    return None


def read_osm(pbf: str):
    wkb = osmium.geom.WKBFactory()
    parts = []
    key = osmium.filter.KeyFilter("boundary")
    for o in osmium.FileProcessor(pbf).with_areas(key).with_filter(key):
        if o.is_area() and not o.from_way() and o.orig_id() in WARDS:
            parts.append(shapely.wkb.loads(wkb.create_multipolygon(o), hex=True))
    if len(parts) != len(WARDS):
        raise SystemExit(f"Thiếu ranh giới phường: chỉ tìm thấy {len(parts)}/{len(WARDS)}")
    district = shapely.union_all(parts)
    x0, y0, x1, y1 = district.bounds
    box = (x0 - BUFFER_M / M_LON, y0 - BUFFER_M / M_LAT, x1 + BUFFER_M / M_LON, y1 + BUFFER_M / M_LAT)

    def inside(lon: float, lat: float) -> bool:
        return box[0] <= lon <= box[2] and box[1] <= lat <= box[3]

    ways, pois = [], []
    keys = osmium.filter.KeyFilter("highway", "amenity", "shop", "leisure", "office")
    for o in osmium.FileProcessor(pbf).with_locations().with_filter(keys):
        tags = {t.k: t.v for t in o.tags}
        if o.is_node():
            if inside(o.lon, o.lat) and (k := poi_kind(tags)):
                pois.append((f"n{o.id}", k, tags.get("name", ""), o.lon, o.lat))
        elif o.is_way():
            pts = [(n.ref, n.lon, n.lat) for n in o.nodes if n.location.valid()]
            if len(pts) < 2 or not inside(pts[0][1], pts[0][2]):
                continue
            hw = tags.get("highway", "").removesuffix("_link")
            if hw in SPEED and tags.get("area") != "yes" and tags.get("access") not in ("no", "private"):
                ow = tags.get("oneway", "no")
                if tags.get("junction") == "roundabout":
                    ow = "yes"
                ways.append((hw, ow, pts))
            elif not tags.get("highway") and (k := poi_kind(tags)):
                pois.append((f"w{o.id}", k, tags.get("name", ""),
                             sum(p[1] for p in pts) / len(pts), sum(p[2] for p in pts) / len(pts)))
    return district, ways, pois


def build_graph(ways):
    """Nút = giao điểm/đầu mút/đỉnh hình học; giữ mọi đỉnh để snap chính xác."""
    ids: dict[int, int] = {}
    lon: list[float] = []
    lat: list[float] = []
    edges: dict[tuple[int, int], float] = {}
    main: set[int] = set()
    for hw, ow, pts in ways:
        idx = []
        for ref, x, y in pts:
            if ref not in ids:
                ids[ref] = len(ids)
                lon.append(x)
                lat.append(y)
            idx.append(ids[ref])
        if hw in ("trunk", "primary", "secondary", "tertiary"):
            main.update(idx)
        for u, v in zip(idx, idx[1:]):
            if u == v:
                continue
            m = math.hypot((lon[u] - lon[v]) * M_LON, (lat[u] - lat[v]) * M_LAT)
            sec = max(m, 0.1) / (SPEED[hw] / 3.6)
            if ow != "-1":
                edges[u, v] = min(sec, edges.get((u, v), math.inf))
            if ow in ("no", "-1", "reversible", "alternating"):
                edges[v, u] = min(sec, edges.get((v, u), math.inf))
    n = len(ids)
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    uv = np.array(list(edges))
    w = np.array(list(edges.values()))
    comp = connected_components(coo_matrix((w, (uv[:, 0], uv[:, 1])), shape=(n, n)), connection="strong")[1]
    keep = comp == np.bincount(comp).argmax()  # thành phần liên thông mạnh lớn nhất
    new = np.cumsum(keep) - 1
    sel = keep[uv[:, 0]] & keep[uv[:, 1]]
    uv, w = new[uv[sel]], w[sel]
    order = np.lexsort((uv[:, 1], uv[:, 0]))
    uv, w = uv[order], w[order]
    m = int(keep.sum())
    indptr = np.concatenate([[0], np.cumsum(np.bincount(uv[:, 0], minlength=m))])
    is_main = np.zeros(n, bool)
    is_main[list(main)] = True
    print(f"Mạng đường: {m}/{n} nút trong SCC lớn nhất, {len(w)} cung")
    return indptr, uv[:, 1], w, np.array(lon)[keep], np.array(lat)[keep], is_main[keep]


def main() -> None:
    from scipy.spatial import cKDTree

    ap = argparse.ArgumentParser()
    ap.add_argument("--pbf", required=True)
    ap.add_argument("--pop", required=True)
    ap.add_argument("--out", default=str(Path(__file__).parents[1] / "data" / "caugiay"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    district, ways, pois = read_osm(args.pbf)
    indptr, indices, weights, nlon, nlat, is_main = build_graph(ways)
    tree = cKDTree(xy(nlon, nlat))
    np.savez_compressed(out / "network.npz", indptr=indptr.astype(np.int32), indices=indices.astype(np.int32),
                        weights=weights.astype(np.float32), lon=nlon, lat=nlat)

    # --- Ô nhu cầu: pixel WorldPop ~100 m chia 2x2, dân số chia đều.
    with rasterio.open(args.pop) as r:
        arr, tr = mask(r, [district], crop=True)
        a, nod = arr[0].astype(float), r.nodata
    rows, cols = np.nonzero((a != nod) & (a > 0))
    lon_c, lat_c, pop, parent = [], [], [], []
    for k, (r_, c_) in enumerate(zip(rows, cols)):
        for dy in (0.25, 0.75):
            for dx in (0.25, 0.75):
                x, y = tr * (c_ + dx, r_ + dy)
                lon_c.append(x)
                lat_c.append(y)
                pop.append(a[r_, c_] / 4)
                parent.append(k)
    lon_c, lat_c, pop = map(np.array, (lon_c, lat_c, pop))
    cxy = xy(lon_c, lat_c)
    cd, cn = tree.query(cxy)

    # --- Trọng số kịch bản: giữ nguyên tổng, chuyển phần alpha theo mật độ điểm hút.
    scen = {}
    for name, (alpha, kinds) in SCENARIOS.items():
        pts = xy(nlon[is_main], nlat[is_main]) if kinds == {"__main_road__"} else \
            xy(*np.array([(p[3], p[4]) for p in pois if p[1] in kinds]).T)
        g = np.zeros(len(pop))
        for s in range(0, len(pts), 500):
            d2 = ((cxy[:, None, :] - pts[None, s:s + 500, :]) ** 2).sum(-1)
            g += np.exp(-d2 / (2 * KERNEL_M**2)).sum(1)
        scen[name] = pop.sum() * ((1 - alpha) * pop / pop.sum() + alpha * g / g.sum())
        print(f"  kịch bản {name}: {len(pts)} điểm hút, alpha={alpha}")
    with open(out / "cells.csv", "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["id", "lon", "lat", "node", "access_s", "population", "parent_pixel", *scen])
        for i in range(len(pop)):
            wr.writerow([i, f"{lon_c[i]:.6f}", f"{lat_c[i]:.6f}", cn[i], f"{cd[i] / (ACCESS_KMH / 3.6):.2f}",
                         f"{pop[i]:.4f}", parent[i], *(f"{scen[s][i]:.4f}" for s in scen)])

    # --- Vị trí ứng viên trong ranh giới; bỏ trùng cùng loại trong bán kính 40 m.
    dens_tree = cKDTree(cxy)
    shapely.prepare(district)
    cand = sorted(p for p in pois if p[1] in BASE_COST and district.contains(shapely.Point(p[3], p[4])))
    kept, kxy = [], []
    for p in cand:
        q = xy([p[3]], [p[4]])[0]
        if any(k[1] == p[1] and np.hypot(*(q - z)) < 40 for k, z in zip(kept, kxy)):
            continue
        kept.append(p)
        kxy.append(q)
    kxy = np.array(kxy)
    local = np.array([pop[ix].sum() for ix in dens_tree.query_ball_point(kxy, 300)])
    rank = local.argsort().argsort() / max(1, len(local) - 1)
    jd, jn = tree.query(kxy)
    with open(out / "candidates.csv", "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["id", "osm_id", "name", "kind", "lon", "lat", "node", "access_s", "cost"])
        for j, p in enumerate(kept):
            wr.writerow([j, p[0], p[2] or f"{KIND_VI[p[1]]} chưa có tên ({p[0]})", p[1], f"{p[3]:.6f}", f"{p[4]:.6f}", jn[j],
                         f"{jd[j] / (ACCESS_KMH / 3.6):.2f}", BASE_COST[p[1]] + round(4 * rank[j])])
    (out / "boundary.geojson").write_text(json.dumps(
        {"type": "Feature", "properties": {"name": "Khu vực quận Cầu Giấy cũ"},
         "geometry": shapely.geometry.mapping(shapely.simplify(district, 2e-5))}))
    (out / "meta.json").write_text(json.dumps({
        "id": "caugiay", "name": "Khu vực quận Cầu Giấy cũ, Hà Nội", "service": "Trạm sạc xe điện",
        "scenarios": {k: v for k, v in zip(scen, ("Ngày thường", "Cuối tuần", "Giờ cao điểm"))},
        "nominal": "ngay_thuong", "wards_osm": WARDS, "access_kmh": ACCESS_KMH, "speed_kmh": SPEED,
        "scenario_alpha": {k: v[0] for k, v in SCENARIOS.items()}, "kernel_m": KERNEL_M,
        "base_cost": BASE_COST}, ensure_ascii=False, indent=1))
    print(f"|I|={len(pop)} (từ {len(rows)} pixel), dân={pop.sum():.0f}, |J|={len(kept)}")
    print(Counter(p[1] for p in kept))
    print("snap ô: median %.0f m, max %.0f m" % (np.median(cd), cd.max()))


if __name__ == "__main__":
    main()
