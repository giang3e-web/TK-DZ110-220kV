"""Giao diện dòng lệnh: ``ddk <lệnh> ...``  (hoặc ``python -m ddk``)."""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from . import __version__
from . import electrical as EL
from . import grounding as GR
from . import insulation as INS
from . import mechanical as ME
from . import tables as T


def _print_checks(checks):
    for c in checks:
        print(f"  [{'ĐẠT' if c['ok'] else 'KHÔNG ĐẠT'}] {c['hang_muc']}: {c['gia_tri']} (giới hạn {c['gioi_han']} {c.get('don_vi', '')})"
              f" - {c.get('can_cu', '')}")


def cmd_design(a):
    from .project import run_project, load_config
    from .report import write_all
    import tomllib
    res = run_project(a.project)
    raw = getattr(res, "raw", {})
    out = raw.get("output", {})
    outdir = Path(a.output) if a.output else Path(a.project).parent / out.get("dir", "ket_qua")
    formats = a.formats.split(",") if a.formats else out.get("formats", ["md", "xlsx", "docx", "dxf", "json"])
    files = write_all(res, outdir, formats)
    dz = raw.get("dzt", {})
    if "dzt" in formats and dz.get("source") and res.towers:
        from .dzt import export_dzt
        src = Path(dz["source"])
        if not src.is_absolute():
            src = Path(a.project).parent / src
        if src.exists():
            files.append(export_dzt(res, src, outdir / (src.stem + "_ddk.dzt"), dz.get("station_offset", 0.0)))
        else:
            print(f"Bỏ qua xuất .dzt: không thấy file gốc {src}")
    q = res.quantities
    print(f"== {res.cfg.name}")
    print(f"Dây dẫn: ACSR {res.conductor.code}" + (f" x{res.cfg.bundle}" if res.cfg.bundle > 1 else "")
          + f" | I = {res.electrical.current_a:.1f} A | ΔU = {res.electrical.du_pct:.2f}%")
    print(f"Cách điện: đỡ {res.insulation.n_suspension} bát, néo {res.insulation.n_tension} bát {res.insulation.insulator}")
    if res.towers:
        print(f"Số cột: {q['tong_so_cot']} - " + ", ".join(f"{k}: {v}" for k, v in q["so_cot_theo_loai"].items()))
    bad = [c for c in res.all_checks() if not c["ok"]]
    print("Kết luận: " + ("tất cả hạng mục kiểm tra ĐẠT" if not bad else f"{len(bad)} hạng mục KHÔNG ĐẠT:"))
    _print_checks(bad)
    print("Đã ghi:")
    for f in files:
        print("  ", f)
    return 0 if not bad else 2


def cmd_select(a):
    load = EL.LoadInput(kv=a.kv, p_mw=a.p, cos_phi=a.cos, circuits=a.mach, bundle=a.phan_pha, length_km=a.L,
                        tmax_h=a.tmax, du_allow_pct=a.du)
    r = EL.select_conductor(load, a.day)
    print(f"I = {r.current_a:.1f} A; Jkt = {r.jkt}; F_kt = {r.f_kt_mm2:.1f} mm² → ACSR {r.conductor}")
    print(f"r0 = {r.r0:.4f} Ω/km, x0 = {r.x0:.4f} Ω/km, ΔU = {r.du_pct:.2f}%, ΔP = {r.dp_kw:.1f} kW, ΔA = {r.da_mwh_year:.1f} MWh/năm")
    _print_checks(r.checks)


def cmd_mech(a):
    w = T.get_ground_wire(a.day) if a.day in T.ground_wire_catalog() else T.get_conductor(a.day)
    w0 = a.w0 if a.w0 else T.wind_zone_w0(a.vung_gio)
    cl = ME.Climate(w0_dan_m2=w0, t_min=a.tmin, t_tb=a.ttb, t_max=a.tmax, ice_mm=a.bang, terrain=a.dia_hinh)
    m = ME.solve_wire(w, a.khoang_cot, a.h, cl, a.kv, a.ghi_chu1)
    print(f"Dây {w.code}: σ đứt = {w.sigma_break:.1f} N/mm², γ1 = {m.loads.gamma1:.5f}, γ max = {m.loads.gamma_max:.5f} N/(m·mm²)")
    print(f"Khoảng cột tới hạn: {m.critical_spans}; trạng thái khống chế: {m.governing}")
    for s in m.states:
        print(f"  {s.name:10s} t={s.t:6.1f}°C  σ={m.sigma[s.name]:8.2f}  [σ]={s.sigma_allow or 0:8.2f}  f={m.sag[s.name]:6.2f} m")
    print("Bảng căng dây:")
    for r in ME.stringing_table(w, m, [a.khoang_cot], 0, 45, 5):
        print("  ", r)
    _print_checks(m.checks)


