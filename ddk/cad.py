"""Đọc bình đồ DXF và lấy trắc dọc, vật giao chéo dọc một tuyến.

- ``read_dxf``: đọc file DXF dạng chữ (ASCII, mọi phiên bản AutoCAD) bằng thư viện chuẩn: LINE, LWPOLYLINE, POLYLINE
  (2D, 3D), POINT, TEXT, MTEXT, INSERT (kèm ATTRIB). DWG là định dạng nhị phân đóng, phải lưu ra DXF trước
  (AutoCAD: SAVEAS → DXF; hoặc ODA File Converter).
- ``sample_profile``: cao độ dọc tuyến lấy từ giao điểm của tuyến với đường đồng mức có cao độ (Z hoặc elevation của
  polyline) và từ điểm cao độ (POINT/INSERT có Z, hoặc chữ số trên lớp điểm cao độ) nằm trong dải hai bên tuyến.
- ``find_crossings``: giao điểm của tuyến với polyline/line trên các lớp người dùng gán mã giao chéo.

Toạ độ trong file nhân hệ số ``scale`` để ra mét (bản vẽ theo mm: 0,001).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np

UNITS = {0: None, 1: 0.0254, 2: 0.3048, 4: 0.001, 5: 0.01, 6: 1.0, 7: 1000.0}  # $INSUNITS -> mét
_NUM = re.compile(r"^[+-]?\d+(?:[.,]\d+)?$")


@dataclass
class Poly:
    layer: str
    pts: np.ndarray          # (n, 3) x, y, z
    closed: bool = False
    kind: str = "poly"      # poly / line

    @property
    def has_z(self) -> bool:
        return bool(np.any(np.abs(self.pts[:, 2]) > 1e-9))


@dataclass
class Spot:
    layer: str
    x: float
    y: float
    z: float
    src: str  # point / text / insert


@dataclass
class Drawing:
    polys: list[Poly] = field(default_factory=list)
    spots: list[Spot] = field(default_factory=list)   # điểm có cao độ (Z hoặc số ghi bằng chữ)
    texts: list[tuple] = field(default_factory=list)  # (layer, x, y, chuỗi)
    insunits: int = 0
    warnings: list[str] = field(default_factory=list)

    def layers(self) -> dict:
        out: dict[str, dict] = {}

        def L(n):
            return out.setdefault(n, {"poly": 0, "poly_z": 0, "point_z": 0, "text_so": 0, "insert_z": 0, "text": 0})
        for p in self.polys:
            r = L(p.layer)
            r["poly"] += 1
            r["poly_z"] += p.has_z
        for s in self.spots:
            L(s.layer)[{"point": "point_z", "text": "text_so", "insert": "insert_z"}[s.src]] += 1
        for t in self.texts:
            L(t[0])["text"] += 1
        return out

    def bbox(self):
        xs = [p.pts[:, 0] for p in self.polys] + [np.array([s.x for s in self.spots])]
        ys = [p.pts[:, 1] for p in self.polys] + [np.array([s.y for s in self.spots])]
        xs = np.concatenate([a for a in xs if len(a)]) if any(len(a) for a in xs) else np.zeros(1)
        ys = np.concatenate([a for a in ys if len(a)]) if any(len(a) for a in ys) else np.zeros(1)
        return float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())


def _pairs(text: str):
    lines = text.splitlines()
    n = len(lines) - 1
    i = 0
    while i < n:
        try:
            code = int(lines[i].strip())
        except ValueError:
            i += 1
            continue
        yield code, lines[i + 1].strip()
        i += 2


def _clean_mtext(s: str) -> str:
    s = re.sub(r"\\[A-Za-z][^;\\]*;", "", s)
    s = s.replace("\\P", " ").replace("{", "").replace("}", "")
    return s.strip()


def read_dxf(data: bytes | str) -> Drawing:
    if isinstance(data, bytes):
        if data[:22].startswith(b"AutoCAD Binary DXF"):
            raise ValueError("File DXF nhị phân chưa đọc được. Lưu lại thành DXF dạng chữ (ASCII).")
        if data[:2] == b"AC" and data[2:6].isdigit():
            raise ValueError("Đây là file DWG. Hãy lưu ra DXF (AutoCAD: lệnh SAVEAS, chọn AutoCAD DXF) rồi mở lại.")
        for enc in ("utf-8", "cp1258", "cp1252", "latin-1"):
            try:
                text = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
    else:
        text = data
    dw = Drawing()
    section = None
    ent: list[tuple[int, str]] | None = None
    ents: list[list[tuple[int, str]]] = []
    header_var = None
    expect_name = False
    for code, val in _pairs(text):
        if code == 0 and val == "SECTION":
            expect_name = True
            continue
        if expect_name and code == 2:
            section = val
            expect_name = False
            continue
        if code == 0 and val == "ENDSEC":
            if ent:
                ents.append(ent)
            ent = None
            section = None
            continue
        if section == "HEADER":
            if code == 9:
                header_var = val
            elif header_var == "$INSUNITS" and code == 70:
                try:
                    dw.insunits = int(val)
                except ValueError:
                    pass
            continue
        if section != "ENTITIES":
            continue
        if code == 0:
            if ent:
                ents.append(ent)
            ent = [(0, val)]
        elif ent is not None:
            ent.append((code, val))
    _build(dw, ents)
    return dw


def _f(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def _build(dw: Drawing, ents) -> None:
    i = 0
    n = len(ents)
    while i < n:
        e = ents[i]
        typ = e[0][1]
        g = {}
        for c, v in e[1:]:
            g.setdefault(c, v)
        layer = g.get(8, "0")
        if typ == "LINE":
            p = np.array([[_f(g.get(10)), _f(g.get(20)), _f(g.get(30))], [_f(g.get(11)), _f(g.get(21)), _f(g.get(31))]])
            dw.polys.append(Poly(layer, p, False, "line"))
        elif typ == "LWPOLYLINE":
            z = _f(g.get(38))
            xs = [_f(v) for c, v in e if c == 10]
            ys = [_f(v) for c, v in e if c == 20]
            if len(xs) >= 2:
                pts = np.column_stack([xs[:len(ys)], ys[:len(xs)], np.full(min(len(xs), len(ys)), z)])
                dw.polys.append(Poly(layer, pts, bool(int(_f(g.get(70))) & 1)))
        elif typ == "POLYLINE":
            flags = int(_f(g.get(70)))
            elev = _f(g.get(30))
            pts = []
            j = i + 1
            while j < n and ents[j][0][1] == "VERTEX":
                vg = {}
                for c, v in ents[j][1:]:
                    vg.setdefault(c, v)
                vf = int(_f(vg.get(70)))
                if not vf & 16 and not vf & 128:  # bỏ điểm khung spline và mặt lưới
                    z = _f(vg.get(30)) if flags & 8 else (_f(vg.get(30)) or elev)
                    pts.append([_f(vg.get(10)), _f(vg.get(20)), z])
                j += 1
            if j < n and ents[j][0][1] == "SEQEND":
                j += 1
            if len(pts) >= 2 and not flags & (16 | 64):
                dw.polys.append(Poly(g.get(8, "0"), np.array(pts), bool(flags & 1)))
            i = j
            continue
        elif typ == "POINT":
            z = _f(g.get(30))
            dw.spots.append(Spot(layer, _f(g.get(10)), _f(g.get(20)), z, "point"))
        elif typ in ("TEXT", "MTEXT"):
            s = g.get(1, "")
            if typ == "MTEXT":
                s = "".join(v for c, v in e if c == 3) + s
                s = _clean_mtext(s)
            x, y = _f(g.get(10)), _f(g.get(20))
            dw.texts.append((layer, x, y, s))
            t = s.strip().replace(" ", "")
            if _NUM.match(t):
                dw.spots.append(Spot(layer, x, y, float(t.replace(",", ".")), "text"))
        elif typ == "INSERT":
            x, y, z = _f(g.get(10)), _f(g.get(20)), _f(g.get(30))
            j = i + 1
            val = None
            while j < n and ents[j][0][1] in ("ATTRIB", "SEQEND"):
                if ents[j][0][1] == "ATTRIB":
                    ag = {}
                    for c, v in ents[j][1:]:
                        ag.setdefault(c, v)
                    t = ag.get(1, "").strip().replace(" ", "")
                    if val is None and _NUM.match(t):
                        val = float(t.replace(",", "."))
                j += 1
            if val is not None or abs(z) > 1e-9:
                dw.spots.append(Spot(layer, x, y, val if val is not None else z, "insert"))
            i = j
            continue
        i += 1


# ----------------------------------------------------------------- hình học dọc tuyến
def route_length(route: np.ndarray) -> np.ndarray:
    """Lý trình tích luỹ tại các đỉnh tuyến."""
    d = np.hypot(np.diff(route[:, 0]), np.diff(route[:, 1]))
    return np.concatenate([[0.0], np.cumsum(d)])


def _segments(polys: list[Poly], scale: float) -> np.ndarray:
    segs = []
    for p in polys:
        q = p.pts.copy()
        if p.closed:
            q = np.vstack([q, q[:1]])
        q[:, :2] *= scale
        segs.append(np.column_stack([q[:-1, 0], q[:-1, 1], q[1:, 0], q[1:, 1], q[:-1, 2], q[1:, 2]]))
    return np.vstack(segs) if segs else np.zeros((0, 6))


def intersect(route: np.ndarray, segs: np.ndarray) -> list[tuple[float, float, int]]:
    """Giao điểm tuyến với các đoạn: (lý trình, z nội suy, chỉ số đoạn)."""
    if not len(segs):
        return []
    out = []
    st = route_length(route)
    ax, ay, bx, by = segs[:, 0], segs[:, 1], segs[:, 2], segs[:, 3]
    ex, ey = bx - ax, by - ay
    for k in range(len(route) - 1):
        px, py = route[k]
        qx, qy = route[k + 1]
        dx, dy = qx - px, qy - py
        m = (np.maximum(ax, bx) >= min(px, qx)) & (np.minimum(ax, bx) <= max(px, qx)) & \
            (np.maximum(ay, by) >= min(py, qy)) & (np.minimum(ay, by) <= max(py, qy))
        idx = np.nonzero(m)[0]
        if not len(idx):
            continue
        den = dx * ey[idx] - dy * ex[idx]
        ok = np.abs(den) > 1e-12
        idx, den = idx[ok], den[ok]
        wx, wy = ax[idx] - px, ay[idx] - py
        t = (wx * ey[idx] - wy * ex[idx]) / den
        u = (wx * dy - wy * dx) / den
        hit = (t >= 0) & (t <= 1) & (u >= 0) & (u <= 1)
        L = math.hypot(dx, dy)
        for j, tt, uu in zip(idx[hit], t[hit], u[hit]):
            z = segs[j, 4] + uu * (segs[j, 5] - segs[j, 4])
            out.append((st[k] + tt * L, float(z), int(j)))
    return sorted(out)


def project_points(route: np.ndarray, xy: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Lý trình và khoảng cách vuông góc của các điểm tới tuyến."""
    st = route_length(route)
    best_d = np.full(len(xy), np.inf)
    best_s = np.zeros(len(xy))
    for k in range(len(route) - 1):
        p, q = route[k], route[k + 1]
        d = q - p
        L2 = float(d @ d) or 1e-12
        t = np.clip(((xy - p) @ d) / L2, 0, 1)
        proj = p + t[:, None] * d
        dist = np.hypot(*(xy - proj).T)
        m = dist < best_d
        best_d[m] = dist[m]
        best_s[m] = st[k] + t[m] * math.sqrt(L2)
    return best_s, best_d


