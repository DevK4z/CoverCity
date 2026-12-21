"""Báo cáo quy hoạch PDF (F5)."""
from __future__ import annotations

import io
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import numpy as np
from covercity_core.analysis import CurvePoint
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import schemas as sc

FONTS = Path(__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("DejaVu", str(FONTS / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(FONTS / "DejaVuSans-Bold.ttf")))

INK = colors.HexColor("#1c2b33")
BLUE, ORANGE = colors.HexColor("#1f6fb2"), colors.HexColor("#d9731a")
ONCE, TWICE, NONE = colors.HexColor("#9cc9e8"), colors.HexColor("#2f7fb8"), colors.HexColor("#e9c3b0")
BODY = ParagraphStyle("body", fontName="DejaVu", fontSize=9, leading=13, textColor=INK, spaceAfter=5)
H1 = ParagraphStyle("h1", parent=BODY, fontName="DejaVu-Bold", fontSize=16, leading=21)
H2 = ParagraphStyle("h2", parent=BODY, fontName="DejaVu-Bold", fontSize=11.5, leading=16, spaceBefore=8)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=8, leading=10, spaceAfter=0)

STATUS = {"optimal": "Tối ưu (đã chứng nhận)", "feasible": "Khả thi, chưa chứng nhận tối ưu",
          "infeasible": "Không có nghiệm khả thi", "unknown": "Chưa tìm được nghiệm"}
