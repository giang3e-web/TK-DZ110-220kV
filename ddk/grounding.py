"""Nối đất cột đường dây.

Giới hạn điện trở nối đất: QCVN 26:2025/BCT mục 1.7.3.3.3, Bảng 1.18.
Điện trở hệ nối đất tính gần đúng theo công thức Dwight cho cọc đứng và tia nằm ngang
với hệ số sử dụng η (GIẢ ĐỊNH, lấy theo sổ tay) - kết quả chỉ để chọn sơ bộ, phải đo kiểm tra
sau thi công.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from . import tables as T

# hệ số sử dụng gần đúng của n tia bố trí hướng tâm (GIẢ ĐỊNH)
ETA_RADIAL = {1: 1.0, 2: 0.9, 3: 0.85, 4: 0.75, 6: 0.65, 8: 0.6}


def r_rod(rho: float, length: float, d: float = 0.016) -> float:
    """Điện trở 1 cọc đứng: R = ρ/(2πL)·(ln(4L/a) - 1), a = bán kính."""
    a = d / 2
    return rho / (2 * math.pi * length) * (math.log(4 * length / a) - 1)


def r_horizontal(rho: float, length: float, depth: float = 0.8, d: float = 0.012) -> float:
    """Điện trở 1 thanh/tia nằm ngang chôn sâu h: Dwight
    R = ρ/(4πL)·[ln(4L/a) + ln(4L/s) - 2 + s/(2L)], s = 2h."""
    a = d / 2
    s = 2 * depth
    return rho / (4 * math.pi * length) * (math.log(4 * length / a) + math.log(4 * length / s) - 2 + s / (2 * length))


@dataclass
class GroundingResult:
    rho: float
    r_limit: float
    n_radials: int
    radial_length: float
    n_rods: int
    rod_length: float
    r_calc: float
    ok: bool
    note: str


def required_limit(rho: float, kv: float, tower_height: float = 0.0, has_gw: bool = True,
                   populated: bool = True, small_earth_fault: bool = False) -> tuple[float, str]:
    if kv <= 35 and small_earth_fault:
        return 50.0, "1.7.3.3.3c: ĐDK 6-35 kV dòng chạm đất nhỏ ≤ 50 Ω"
    if kv <= 22 and not populated and not has_gw:
        lim = 30.0 if rho <= 100 else 0.3 * rho
        return lim, "1.7.3.3.3b: ĐDK 6-22 kV khu vực không dân cư"
    lim = T.grounding_limit(rho)
    note = "Bảng 1.18"
    if tower_height > 40 and has_gw:
        lim /= 2
        note += "; cột cao > 40 m có dây chống sét: giảm 2 lần (1.7.3.3.3h)"
    return lim, note


def design(rho: float, kv: float, tower_height: float = 0.0, has_gw: bool = True, populated: bool = True,
           depth: float = 0.8, radial_options=(2, 4, 6, 8), length_options=(5, 10, 15, 20, 25, 30, 40, 50, 60),
           rod_length: float = 2.5, rods_per_radial: int = 0) -> GroundingResult:
    """Chọn số tia và chiều dài tia nhỏ nhất (tổng chiều dài) đạt giới hạn điện trở."""
    lim, note = required_limit(rho, kv, tower_height, has_gw, populated)
    best = None
    for n in radial_options:
        eta = ETA_RADIAL.get(n, 0.6)
        for L in length_options:
            r1 = r_horizontal(rho, L, depth)
            if rods_per_radial:
                rr = r_rod(rho, rod_length)
                r1 = 1 / (1 / r1 + rods_per_radial * 0.7 / rr)
            r = r1 / (n * eta)
            if r <= lim:
                cand = (n * L, n, L, r)
                if best is None or cand[0] < best[0]:
                    best = cand
                break
    if best is None:
        n, L = radial_options[-1], length_options[-1]
        r = r_horizontal(rho, L, depth) / (n * ETA_RADIAL.get(n, 0.6))
        return GroundingResult(rho, lim, n, L, rods_per_radial * n, rod_length, round(r, 2), False,
                               note + "; KHÔNG ĐẠT với phương án tia - cần cọc sâu/hóa chất giảm điện trở")
    _, n, L, r = best
    return GroundingResult(rho, lim, n, L, rods_per_radial * n, rod_length, round(r, 2), True, note)
