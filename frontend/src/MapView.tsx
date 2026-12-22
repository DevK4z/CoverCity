import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef } from "react";
import type { Area, Isochrone, Solution } from "./api";
import { int, kindName, minutes, placeName } from "./format";

export type Layer = "coverage" | "demand";
/** Ramp tuần tự một sắc (xanh), nhạt = ít nhu cầu. */
export const RAMP = ["#dbeafe", "#b6d5f8", "#84b9f3", "#519ced", "#2370cd", "#1757ac", "#0e3d7e"];
export const COVER = { none: "#f08a4b", once: "#7fb6ef", twice: "#1d5fb8" };

const escape = (s: string) => s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

/** Ngưỡng phân vị để ramp dùng hết dải màu dù phân bố lệch. */
export function breaks(w: number[]): number[] {
  const s = [...w].sort((a, b) => a - b);
  return RAMP.slice(1).map((_, k) => s[Math.floor(((k + 1) / RAMP.length) * s.length)] ?? 0);
}

interface Props {
  area: Area; scenario: number; layer: Layer; solution: Solution | null; isochrone: Isochrone | null;
  radius: number; focus: number | null; onFocus: (j: number | null) => void; showCandidates: boolean;
}

export function MapView({ area, scenario, layer, solution, isochrone, radius, focus, onFocus, showCandidates }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);

  useEffect(() => {
    const m = L.map(host.current!, { preferCanvas: true, zoomControl: false, attributionControl: true });
    L.control.zoom({ position: "bottomright", zoomInTitle: "Phóng to", zoomOutTitle: "Thu nhỏ" }).addTo(m);
    L.control.scale({ imperial: false, position: "bottomright" }).addTo(m);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, className: "tiles",
      attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> · dân số <a href="https://www.worldpop.org">WorldPop</a>',
    }).addTo(m);
    m.createPane("cells").style.zIndex = "350";
    m.createPane("iso").style.zIndex = "380";
    map.current = m;
    const ro = new ResizeObserver(() => m.invalidateSize());
    ro.observe(host.current!);
    return () => { ro.disconnect(); m.remove(); map.current = null; };
  }, []);

  useEffect(() => {
    const m = map.current!;
    const [dx, dy] = area.cell_size;
    m.fitBounds([
      [Math.min(...area.cell_lat) - dy, Math.min(...area.cell_lon) - dx],
      [Math.max(...area.cell_lat) + dy, Math.max(...area.cell_lon) + dx]], { padding: [24, 24] });
    if (!area.boundary) return;
    const b = L.geoJSON(area.boundary, { interactive: false, style: { color: "#16303f", weight: 2, opacity: 0.7, fill: false, dashArray: "6 5" } }).addTo(m);
    return () => { b.remove(); };
  }, [area]);

  useEffect(() => {
    const m = map.current!;
    const renderer = L.canvas({ pane: "cells" });
    const group = L.layerGroup().addTo(m);
    const w = area.weights[scenario] ?? [];
    const cut = breaks(w);
    const [hx, hy] = [area.cell_size[0] / 2, area.cell_size[1] / 2];
    area.cell_lon.forEach((x, i) => {
      const y = area.cell_lat[i]!;
      const count = solution?.cover_count[i] ?? 0;
      let color: string, opacity: number;
      if (layer === "demand" || !solution) {
        color = RAMP[cut.filter((c) => w[i]! >= c).length]!;
        opacity = 0.75;
      } else {
        color = count === 0 ? COVER.none : count === 1 ? COVER.once : COVER.twice;
        opacity = count === 0 ? 0.42 : 0.5;
      }
      L.rectangle([[y - hy, x - hx], [y + hy, x + hx]], { pane: "cells", renderer, stroke: false, fillColor: color, fillOpacity: opacity })
        .bindTooltip(() => `Khoảng <b>${int(w[i]!)}</b> người cần trạm ở ô này<br>${solution ? (count ? `Tới được ${count} trạm trong ${minutes(radius)}` : `<b>Không</b> tới được trạm nào trong ${minutes(radius)}`) : ""}`, { sticky: true, direction: "top", offset: [0, -6] })
        .addTo(group);
    });
    return () => { group.remove(); renderer.remove(); };
  }, [area, scenario, layer, solution, radius]);

  useEffect(() => {
    if (!isochrone) return;
    const m = map.current!;
    const renderer = L.canvas({ pane: "iso" });
    const lines = isochrone.segments.map((s): L.LatLngTuple[] => [[s[1], s[0]], [s[3], s[2]]]);
    const halo = L.polyline(lines, { pane: "iso", renderer, color: "#fff", weight: 5, opacity: 0.9, interactive: false }).addTo(m);
    const line = L.polyline(lines, { pane: "iso", renderer, color: "#d9580d", weight: 2.2, opacity: 0.95, interactive: false }).addTo(m);
    return () => { halo.remove(); line.remove(); renderer.remove(); };
  }, [isochrone]);

  useEffect(() => {
    const m = map.current!;
    const group = L.layerGroup().addTo(m);
    const chosen = new Map((solution?.result.selected_stations ?? []).map((j, k) => [j, k + 1]));
    if (showCandidates) {
      const renderer = L.canvas({ pane: "iso" });
      for (const c of area.candidates) {
        if (chosen.has(c.id)) continue;
        L.circleMarker([c.lat, c.lon], { renderer, radius: 3.5, color: "#fff", weight: 1, fillColor: "#46606e", fillOpacity: 0.9 })
          .bindTooltip(`${escape(placeName(c.name))}<br>${escape(kindName(c.kind))} · chi phí ${int(c.cost)}`, { direction: "top" }).addTo(group);
      }
    }
    for (const [j, order] of chosen) {
      const c = area.candidates[j]!;
      L.marker([c.lat, c.lon], {
        keyboard: true, title: "", alt: `Trạm ${order}: ${c.name}`, zIndexOffset: 1000 + (focus === j ? 1000 : 0),
        icon: L.divIcon({ className: `pin ${focus === j ? "pin-focus" : ""}`, html: `<span>${order}</span>`, iconSize: [28, 28] }),
      }).bindTooltip(`<b>Trạm ${order}. ${escape(placeName(c.name))}</b><br>${escape(kindName(c.kind))} · chi phí ${int(c.cost)}<br><i>Bấm để xem đường đi tới trạm</i>`, { direction: "top", offset: [0, -12] })
        .on("click", () => onFocus(focus === j ? null : j)).addTo(group);
    }
    return () => { group.remove(); };
  }, [area, solution, focus, onFocus, showCandidates]);

  useEffect(() => {
    if (focus === null) return;
    const c = area.candidates[focus];
    if (c) map.current!.panTo([c.lat, c.lon], { animate: true });
  }, [focus, area]);

  return <div ref={host} className="map" role="application" aria-label={`Bản đồ ${area.name}`} />;
}
