"""Cầu nối với phần mềm AutoCAD DZTBA110 (file dự án ``.dzt``).

- ``import_dzt``: đọc file ``.dzt`` (đường dây 110/220 kV) và tạo thư mục dự án ddk gồm
  project.toml, route_points.csv, profile.csv, crossings.csv, towers.csv (bảng loại cột của dự án).
- ``export_dzt``: ghi danh sách cột do ddk rải tự động vào bản sao của file ``.dzt`` gốc
  (thay mục <Cots>), để mở bằng lệnh ``DZTMO`` trong AutoCAD và vẽ mặt cắt dọc, tổng kê, xuất hồ sơ.

File .dzt là XML của lớp ``DuAn`` trong DZTBA.Core. Chỉ dùng các trường cần thiết, các trường
khác giữ nguyên.
"""
from __future__ import annotations

import csv
import math
import os
import xml.etree.ElementTree as ET
from pathlib import Path

# loại địa vật DZTBA -> (mã khoảng cách ddk, chiều cao mặc định nếu Cao = 0)
DIAVAT_MAP = {
    "DUONG": ("oto_ngoai_tang_cuong", 0.0), "DUONG12": ("oto_ngoai_tang_cuong", 0.0), "CAOTOC": ("cao_toc", 0.0),
    "DUONGSAT": ("duong_sat", 4.5), "SUOI": ("mat_nuoc", 0.0), "AO": ("mat_nuoc", 0.0), "SONG": ("song_co_tau", 0.0),
    "DE": ("mat_de", 0.0), "CAY": ("cay", 0.0), "NHA": ("nha_cong_trinh", 0.0), "DDK": ("giao_cheo_ddk", 0.0),
    "TTIN": ("vien_thong", 0.0),
}
KHUVUC_MAP = {"VANG": "dat_co_gioi", "NGOAI": "ngoai_tang_cuong", "TANGCUONG": "tang_cuong", "KHODEN": "dat_kho_den"}


def _t(el, tag, default=""):
    x = el.find(tag) if el is not None else None
    return x.text if x is not None and x.text is not None else default


def _f(el, tag, default=0.0):
    try:
        return float(_t(el, tag, str(default)).replace(",", "."))
    except ValueError:
        return default


def read_dzt(path: str | Path) -> dict:
    root = ET.parse(path).getroot()
    dk = root.find("DK")
    tt = root.find("TT")
    d = {
        "ten": _t(tt, "TenDuongDay") or _t(tt, "TenCongTrinh") or Path(path).stem,
        "kv": 220 if _f(dk, "Udm", 110) >= 200 else 110,
        "q0": _f(dk, "Q0", 83), "dia_hinh": _t(dk, "DiaHinh", "B") or "B", "khu_vuc": (_t(dk, "KhuVuc", "VANG") or "VANG").upper(),
        "do_cao": _f(dk, "DoCaoBien"), "tmin": _f(dk, "TMin", 10), "ttb": _f(dk, "TTb", 25), "tmax": _f(dk, "TMax", 40),
        "p": _f(dk, "P", 10), "cosphi": _f(dk, "CosPhi", 0.9), "in1_ka": _f(dk, "IN1", 10000) / 1000.0, "tnm": _f(dk, "TNm", 0.5),
        "so_dcs": int(_f(dk, "SoDcs", 1)), "duong_ro": _f(dk, "DuongRo", 20), "lchuoi": _f(dk, "LChuoi", 0), "dpha": _f(dk, "DPha", 4),
        "rho": _f(dk, "Rho", 100),
        "day_dan": _t(root.find("DD"), "Ten"), "dcs": _t(root.find("CS"), "Ten"), "opgw": _t(root.find("CQ"), "Ten"),
        "wires": {tag: {k: _f(root.find(tag), k) for k in ("F", "D", "G", "E", "Alpha", "Tdut", "STb", "SMax", "KNhiet")}
                  for tag in ("DD", "CS", "CQ") if root.find(tag) is not None},
        "loai_cot": [], "cot": [], "dia_hinh_pts": [], "dia_vat": [],
    }
    for lc in root.iter("LoaiCot"):
        d["loai_cot"].append({k: _t(lc, k) for k in ("Ten", "H", "HXa", "HDcs", "TamXa", "KhoiLuong", "LgioMax", "LtlMax",
                                                     "GocMax", "SoTang", "XaNgoai", "KhongRai")})
    cots = root.find("Cots")
    for c in (cots if cots is not None else []):
        d["cot"].append({"ten": _t(c, "Ten"), "loai": _t(c, "Loai"), "ky_hieu": _t(c, "KyHieu"), "ly_trinh": _f(c, "LyTrinh"),
                         "goc": _f(c, "Goc"), "mong": _t(c, "Mong"), "noi_dat": _t(c, "NoiDat")})
    dh = root.find("DiaHinh")
    for p in (dh if dh is not None else []):
        if p.tag == "DiemDiaHinh":
            d["dia_hinh_pts"].append((_f(p, "X"), _f(p, "Z"), _t(p, "Ten"), _t(p, "GhiChu")))
    dv = root.find("DiaVats")
    for v in (dv if dv is not None else []):
        d["dia_vat"].append({"ten": _t(v, "Ten"), "loai": _t(v, "Loai").upper(), "tu": _f(v, "Tu"), "den": _f(v, "Den"),
                             "cao": _f(v, "Cao"), "cam_dat": _t(v, "CamDat").lower() == "true"})
    return d


