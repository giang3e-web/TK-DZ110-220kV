"""Bộ bản vẽ DXF của tuyến: bình đồ tuyến, sơ đồ các loại cột dùng trên tuyến, bảng kê cột, bảng căng dây.

Cùng với trắc dọc (``dxf.write_profile_dxf``) tạo thành bộ bản vẽ ``write_drawing_set``. Bình đồ ghi theo toạ độ
gốc của bình đồ đo vẽ (chia cho ``scale`` nếu bản vẽ gốc không theo mét) nên chèn chồng (XREF/INSERT tại 0,0) lên bình
đồ được.
"""
from __future__ import annotations

import math
import zipfile
from pathlib import Path

from .dxf import DXF, table, write_profile_dxf

PLAN_LAYERS = {"TUYEN": 1, "COT_DO": 7, "COT_NEO": 3, "TEN_COT": 7, "GOC_LAI": 2, "LY_TRINH": 8, "KHOANG_COT": 4, "CHU": 7}


def _route_xy(res):
    pts = res.route_points
    if not pts:
        L = res.profile.length if res.profile else 0
        return [(0.0, 0.0, 0.0), (L, 0.0, L)]
    return [(p.x, p.y, p.station) for p in pts]


def _at(route, s):
    for (x1, y1, s1), (x2, y2, s2) in zip(route[:-1], route[1:]):
        if s <= s2 + 1e-9:
            t = (s - s1) / ((s2 - s1) or 1e-12)
            return x1 + t * (x2 - x1), y1 + t * (y2 - y1), math.atan2(y2 - y1, x2 - x1)
    (x1, y1, _), (x2, y2, _) = route[-2], route[-1]
    return x2, y2, math.atan2(y2 - y1, x2 - x1)


def _dms(a: float) -> str:
    d = int(a)
    m = round((a - d) * 60)
    if m == 60:
        d, m = d + 1, 0
    return f"{d}°{m:02d}'"


def write_plan_dxf(res, path, scale: float = 1.0) -> None:
    """Bình đồ tuyến: tim tuyến, cột đỡ (tròn), cột néo (vuông), tên và loại cột, góc lái, cọc lý trình 100 m, khoảng cột."""
    route = _route_xy(res)
    k = 1.0 / scale  # mét -> đơn vị bản vẽ
    L = route[-1][2]
    th = min(max(L / 500.0, 2.0), 8.0)
    d = DXF(PLAN_LAYERS)
    d.poly([(x * k, y * k) for x, y, _ in route], "TUYEN")
    # cọc lý trình
    s = 0.0
    while s <= L + 1e-6:
        x, y, a = _at(route, s)
        nx, ny = -math.sin(a), math.cos(a)
        big = abs(s % 1000) < 1e-6
        r = th * (1.5 if big else 0.7)
        d.line((x - nx * r) * k, (y - ny * r) * k, (x + nx * r) * k, (y + ny * r) * k, "LY_TRINH")
        if big:
            d.text((x + nx * r * 1.4) * k, (y + ny * r * 1.4) * k, th * 1.2 * k, f"Km{int(s // 1000)}", "LY_TRINH",
                   math.degrees(a))
        s += 100.0
    # góc lái tại điểm góc
    for p in res.route_points[1:-1] if res.route_points else []:
        if p.angle_deg > 1e-6:
            d.text((p.x + th * 2) * k, (p.y - th * 3) * k, th * k, f"{p.name}: {_dms(p.angle_deg)} {p.side}", "GOC_LAI")
    # cột
    for t in res.towers:
        x, y, a = _at(route, t.station)
        nx, ny = -math.sin(a), math.cos(a)
        r = th * 0.8
        if t.ttype.is_suspension:
            d.circle(x * k, y * k, r * k, "COT_DO")
        else:
            c, s_ = math.cos(a), math.sin(a)
            sq = [(-r, -r), (r, -r), (r, r), (-r, r)]
            d.poly([((x + u * c - v * s_) * k, (y + u * s_ + v * c) * k) for u, v in sq], "COT_NEO", closed=True)
        rot = math.degrees(a)
        if rot > 90 or rot < -90:
            rot += 180
        d.text((x + nx * th * 2) * k, (y + ny * th * 2) * k, th * k, f"{t.name}", "TEN_COT", rot)
        d.text((x + nx * th * 3.4) * k, (y + ny * th * 3.4) * k, th * 0.7 * k, t.ttype.code, "TEN_COT", rot)
    for sp in res.spans:
        x, y, a = _at(route, sp["ly_trinh_dau"] + sp["chieu_dai"] / 2)
        nx, ny = -math.sin(a), math.cos(a)
        rot = math.degrees(a)
        if rot > 90 or rot < -90:
            rot += 180
        d.text((x - nx * th * 2) * k, (y - ny * th * 2) * k, th * 0.8 * k, f"{sp['chieu_dai']:.0f}", "KHOANG_COT", rot, "C")
    x0, y0, _ = route[0]
    d.text(x0 * k, (y0 + th * 8) * k, th * 1.6 * k, f"BÌNH ĐỒ TUYẾN - {res.cfg.name}", "CHU")
    d.text(x0 * k, (y0 + th * 6) * k, th * 0.8 * k, "Tròn: cột đỡ; vuông: cột néo; cọc lý trình 100 m; số giữa khoảng cột: chiều dài (m)", "CHU")
    d.save(path)


