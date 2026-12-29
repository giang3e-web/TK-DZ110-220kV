"""Tính toán cơ lý dây dẫn và dây chống sét theo phương pháp ứng suất cho phép.

- Tải trọng gió lên dây: P = a·Cx·K1·q·F·sin²φ·k(ze)  (QCVN 26:2025 2.3.2.9.2)
- Tải trọng băng: g = 27,7·t·(d + t/1000)  (2.3.2.1.5)
- Các chế độ khí hậu: Bảng 2.21
- Ứng suất cho phép: Bảng 2.17
- Phương trình trạng thái dây:
  σ - γ²·l²·E/(24σ²) = σ0 - γ0²·l²·E/(24σ0²) - α·E·(t - t0)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import tables as T


@dataclass
class Climate:
    w0_dan_m2: float = 95.0  # áp lực gió cơ sở W0
    t_min: float = 5.0  # GIẢ ĐỊNH mặc định, phải nhập theo số liệu khí tượng tuyến
    t_tb: float = 25.0
    t_max: float = 40.0
    t_wind: float = 25.0  # nhiệt độ khi gió lớn nhất (Bảng 2.21)
    ice_mm: float = 0.0  # chiều dày băng (0 = không có băng tuyết)
    terrain: str = "B"  # dạng địa hình A/B/C (TCVN 2737)
    wind_angle_deg: float = 90.0  # góc gió với tuyến
    wind_reliability: bool = False  # nhân hệ số độ tin cậy 1,2 và hệ số tuổi thọ cho tải gió lên dây
    altitude_m: float = 0.0


def k_ze(z: float, terrain: str = "B") -> float:
    """Hệ số thay đổi áp lực gió theo độ cao: k = 1,844·(z/zg)^(2m)
    (công thức TCVN 2737:1995 - GIẢ ĐỊNH tương đương TCVN 2737:2023, cần đối chiếu)."""
    zg, m = {"A": (250, 0.07), "B": (300, 0.09), "C": (400, 0.14)}[terrain.upper()]
    z = max(z, 3.0)
    return 1.844 * (min(z, zg) / zg) ** (2 * m)


@dataclass
class State:
    name: str
    t: float
    gamma: float  # N/(m.mm2)
    sigma_allow: float | None  # N/mm2, None nếu không khống chế


@dataclass
class WireLoads:
    gamma1: float  # trọng lượng bản thân
    gamma_ice: float
    gamma_wind_max: float  # gió W0 (không băng)
    gamma_wind_ice: float  # gió 25 daN/m2 khi có băng
    gamma_max: float  # tổng hợp khi gió lớn nhất
    gamma_ice_total: float
    p_wind_N_m: float  # lực gió trên 1 m dây khi W0
    details: dict = field(default_factory=dict)


def wind_force_per_m(w0: float, d_mm: float, span: float, h_eq: float, cl: Climate, kv: float,
                     cx: float | None = None) -> tuple[float, dict]:
    """Lực gió lên 1 m dây (N/m) với áp lực gió q = w0 (daN/m2)."""
    a = T.interp_table("wind_a.csv", w0, "q_dan_m2", "a")
    k1 = T.interp_table("wind_k1.csv", span, "span_m", "k1")
    if cx is None:
        cx = 1.1 if d_mm >= 20 else 1.2
    kz = k_ze(h_eq, cl.terrain)
    sin2 = math.sin(math.radians(cl.wind_angle_deg)) ** 2
    p = a * cx * k1 * (w0 * 10.0) * (d_mm / 1000.0) * sin2 * kz  # N/m
    red = 1.0
    if kv <= 22 and h_eq < 12:
        red = 0.85  # 2.3.2.9.4 giảm 15% cho ĐDK đến 22 kV, độ cao < 12 m
    rel = 1.0
    if cl.wind_reliability:
        life = T.voltage_level(kv)["service_life"]
        rel = 1.2 * T.interp_table("wind_life_factor.csv", life, "years", "factor")
    p *= red * rel
    return p, {"a": round(a, 3), "K1": round(k1, 3), "Cx": cx, "k(ze)": round(kz, 3), "sin²φ": round(sin2, 3),
               "giảm 15% (≤22kV, h<12m)": red, "hệ số tin cậy": round(rel, 3)}


def wire_loads(w: T.Wire, span: float, h_eq: float, cl: Climate, kv: float) -> WireLoads:
    g1 = w.gamma1
    p, det = wind_force_per_m(cl.w0_dan_m2, w.d_mm, span, h_eq, cl, kv)
    gw = p / w.area
    g_ice = 0.0
    gwi = 0.0
    if cl.ice_mm > 0:
        g_ice = 27.7 * cl.ice_mm * (w.d_mm / 1000.0 + cl.ice_mm / 1000.0) / w.area
        d_ice = w.d_mm + 2 * cl.ice_mm
        cl_ice = Climate(**{**cl.__dict__})
        pi, _ = wind_force_per_m(25.0, d_ice, span, h_eq, cl_ice, kv, cx=1.2)  # 2.3.2.1.5: q=25 daN/m2, Cx=1,2
        gwi = pi / w.area
    return WireLoads(g1, g_ice, gw, gwi, math.hypot(g1, gw), math.hypot(g1 + g_ice, gwi), p, det)


# ----------------------------------------------------------------- phương trình trạng thái
def solve_state(sigma0: float, gamma0: float, t0: float, gamma: float, t: float, l: float, E: float, alpha: float) -> float:
    """Giải phương trình trạng thái tìm σ (N/mm2) ở trạng thái mới."""
    A = sigma0 - gamma0 ** 2 * l ** 2 * E / (24 * sigma0 ** 2) - alpha * E * (t - t0)
    B = gamma ** 2 * l ** 2 * E / 24
    # σ³ - Aσ² - B = 0, nghiệm dương duy nhất
    s = max(A, 1.0) + (B ** (1 / 3) if B > 0 else 1.0)
    for _ in range(200):
        f = s ** 3 - A * s ** 2 - B
        df = 3 * s ** 2 - 2 * A * s
        if df == 0:
            break
        ns = s - f / df
        if ns <= 0:
            ns = s / 2
        if abs(ns - s) < 1e-9:
            s = ns
            break
        s = ns
    return s


def critical_span(si: State, sj: State, E: float, alpha: float) -> float | None:
    """Khoảng cột tới hạn giữa 2 trạng thái khống chế (None nếu ảo)."""
    num = 24 * ((si.sigma_allow - sj.sigma_allow) / E + alpha * (si.t - sj.t))
    den = (si.gamma / si.sigma_allow) ** 2 - (sj.gamma / sj.sigma_allow) ** 2
    if den == 0:
        return None
    v = num / den
    return math.sqrt(v) if v > 0 else None


@dataclass
class MechResult:
    wire: str
    ruling_span: float
    governing: str
    sigma: dict  # tên trạng thái -> σ
    sag: dict  # tên trạng thái -> độ võng ở khoảng cột đại biểu
    states: list[State]
    critical_spans: dict
    loads: WireLoads
    sigma_break: float
    checks: list[dict] = field(default_factory=list)

    def sag_at(self, state: str, span: float) -> float:
        return self.sag[state] * (span / self.ruling_span) ** 2


def build_states(w: T.Wire, loads: WireLoads, cl: Climate, use_note1: bool = False) -> list[State]:
    pm, ptb = T.allowable_pct(w, use_note1)
    sb = w.sigma_break
    st = [
        State("Tmin", cl.t_min, loads.gamma1, sb * pm / 100),
        State("Gió max", cl.t_wind, loads.gamma_max, sb * pm / 100),
        State("Ttb", cl.t_tb, loads.gamma1, sb * ptb / 100),
        State("Tmax", cl.t_max, loads.gamma1, None),
    ]
    if cl.ice_mm > 0:
        st.insert(2, State("Băng", -5.0, loads.gamma_ice_total, sb * pm / 100))
    return st


def solve_wire(w: T.Wire, ruling_span: float, h_eq: float, cl: Climate, kv: float,
               use_note1: bool = False, extra_states: list[tuple[str, float]] | None = None,
               sigma_cap_tb: float | None = None) -> MechResult:
    """Xác định trạng thái khống chế và ứng suất, độ võng ở các trạng thái cho khoảng cột đại biểu.

    ``sigma_cap_tb``: giới hạn thêm ứng suất ở Ttb (dùng cho dây chống sét khi cần võng ít hơn).
    """
    loads = wire_loads(w, ruling_span, h_eq, cl, kv)
    states = build_states(w, loads, cl, use_note1)
    if sigma_cap_tb is not None:
        for s in states:
            if s.name == "Ttb":
                s.sigma_allow = min(s.sigma_allow, sigma_cap_tb)
    ctrl = [s for s in states if s.sigma_allow]
    best = None
    for g in ctrl:
        sig = {s.name: solve_state(g.sigma_allow, g.gamma, g.t, s.gamma, s.t, ruling_span, w.E, w.alpha) for s in states}
        if all(sig[s.name] <= s.sigma_allow * (1 + 1e-6) for s in ctrl):
            if best is None or sig[g.name] < best[1][g.name] + 1e-9:
                best = (g, sig)
    if best is None:  # không có trạng thái thỏa mãn hoàn toàn -> lấy trạng thái cho ứng suất nhỏ nhất
        cand = []
        for g in ctrl:
            sig = {s.name: solve_state(g.sigma_allow, g.gamma, g.t, s.gamma, s.t, ruling_span, w.E, w.alpha) for s in states}
            cand.append((max(sig[s.name] / s.sigma_allow for s in ctrl), g, sig))
        _, g, sig = min(cand, key=lambda c: c[0])
        best = (g, sig)
    g, sig = best
    extra = extra_states or []
    for name, t in extra:
        sig[name] = solve_state(g.sigma_allow, g.gamma, g.t, loads.gamma1, t, ruling_span, w.E, w.alpha)
    sag = {}
    for s in states:
        sag[s.name] = s.gamma * ruling_span ** 2 / (8 * sig[s.name])
    for name, _ in extra:
        sag[name] = loads.gamma1 * ruling_span ** 2 / (8 * sig[name])
    # độ võng thẳng đứng khi gió: chiếu theo thành phần trọng lượng
    sag["Gió max (đứng)"] = loads.gamma1 * ruling_span ** 2 / (8 * sig["Gió max"])
    crit = {}
    names = {s.name: s for s in ctrl}
    for a, b in (("Tmin", "Ttb"), ("Tmin", "Gió max"), ("Ttb", "Gió max")):
        if a in names and b in names:
            v = critical_span(names[a], names[b], w.E, w.alpha)
            crit[f"l_k({a}-{b})"] = round(v, 1) if v else "ảo"
    res = MechResult(w.code, ruling_span, g.name, sig, sag, states, crit, loads, w.sigma_break)
    for s in ctrl:
        res.checks.append({
            "hang_muc": f"Ứng suất {w.code} - {s.name}", "gia_tri": round(sig[s.name], 2),
            "gioi_han": round(s.sigma_allow, 2), "don_vi": "N/mm²", "ok": sig[s.name] <= s.sigma_allow * 1.0001,
            "can_cu": "QCVN 26:2025 2.3.2.8 Bảng 2.17",
        })
    return res


def vibration_check(w: T.Wire, sigma_tb: float, span: float) -> dict:
    """Bảo vệ chống rung - Bảng 2.25 (trả về yêu cầu lắp tạ chống rung hay không)."""
    if span > 500:
        lim = 0.0
    elif span < 120:
        return {"hang_muc": f"Chống rung {w.code}", "gia_tri": round(sigma_tb, 1), "gioi_han": "-",
                "don_vi": "N/mm²", "ok": True, "can_cu": "Bảng 2.25 (khoảng cột < 120 m)", "can_chong_rung": False}
    elif w.kind == "acsr":
        lim = 60.0 if w.al_nominal <= 95 else 50.0
    elif w.kind in ("thep", "opgw"):
        lim = 240.0
    else:
        lim = 40.0
    need = sigma_tb > lim
    return {"hang_muc": f"Chống rung {w.code} (σ ở Ttb)", "gia_tri": round(sigma_tb, 1), "gioi_han": lim,
            "don_vi": "N/mm²", "ok": True, "can_cu": "QCVN 26:2025 2.3.3.1 Bảng 2.25", "can_chong_rung": need}


def stringing_table(w: T.Wire, m: MechResult, spans: list[float], t_from: float, t_to: float, step: float = 5.0) -> list[dict]:
    """Bảng căng dây lắp dựng: ứng suất, lực căng, độ võng theo nhiệt độ cho khoảng cột đại biểu
    và độ võng quy đổi cho từng khoảng cột thực tế f_i = f_đb·(l_i/l_đb)²."""
    g = next(s for s in m.states if s.name == m.governing)
    rows = []
    t = t_from
    while t <= t_to + 1e-9:
        s = solve_state(g.sigma_allow, g.gamma, g.t, m.loads.gamma1, t, m.ruling_span, w.E, w.alpha)
        f = m.loads.gamma1 * m.ruling_span ** 2 / (8 * s)
        row = {"t_C": t, "sigma_N_mm2": round(s, 2), "T_kN": round(s * w.area / 1000, 2), "f_dai_bieu_m": round(f, 2)}
        for sp in spans:
            row[f"f_{sp:.0f}m"] = round(f * (sp / m.ruling_span) ** 2, 2)
        rows.append(row)
        t += step
    return rows


def ruling_span(spans: list[float]) -> float:
    """Khoảng cột đại biểu l_đb = sqrt(Σl³/Σl)."""
    spans = [s for s in spans if s > 0]
    if not spans:
        return 0.0
    return math.sqrt(sum(s ** 3 for s in spans) / sum(spans))
