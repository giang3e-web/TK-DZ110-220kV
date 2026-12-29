"""Lớp nối trang web với ``ddk.cad``: mở bình đồ DXF, chọn tuyến, lấy trắc dọc, tạo dự án và bộ bản vẽ.

Mọi hàm nhận và trả chuỗi JSON. Dùng chung trạng thái kết quả thiết kế với ``webapp`` (``webapp.STATE["res"]``).
"""
from __future__ import annotations

import csv
import io
import json
import math
from pathlib import Path

import numpy as np

import webapp as WA
from ddk import cad as CAD

ST: dict = {}


def _j(x) -> str:
    return json.dumps(WA._clean(x), ensure_ascii=False)


def _decimate(pts: np.ndarray, tol: float) -> list[float]:
    keep = [pts[0, :2]]
    for p in pts[1:-1, :2]:
        if abs(p[0] - keep[-1][0]) + abs(p[1] - keep[-1][1]) >= tol:
            keep.append(p)
    keep.append(pts[-1, :2])
    return [round(float(v), 3) for q in keep for v in q]


def open_dxf(path: str) -> str:
    data = Path(path).read_bytes()
    dw = CAD.read_dxf(data)
    if not dw.polys and not dw.spots:
        raise ValueError("Không thấy đối tượng vẽ nào (LINE, POLYLINE, POINT, TEXT) trong phần ENTITIES của file DXF.")
    ST.clear()
    ST["dw"] = dw
    ST["name"] = Path(path).stem
    x0, y0, x1, y1 = dw.bbox()
    diag = math.hypot(x1 - x0, y1 - y0) or 1.0
    total = sum(len(p.pts) for p in dw.polys)
    tol = diag / 4000 * max(1.0, total / 300000)
    lay: dict[str, list] = {}
    for i, p in enumerate(dw.polys):
        pts = np.vstack([p.pts, p.pts[:1]]) if p.closed else p.pts
        lay.setdefault(p.layer, []).append([i, _decimate(pts, tol)])
    spots: dict[str, list] = {}
    for s in dw.spots:
        lst = spots.setdefault(s.layer, [])
        if len(lst) < 40000:
            lst += [round(s.x, 3), round(s.y, 3)]
    units = CAD.UNITS.get(dw.insunits)
    return _j({"ten": ST["name"], "bbox": [x0, y0, x1, y1], "insunits": dw.insunits, "scale": units,
               "layers": dw.layers(), "poly": lay, "spots": spots, "n_poly": len(dw.polys), "n_spot": len(dw.spots),
               "n_text": len(dw.texts)})


def route_from_poly(js: str) -> str:
    a = json.loads(js)
    p = ST["dw"].polys[int(a["id"])]
    pts = p.pts[:, :2].tolist()
    if a.get("reverse"):
        pts.reverse()
    return _j({"route": pts, "layer": p.layer})


def prepare(js: str) -> str:
    """Lấy trắc dọc và giao chéo dọc tuyến; tuyến theo đơn vị bản vẽ."""
    a = json.loads(js)
    dw = ST.get("dw")
    if dw is None:
        raise ValueError("Chưa mở file DXF.")
    scale = float(a.get("scale") or 1.0)
    raw = np.array(a["route"], dtype=float)
    if len(raw) < 2:
        raise ValueError("Tuyến cần ít nhất 2 điểm.")
    route_m = raw * scale
    simp = CAD.simplify_route(route_m, float(a.get("min_angle", 1.0)), float(a.get("min_seg", 30.0)))
    prof = CAD.sample_profile(dw, simp, scale, a.get("contours", []), a.get("spots", []), float(a.get("buffer", 20)))
    codes = {k: v for k, v in (a.get("crossings") or {}).items() if v.get("code")}
    cr = CAD.find_crossings(dw, simp, scale, codes)
    names = ["Đầu"] + [f"G{i}" for i in range(1, len(simp) - 1)] + ["Cuối"]
    ST.update(route_m=simp, scale=scale, prof=prof, cr=cr, names=names, area=a.get("area", "dat_co_gioi"))
    return _j({"dinh": len(simp), "goc": len(simp) - 2, "dai": prof.length, "tram": prof.stations, "cao": prof.elev,
               "nguon": prof.sources, "canh_bao": prof.warnings, "giao_cheo": cr,
               "tuyen_m": simp.tolist(), "khoang_trong": prof.max_gap,
               "so_diem": {s: prof.sources.count(s) for s in set(prof.sources)}})