def simplify_route(route: np.ndarray, min_angle_deg: float = 1.0, min_seg: float = 0.0) -> np.ndarray:
    """Bỏ các đỉnh có góc lái nhỏ hơn ngưỡng (mỗi đỉnh còn lại là một cột néo góc)."""
    pts = [route[0]]
    for i in range(1, len(route) - 1):
        a = route[i] - pts[-1]
        b = route[i + 1] - route[i]
        if np.hypot(*a) < max(min_seg, 1e-6):
            continue
        ang = abs(math.degrees(math.atan2(a[0] * b[1] - a[1] * b[0], a @ b)))
        if ang >= min_angle_deg:
            pts.append(route[i])
    pts.append(route[-1])
    return np.array(pts)


@dataclass
class ProfileResult:
    stations: list[float]
    elev: list[float]
    sources: list[str]
    length: float
    max_gap: float
    warnings: list[str]


def sample_profile(dw: Drawing, route: np.ndarray, scale: float, contour_layers: list[str], spot_layers: list[str],
                   buffer_m: float = 20.0, merge_m: float = 0.5) -> ProfileResult:
    """``route`` theo mét. Lấy cao độ từ đường đồng mức và điểm cao độ, trả về các điểm trắc dọc theo lý trình."""
    L = float(route_length(route)[-1])
    samples: list[tuple[float, float, str]] = []
    cl = set(contour_layers)
    polys = [p for p in dw.polys if p.layer in cl and p.has_z]
    for s, z, _ in intersect(route, _segments(polys, scale)):
        samples.append((s, z, "đồng mức"))
    sl = set(spot_layers)
    spots = [s for s in dw.spots if s.layer in sl]
    # đỉnh của polyline 3D trên lớp điểm cao độ (ví dụ tuyến đo) cũng là điểm cao độ
    for p in dw.polys:
        if p.layer in sl and p.has_z:
            spots += [Spot(p.layer, x, y, z, "point") for x, y, z in p.pts]
    if spots:
        xy = np.array([[s.x * scale, s.y * scale] for s in spots])
        st, dist = project_points(route, xy)
        for s, d, sp in zip(st, dist, spots):
            if d <= buffer_m:
                samples.append((float(s), float(sp.z), "điểm cao độ"))
    warn = []
    if not samples:
        raise ValueError("Không lấy được cao độ nào dọc tuyến. Chọn lớp đường đồng mức có cao độ (Z) hoặc lớp điểm cao độ, "
                         "hoặc tăng bề rộng dải lấy điểm.")
    samples.sort()
    st_, z_, src_ = [], [], []
    for s, z, src in samples:
        if st_ and s - st_[-1] < merge_m:
            z_[-1] = (z_[-1] + z) / 2
            continue
        st_.append(s)
        z_.append(z)
        src_.append(src)
    if st_[0] > 1e-6:
        warn.append(f"Đoạn đầu tuyến 0–{st_[0]:.0f} m không có số liệu cao độ, lấy bằng điểm gần nhất.")
        st_.insert(0, 0.0)
        z_.insert(0, z_[0])
        src_.insert(0, "ngoại suy")
    if st_[-1] < L - 1e-6:
        warn.append(f"Đoạn cuối tuyến {st_[-1]:.0f}–{L:.0f} m không có số liệu cao độ, lấy bằng điểm gần nhất.")
        st_.append(L)
        z_.append(z_[-1])
        src_.append("ngoại suy")
    gaps = np.diff(st_)
    mg = float(gaps.max()) if len(gaps) else 0.0
    if mg > 150:
        k = int(np.argmax(gaps))
        warn.append(f"Khoảng trống cao độ lớn nhất {mg:.0f} m (lý trình {st_[k]:.0f}–{st_[k + 1]:.0f} m), trắc dọc nội suy "
                    "thẳng; nên bổ sung điểm cao độ.")
    return ProfileResult(st_, z_, src_, L, mg, warn)


