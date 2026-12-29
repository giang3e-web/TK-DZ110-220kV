"""Đọc các bảng số liệu (CSV) trong thư mục ``ddk/data`` và hàm nội suy.

Mọi bảng đều là CSV có thể sửa bằng Excel. Dòng bắt đầu bằng ``#`` là ghi chú
nguồn gốc số liệu. Có thể trỏ tới thư mục số liệu riêng bằng biến môi trường
``DDK_DATA_DIR`` hoặc tham số ``data_dir``.
"""
from __future__ import annotations

import csv
import math
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
VOLTAGES = (22, 35, 110, 220, 500)


def data_dir(custom: str | os.PathLike | None = None) -> Path:
    if custom:
        return Path(custom)
    env = os.environ.get("DDK_DATA_DIR")
    return Path(env) if env else DATA_DIR


def read_csv(name: str, custom_dir: str | None = None) -> list[dict]:
    """Đọc CSV bỏ qua dòng ghi chú ``#``. Tìm ở thư mục riêng trước, rồi thư mục mặc định."""
    paths = []
    if custom_dir:
        paths.append(Path(custom_dir) / name)
    paths.append(data_dir() / name)
    paths.append(DATA_DIR / name)
    for p in paths:
        if p.exists():
            with open(p, encoding="utf-8-sig", newline="") as f:
                lines = [ln for ln in f if ln.strip() and not ln.lstrip().startswith("#")]
            return list(csv.DictReader(lines))
    raise FileNotFoundError(name)


def fnum(v, default=None):
    if v is None:
        return default
    s = str(v).strip().replace(",", ".")
    if s == "":
        return default
    return float(s)


def interp(x: float, xs: list[float], ys: list[float]) -> float:
    """Nội suy tuyến tính, giữ giá trị biên khi ngoài khoảng."""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for i in range(1, len(xs)):
        if x <= xs[i]:
            x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return ys[-1]


def interp_table(name: str, x: float, xcol: str, ycol: str) -> float:
    rows = read_csv(name)
    xs = [fnum(r[xcol]) for r in rows]
    ys = [fnum(r[ycol]) for r in rows]
    return interp(x, xs, ys)


def kv_column(kv: float) -> str:
    """Chọn cột cấp điện áp trong các bảng khoảng cách (22/35/110/220/500)."""
    for v in VOLTAGES:
        if kv <= v + 1e-9:
            return f"kv{v}"
    return "kv500"


# ----------------------------------------------------------------- dây dẫn
@dataclass
class Wire:
    code: str
    kind: str  # acsr / thep / opgw
    area: float  # mm2 tổng
    area_al: float
    area_st: float
    d_mm: float
    mass_kg_km: float
    rts_N: float
    E: float  # N/mm2
    alpha: float  # 1/°C
    r20_ohm_km: float = 0.0
    i_cp_A: float = 0.0
    k_sc: float = 93.0
    assumed: list[str] = field(default_factory=list)

    @property
    def gamma1(self) -> float:
        """Tải trọng riêng do trọng lượng bản thân, N/(m.mm2)."""
        return self.mass_kg_km / 1000.0 * 9.81 / self.area

    @property
    def sigma_break(self) -> float:
        """Ứng suất kéo đứt, N/mm2."""
        return self.rts_N / self.area

    @property
    def al_st_ratio(self) -> float:
        return self.area_al / self.area_st if self.area_st else 99.0

    @property
    def al_nominal(self) -> int:
        return int(float(self.code.split("/")[0])) if "/" in self.code else int(self.area)


@lru_cache(maxsize=None)
def acsr_catalog() -> dict[str, Wire]:
    el = read_csv("acsr_elastic.csv")
    rx = [fnum(r["al_st_ratio"]) for r in el]
    Es = [fnum(r["E_N_mm2"]) for r in el]
    als = [fnum(r["alpha_1e6"]) for r in el]
    out = {}
    for r in read_csv("acsr.csv"):
        a_al = fnum(r["al_n"]) * math.pi * fnum(r["al_d_mm"]) ** 2 / 4
        a_st = fnum(r["st_n"]) * math.pi * fnum(r["st_d_mm"]) ** 2 / 4
        ratio = a_al / a_st
        out[r["code"]] = Wire(
            code=r["code"], kind="acsr", area=a_al + a_st, area_al=a_al, area_st=a_st,
            d_mm=fnum(r["d_mm"]), mass_kg_km=fnum(r["mass_kg_km"]), rts_N=fnum(r["rts_N"]),
            E=interp(ratio, rx, Es), alpha=interp(ratio, rx, als) * 1e-6,
            r20_ohm_km=fnum(r["r20_ohm_km"]), i_cp_A=fnum(r["i_cp_A"]), k_sc=93.0,
            assumed=["E", "alpha"],
        )
    return out


def get_conductor(code: str) -> Wire:
    code = code.replace("AC", "").replace("ACSR", "").strip()
    cat = acsr_catalog()
    if code in cat:
        return cat[code]
    # cho phép ghi "185" -> lấy mã đầu tiên có tiết diện nhôm 185
    for k, w in cat.items():
        if k.split("/")[0] == code:
            return w
    raise KeyError(f"Không có dây ACSR '{code}' trong acsr.csv")