def _conductor_code(name: str) -> str:
    s = (name or "").upper().replace("ACSR", "").replace("AC", "").replace("-", "").strip()
    return s or "auto"


def _tower_rows(d: dict) -> list[list]:
    rows = []
    kv = d["kv"]
    for lc in d["loai_cot"]:
        ten = lc["Ten"]
        if not ten or str(lc.get("KhongRai", "")).lower() == "true":
            continue
        H, hxa, hdcs = float(lc["H"] or 0), float(lc["HXa"] or 0), float(lc["HDcs"] or 0)
        tam = float(lc["TamXa"] or 3.0)
        st = int(float(lc["SoTang"] or 2))
        xn = float(lc.get("XaNgoai") or 0)
        up = ten.upper().lstrip("Đ").lstrip("D")
        is_ten = ten.upper().startswith("N")
        func = "cuoi" if ten.upper().startswith("NC") else ("neo" if is_ten else "do")
        gmax = float(lc["GocMax"] or 0)
        amin, amax = (0, gmax or 90) if is_ten else (0, gmax or 2)
        lg = float(lc["LgioMax"] or 0) or 9999
        lt = float(lc["LtlMax"] or 0) or 9999
        dp = d["dpha"]
        if st >= 3:
            circ = 2
            ph = [(-tam, hxa), (tam, hxa), (-tam, hxa + dp), (tam, hxa + dp), (-tam, hxa + 2 * dp), (tam, hxa + 2 * dp)]
        elif st == 1:
            circ = 1
            xo = xn or 2 * tam
            ph = [(-xo, hxa), (0.0, hxa), (xo, hxa)]
        else:
            circ = 1
            ph = [(-tam, hxa), (tam, hxa), (-tam, hxa + dp)]
        gw = [(0.0, hdcs or H)] if d["so_dcs"] <= 1 else [(-tam / 2, hdcs or H), (tam / 2, hdcs or H)]
        pts = lambda P: ";".join(f"{x:g}:{y:g}" for x, y in P)
        rows.append([ten, kv, circ, func, "thep", "treo", amin, amax, lg, lt, H, pts(ph), pts(gw), "DZT"])
    return rows


