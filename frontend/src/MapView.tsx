import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef } from "react";
import type { Area, Isochrone, Solution } from "./api";
import { int, kindLetter, kindName, minutes } from "./format";

export type Layer = "coverage" | "demand";
const RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"];
export const COVER = { none: "#ec4647", once: "#84b9f3", twice: "#1b64be" };
export const rampColors = RAMP;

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
    const m = L.map(host.current!, { preferCanvas: true, zoomControl: false });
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
      [Math.max(...area.cell_lat) + dy, Math.max(...area.cell_lon) + dx]], { padding: [12, 12] });
    if (!area.boundary) return;
    const b = L.geoJSON(area.boundary, { interactive: false, style: { color: "#16303f", weight: 1.5, fill: false, dashArray: "5 4" } }).addTo(m);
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
        opacity = 0.72;
      } else {
        color = count === 0 ? COVER.none : count === 1 ? COVER.once : COVER.twice;
        opacity = count === 0 ? 0.3 : 0.55;
      }
      L.rectangle([[y - hy, x - hx], [y + hy, x + hx]], { pane: "cells", renderer, stroke: false, fillColor: color, fillOpacity: opacity })
        .bindTooltip(() => `<b>${int(w[i]!)}</b> nhu cầu trong ô<br>${solution ? (count ? `${count} trạm phục vụ` : "Chưa được phục vụ") : "Chưa có phương án"}`, { sticky: true })
        .addTo(group);
    });
    return () => { group.remove(); renderer.remove(); };
  }, [area, scenario, layer, solution]);

  useEffect(() => {
    if (!isochrone) return;
    const m = map.current!;
    const renderer = L.canvas({ pane: "iso" });
    const bands = [1 / 3, 2 / 3, 1];
    const groups = bands.map((hi, k) => {
      const lo = k ? bands[k - 1]! * radius : -1;
      const lines = isochrone.segments.filter((s) => s[4] > lo && s[4] <= hi * radius + 0.1)
        .map((s): L.LatLngTuple[] => [[s[1], s[0]], [s[3], s[2]]]);
      return L.polyline(lines, { pane: "iso", renderer, color: "#16303f", weight: [3.4, 2.2, 1.1][k], opacity: [0.95, 0.75, 0.6][k], interactive: false }).addTo(m);
    });
    return () => { groups.forEach((g) => g.remove()); renderer.remove(); };
  }, [isochrone, radius]);

  useEffect(() => {
    const m = map.current!;
    const group = L.layerGroup().addTo(m);
    const chosen = new Map((solution?.result.selected_stations ?? []).map((j, k) => [j, k + 1]));
    for (const c of area.candidates) {
      const order = chosen.get(c.id);
      if (!order && !showCandidates && focus !== c.id) continue;
      const size = order ? 26 : 15;
      const label = `${c.name}, ${kindName(c.kind)}, chi phí ${int(c.cost)}`;
      L.marker([c.lat, c.lon], {
        keyboard: !!order, title: "", alt: label, zIndexOffset: order ? 1000 : 0,
        icon: L.divIcon({
          className: `pin ${order ? "pin-on" : ""} ${focus === c.id ? "pin-focus" : ""}`,
          html: `<span>${kindLetter(c.kind)}</span>`, iconSize: [size, size],
        }),
      }).bindTooltip(`<b>${order ? `${order}. ` : ""}${escape(c.name)}</b><br>${escape(kindName(c.kind))} · chi phí ${int(c.cost)}<br><i>Bấm để xem vùng ${minutes(radius)}</i>`)
        .on("click", () => onFocus(focus === c.id ? null : c.id)).addTo(group);
    }
    return () => { group.remove(); };
  }, [area, solution, focus, onFocus, showCandidates, radius]);

  return <div ref={host} className="map" role="application" aria-label={`Bản đồ ${area.name}`} />;
}
