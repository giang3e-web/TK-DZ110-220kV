"""Tuyến, trắc dọc và kiểm tra khoảng cách an toàn trong khoảng cột.

File đầu vào (CSV, UTF-8):

- ``route_points.csv``: ``name,x,y`` - toạ độ các điểm góc (VN-2000 hoặc toạ độ cục bộ, m).
  Lý trình và góc lái được tính tự động.
- ``profile.csv``: ``station,elevation,area[,no_tower]`` - trắc dọc theo lý trình (m).
  ``area`` là mã khoảng cách trong ``clearances.csv`` áp dụng từ điểm đó trở đi
  (ví dụ ``dat_co_gioi``, ``ngoai_tang_cuong``, ``tang_cuong``...). ``no_tower=1`` cấm đặt cột.
- ``crossings.csv``: ``station,code,top_elevation,height,width,name`` - vật giao chéo.
  ``code`` là mã trong ``clearances.csv``; cao độ đỉnh vật lấy theo ``top_elevation``
  hoặc ``cao độ mặt đất + height``. ``width`` là bề rộng vùng cấm đặt cột (m).
"""
from __future__ import annotations

import bisect
import csv
import math

import numpy as np
from dataclasses import dataclass, field
from pathlib import Path

from . import tables as T


def _read(path: str | Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        lines = [ln for ln in f if ln.strip() and not ln.lstrip().startswith("#")]
    return list(csv.DictReader(lines))


@dataclass
class RoutePoint:
    name: str
    x: float
    y: float
    station: float = 0.0
    angle_deg: float = 0.0  # góc lái (độ), dương = rẽ phải
    side: str = ""


def load_route(path: str | Path) -> list[RoutePoint]:
    pts = [RoutePoint(r["name"], T.fnum(r["x"]), T.fnum(r["y"])) for r in _read(path)]
    compute_route(pts)
    return pts


def compute_route(pts: list[RoutePoint]) -> None:
    s = 0.0
    for i, p in enumerate(pts):
        if i > 0:
            s += math.dist((pts[i - 1].x, pts[i - 1].y), (p.x, p.y))
        p.station = s
    for i in range(1, len(pts) - 1):
        a = math.atan2(pts[i].y - pts[i - 1].y, pts[i].x - pts[i - 1].x)
        b = math.atan2(pts[i + 1].y - pts[i].y, pts[i + 1].x - pts[i].x)
        d = math.degrees(b - a)
        while d > 180:
            d -= 360
        while d < -180:
            d += 360
        pts[i].angle_deg = abs(d)
        pts[i].side = "trái" if d > 0 else "phải"


@dataclass
class Profile:
    stations: list[float]
    elev: list[float]
    area: list[str]
    no_tower: list[bool]

    def ground(self, s: float) -> float:
        return T.interp(s, self.stations, self.elev)

    def area_at(self, s: float) -> str:
        i = bisect.bisect_right(self.stations, s) - 1
        return self.area[max(0, min(i, len(self.area) - 1))]

    def forbidden(self, s: float) -> bool:
        i = bisect.bisect_right(self.stations, s) - 1
        return self.no_tower[max(0, min(i, len(self.no_tower) - 1))]

    @property
    def length(self) -> float:
        return self.stations[-1]

    def required_grid(self, kv: float, step: float = 1.0):
        """Lưới cao độ yêu cầu (mặt đất + khoảng cách an toàn) mỗi ``step`` m, có bộ nhớ đệm."""
        key = (kv, step)
        cache = self.__dict__.setdefault("_grid", {})
        if key not in cache:
            n = int(math.ceil((self.stations[-1] - self.stations[0]) / step)) + 1
            xs = self.stations[0] + np.arange(n) * step
            g = np.interp(xs, self.stations, self.elev)
            idx = np.clip(np.searchsorted(self.stations, xs, side="right") - 1, 0, len(self.area) - 1)
            clear = {}
            for a in set(self.area):
                c, _ = T.clearance_rule(a, kv)
                if c is None:
                    raise ValueError(f"Mã khu vực '{a}' không có khoảng cách cho {kv} kV")
                clear[a] = c
            cl = np.array([clear[self.area[i]] for i in idx])
            codes = np.array([self.area[i] for i in idx])
            cache[key] = (xs, g + cl, codes)
        return cache[key]


def load_profile(path: str | Path, default_area: str = "dat_co_gioi") -> Profile:
    rows = sorted(_read(path), key=lambda r: T.fnum(r["station"]))
    return Profile(
        [T.fnum(r["station"]) for r in rows],
        [T.fnum(r["elevation"]) for r in rows],
        [(r.get("area") or default_area).strip() for r in rows],
        [str(r.get("no_tower", "0")).strip() in ("1", "x", "true", "True") for r in rows],
    )


def flat_profile(length: float, elevation: float = 0.0, area: str = "dat_co_gioi") -> Profile:
    return Profile([0.0, length], [elevation, elevation], [area, area], [False, False])


@dataclass
class Crossing:
    station: float
    code: str
    top_elevation: float | None
    height: float
    width: float
    name: str

    def top(self, prof: Profile) -> float:
        if self.top_elevation is not None:
            return self.top_elevation
        return prof.ground(self.station) + self.height


def load_crossings(path: str | Path | None) -> list[Crossing]:
    if not path or not Path(path).exists():
        return []
    out = []
    for r in _read(path):
        out.append(Crossing(T.fnum(r["station"]), r["code"].strip(), T.fnum(r.get("top_elevation")),
                            T.fnum(r.get("height"), 0.0), T.fnum(r.get("width"), 0.0), r.get("name", "")))
    return sorted(out, key=lambda c: c.station)


# ----------------------------------------------------------------- đường dây dẫn trong khoảng cột
def conductor_y(s: float, s1: float, y1: float, s2: float, y2: float, sigma: float, gamma: float) -> float:
    """Cao độ dây (parabol) tại lý trình s giữa 2 điểm treo."""
    l = s2 - s1
    u = s - s1
    return y1 + (y2 - y1) * u / l - gamma * u * (l - u) / (2 * sigma)


def required_elevation(s: float, prof: Profile, kv: float) -> tuple[float, str]:
    code = prof.area_at(s)
    c, _ = T.clearance_rule(code, kv)
    if c is None:
        raise ValueError(f"Mã khu vực '{code}' không có khoảng cách cho {kv} kV")
    return prof.ground(s) + c, code


@dataclass
class SpanCheck:
    s1: float
    s2: float
    min_margin: float
    at_station: float
    conductor_y: float
    required_y: float
    control: str
    crossings: list[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.min_margin >= -1e-6


def check_span(s1: float, y1: float, s2: float, y2: float, sigma: float, gamma: float, prof: Profile,
               crossings: list[Crossing], kv: float, step: float = 1.0) -> SpanCheck:
    """Khoảng cách nhỏ nhất từ dây dẫn thấp nhất đến mặt đất/vật giao chéo trong khoảng cột."""
    l = s2 - s1
    xs, req, codes = prof.required_grid(kv, step)
    i0 = int(np.searchsorted(xs, s1, side="left"))
    i1 = int(np.searchsorted(xs, s2, side="right"))
    x = xs[i0:i1]
    if len(x) == 0:
        x = np.array([s1, s2])
        r = np.array([required_elevation(s1, prof, kv)[0], required_elevation(s2, prof, kv)[0]])
        cd = np.array([prof.area_at(s1), prof.area_at(s2)])
    else:
        r = req[i0:i1]
        cd = codes[i0:i1]
    u = x - s1
    yc = y1 + (y2 - y1) * u / l - gamma * u * (l - u) / (2 * sigma)
    m = yc - r
    k = int(np.argmin(m))
    best = (float(m[k]), float(x[k]), float(yc[k]), float(r[k]), str(cd[k]))
    cr_out = []
    for c in crossings:
        if s1 < c.station < s2:
            clear, rule = T.clearance_rule(c.code, kv)
            if clear is None:
                continue
            ycr = conductor_y(c.station, s1, y1, s2, y2, sigma, gamma)
            base = c.top(prof) if rule["base"] == "object" else prof.ground(c.station)
            rq = base + clear
            mm = ycr - rq
            cr_out.append({"ten": c.name or c.code, "ma": c.code, "ly_trinh": c.station, "cao_do_day": round(ycr, 2),
                           "cao_do_yeu_cau": round(rq, 2), "du": round(mm, 2), "ok": mm >= 0, "can_cu": rule["nguon"]})
            if mm < best[0]:
                best = (mm, c.station, ycr, rq, f"giao chéo: {c.name or c.code}")
    return SpanCheck(s1, s2, best[0], best[1], best[2], best[3], best[4], cr_out)


def low_point_from_start(l: float, dh: float, sigma: float, gamma: float) -> float:
    """Khoảng cách từ điểm treo đầu đến điểm thấp nhất của dây (dh = y2 - y1)."""
    return l / 2 - sigma / gamma * dh / l