def _csv(head, rows, note) -> str:
    f = io.StringIO()
    f.write(f"# {note}\n")
    w = csv.writer(f, lineterminator="\n")
    w.writerow(head)
    w.writerows(rows)
    return f.getvalue()


def make_project(js: str) -> str:
    """Tạo dự án ddk (raw + CSV) từ tuyến đã lấy trắc dọc, giữ các thông số khác của dự án đang mở."""
    a = json.loads(js)
    if "prof" not in ST:
        raise ValueError("Chưa lấy trắc dọc.")
    raw = json.loads(json.dumps(a.get("raw") or {}))
    keep = a.get("files") or {}
    kv = (a.get("set") or {}).get("line", {}).get("kv")
    if kv and kv != raw.get("line", {}).get("kv"):
        # đổi cấp điện áp: lấy thông số (dây, cách điện, khí hậu, phụ tải) từ dự án mẫu cùng cấp
        ex = {22: "22kV", 35: "35kV", 110: "110kV_1mach", 220: "220kV_2mach", 500: "500kV_2mach"}.get(int(kv))
        if ex is None:
            raise ValueError(f"Chưa có dự án mẫu cho cấp {kv} kV.")
        name = raw.get("project", {}).get("name")
        mau = json.loads(WA.load_example(ex))
        raw, keep = mau["raw"], {}
        if name:
            raw.setdefault("project", {})["name"] = name
    for k in ("dzt", "output"):
        raw.pop(k, None)
    for sec, vals in (a.get("set") or {}).items():
        raw.setdefault(sec, {}).update({k: v for k, v in vals.items() if v not in (None, "")})
    raw.setdefault("project", {})["name"] = a.get("name") or raw.get("project", {}).get("name") or ST.get("name", "Tuyến")
    route = raw.setdefault("route", {})
    route["default_area"] = ST["area"]
    raw["cad"] = {"nguon": ST.get("name", ""), "scale": ST["scale"]}
    src = ST.get("name", "DXF")
    rp = [[n, f"{x:.3f}", f"{y:.3f}"] for n, (x, y) in zip(ST["names"], ST["route_m"])]
    pr = [[f"{s:.2f}", f"{z:.2f}", ST["area"], 0] for s, z in zip(ST["prof"].stations, ST["prof"].elev)]
    cr = [[c["station"], c["code"], c["top_elevation"], c["height"], c["width"], c["name"]] for c in ST["cr"]]
    files = {
        "route_points.csv": _csv(["name", "x", "y"], rp, f"Tuyến chọn trên bình đồ {src} (toạ độ mét)"),
        "profile.csv": _csv(["station", "elevation", "area", "no_tower"], pr, f"Trắc dọc lấy từ bình đồ {src}"),
        "crossings.csv": _csv(["station", "code", "top_elevation", "height", "width", "name"], cr,
                              f"Giao chéo lấy từ bình đồ {src}; kiểm tra chiều cao vật (height) trước khi tính"),
        "towers.csv": keep.get("towers.csv", ""),
        "ground_wires.csv": keep.get("ground_wires.csv", ""),
    }
    WA.STATE.pop("dzt_src", None)
    return _j({"raw": raw, "files": files})


def towers_xy() -> str:
    """Vị trí cột trên bình đồ (đơn vị bản vẽ) sau khi thiết kế."""
    res = WA.STATE.get("res")
    if res is None or "route_m" not in ST:
        return _j([])
    scale = ST["scale"]
    out = []
    for t in res.towers:
        x, y, _ = CAD.point_at(ST["route_m"], t.station)
        out.append({"x": x / scale, "y": y / scale, "ten": t.name, "loai": t.ttype.code, "neo": not t.ttype.is_suspension,
                    "dat": all(c["ok"] for c in t.checks)})
    return _j(out)
