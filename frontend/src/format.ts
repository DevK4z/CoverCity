const n0 = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 0 });
const n1 = new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const n2 = new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const int = (v: number | null) => (v === null ? "–" : n0.format(v));
export const pct = (v: number | null, digits: 1 | 2 = 1) => (v === null ? "–" : `${(digits === 1 ? n1 : n2).format(100 * v)}%`);
export const points = (v: number) => `${v > 0.0005 ? "+" : ""}${n1.format(Math.abs(v) < 0.0005 ? 0 : 100 * v)} điểm %`;
export const minutes = (s: number) => `${(s / 60).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} phút`;
export const duration = (ms: number) => (ms < 1000 ? `${n0.format(ms)} ms` : `${n1.format(ms / 1000)} giây`);

/** Tên hiển thị và chữ viết tắt trên bản đồ của từng loại vị trí. */
export const KINDS: Record<string, [string, string]> = {
  parking: ["Bãi đỗ xe", "P"], fuel: ["Trạm xăng", "X"], charging_station: ["Trạm sạc sẵn có", "S"],
  marketplace: ["Chợ", "C"], mall: ["Trung tâm thương mại", "M"], supermarket: ["Siêu thị", "U"],
  school: ["Trường học", "T"], university: ["Đại học, cao đẳng", "Đ"], hospital: ["Bệnh viện", "B"],
  clinic: ["Phòng khám", "K"], community_centre: ["Nhà văn hóa", "V"], townhall: ["Trụ sở phường", "H"],
  park: ["Công viên", "Y"], sports_centre: ["Trung tâm thể thao", "G"], bus_station: ["Bến xe", "E"],
};
export const kindName = (k: string) => KINDS[k]?.[0] ?? k;
export const kindLetter = (k: string) => KINDS[k]?.[1] ?? "•";
/** Bỏ mã OSM ở cuối tên (vd. "Bãi đỗ xe chưa có tên (n123)") cho dễ đọc. */
export const placeName = (s: string) => s.replace(/\s*\((?:n|w|r)\d+\)$/, "");
