"""Cách điện và khoảng cách trên cột.

- Số bát cách điện: QCVN 26:2025 2.3.3.11.2 - 2.3.3.11.3
- Khoảng cách cách điện tại cột: Bảng 2.30 (+1,4%/100 m khi độ cao > 1000 m)
- Khoảng cách giữa các pha: 2.3.3.7 (D = U/110 + 0,65·√(f+λ) ...)
- Góc lệch chuỗi sứ: 2.3.2.9.8, Bảng 2.23
- Góc bảo vệ dây chống sét: 2.3.3.13.1; khoảng cách DCS - dây dẫn giữa khoảng cột: Bảng 2.29
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import tables as T

POLLUTION_MM_KV = {"nhe": 16, "trung_binh": 20, "nang": 25, "rat_nang": 31}


@dataclass
class InsulationResult:
    insulator: str
    n_suspension: int
    n_tension: int
    string_length_m: float
    creepage_ratio: float
    clearances: dict
    notes: list[str] = field(default_factory=list)


def insulator_count(kv: float, insulator: T.Insulator, pollution: str = "trung_binh",
                    altitude_m: float = 0.0, fittings_m: float | None = None) -> InsulationResult:
    vl = T.voltage_level(kv)
    notes = []
    if kv <= 35:
        n = int(vl["n_disc_suspension_le35"])
        notes.append("≤35 kV: số bát chuỗi đỡ theo 2.3.3.11.2a (22 kV: 2 bát, 35 kV: 3 bát), chuỗi néo +1 bát; "
                     "không phụ thuộc độ cao.")
        nt = n + 1
        if insulator.creepage_mm < 250:
            notes.append("CẢNH BÁO: đường rò mỗi bát < 250 mm, không đạt 2.3.3.11.2a.")
    else:
        d = POLLUTION_MM_KV[pollution]
        n = math.ceil(d * vl["umax_kv"] / insulator.creepage_mm - 1e-9)
        notes.append(f"n = d·Umax/D = {d}×{vl['umax_kv']:g}/{insulator.creepage_mm:g} → {n} bát (2.3.3.11.2c).")
        if (kv <= 110 and 1000 < altitude_m <= 2500) or (kv >= 220 and 1000 < altitude_m <= 2000):
            n += 1
            notes.append("Độ cao > 1000 m: +1 bát (2.3.3.11.3b).")
        nt = n + 1
        notes.append("Chuỗi néo +1 bát (2.3.3.11.3a).")
    if fittings_m is None:
        fittings_m = 0.3 if kv <= 35 else (0.5 if kv <= 110 else 0.8)  # GIẢ ĐỊNH chiều dài phụ kiện
    lam = n * insulator.height_mm / 1000.0 + fittings_m
    construct = n * insulator.height_mm
    ratio = n * insulator.creepage_mm / construct if construct else 0
    if kv >= 110 and ratio > 2.3:
        notes.append(f"Tỉ số đường rò/chiều dài cấu tạo = {ratio:.2f} > 2,3: phải kiểm tra theo quá điện áp thao tác "
                     f"{vl['switching_kv']:g} kV (Bảng 2.28).")
    k_alt = 1.0 + max(0.0, altitude_m - 1000.0) / 100.0 * 0.014
    clear = {}
    for code in ("cd_khi_quyen_treo", "cd_noi_bo", "cd_van_hanh", "than_cot_sua_chua"):
        v = T.phase_rule(code, kv)
        if v is not None:
            clear[code] = round(v * (k_alt if code.startswith("cd_") else 1.0), 3)
    if k_alt > 1:
        notes.append(f"Độ cao {altitude_m:g} m: khoảng cách cách điện tăng {100 * (k_alt - 1):.1f}% (2.3.2.15.2).")
    return InsulationResult(insulator.code, n, nt, round(lam, 3), round(ratio, 2), clear, notes)


def phase_spacing_required(kv: float, sag_m: float, lam_m: float, insulation: str) -> dict:
    """Khoảng cách tối thiểu giữa các pha trong 1 mạch theo 2.3.3.7."""
    base = kv / 110.0
    if insulation == "dung" and kv <= 35:
        d = base + 0.45 * math.sqrt(sag_m)
        return {"ngang": d, "dung": d, "cong_thuc": "D = U/110 + 0,45·√f (2.3.3.7.2)"}
    return {
        "ngang": base + 0.65 * math.sqrt(sag_m + lam_m),
        "dung": base + 0.42 * math.sqrt(sag_m),
        "lech_mat_phang_h_nho": base + 0.65 * math.sqrt(sag_m + lam_m),
        "lech_mat_phang_h_lon": base + 0.43 * math.sqrt(sag_m),
        "cong_thuc": "D = U/110 + 0,65·√(f+λ) (ngang); U/110 + 0,42·√f (đứng) - 2.3.3.7.1",
    }


def check_tower_geometry(tower: T.TowerType, kv: float, sag_m: float, lam_m: float) -> list[dict]:
    """Kiểm tra khoảng cách giữa các pha cùng mạch trên cột so với 2.3.3.7 và giữa 2 mạch (Bảng 2.26)."""
    req = phase_spacing_required(kv, sag_m, lam_m, tower.insulation)
    out = []
    ph = tower.phases
    circuits = max(tower.circuits, 1)
    per = len(ph) // circuits if circuits else len(ph)
    # quy ước: 1 mạch = các pha phía x<0 (hoặc toàn bộ nếu 1 mạch)
    if circuits == 1:
        groups = [ph]
    else:
        groups = [[p for p in ph if p[0] < 0], [p for p in ph if p[0] > 0]]
    worst = None
    for g in groups:
        for i in range(len(g)):
            for j in range(i + 1, len(g)):
                (x1, y1), (x2, y2) = g[i], g[j]
                dh = abs(y1 - y2)
                d = math.dist(g[i], g[j])
                if dh < 0.01:
                    need = req["ngang"]
                elif abs(x1 - x2) < 0.01:
                    need = req["dung"]
                else:
                    need = req.get("lech_mat_phang_h_nho" if dh < kv / 110 else "lech_mat_phang_h_lon", req["ngang"])
                margin = d - need
                if worst is None or margin < worst[0]:
                    worst = (margin, d, need)
    if worst:
        out.append({"hang_muc": f"Khoảng cách pha cùng mạch - cột {tower.code}", "gia_tri": round(worst[1], 2),
                    "gioi_han": round(worst[2], 2), "don_vi": "m", "ok": worst[0] >= 0,
                    "can_cu": "QCVN 26:2025 2.3.3.7 (" + req["cong_thuc"] + f", f={sag_m:.2f} m, λ={lam_m:.2f} m)"})
    if circuits >= 2 and len(groups) == 2 and groups[0] and groups[1]:
        dmin = min(math.dist(a, b) for a in groups[0] for b in groups[1])
        lim = T.phase_rule("mach_lien_ke", kv)
        out.append({"hang_muc": f"Khoảng cách 2 mạch liền kề - cột {tower.code}", "gia_tri": round(dmin, 2),
                    "gioi_han": lim, "don_vi": "m", "ok": dmin >= lim, "can_cu": "QCVN 26:2025 2.3.3.8 Bảng 2.26"})
    return out


def swing_angle(p_wind_N_m: float, wind_span: float, gamma1: float, area: float, weight_span: float,
                string_mass_kg: float, q_dan_m2: float, bundle: int = 1) -> float:
    """Góc lệch chuỗi sứ treo: tgφ = K·P2/(Gd + 0,5·Gc) (2.3.2.9.8)."""
    k = T.interp_table("swing_k.csv", q_dan_m2, "q_dan_m2", "k")
    p2 = p_wind_N_m * wind_span * bundle
    gd = gamma1 * area * weight_span * bundle
    gc = string_mass_kg * 9.81
    return math.degrees(math.atan2(k * p2, gd + 0.5 * gc))


def shielding_angle(tower: T.TowerType) -> float | None:
    """Góc bảo vệ lớn nhất (độ) của dây chống sét đối với pha ngoài cùng."""
    if not tower.gw:
        return None
    worst = 0.0
    for (xp, yp) in tower.phases:
        best = None
        for (xg, yg) in tower.gw:
            if yg <= yp:
                continue
            a = math.degrees(math.atan2(abs(xp - xg), yg - yp)) * (1 if abs(xp) > abs(xg) else -1)
            best = a if best is None else min(best, a)
        if best is not None:
            worst = max(worst, best)
    return worst


def shielding_limit(tower: T.TowerType, high_lightning: bool, single_shaft: bool = False) -> float:
    """Giới hạn góc bảo vệ theo 2.3.3.13.1: cột BTCT ≤30°; cột kim loại một trụ ≤20°;
    cột kim loại một trụ 2 dây chống sét vùng sét > 40 giờ/năm ≤0°. Cột tháp thép
    (không phải một trụ) lấy ≤30° - GIẢ ĐỊNH, người thiết kế có thể chọn thấp hơn (2.3.3.13.1đ)."""
    if single_shaft:
        return 0.0 if (len(tower.gw) >= 2 and high_lightning) else 20.0
    return 30.0