KIND = {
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
METHOD = {"greedy": "Tham lam", "greedy-cardinality": "Tham lam theo số lượng", "milp": "MILP (HiGHS)",
          "exact": "Nhánh cận", "enumerate": "Vét cạn"}


def num(v: float | None, digits: int = 0) -> str:
    if v is None:
        return "–"
    return f"{v:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def pct(v: float | None, digits: int = 1) -> str:
    return "–" if v is None else num(100 * v, digits) + "%"


def table(rows: list[list[str]], widths: list[float]) -> Table:
    body = [[Paragraph(escape(c), CELL) for c in r] for r in rows]
    t = Table(body, colWidths=[w * mm for w in widths], repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6eef3")),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#b8c5cc")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def draw_map(area: sc.AreaDetail, sol: sc.OptimizeOut, width: float, height: float) -> Drawing:
    lon, lat = np.array(area.cell_lon), np.array(area.cell_lat)
    kx = float(np.cos(np.radians(lat.mean())))
    dx, dy = area.cell_size
    x0, y0 = lon.min() - dx, lat.min() - dy
    scale = min(width / ((lon.max() + dx - x0) * kx), height / (lat.max() + dy - y0))
    off = (width - (lon.max() + dx - x0) * kx * scale) / 2

    def place(x: float, y: float) -> tuple[float, float]:
        return off + (x - x0) * kx * scale, (y - y0) * scale

    d = Drawing(width, height + 16)
    w, h = dx * kx * scale, dy * scale
    for x, y, c in zip(lon, lat, sol.cover_count):
        px, py = place(float(x), float(y))
        d.add(Rect(px - w / 2, py - h / 2, w, h, strokeWidth=0, strokeColor=None,
                   fillColor=NONE if c == 0 else ONCE if c == 1 else TWICE))
    for k, j in enumerate(sol.result.selected_stations, 1):
        c_ = area.candidates[j]
        px, py = place(c_.lon, c_.lat)
        d.add(Circle(px, py, 5.5, fillColor=INK, strokeColor=colors.white, strokeWidth=0.8))
        d.add(String(px, py - 2.2, str(k), fontName="DejaVu-Bold", fontSize=6, fillColor=colors.white,
                     textAnchor="middle"))
    x = 0.0
    for color, label in ((ONCE, "Phủ bởi 1 trạm"), (TWICE, "Phủ kép (≥ 2 trạm)"), (NONE, "Chưa được phục vụ")):
        d.add(Rect(x, height + 5, 8, 8, fillColor=color, strokeColor=None))
        d.add(String(x + 11, height + 6, label, fontName="DejaVu", fontSize=7.5, fillColor=INK))
        x += 125
    return d


def draw_curve(points: list[CurvePoint], names: list[str], width: float, height: float) -> Drawing:
    d = Drawing(width, height)
    p = LinePlot()
    p.x, p.y, p.width, p.height = 36, 28, width - 50, height - 52
    p.data = [[(q.budget, 100 * q.coverage[s]) for q in points] for s in range(len(names))]
    palette = [BLUE, ORANGE, colors.HexColor("#3c8d5a"), colors.HexColor("#8a5fb0")]
    x = 36.0
    for s, name in enumerate(names):
        color = palette[s % len(palette)]
        p.lines[s].strokeColor, p.lines[s].strokeWidth = color, 1.5
        d.add(Line(x, height - 8, x + 14, height - 8, strokeColor=color, strokeWidth=2))
        d.add(String(x + 18, height - 11, name, fontName="DejaVu", fontSize=7.5, fillColor=INK))
        x += 110
    for axis in (p.xValueAxis, p.yValueAxis):
        axis.labels.fontName, axis.labels.fontSize = "DejaVu", 7
    p.yValueAxis.valueMin, p.yValueAxis.valueMax, p.yValueAxis.valueStep = 0, 100, 20
    p.yValueAxis.visibleGrid, p.yValueAxis.gridStrokeColor = True, colors.HexColor("#dde4e8")
    p.xValueAxis.valueMin = 0
    d.add(p)
    d.add(String(36 + p.width / 2, 4, "Ngân sách (đơn vị chi phí); trục dọc: % nhu cầu được phủ",
                 fontName="DejaVu", fontSize=7.5, fillColor=INK, textAnchor="middle"))
    return d


def footer(canvas: Any, doc: Any) -> None:
    """Chân trang; khu vực tự nạp cũng có thể dẫn xuất từ OSM nên luôn ghi nguồn."""
    canvas.setFont("DejaVu", 7)
    canvas.setFillColor(colors.HexColor("#5a6b74"))
    canvas.drawString(18 * mm, 10 * mm, "CoverCity – Dữ liệu © OpenStreetMap contributors (ODbL), WorldPop (CC BY 4.0)")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Trang {doc.page}")


def build_pdf(area: sc.AreaDetail, q: sc.OptimizeIn, cmp: sc.CompareOut, curve: list[CurvePoint]) -> bytes:
    main = cmp.robust if q.mode == "robust" else cmp.nominal
    r = main.result
    names = [area.scenarios.get(s, s) for s in cmp.scenarios]
    p: Callable[[str], Paragraph] = lambda text: Paragraph(text, BODY)
    width = A4[0] - 36 * mm
    worst = int(np.argmin(main.coverage))
    story: list[Any] = [
        Paragraph(f"Báo cáo quy hoạch: {escape(area.service)}", H1),
        p(f"{escape(area.name)}. Lập ngày {date.today():%d/%m/%Y}."),
        p("<b>Không có phương án khả thi</b> với ngân sách và ràng buộc đã chọn. Bản đồ và bảng dưới đây ứng với "
          "trường hợp không đặt trạm nào.") if r.objective is None else p(f"<b>Phương án:</b> đặt {len(r.selected_stations)} trạm, tổng chi phí {num(r.total_cost)} trên ngân sách "
          f"{num(q.budget)}. Trong {num(q.radius_s / 60, 1)} phút đi lại, phương án phục vụ "
          f"{pct(main.coverage[worst])} nhu cầu ở kịch bản bất lợi nhất ({escape(names[worst])})."),
        Paragraph("Bản đồ bao phủ", H2), draw_map(area, main, width, 112 * mm),
        Paragraph("Danh sách trạm", H2),
        table([["#", "Vị trí", "Loại", "Chi phí", "Tọa độ"]] + [
            [str(k), area.candidates[j].name,
             KIND.get(area.candidates[j].kind, area.candidates[j].kind), num(area.candidates[j].cost),
             f"{area.candidates[j].lat:.5f}, {area.candidates[j].lon:.5f}"]
            for k, j in enumerate(r.selected_stations, 1)], [8, 78, 32, 18, 38]),
        KeepTogether([
            Paragraph("So sánh nghiệm danh định và nghiệm bền vững", H2),
            table([["Kịch bản", "Danh định", "Bền vững", "Chênh lệch (điểm %)"]] + [
                [n, pct(a), pct(b), num(100 * (b - a), 1)]
                for n, a, b in zip(names, cmp.nominal.coverage, cmp.robust.coverage)]
                + [["Tồi nhất", pct(min(cmp.nominal.coverage)), pct(min(cmp.robust.coverage)),
                    num(100 * cmp.worst_case_gain, 1)]], [54, 40, 40, 40])]),
        KeepTogether([Paragraph("Đường cong ngân sách (thuật toán tham lam)", H2),
                      draw_curve(curve, names, width, 68 * mm)]),
        KeepTogether([
            Paragraph("Chất lượng nghiệm", H2),
            table([["", "Danh định", "Bền vững"]] + [
                [label, f(cmp.nominal.result), f(cmp.robust.result)] for label, f in ROWS], [40, 67, 67]),
            Spacer(1, 6), p(f"Thuật toán: {METHOD[q.method]}. λ = {num(q.overlap_penalty)}, "
                            f"β = {num(q.double_bonus, 2)}, ρ = {num(q.min_double_fraction, 2)}.")]),
        KeepTogether([Paragraph("Phạm vi kết luận", H2)] + [
            p("• " + t) for t in SCOPE if "WorldPop" not in t or not area.id.startswith("custom")]),
    ]
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                      bottomMargin=18 * mm, title=f"Báo cáo quy hoạch – {area.name}",
                      author="CoverCity").build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


ROWS: list[tuple[str, Callable[[sc.SolveOut], str]]] = [
    ("Trạng thái", lambda r: STATUS.get(r.status, r.status)),
    ("Cận dưới LB", lambda r: num(r.lb)), ("Cận trên UB", lambda r: num(r.ub)),
    ("Khoảng cách (UB − LB)/LB", lambda r: pct(r.gap, 2)),
    ("Thời gian giải", lambda r: num(r.runtime_ms) + " ms"),
    ("Bộ giải", lambda r: r.solver_info), ("Lý do dừng", lambda r: r.stop_reason),
]
SCOPE = [
    "Tính tối ưu (nếu có) là tối ưu của mô hình với đúng dữ liệu, bán kính và các kịch bản nêu trên; "
    "không suy ra cho kịch bản chưa được mô hình hóa.",
    "Thời gian đi lại là ước lượng tĩnh theo cấp đường, không phải số đo giao thông thực.",
    "Dân số là ước lượng dạng lưới của WorldPop; mỗi pixel khoảng 100 m được chia đều thành bốn ô khoảng 50 m.",
    "Chi phí trạm và trọng số từng kịch bản là giả định của mô hình. Cần thay bằng báo giá và khảo sát "
    "thực địa trước khi ra quyết định đầu tư.",
]