def cmd_insul(a):
    r = INS.insulator_count(a.kv, T.get_insulator(a.bat), a.o_nhiem, a.do_cao)
    print(f"{a.bat}: chuỗi đỡ {r.n_suspension} bát, chuỗi néo {r.n_tension} bát, λ ≈ {r.string_length_m} m")
    for n in r.notes:
        print("  -", n)
    print("  Khoảng cách cách điện tại cột:", r.clearances)


def cmd_ground(a):
    r = GR.design(a.rho, a.kv, a.chieu_cao_cot, True)
    print(f"ρ = {r.rho} Ω·m → R yêu cầu ≤ {r.r_limit:.2f} Ω ({r.note})")
    print(f"Phương án: {r.n_radials} tia × {r.radial_length} m → R ≈ {r.r_calc} Ω → {'ĐẠT' if r.ok else 'KHÔNG ĐẠT'}")


def cmd_tram(a):
    import json
    from . import tram as TR
    if a.file:
        if a.file.endswith(".toml"):
            import tomllib
            with open(a.file, "rb") as f:
                d = tomllib.load(f).get("tram", {})
        else:
            with open(a.file, encoding="utf-8") as f:
                d = json.load(f)
        t = TR.tu_dict(d)
    else:
        t = TR.mau_110kv()
    if a.mau:
        with open(a.mau, "w", encoding="utf-8") as f:
            json.dump(TR.tram_dict(t), f, ensure_ascii=False, indent=2)
        print(f"Đã ghi số liệu trạm vào {a.mau}")
        return 0
    r = TR.tinh(t)
    print(f"== {t.ten}")
    nhom = None
    for m in r.muc:
        if m["nhom"] != nhom:
            nhom = m["nhom"]
            print(nhom)
        print(f"  {m['ten']}: {m['gia_tri']} {m['don_vi']}")
    bad = [c for c in r.kiem_tra if not c["ok"]]
    print("Kết luận: " + ("tất cả hạng mục kiểm tra ĐẠT" if not bad else f"{len(bad)} hạng mục KHÔNG ĐẠT:"))
    _print_checks(bad)
    return 0 if not bad else 2


def cmd_catalog(a):
    print("Dây ACSR (QCVN 26:2025 Bảng H.9):")
    for w in T.acsr_catalog().values():
        print(f"  {w.code:8s} F={w.area:7.1f} mm²  d={w.d_mm:5.2f}  {w.mass_kg_km:5.0f} kg/km  Icp={w.i_cp_A:4.0f} A")
    print("Cột (towers.csv):")
    for t in T.tower_catalog():
        print(f"  {t.code:14s} {t.kv:>4g}kV {t.circuits} mạch {t.function:5s} H={t.height_total:5.1f} m  góc {t.min_angle:g}-{t.max_angle:g}°"
              f"  nguồn: {'Tập 4.2 EVN' if t.source == 'TL' else 'giả định'}")


def cmd_import_dzt(a):
    from .dzt import import_dzt
    p = import_dzt(a.file, a.thu_muc)
    print(f"Đã tạo dự án ddk từ {a.file}: {p}")
    print(f"Chạy tiếp: ddk thiet-ke {p}   (kết quả có file *_ddk.dzt để mở bằng DZTMO trong AutoCAD)")