def import_dzt(path: str | Path, outdir: str | Path) -> Path:
    """Tạo thư mục dự án ddk từ file .dzt. Trả về đường dẫn project.toml."""
    d = read_dzt(path)
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    area = KHUVUC_MAP.get(d["khu_vuc"], "dat_co_gioi")
    pts = sorted(d["dia_hinh_pts"])
    if not pts:
        raise ValueError("File .dzt không có địa hình (DiaHinh)")
    x0 = pts[0][0]
    cots = sorted(d["cot"], key=lambda c: c["ly_trinh"])
    # điểm góc: cột đầu, cột có góc lái, cột cuối; toạ độ dựng từ lý trình và góc (T+ trái, P- phải)
    angles = [cots[0]] + [c for c in cots[1:-1] if abs(c["goc"]) > 1e-6] + [cots[-1]] if cots else []
    if not angles:
        angles = [{"ten": "Đầu", "ly_trinh": pts[0][0], "goc": 0}, {"ten": "Cuối", "ly_trinh": pts[-1][0], "goc": 0}]
    s_start = angles[0]["ly_trinh"]
    route = []
    hd, x, y = 0.0, 0.0, 0.0
    for i, c in enumerate(angles):
        if i > 0:
            L = c["ly_trinh"] - angles[i - 1]["ly_trinh"]
            x += L * math.cos(hd)
            y += L * math.sin(hd)
        route.append([c["ten"], f"{x:.3f}", f"{y:.3f}"])
        hd += math.radians(c["goc"])
    with open(out / "route_points.csv", "w", encoding="utf-8", newline="") as f:
        f.write(f"# Tạo từ {Path(path).name}: điểm góc theo lý trình và góc lái của các cột trong file .dzt\n")
        w = csv.writer(f)
        w.writerow(["name", "x", "y"])
        w.writerows(route)
    with open(out / "profile.csv", "w", encoding="utf-8", newline="") as f:
        f.write(f"# Trắc dọc từ {Path(path).name} (lý trình tính lại từ cột đầu = 0)\n")
        w = csv.writer(f)
        w.writerow(["station", "elevation", "area", "no_tower", "coc"])
        for (X, Z, ten, gc) in pts:
            if X >= s_start - 1e-6:
                w.writerow([f"{X - s_start:.2f}", f"{Z:.2f}", area, 0, ten])
    with open(out / "crossings.csv", "w", encoding="utf-8", newline="") as f:
        f.write("# Địa vật từ file .dzt. width = vùng cấm đặt cột khi CamDat = true\n")
        w = csv.writer(f)
        w.writerow(["station", "code", "top_elevation", "height", "width", "name"])
        for v in d["dia_vat"]:
            if v["loai"] not in DIAVAT_MAP:
                continue
            code, hdef = DIAVAT_MAP[v["loai"]]
            mid = (v["tu"] + v["den"]) / 2 - s_start
            width = (v["den"] - v["tu"]) if v["cam_dat"] else 0.0
            w.writerow([f"{mid:.2f}", code, "", f"{v['cao'] or hdef:g}", f"{width:.1f}", v["ten"]])
    rows = _tower_rows(d)
    with open(out / "towers.csv", "w", encoding="utf-8", newline="") as f:
        f.write(f"# Bảng loại cột lấy từ {Path(path).name}. Toạ độ pha suy từ cao xà dưới, tầm xà, khoảng cách pha DPha;\n"
                "# 0 trong file .dzt (không xét) được ghi là 9999 (khoảng cột) hoặc 90° (góc néo).\n")
        w = csv.writer(f)
        w.writerow(["code", "kv", "circuits", "chuc_nang", "vat_lieu", "cach_dien", "min_angle_deg", "max_angle_deg",
                    "max_wind_span_m", "max_weight_span_m", "height_total_m", "phases", "gw", "nguon"])
        w.writerows(rows)
    circuits = max((r[2] for r in rows), default=1)
    gtag = "CQ" if d["opgw"] else "CS"
    gw = d["opgw"] or d["dcs"]
    gw_known = False
    ratio = 0.9
    W = d["wires"]
    if gw and gtag in W and W[gtag]["F"] > 0:
        g = W[gtag]
        kind = "opgw" if "OPGW" in gw.upper() else "thep"
        with open(out / "ground_wires.csv", "w", encoding="utf-8", newline="") as f:
            f.write(f"# Dây chống sét lấy từ {Path(path).name} (G kg/m, Tdut daN, E daN/mm2 đổi sang N)\n")
            w = csv.writer(f)
            w.writerow(["code", "loai", "area_mm2", "d_mm", "mass_kg_km", "rts_N", "E_N_mm2", "alpha_1e6", "k_sc"])
            w.writerow([gw, kind, g["F"], g["D"], g["G"] * 1000, g["Tdut"] * 10, g["E"] * 10, g["Alpha"],
                        g["KNhiet"] if g["KNhiet"] > 0 else (91 if kind == "opgw" else 56)])
        gw_known = True
        c = W.get("DD")
        if c and c["F"] and c["STb"] and g["STb"]:
            ratio = (g["G"] / g["F"] / g["STb"]) / (c["G"] / c["F"] / c["STb"])
            ratio = max(0.3, min(1.0, ratio))
    toml = f'''# Dự án tạo tự động từ {Path(path).name} bằng "ddk nhap-dzt". Kiểm tra lại trước khi dùng.
[project]
name = "{d['ten'].replace('"', "'")}"

[line]
kv = {d['kv']}
circuits = {circuits}
conductor = "{_conductor_code(d['day_dan'])}"
ground_wire = "{gw if gw_known else ('OPGW-120' if d['kv'] >= 220 else 'OPGW-70')}"
pollution = "{ {16: 'nhe', 20: 'trung_binh', 25: 'nang', 31: 'rat_nang'}.get(int(d['duong_ro']), 'trung_binh') }"
string_length_m = {d['lchuoi'] or 0}   # chiều dài chuỗi cách điện LChuoi trong .dzt (0 = tự tính)

[load]
p_mw = {d['p']}
cos_phi = {d['cosphi']}
tmax_h = 4000

[climate]
w0_dan_m2 = {d['q0']}
terrain = "{d['dia_hinh']}"
t_min = {d['tmin']}
t_tb = {d['ttb']}
t_max = {d['tmax']}
altitude_m = {d['do_cao']}

[short_circuit]
ik1_ka = {d['in1_ka']:.2f}
t_s = {d['tnm']}
gw_share = {1.0 / max(d['so_dcs'], 1):.2f}

[grounding]
rho_ohm_m = {d['rho']}

[route]
points = "route_points.csv"
profile = "profile.csv"
crossings = "crossings.csv"
default_area = "{area}"

[design]
towers_dir = "."
gw_sag_ratio = {ratio:.3f}   # tỉ lệ độ võng DCS/dây dẫn ở Ttb suy từ ứng suất trung bình trong .dzt
min_span_m = 60
max_span_m = {400 if d['kv'] < 200 else 500}   # giả định: bảng loại cột trong .dzt không khai báo khoảng cột cho phép

[dzt]
source = "{Path(os.path.relpath(Path(path).resolve(), out.resolve())).as_posix()}"
station_offset = {s_start}

[output]
dir = "ket_qua"
formats = ["md", "xlsx", "docx", "dxf", "json", "dzt"]
'''
    (out / "project.toml").write_text(toml, encoding="utf-8")
    return out / "project.toml"