@lru_cache(maxsize=None)
def ground_wire_catalog(custom_dir: str | None = None) -> dict[str, Wire]:
    out = {}
    rows = read_csv("ground_wires.csv")
    if custom_dir and (Path(custom_dir) / "ground_wires.csv").exists():
        rows = rows + read_csv("ground_wires.csv", custom_dir)  # dây của dự án ghi đè dây cùng tên
    for r in rows:
        a = fnum(r["area_mm2"])
        out[r["code"]] = Wire(
            code=r["code"], kind=r["loai"], area=a, area_al=0.0, area_st=a,
            d_mm=fnum(r["d_mm"]), mass_kg_km=fnum(r["mass_kg_km"]), rts_N=fnum(r["rts_N"]),
            E=fnum(r["E_N_mm2"]), alpha=fnum(r["alpha_1e6"]) * 1e-6, k_sc=fnum(r["k_sc"]),
            assumed=["toàn bộ thông số"],
        )
    return out


def get_ground_wire(code: str, custom_dir: str | None = None) -> Wire:
    cat = ground_wire_catalog(custom_dir)
    if code in cat:
        return cat[code]
    try:  # dùng dây ACSR làm dây chống sét
        return get_conductor(code)
    except KeyError:
        raise KeyError(f"Không có dây chống sét '{code}' trong ground_wires.csv / acsr.csv")


# ----------------------------------------------------------------- cấp điện áp
@lru_cache(maxsize=None)
def voltage_level(kv: float) -> dict:
    for r in read_csv("voltage_levels.csv"):
        if abs(fnum(r["kv"]) - kv) < 0.5:
            return {k: fnum(v) for k, v in r.items()}
    raise KeyError(f"Cấp điện áp {kv} kV chưa có trong voltage_levels.csv")


def clearance_rule(code: str, kv: float) -> tuple[float | None, dict]:
    for r in read_csv("clearances.csv"):
        if r["code"] == code:
            return fnum(r[kv_column(kv)]), r
    raise KeyError(f"Mã khoảng cách '{code}' không có trong clearances.csv")


def phase_rule(code: str, kv: float) -> float | None:
    for r in read_csv("phase_rules.csv"):
        if r["code"] == code:
            return fnum(r[kv_column(kv)])
    raise KeyError(code)


def jkt(material: str, tmax_h: float) -> float:
    for r in read_csv("jkt.csv"):
        if r["vat_lieu"] == material:
            if tmax_h <= 3000:
                return fnum(r["h_1000_3000"])
            if tmax_h <= 5000:
                return fnum(r["h_3000_5000"])
            return fnum(r["h_tren_5000"])
    raise KeyError(material)


def allowable_pct(w: Wire, use_note1: bool = False) -> tuple[float, float]:
    """(% ứng suất cho phép khi tải lớn nhất/Tmin, % khi nhiệt độ trung bình) - Bảng 2.17."""
    kind = w.kind
    s = w.al_nominal if kind == "acsr" else w.area
    ratio = w.al_st_ratio
    for r in read_csv("allowable_stress.csv"):
        if r["loai"] != kind:
            continue
        if fnum(r["s_min"]) <= s <= fnum(r["s_max"]) and fnum(r["ratio_min"]) <= ratio < fnum(r["ratio_max"]):
            pm = fnum(r["pct_max_note1"] if use_note1 else r["pct_max"])
            return pm, fnum(r["pct_tb"])
    return (45.0, 25.0) if kind == "acsr" else (50.0, 30.0)


def wind_zone_w0(zone: str) -> float:
    for r in read_csv("wind_zones.csv"):
        if r["zone"].upper() == zone.upper():
            return fnum(r["w0_dan_m2"])
    raise KeyError(f"Vùng gió '{zone}' không có trong wind_zones.csv")


def grounding_limit(rho: float) -> float:
    if rho > 5000:
        return 6e-3 * rho
    for r in read_csv("grounding_limits.csv"):
        if rho <= fnum(r["rho_max"]):
            return fnum(r["r_max"])
    return 30.0


@dataclass
class Insulator:
    code: str
    kind: str
    height_mm: float
    creepage_mm: float
    mass_kg: float
    fail_load_kN: float


def get_insulator(code: str) -> Insulator:
    for r in read_csv("insulators.csv"):
        if r["code"] == code:
            return Insulator(r["code"], r["kieu"], fnum(r["height_mm"]), fnum(r["creepage_mm"]),
                             fnum(r["mass_kg"]), fnum(r["fail_load_kN"]))
    raise KeyError(code)


# ----------------------------------------------------------------- cột
@dataclass
class TowerType:
    code: str
    kv: float
    circuits: int
    function: str  # do / neo / cuoi
    material: str
    insulation: str  # treo / dung
    min_angle: float
    max_angle: float
    max_wind_span: float
    max_weight_span: float
    height_total: float
    phases: list[tuple[float, float]]
    gw: list[tuple[float, float]]
    source: str

    @property
    def lowest_phase(self) -> float:
        return min(y for _, y in self.phases)

    @property
    def is_suspension(self) -> bool:
        return self.function == "do"


def _pts(s: str) -> list[tuple[float, float]]:
    out = []
    for p in (s or "").split(";"):
        p = p.strip()
        if p:
            x, y = p.split(":")
            out.append((float(x), float(y)))
    return out


def tower_catalog(custom_dir: str | None = None) -> list[TowerType]:
    out = []
    for r in read_csv("towers.csv", custom_dir):
        out.append(TowerType(
            code=r["code"], kv=fnum(r["kv"]), circuits=int(fnum(r["circuits"])), function=r["chuc_nang"],
            material=r["vat_lieu"], insulation=r["cach_dien"], min_angle=fnum(r["min_angle_deg"]),
            max_angle=fnum(r["max_angle_deg"]), max_wind_span=fnum(r["max_wind_span_m"]),
            max_weight_span=fnum(r["max_weight_span_m"]), height_total=fnum(r["height_total_m"]),
            phases=_pts(r["phases"]), gw=_pts(r["gw"]), source=r["nguon"],
        ))
    return out