def cmd_template(a):
    src = Path(__file__).parent / "templates"
    dst = Path(a.thu_muc)
    dst.mkdir(parents=True, exist_ok=True)
    for f in src.iterdir():
        shutil.copy(f, dst / f.name)
    print(f"Đã tạo dự án mẫu trong {dst}. Sửa project.toml, route_points.csv, profile.csv, crossings.csv rồi chạy:")
    print(f"  ddk thiet-ke {dst / 'project.toml'}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="ddk", description="Tự động thiết kế đường dây trên không 22-220 kV theo QCVN 26:2025/BCT")
    p.add_argument("--version", action="version", version=__version__)
    sp = p.add_subparsers(dest="cmd", required=True)

    s = sp.add_parser("thiet-ke", help="Thiết kế toàn bộ từ file dự án .toml")
    s.add_argument("project")
    s.add_argument("-o", "--output")
    s.add_argument("--formats", help="md,xlsx,docx,dxf,json")
    s.set_defaults(f=cmd_design)

    s = sp.add_parser("chon-day", help="Chọn tiết diện dây dẫn")
    s.add_argument("--kv", type=float, required=True)
    s.add_argument("--p", type=float, required=True, help="MW")
    s.add_argument("--cos", type=float, default=0.9)
    s.add_argument("--L", type=float, default=1.0, help="km")
    s.add_argument("--tmax", type=float, default=4000)
    s.add_argument("--du", type=float, default=5.0)
    s.add_argument("--mach", type=int, default=1)
    s.add_argument("--phan-pha", type=int, default=1)
    s.add_argument("--day", default="auto")
    s.set_defaults(f=cmd_select)

    s = sp.add_parser("co-ly", help="Tính cơ lý dây, bảng căng dây")
    s.add_argument("--day", required=True)
    s.add_argument("--kv", type=float, default=110)
    s.add_argument("--khoang-cot", type=float, required=True)
    s.add_argument("--vung-gio", default="II-B")
    s.add_argument("--w0", type=float)
    s.add_argument("--tmin", type=float, default=5)
    s.add_argument("--ttb", type=float, default=25)
    s.add_argument("--tmax", type=float, default=40)
    s.add_argument("--bang", type=float, default=0)
    s.add_argument("--dia-hinh", default="B")
    s.add_argument("--h", type=float, default=15, help="độ cao quy đổi (m)")
    s.add_argument("--ghi-chu1", action="store_true", help="áp dụng 50%% theo ghi chú (*1) Bảng 2.17")
    s.set_defaults(f=cmd_mech)

    s = sp.add_parser("cach-dien", help="Số bát cách điện")
    s.add_argument("--kv", type=float, required=True)
    s.add_argument("--bat", default="U70BL")
    s.add_argument("--o-nhiem", default="trung_binh", choices=list(INS.POLLUTION_MM_KV))
    s.add_argument("--do-cao", type=float, default=0)
    s.set_defaults(f=cmd_insul)

    s = sp.add_parser("noi-dat", help="Nối đất cột")
    s.add_argument("--rho", type=float, required=True)
    s.add_argument("--kv", type=float, default=110)
    s.add_argument("--chieu-cao-cot", type=float, default=30)
    s.set_defaults(f=cmd_ground)

    s = sp.add_parser("tram", help="Tính toán trạm biến áp 110/220 kV (dòng, tự dùng, ắc quy, chống sét van, thanh cái, nối đất, kim thu sét)")
    s.add_argument("file", nargs="?", help="file .json (hoặc .toml có mục [tram]); bỏ trống = trạm mẫu 110 kV")
    s.add_argument("--mau", help="ghi số liệu trạm (mẫu hoặc từ file) ra file .json để sửa")
    s.set_defaults(f=cmd_tram)

    s = sp.add_parser("danh-muc", help="Liệt kê dây và cột trong thư viện")
    s.set_defaults(f=cmd_catalog)

    s = sp.add_parser("nhap-dzt", help="Tạo dự án ddk từ file .dzt của phần mềm DZTBA110 (AutoCAD)")
    s.add_argument("file")
    s.add_argument("thu_muc")
    s.set_defaults(f=cmd_import_dzt)

    s = sp.add_parser("tao-mau", help="Tạo thư mục dự án mẫu")
    s.add_argument("thu_muc")
    s.set_defaults(f=cmd_template)

    a = p.parse_args(argv)
    return a.f(a) or 0


if __name__ == "__main__":
    sys.exit(main())