def write_towers_dxf(res, path) -> None:
    """Sơ đồ các loại cột dùng trên tuyến (toạ độ điểm treo theo danh mục cột), vẽ theo mét."""
    used: dict[str, list] = {}
    for t in res.towers:
        used.setdefault(t.ttype.code, [t.ttype, 0])[1] += 1
    lam = res.insulation.string_length_m
    d = DXF({"COT": 7, "XA": 5, "CACH_DIEN": 3, "DAY": 1, "DCS": 6, "KICH_THUOC": 8, "CHU": 7})
    x = 0.0
    th = 0.8
    for code, (tt, n) in sorted(used.items(), key=lambda kv: (not kv[1][0].is_suspension, kv[0])):
        H = tt.height_total
        allx = [abs(p[0]) for p in tt.phases + tt.gw] or [1.0]
        half = max(allx) + 2.0
        cx = x + half + 4
        steel = tt.material.lower().startswith("thep")
        b0 = max(1.2, H * 0.07) if steel else 0.25
        top = 0.6 if steel else 0.15
        d.line(cx - half - 3, 0, cx + half + 3, 0, "KICH_THUOC")
        d.poly([(cx - b0, 0), (cx - top, H), (cx + top, H), (cx + b0, 0)], "COT")
        hang = tt.is_suspension and tt.insulation == "treo"
        for px, py in tt.phases:
            w = b0 - (b0 - top) * py / H
            d.line(cx + math.copysign(w, px), py, cx + px, py, "XA")
            if hang:
                d.line(cx + px, py, cx + px, py - lam, "CACH_DIEN")
                d.circle(cx + px, py - lam, 0.25, "DAY")
            elif tt.insulation == "dung":
                d.line(cx + px, py, cx + px, py + 0.3, "CACH_DIEN")
                d.circle(cx + px, py + 0.45, 0.15, "DAY")
            else:
                d.line(cx + px, py, cx + px + math.copysign(lam, px), py, "CACH_DIEN")
                d.circle(cx + px + math.copysign(lam, px), py, 0.25, "DAY")
            d.text(cx + px + math.copysign(0.6, px), py + 0.3, th * 0.8, f"{py:g}", "KICH_THUOC", align="L" if px > 0 else "R")
        for gx, gy in tt.gw:
            d.line(cx, gy, cx + gx, gy, "XA")
            d.circle(cx + gx, gy, 0.2, "DCS")
        ys = sorted({p[1] for p in tt.phases} | {g[1] for g in tt.gw} | {H})
        xd = cx - half - 1.5
        d.line(xd, 0, xd, H, "KICH_THUOC")
        prev = 0.0
        for yv in ys:
            d.line(xd - 0.4, yv, xd + 0.4, yv, "KICH_THUOC")
            d.text(xd - 0.6, (prev + yv) / 2, th * 0.8, f"{yv - prev:.1f}", "KICH_THUOC", 90, "C")
            prev = yv
        nguon = "chiều cao theo Tập 4.2 EVN" if tt.source == "TL" else ("theo file .dzt" if tt.source == "DZT" else "giả định")
        fn = {"do": "cột đỡ", "neo": "cột néo", "cuoi": "cột néo cuối"}.get(tt.function, tt.function)
        d.text(cx, -2.5, th * 1.4, code, "CHU", align="C")
        d.text(cx, -4.3, th, f"{fn}, H = {H:g} m, {n} cột", "CHU", align="C")
        d.text(cx, -5.8, th * 0.8, f"Số liệu: {nguon}; góc {tt.min_angle:g}–{tt.max_angle:g}°", "CHU", align="C")
        x = cx + half + 6
    d.text(0, -9, th * 1.6, f"SƠ ĐỒ CỘT - {res.cfg.name}", "CHU")
    d.text(0, -11, th, f"Chuỗi cách điện λ = {lam:.2f} m. Kích thước theo danh mục cột của dự án (towers.csv); "
           "tầm xà, khoảng cột cho phép ghi giả định khi không có số liệu thật.", "CHU")
    d.save(path)