def find_crossings(dw: Drawing, route: np.ndarray, scale: float, layer_codes: dict[str, dict], cluster_m: float = 40.0) -> list[dict]:
    """Vật giao chéo từ các lớp được gán mã. ``layer_codes``: lớp -> {code, height, width_min}.

    Các giao điểm của cùng một lớp cách nhau dưới ``cluster_m`` gộp thành một vật (ví dụ hai mép đường)."""
    out = []
    for layer, opt in layer_codes.items():
        polys = [p for p in dw.polys if p.layer == layer]
        hits = [s for s, _, _ in intersect(route, _segments(polys, scale))]
        if not hits:
            continue
        groups = [[hits[0]]]
        for s in hits[1:]:
            if s - groups[-1][-1] <= cluster_m:
                groups[-1].append(s)
            else:
                groups.append([s])
        for g in groups:
            width = max(g[-1] - g[0], float(opt.get("width_min", 0) or 0))
            out.append({"station": round((g[0] + g[-1]) / 2, 2), "code": opt["code"], "top_elevation": "",
                        "height": opt.get("height", 0) or 0, "width": round(width, 1), "name": opt.get("name") or layer})
    return sorted(out, key=lambda c: c["station"])


def point_at(route: np.ndarray, s: float) -> tuple[float, float, float]:
    """Toạ độ và hướng (độ) tại lý trình s."""
    st = route_length(route)
    k = int(np.clip(np.searchsorted(st, s, side="right") - 1, 0, len(route) - 2))
    p, q = route[k], route[k + 1]
    L = st[k + 1] - st[k] or 1e-12
    t = (s - st[k]) / L
    xy = p + t * (q - p)
    return float(xy[0]), float(xy[1]), math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))