def export_dzt(res, source: str | Path, out_path: str | Path, station_offset: float = 0.0) -> Path:
    """Ghi các cột ddk rải vào bản sao file .dzt (mục <Cots>)."""
    tree = ET.parse(source)
    root = tree.getroot()
    cots = root.find("Cots")
    old = {}
    if cots is None:
        cots = ET.SubElement(root, "Cots")
    for c in list(cots):
        old.setdefault(_t(c, "KyHieu"), c)
        cots.remove(c)
    default_nd = next((_t(c, "NoiDat") for c in old.values() if _t(c, "NoiDat")), "")
    n = len(res.towers)
    for i, t in enumerate(res.towers):
        c = ET.SubElement(cots, "Cot")
        loai = "D" if t.ttype.is_suspension else ("NC" if i in (0, n - 1) else "N")
        sign = 1 if t.side == "trái" else -1
        prev = old.get(t.ttype.code)
        vals = [("Ten", t.name), ("Loai", loai), ("KyHieu", t.ttype.code), ("LyTrinh", f"{t.station + station_offset:.2f}"),
                ("Goc", f"{sign * t.angle:.4f}" if t.angle else "0"), ("Mong", _t(prev, "Mong") if prev is not None else ""),
                ("NoiDat", _t(prev, "NoiDat") if prev is not None else default_nd), ("Hyc", "0"),
                ("GiuViTri", "true" if t.route_point else "false"), ("GhiChu", "ddk rải tự động")]
        for k, v in vals:
            ET.SubElement(c, k).text = v
    ET.indent(tree, "  ")
    tree.write(out_path, encoding="utf-8", xml_declaration=True)
    return Path(out_path)