def write_tower_table_dxf(res, path) -> None:
    """Bảng kê cột trên tuyến."""
    d = DXF({"BANG": 7})
    rows = []
    for i, t in enumerate(res.towers):
        span = res.towers[i + 1].station - t.station if i + 1 < len(res.towers) else None
        rows.append([i + 1, t.name, t.ttype.code, f"{t.station:.1f}", f"{span:.1f}" if span is not None else "",
                     f"{t.ground:.2f}", f"{t.angle:.2f} {t.side}".strip() if t.angle else "",
                     f"{t.wind_span:.1f}", f"{t.weight_span:.1f}", "; ".join(t.warnings)])
    table(d, 0, 0, ["STT", "Tên cột", "Loại cột", "Lý trình (m)", "Khoảng cột (m)", "Cao độ (m)", "Góc lái (°)",
                    "KC gió (m)", "KC trọng lượng (m)", "Ghi chú"], rows, 2.5, title=f"BẢNG KÊ CỘT - {res.cfg.name}")
    d.save(path)


def _head(k: str) -> str:
    m = {"t_C": "t (°C)", "sigma_N_mm2": "σ (N/mm²)", "T_kN": "T (kN)", "f_dai_bieu_m": "f đại biểu (m)"}
    if k in m:
        return m[k]
    if k.startswith("f_") and k.endswith("m"):
        return f"f {k[2:-1]} m"
    return k


def write_stringing_dxf(res, path) -> None:
    """Bảng căng dây lắp dựng cho từng khoảng néo."""
    d = DXF({"BANG": 7})
    y = 0.0
    names = [t.name for t in res.towers]
    for sec in res.sections:
        if not sec.stringing:
            continue
        keys = list(sec.stringing[0].keys())
        head = [_head(k) for k in keys]
        a = names[sec.start] if sec.start < len(names) else sec.start
        b = names[sec.end] if sec.end < len(names) else sec.end
        title = f"Khoảng néo {sec.index}: {a} - {b}, l đại biểu = {sec.ruling:.1f} m, dây {sec.mech.wire}"
        y = table(d, 0, y, head, [[r[k] for k in keys] for r in sec.stringing], 2.0, title=title) - 12
    d.text(0, 14, 4, f"BẢNG CĂNG DÂY LẮP DỰNG - {res.cfg.name}", "BANG")
    d.save(path)


def write_drawing_set(res, outdir, scale: float = 1.0) -> list[Path]:
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    files = []
    if res.towers:
        p = outdir / "binh_do_tuyen.dxf"
        write_plan_dxf(res, p, scale)
        files.append(p)
        if res.profile is not None:
            p = outdir / "trac_doc.dxf"
            write_profile_dxf(res, p)
            files.append(p)
        p = outdir / "so_do_cot.dxf"
        write_towers_dxf(res, p)
        files.append(p)
        p = outdir / "bang_ke_cot.dxf"
        write_tower_table_dxf(res, p)
        files.append(p)
    if any(s.stringing for s in res.sections):
        p = outdir / "bang_cang_day.dxf"
        write_stringing_dxf(res, p)
        files.append(p)
    return files


def zip_drawing_set(res, zpath, scale: float = 1.0, extra: list[Path] | None = None) -> Path:
    zpath = Path(zpath)
    files = write_drawing_set(res, zpath.parent / "ban_ve", scale) + list(extra or [])
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, "ban_ve/" + Path(f).name)
    return zpath
