"""Đọc file dự án ``*.toml`` và chạy thiết kế."""
from __future__ import annotations

import tomllib
from pathlib import Path

from . import design as D
from . import mechanical as ME
from . import route as RT
from . import tables as T


def load_config(path: str | Path) -> tuple[D.DesignConfig, dict, Path]:
    path = Path(path)
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    base = path.parent
    pj, ln, ld = raw.get("project", {}), raw.get("line", {}), raw.get("load", {})
    cm, sc, gr, ds = raw.get("climate", {}), raw.get("short_circuit", {}), raw.get("grounding", {}), raw.get("design", {})
    w0 = cm.get("w0_dan_m2")
    if w0 is None:
        w0 = T.wind_zone_w0(cm.get("wind_zone", "II-B"))
    clim = ME.Climate(
        w0_dan_m2=float(w0), t_min=cm.get("t_min", 5.0), t_tb=cm.get("t_tb", 25.0), t_max=cm.get("t_max", 40.0),
        t_wind=cm.get("t_wind", 25.0), ice_mm=cm.get("ice_mm", 0.0), terrain=cm.get("terrain", "B"),
        wind_angle_deg=cm.get("wind_angle_deg", 90.0), wind_reliability=cm.get("wind_reliability", False),
        altitude_m=cm.get("altitude_m", 0.0),
    )
    towers_dir = ds.get("towers_dir")
    cfg = D.DesignConfig(
        name=pj.get("name", path.stem), kv=float(ln["kv"]), circuits=int(ln.get("circuits", 1)),
        conductor=str(ln.get("conductor", "auto")), bundle=int(ln.get("bundle", 1)),
        bundle_spacing_m=ln.get("bundle_spacing_m", 0.4), ground_wire=ln.get("ground_wire"),
        insulator=ln.get("insulator"), string_length_m=float(ln.get("string_length_m", 0) or 0), insulator_pin=ln.get("insulator_pin"), pollution=ln.get("pollution", "trung_binh"),
        p_mw=float(ld.get("p_mw", 10)), cos_phi=float(ld.get("cos_phi", 0.9)), tmax_h=float(ld.get("tmax_h", 4000)),
        du_allow_pct=float(ld.get("du_allow_pct", 5)), night_peak=bool(ld.get("night_peak", False)),
        length_km=ln.get("length_km"), climate=clim, high_lightning=cm.get("high_lightning", False),
        ik1_ka=float(sc.get("ik1_ka", 10)), t_sc_s=float(sc.get("t_s", 0.5)), gw_share=float(sc.get("gw_share", 1.0)),
        rho_ohm_m=float(gr.get("rho_ohm_m", 100)), populated=bool(gr.get("populated", True)),
        design_span_m=ds.get("design_span_m"), min_span_m=ds.get("min_span_m", 50.0), max_span_m=ds.get("max_span_m"), step_m=ds.get("step_m", 5.0),
        clearance_margin_m=ds.get("clearance_margin_m", 0.5), max_section_m=ds.get("max_section_m"),
        use_note1_50pct=ds.get("use_note1_50pct", False), cost_exponent=ds.get("cost_exponent", 1.5), gw_sag_ratio=ds.get("gw_sag_ratio", 0.9),
        towers_dir=str(base / towers_dir) if towers_dir else None,
        suspension_types=ds.get("suspension_types"), tension_types=ds.get("tension_types"),
        t_check_extra=ds.get("t_check_conductor"),
    )
    return cfg, raw, base


def run_project(path: str | Path, fixed_towers: list[dict] | None = None) -> D.DesignResult:
    cfg, raw, base = load_config(path)
    rt = raw.get("route", {})
    pts = RT.load_route(base / rt["points"]) if rt.get("points") else None
    prof = None
    if rt.get("profile"):
        prof = RT.load_profile(base / rt["profile"], rt.get("default_area", "dat_co_gioi"))
    elif pts:
        prof = RT.flat_profile(pts[-1].station, 0.0, rt.get("default_area", "dat_co_gioi"))
    crossings = RT.load_crossings(base / rt["crossings"]) if rt.get("crossings") else []
    res = D.run(cfg, pts, prof, crossings, fixed_towers)
    res.raw = raw
    return res
