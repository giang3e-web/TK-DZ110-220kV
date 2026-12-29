"""Xuất kết quả thiết kế: Markdown, Excel, Word, DXF, JSON."""
from __future__ import annotations

import json
from pathlib import Path

from .markdown import to_markdown
from .dxf import write_profile_dxf


def to_dict(res) -> dict:
    cfg = res.cfg
    d = {
        "ten": cfg.name,
        "cap_dien_ap_kv": cfg.kv,
        "so_mach": cfg.circuits,
        "day_dan": res.conductor.code,
        "phan_pha": cfg.bundle,
        "day_chong_set": res.ground_wire.code if res.ground_wire else None,
        "dat_tat_ca_kiem_tra": res.ok,
        "dien": {
            "dong_dien_A": round(res.electrical.current_a, 1), "jkt": res.electrical.jkt,
            "F_kt_mm2": round(res.electrical.f_kt_mm2, 1), "r0_ohm_km": round(res.electrical.r0, 4),
            "x0_ohm_km": round(res.electrical.x0, 4), "dU_pct": round(res.electrical.du_pct, 3),
            "dP_kW": round(res.electrical.dp_kw, 1), "dA_MWh_nam": round(res.electrical.da_mwh_year, 1),
        },
        "cach_dien": {
            "bat": res.insulation.insulator, "so_bat_do": res.insulation.n_suspension,
            "so_bat_neo": res.insulation.n_tension, "chieu_dai_chuoi_m": res.insulation.string_length_m,
        },
        "cot": [{"ten": t.name, "ly_trinh": round(t.station, 1), "cao_do_dat": round(t.ground, 2), "loai": t.ttype.code,
                 "goc_lai": round(t.angle, 2), "kc_gio": round(t.wind_span, 1), "kc_trong_luong": round(t.weight_span, 1),
                 "goc_lech_chuoi": round(t.swing_deg, 1) if t.swing_deg is not None else None} for t in res.towers],
        "khoang_neo": [{"so": s.index, "kc_dai_bieu": round(s.ruling, 1), "trang_thai_khong_che": s.mech.governing,
                        "ung_suat": {k: round(v, 2) for k, v in s.mech.sigma.items()}} for s in res.sections],
        "khoang_cot": [{k: v for k, v in sp.items() if k not in ("yA", "yB", "sigma", "gamma")} for sp in res.spans],
        "kiem_tra": res.all_checks(),
        "khoi_luong": res.quantities,
        "gia_dinh": res.assumptions,
    }
    return d


def write_all(res, outdir: str | Path, formats=("md", "xlsx", "docx", "dxf", "json")) -> list[Path]:
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    files = []
    if "md" in formats:
        p = outdir / "bao_cao.md"
        p.write_text(to_markdown(res), encoding="utf-8")
        files.append(p)
    if "json" in formats:
        p = outdir / "ket_qua.json"
        p.write_text(json.dumps(to_dict(res), ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        files.append(p)
    if "xlsx" in formats:
        try:
            from .excel import write_excel
            p = outdir / "tinh_toan.xlsx"
            write_excel(res, p)
            files.append(p)
        except ImportError:
            print("Bỏ qua Excel: chưa cài openpyxl (pip install openpyxl)")
    if "docx" in formats:
        try:
            from .word import write_docx
            p = outdir / "thuyet_minh.docx"
            write_docx(res, p)
            files.append(p)
        except ImportError:
            print("Bỏ qua Word: chưa cài python-docx (pip install python-docx)")
    if "dxf" in formats and res.profile is not None and res.towers:
        p = outdir / "trac_doc.dxf"
        write_profile_dxf(res, p)
        files.append(p)
    return files
