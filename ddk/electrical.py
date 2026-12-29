"""Tính toán về điện: chọn tiết diện dây dẫn, tổn thất điện áp, tổn thất công suất,
kiểm tra phát nóng, vầng quang, tiết diện tối thiểu và ổn định nhiệt dây chống sét.

Căn cứ: QCVN 26:2025/BCT mục 2.3.2.2 - 2.3.2.13, Phụ lục H-1, H-4.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import tables as T


@dataclass
class LoadInput:
    kv: float
    p_mw: float
    cos_phi: float = 0.9
    circuits: int = 1
    bundle: int = 1
    length_km: float = 1.0
    tmax_h: float = 4000.0  # số giờ sử dụng công suất lớn nhất
    night_peak: bool = False  # phụ tải cực đại ban đêm -> Jkt +40% (2.3.2.2.2a)
    du_allow_pct: float = 5.0  # tổn thất điện áp cho phép (%) - người dùng đặt theo yêu cầu phụ tải
    t_conductor_c: float = 50.0  # nhiệt độ dây để tính điện trở (giả định)
    dtb_m: float | None = None  # khoảng cách trung bình hình học giữa pha
    bundle_spacing_m: float = 0.4  # khoảng cách dây phân pha (giả định)
    crossing_case: str = "binh_thuong"  # trường hợp tiết diện tối thiểu Bảng 2.16


def current_a(p_mw: float, kv: float, cos_phi: float, circuits: int = 1) -> float:
    """Dòng điện mỗi mạch (A)."""
    return p_mw * 1000.0 / (math.sqrt(3) * kv * cos_phi * circuits)


def resistance_ohm_km(w: T.Wire, t_c: float = 20.0, bundle: int = 1) -> float:
    """Điện trở 1 pha ở nhiệt độ t (hệ số nhiệt nhôm 0,00403 - giả định)."""
    return w.r20_ohm_km * (1 + 0.00403 * (t_c - 20.0)) / bundle


def reactance_ohm_km(w: T.Wire, dtb_m: float, bundle: int = 1, spacing_m: float = 0.4) -> float:
    """Điện kháng 1 pha x0 = 0,1445·lg(Dtb/r_đt) (50 Hz). Bán kính trung bình hình học
    r' = 0,81·r cho dây ACSR nhiều lớp (giả định); dây phân pha dùng bán kính đẳng trị."""
    r = w.d_mm / 2000.0 * 0.81
    if bundle > 1:
        # khoảng cách đều trên vòng tròn, bán kính vòng R = a / (2 sin(pi/n))
        R = spacing_m / (2 * math.sin(math.pi / bundle))
        r = (bundle * r * R ** (bundle - 1)) ** (1.0 / bundle)
    return 0.1445 * math.log10(dtb_m / r)


def dtb_from_phases(phases: list[tuple[float, float]]) -> float:
    """Dtb = (D12·D23·D31)^(1/3) lấy 3 pha đầu (1 mạch)."""
    p = phases[:3]
    if len(p) < 3:
        return 0.0
    d = [math.dist(p[0], p[1]), math.dist(p[1], p[2]), math.dist(p[2], p[0])]
    return (d[0] * d[1] * d[2]) ** (1 / 3)


def loss_hours(tmax_h: float) -> float:
    """Thời gian tổn thất công suất lớn nhất τ = (0,124 + Tmax·1e-4)²·8760 (công thức kinh nghiệm)."""
    return (0.124 + tmax_h * 1e-4) ** 2 * 8760


