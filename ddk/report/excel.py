"""Xuất bảng tính Excel (.xlsx): bằng openpyxl nếu có, nếu không thì bằng ``ooxml`` (thư viện chuẩn)."""
from __future__ import annotations

from .content import CHECK_HEAD, check_rows

try:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    HEAD_FILL = PatternFill("solid", fgColor="DDEBF7")
    BAD_FILL = PatternFill("solid", fgColor="F8CBAD")
except ImportError:  # trang web Pyodide, máy không cài openpyxl
    Workbook = None


class _Book:
    """Gom các trang tính rồi ghi bằng openpyxl hoặc ooxml."""

    def __init__(self):
        self.sheets = []

    def add(self, title, head, rows, widths=None):
        sh = {"title": title, "head": head, "rows": [list(r) for r in rows], "widths": widths or {}, "bad_col": None}
        self.sheets.append(sh)
        return sh

    def save(self, path):
        if Workbook is None:
            from .ooxml import write_xlsx
            write_xlsx(path, self.sheets)
            return
        wb = Workbook()
        wb.remove(wb.active)
        for sh in self.sheets:
            ws = _sheet(wb, sh["title"], sh["head"], sh["rows"], sh["widths"])
            if sh["bad_col"]:
                _mark_bad(ws, sh["bad_col"])
        wb.save(path)


def _sheet(wb, title, head, rows, widths=None):
    ws = wb.create_sheet(title)
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = HEAD_FILL
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for r in rows:
        ws.append(list(r))
    ws.freeze_panes = "A2"
    for i, h in enumerate(head, start=1):
        w = (widths or {}).get(i) or min(max(len(str(h)), *(len(str(r[i - 1])) for r in rows)) + 2 if rows else len(str(h)) + 2, 60)
        ws.column_dimensions[get_column_letter(i)].width = max(w, 8)
    return ws


def _mark_bad(ws, col_idx, bad_text="KHÔNG ĐẠT"):
    for row in ws.iter_rows(min_row=2):
        if str(row[col_idx - 1].value) == bad_text or row[col_idx - 1].value is False:
            for c in row:
                c.fill = BAD_FILL


def write_excel(res, path) -> None:
    cfg = res.cfg
    wb = _Book()
    el = res.electrical
    summary = [
        ["Tên công trình", cfg.name], ["Cấp điện áp (kV)", cfg.kv], ["Số mạch", cfg.circuits],
        ["Dây dẫn", f"ACSR {res.conductor.code}" + (f" x{cfg.bundle}" if cfg.bundle > 1 else "")],
        ["Dây chống sét", res.ground_wire.code if res.ground_wire else "-"],
        ["Dòng điện tính toán (A)", round(el.current_a, 1)], ["Tổn thất điện áp (%)", round(el.du_pct, 3)],
        ["Tổn thất công suất (kW)", round(el.dp_kw, 1)],
        ["Chuỗi đỡ / néo", f"{res.insulation.n_suspension} / {res.insulation.n_tension} bát {res.insulation.insulator}"],
        ["Tổng số cột", len(res.towers)],
        ["Kết luận", "Tất cả đạt" if res.ok else f"{sum(not c['ok'] for c in res.all_checks())} hạng mục KHÔNG ĐẠT"],
    ]
    wb.add("Tong hop", ["Thông số", "Giá trị"], summary, {1: 32, 2: 50})
    ws = wb.add("Kiem tra", CHECK_HEAD, check_rows(sorted(res.all_checks(), key=lambda c: c["ok"])), {1: 60, 6: 50})
    ws["bad_col"] = 5
    if el.candidates:
        wb.add("Chon day", list(el.candidates[0].keys()), [list(c.values()) for c in el.candidates])
    rows = []
    for sec in res.sections:
        for m in [sec.mech] + ([sec.mech_gw] if sec.mech_gw else []):
            for s in m.states:
                rows.append([sec.index, m.wire, round(sec.ruling, 1), s.name, s.t, round(s.gamma, 6), round(m.sigma[s.name], 3),
                             round(s.sigma_allow, 3) if s.sigma_allow else None, round(m.sag[s.name], 3), m.governing])
    wb.add("Co ly", ["Khoảng néo", "Dây", "l_đb (m)", "Trạng thái", "t (°C)", "γ (N/m.mm²)", "σ (N/mm²)",
                         "[σ] (N/mm²)", "f đại biểu (m)", "Khống chế"], rows)
    for sec in res.sections:
        if sec.stringing:
            keys = list(sec.stringing[0].keys())
            wb.add(f"Cang day KN{sec.index}"[:31], keys, [[r[k] for k in keys] for r in sec.stringing])
    if res.towers:
        wb.add("Cot", ["Cột", "Lý trình (m)", "Cao độ đất (m)", "Loại cột", "Chức năng", "Chiều cao (m)", "Góc lái (°)",
                           "Hướng", "KC gió (m)", "KC trọng lượng (m)", "Lệch chuỗi (°)", "Nguồn số liệu cột", "Ghi chú"],
               [[t.name, round(t.station, 1), round(t.ground, 2), t.ttype.code, t.ttype.function, t.ttype.height_total,
                 round(t.angle, 2), t.side, round(t.wind_span, 1), round(t.weight_span, 1),
                 round(t.swing_deg, 1) if t.swing_deg is not None else None,
                 "Tập 4.2 EVN" if t.ttype.source == "TL" else "giả định", "; ".join(t.warnings)] for t in res.towers])
        ws = wb.add("Khoang cot", ["Từ cột", "Đến cột", "Khoảng néo", "Lý trình đầu", "Dài (m)", "Chênh cao treo (m)",
                                       "f max (m)", "Trạng thái", "Dư khoảng cách (m)", "Tại lý trình", "Khống chế", "Đạt"],
                    [[sp["tu_cot"], sp["den_cot"], sp["khoang_neo"], sp["ly_trinh_dau"], sp["chieu_dai"], sp["chenh_cao_treo"],
                      sp["do_vong_max"], sp["trang_thai"], sp["kc_nho_nhat_du"], sp["tai_ly_trinh"], sp["khong_che"], sp["ok"]]
                     for sp in res.spans])
        ws["bad_col"] = 12
        cr = [c for sp in res.spans for c in sp["giao_cheo"]]
        if cr:
            wb.add("Giao cheo", list(cr[0].keys()), [list(c.values()) for c in cr])
    q = [[k, ", ".join(f"{a}: {b}" for a, b in v.items()) if isinstance(v, dict) else v] for k, v in res.quantities.items()]
    wb.add("Khoi luong", ["Hạng mục", "Khối lượng"], q, {1: 30, 2: 70})
    wb.add("Gia dinh", ["Giả định / số liệu cần kiểm tra"], [[a] for a in res.assumptions], {1: 120})
    wb.save(path)