@dataclass
class ElectricalResult:
    conductor: str
    current_a: float
    jkt: float
    f_kt_mm2: float
    r0: float
    x0: float
    du_pct: float
    dp_kw: float
    da_mwh_year: float
    loss_pct: float
    checks: list[dict] = field(default_factory=list)
    candidates: list[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(c["ok"] for c in self.checks)


def _check(name: str, value, limit, ok: bool, basis: str, unit: str = "") -> dict:
    return {"hang_muc": name, "gia_tri": value, "gioi_han": limit, "don_vi": unit, "ok": bool(ok), "can_cu": basis}


def evaluate(load: LoadInput, w: T.Wire, jkt_value: float, f_kt: float) -> ElectricalResult:
    vl = T.voltage_level(load.kv)
    i = current_a(load.p_mw, load.kv, load.cos_phi, load.circuits)
    dtb = load.dtb_m or vl["dtb_default_m"]
    r0 = resistance_ohm_km(w, load.t_conductor_c, load.bundle)
    x0 = reactance_ohm_km(w, dtb, load.bundle, load.bundle_spacing_m)
    R = r0 * load.length_km
    X = x0 * load.length_km
    q_mvar = load.p_mw * math.tan(math.acos(load.cos_phi))
    n = load.circuits
    du_pct = (load.p_mw * R + q_mvar * X) / (n * load.kv ** 2) * 100.0  # Phụ lục H-1
    dp_mw = (load.p_mw ** 2 + q_mvar ** 2) / load.kv ** 2 * R / n
    tau = loss_hours(load.tmax_h)
    da = dp_mw * tau
    a_year = load.p_mw * load.tmax_h
    res = ElectricalResult(w.code, i, jkt_value, f_kt, r0, x0, du_pct, dp_mw * 1000, da, da / a_year * 100 if a_year else 0)
    cat = sorted(T.acsr_catalog().values(), key=lambda c: c.area_al)
    std = sorted({c.al_nominal for c in cat})
    nearest = min(std, key=lambda a: abs(a - f_kt)) if f_kt else 0
    res.checks.append(_check("Tiết diện theo mật độ dòng điện kinh tế (quy về tiết diện chuẩn gần nhất)",
                             w.al_nominal, nearest, w.al_nominal >= nearest,
                             f"QCVN 26:2025 2.3.2.2, Bảng 2.15 (F = I/Jkt = {f_kt:.0f} mm², Jkt = {jkt_value:g})", "mm²"))
    icp = w.i_cp_A * load.bundle
    # phát nóng: dòng lâu dài cho phép (2.3.2.5; H-4). Dự phòng tăng phụ tải 25-30% không áp dụng tự động.
    res.checks.append(_check("Dòng điện lâu dài cho phép", round(i, 1), round(icp, 1), i <= icp,
                             "QCVN 26:2025 2.3.2.5, Phụ lục H-4 Bảng H.9", "A"))
    res.checks.append(_check("Tổn thất điện áp", round(du_pct, 2), load.du_allow_pct, du_pct <= load.du_allow_pct,
                             "QCVN 26:2025 2.3.2.3, Phụ lục H-1", "%"))
    corona = vl["min_corona_mm2"]
    if corona and load.bundle == 1:
        res.checks.append(_check("Tiết diện tối thiểu theo vầng quang (độ cao ≤1000m)", w.al_nominal, corona,
                                 w.al_nominal >= corona, "QCVN 26:2025 2.3.2.10 Bảng 2.24", "mm²"))
    mins = {r["truong_hop"]: r for r in T.read_csv("min_section.csv")}
    smin = T.fnum(mins.get(load.crossing_case, mins["binh_thuong"])["acsr"])
    res.checks.append(_check("Tiết diện tối thiểu theo độ bền cơ học", w.al_nominal, smin, w.al_nominal >= smin,
                             "QCVN 26:2025 2.3.2.7 Bảng 2.16", "mm²"))
    return res


def select_conductor(load: LoadInput, fixed: str | None = None) -> ElectricalResult:
    """Chọn dây ACSR theo mật độ dòng điện kinh tế rồi kiểm tra (2.3.2.2).

    Nếu ``fixed`` khác None/"auto" thì chỉ kiểm tra dây đó.
    """
    i = current_a(load.p_mw, load.kv, load.cos_phi, load.circuits)
    j = T.jkt("nhom_tran", load.tmax_h)
    if load.night_peak:
        j *= 1.4
    f_kt = i / j / load.bundle
    cat = T.acsr_catalog()
    if fixed and fixed.lower() != "auto":
        w = T.get_conductor(fixed)
        return evaluate(load, w, j, f_kt)
    # ứng viên: dây tiêu chuẩn có tỉ số nhôm/thép thông dụng (bỏ loại lõi thép lớn dùng cho vượt sông)
    cands = sorted((w for w in cat.values() if 4.0 <= w.al_st_ratio <= 20.0), key=lambda w: (w.area_al, w.area_st))
    tried = []
    # tiết diện tiêu chuẩn gần nhất với F_kt, sau đó tăng dần đến khi đạt mọi kiểm tra
    start = min(range(len(cands)), key=lambda k: abs(cands[k].area_al - f_kt))
    best = None
    for w in cands[start:]:
        r = evaluate(load, w, j, f_kt)
        tried.append({"day": w.code, "I_cp": w.i_cp_A * load.bundle, "dU%": round(r.du_pct, 2), "dat": r.ok})
        if r.ok:
            best = r
            break
    if best is None:
        best = evaluate(load, cands[-1], j, f_kt)
    best.candidates = tried
    return best


def ground_wire_thermal(gw: T.Wire, ik1_ka: float, t_s: float) -> dict:
    """Ổn định nhiệt dây chống sét khi ngắn mạch 1 pha: I = K·S/√t (2.3.2.13)."""
    i_allow = gw.k_sc * gw.area / math.sqrt(t_s) / 1000.0  # kA
    return _check(f"Ổn định nhiệt dây chống sét {gw.code}", round(i_allow, 2), ik1_ka, i_allow >= ik1_ka,
                  "QCVN 26:2025 2.3.2.13: I = K·S/√t", "kA")
