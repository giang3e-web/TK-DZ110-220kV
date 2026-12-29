"""Lớp nối giữa trang web (JavaScript) và mô-đun ddk chạy trong Pyodide.

Mọi hàm nhận và trả chuỗi JSON để JavaScript gọi đơn giản. Dự án đường dây được ghi thành thư mục
``/work/du_an`` (project.toml + CSV) rồi chạy đúng như lệnh ``ddk thiet-ke`` trên máy tính, nên kết quả
trên web và trên dòng lệnh là một.
"""
from __future__ import annotations

import csv
import io
import json
import math
import shutil
import tomllib
import zipfile
from pathlib import Path

from ddk import electrical as EL
from ddk import grounding as GR
from ddk import insulation as INS
from ddk import mechanical as ME
from ddk import route as RT
from ddk import tables as T
from ddk import tram as TR

WORK = Path("/work")
PROJ = WORK / "du_an"
OUT = WORK / "ket_qua"
EXAMPLES = Path("/app/examples")
FILES = ["route_points.csv", "profile.csv", "crossings.csv", "towers.csv", "ground_wires.csv"]
STATE: dict = {}


def _j(x) -> str:
    return json.dumps(x, ensure_ascii=False, default=_default)


def _default(o):
    if isinstance(o, float) and (math.isnan(o) or math.isinf(o)):
        return None
    if hasattr(o, "__dict__"):
        return o.__dict__
    return str(o)


def _clean(x):
    """Thay NaN/inf bằng None để JSON hợp lệ."""
    if isinstance(x, float):
        return None if (math.isnan(x) or math.isinf(x)) else x
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    return x


# ----------------------------------------------------------------- TOML
def _tv(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_tv(x) for x in v) + "]"
    return json.dumps(str(v), ensure_ascii=False)


def to_toml(raw: dict) -> str:
    out = ["# Dự án lập trên trang web DZTBA (mô-đun ddk). Chạy lại trên máy: ddk thiet-ke project.toml", ""]
    for sec, vals in raw.items():
        if not isinstance(vals, dict):
            continue
        items = [(k, v) for k, v in vals.items() if v is not None and v != ""]
        if not items:
            continue
        out.append(f"[{sec}]")
        out += [f"{k} = {_tv(v)}" for k, v in items]
        out.append("")
    return "\n".join(out)


# ----------------------------------------------------------------- danh mục cho giao diện
def catalog() -> str:
    acsr = [{"code": w.code, "F": w.area, "d": w.d_mm, "kg_km": w.mass_kg_km, "icp": w.i_cp_A} for w in T.acsr_catalog().values()]
    gws = [{"code": w.code, "F": w.area, "d": w.d_mm} for w in T.ground_wire_catalog().values()]
    ins = [r["code"] for r in T.read_csv("insulators.csv") if r.get("kieu") == "treo"]
    zones = [{"zone": r["zone"], "w0": T.fnum(r["w0_dan_m2"])} for r in T.read_csv("wind_zones.csv")]
    areas = [{"code": r["code"], "mo_ta": r["mo_ta"], "base": r["base"]} for r in T.read_csv("clearances.csv")]
    towers = [{"code": t.code, "kv": t.kv, "mach": t.circuits, "chuc_nang": t.function, "H": t.height_total,
               "goc": f"{t.min_angle:g}-{t.max_angle:g}", "nguon": "Tập 4.2 EVN" if t.source == "TL" else "giả định"}
              for t in T.tower_catalog()]
    ex = []
    if EXAMPLES.exists():
        for d in sorted(EXAMPLES.iterdir()):
            if (d / "project.toml").exists():
                with open(d / "project.toml", "rb") as f:
                    nm = tomllib.load(f).get("project", {}).get("name", d.name)
                ex.append({"id": d.name, "ten": nm})
            elif d.suffix.lower() == ".dzt":
                ex.append({"id": d.name, "ten": f"File {d.name} của phần mềm DZTBA110 (nhập .dzt)"})
    return _j({"acsr": acsr, "gw": gws, "insulators": ins, "zones": zones, "areas": areas, "towers": towers,
               "pollution": list(INS.POLLUTION_MM_KV), "examples": ex})


# ----------------------------------------------------------------- dự án đường dây
def _read_project(folder: Path) -> dict:
    with open(folder / "project.toml", "rb") as f:
        raw = tomllib.load(f)
    rt = raw.setdefault("route", {})
    files = {}
    for name in FILES:
        key = {"route_points.csv": "points", "profile.csv": "profile", "crossings.csv": "crossings"}.get(name)
        src = folder / (rt.get(key) or name) if key else folder / name
        if src.exists():
            files[name] = src.read_text(encoding="utf-8")
    if (raw.get("design", {}) or {}).get("towers_dir") and "towers.csv" not in files:
        files["towers.csv"] = ""
    return {"raw": raw, "files": files}


def _reset_proj():
    if PROJ.exists():
        shutil.rmtree(PROJ)
    PROJ.mkdir(parents=True)


def load_example(name: str) -> str:
    src = EXAMPLES / name
    if src.suffix.lower() == ".dzt":
        return import_dzt_path(str(src))
    _reset_proj()
    STATE.pop("dzt_src", None)
    d = _read_project(src)
    d["raw"].pop("dzt", None)
    d["raw"].pop("output", None)
    return _j(d)


def import_dzt_path(path: str) -> str:
    from ddk.dzt import import_dzt
    _reset_proj()
    src = Path(path)
    keep = WORK / "nguon" / src.name
    keep.parent.mkdir(parents=True, exist_ok=True)
    if src.resolve() != keep.resolve():
        shutil.copy(src, keep)
    p = import_dzt(keep, PROJ)
    d = _read_project(PROJ)
    d["raw"]["dzt"]["source"] = str(keep)
    d["raw"].pop("output", None)
    STATE["dzt_src"] = str(keep)
    return _j(d)


def import_project_zip(path: str) -> str:
    """Nhập thư mục dự án ddk nén .zip (project.toml + CSV)."""
    _reset_proj()
    STATE.pop("dzt_src", None)
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.endswith("project.toml")]
        if not names:
            raise ValueError("File .zip không có project.toml")
        root = names[0][: -len("project.toml")]
        for n in z.namelist():
            if n.startswith(root) and not n.endswith("/") and "/" not in n[len(root):]:
                (PROJ / n[len(root):]).write_bytes(z.read(n))
    d = _read_project(PROJ)
    d["raw"].pop("output", None)
    if "dzt" in d["raw"]:
        d["raw"].pop("dzt")
    return _j(d)


def _write_project(data: dict) -> Path:
    raw = data["raw"]
    files = data.get("files", {})
    PROJ.mkdir(parents=True, exist_ok=True)
    rt = raw.setdefault("route", {})
    for name in ("route_points.csv", "profile.csv", "crossings.csv"):
        key = {"route_points.csv": "points", "profile.csv": "profile", "crossings.csv": "crossings"}[name]
        txt = (files.get(name) or "").strip()
        if txt:
            (PROJ / name).write_text(txt + "\n", encoding="utf-8")
            rt[key] = name
        else:
            rt.pop(key, None)
            (PROJ / name).unlink(missing_ok=True)
    ds = raw.setdefault("design", {})
    for name in ("towers.csv", "ground_wires.csv"):
        txt = (files.get(name) or "").strip()
        if txt:
            (PROJ / name).write_text(txt + "\n", encoding="utf-8")
        else:
            (PROJ / name).unlink(missing_ok=True)
    if (files.get("towers.csv") or "").strip() or (files.get("ground_wires.csv") or "").strip():
        ds["towers_dir"] = "."
    else:
        ds.pop("towers_dir", None)
    path = PROJ / "project.toml"
    path.write_text(to_toml(raw), encoding="utf-8")
    return path


def run_line(data_json: str) -> str:
    from ddk.project import run_project
    for fn in (getattr(T, n) for n in dir(T)):
        if hasattr(fn, "cache_clear"):
            fn.cache_clear()
    data = json.loads(data_json)
    path = _write_project(data)
    fixed = data.get("cot_co_dinh") or None
    res = run_project(path, fixed_towers=fixed)
    STATE["res"] = res
    STATE["raw"] = data["raw"]
    STATE["co_dinh"] = bool(fixed)
    return _j(_clean(_result_view(res)))


def cad_payload() -> str:
    """Số liệu gửi sang AutoCAD (lệnh DZTWEB của DZTBA): trắc dọc, cột, dây, các hạng mục không đạt.
    Nếu dự án mở từ file .dzt thì kèm nội dung file _ddk.dzt để DZTBA nạp làm dự án đang mở."""
    res = STATE.get("res")
    if res is None or res.profile is None:
        raise ValueError("Chưa có kết quả tuyến, hãy bấm Tính toán trước.")
    ve = _plot(res)
    raw = STATE.get("raw", {}) or {}
    by_name = {t.name: t for t in res.towers}
    for c in ve["cot"]:
        t = by_name.get(c["ten"])
        if t is not None:
            c["chuc_nang"] = t.ttype.function
            c["loi"] = [ch["hang_muc"] for ch in t.checks if not ch["ok"]] + [w for w in t.warnings]
    out = {
        "phien_ban": 1, "ten": res.cfg.name, "kv": res.cfg.kv, "mach": res.cfg.circuits,
        "day_dan": res.conductor.code,
        "lech_ly_trinh": float((raw.get("dzt", {}) or {}).get("station_offset", 0.0)),
        "co_dinh": bool(STATE.get("co_dinh")),
        "khong_dat": [c["hang_muc"] for c in res.all_checks() if not c["ok"]][:60],
        **ve,
    }
    src = STATE.get("dzt_src")
    if src:
        from ddk.dzt import export_dzt
        off = float((raw.get("dzt", {}) or {}).get("station_offset", 0.0))
        OUT.mkdir(parents=True, exist_ok=True)
        p = export_dzt(res, src, OUT / (Path(src).stem + "_ddk.dzt"), off)
        out["dzt"] = {"ten": p.name, "noi_dung": p.read_text(encoding="utf-8-sig")}
    return _j(_clean(out))


def _result_view(res) -> dict:
    from ddk.report import to_dict
    d = to_dict(res)
    cfg = res.cfg
    d["kiem_tra"] = sorted(d["kiem_tra"], key=lambda c: c["ok"])
    d["so_khong_dat"] = sum(not c["ok"] for c in res.all_checks())
    el = res.electrical
    d["dien"]["ung_vien"] = el.candidates
    d["cach_dien_chi_tiet"] = {"ghi_chu": res.insulation.notes, "khoang_cach": res.insulation.clearances}
    md = res.mech_design
    d["co_ly_thiet_ke"] = _mech_view(md)
    d["khoang_neo_chi_tiet"] = []
    for s in res.sections:
        d["khoang_neo_chi_tiet"].append({
            "so": s.index, "tu": s.start, "den": s.end, "kc_dai_bieu": round(s.ruling, 1),
            "co_ly": _mech_view(s.mech) if s.mech else None, "co_ly_dcs": _mech_view(s.mech_gw) if s.mech_gw else None,
            "cang_day": s.stringing, "chong_rung": s.vibration,
        })
    d["cot_chi_tiet"] = [{"ten": t.name, "ly_trinh": round(t.station, 1), "cao_do": round(t.ground, 2), "loai": t.ttype.code,
                          "chuc_nang": t.ttype.function, "H": t.ttype.height_total, "goc": round(t.angle, 2), "huong": t.side,
                          "kc_gio": round(t.wind_span, 1), "kc_tl": round(t.weight_span, 1),
                          "lech": round(t.swing_deg, 1) if t.swing_deg is not None else None,
                          "nguon": "Tập 4.2 EVN" if t.ttype.source == "TL" else "giả định",
                          "ghi_chu": "; ".join(t.warnings), "dat": all(c["ok"] for c in t.checks)} for t in res.towers]
    if res.grounding:
        g = res.grounding
        d["noi_dat"] = {"rho": g.rho, "r_yc": g.r_limit, "so_tia": g.n_radials, "dai_tia": g.radial_length,
                        "so_coc": g.n_rods, "dai_coc": g.rod_length, "r_tinh": g.r_calc, "dat": g.ok, "ghi_chu": g.note}
    d["canh_bao"] = res.warnings
    d["ve"] = _plot(res)
    d["co_dzt"] = bool(STATE.get("dzt_src"))
    d["co_dinh"] = bool(STATE.get("co_dinh"))
    return d


def _mech_view(m) -> dict:
    return {"day": m.wire, "kc_dai_bieu": round(m.ruling_span, 1), "khong_che": m.governing,
            "kc_toi_han": {k: (round(v, 1) if isinstance(v, (int, float)) and v is not None else v) for k, v in m.critical_spans.items()},
            "trang_thai": [{"ten": s.name, "t": s.t, "gamma": round(s.gamma, 6), "sigma": round(m.sigma[s.name], 3),
                            "sigma_cp": round(s.sigma_allow, 3) if s.sigma_allow else None, "vong": round(m.sag[s.name], 3)} for s in m.states],
            "sigma_dut": round(m.sigma_break, 2), "gamma1": round(m.loads.gamma1, 6), "gamma_max": round(m.loads.gamma_max, 6),
            "kiem_tra": m.checks}


def _plot(res) -> dict | None:
    prof = res.profile
    if prof is None:
        return None
    n = len(prof.stations)
    stride = max(1, n // 3000)
    ground = [[round(s, 2), round(z, 3)] for s, z in list(zip(prof.stations, prof.elev))[::stride]]
    if ground and ground[-1][0] != round(prof.stations[-1], 2):
        ground.append([round(prof.stations[-1], 2), round(prof.elev[-1], 3)])
    xs, req, _ = prof.required_grid(res.cfg.kv, max(prof.length / 1500.0, 1.0))
    reqd = [[round(float(x), 2), round(float(r), 3)] for x, r in zip(xs, req)]
    wires = []
    for sp in res.spans:
        s1 = sp["ly_trinh_dau"]
        s2 = s1 + sp["chieu_dai"]
        k = max(int(sp["chieu_dai"] / 5), 8)
        pts = [[round(s1 + (s2 - s1) * i / k, 2),
                round(RT.conductor_y(s1 + (s2 - s1) * i / k, s1, sp["yA"], s2, sp["yB"], sp["sigma"], sp["gamma"]), 3)]
               for i in range(k + 1)]
        wires.append({"pts": pts, "ok": sp["ok"], "tai": sp["tai_ly_trinh"], "du": sp["kc_nho_nhat_du"]})
    towers = [{"s": round(t.station, 2), "z": round(t.ground, 3), "h": t.ttype.height_total, "ten": t.name, "loai": t.ttype.code,
               "neo": not t.ttype.is_suspension, "dat": all(c["ok"] for c in t.checks)} for t in res.towers]
    cr = []
    for c in res.crossings:
        try:
            cr.append({"s": round(c.station, 2), "z0": round(prof.ground(c.station), 3), "z": round(c.top(prof), 3),
                       "ten": c.name or c.code, "w": getattr(c, "width", 0) or 0})
        except Exception:
            pass
    return {"dat": ground, "yeu_cau": reqd, "day": wires, "cot": towers, "giao_cheo": cr}


# ----------------------------------------------------------------- tải file kết quả
def _make(kind: str) -> Path:
    res = STATE.get("res")
    if res is None:
        raise ValueError("Chưa có kết quả, hãy bấm Tính toán trước.")
    OUT.mkdir(parents=True, exist_ok=True)
    from ddk import report as R
    if kind == "xlsx":
        from ddk.report.excel import write_excel
        p = OUT / "tinh_toan.xlsx"
        write_excel(res, p)
    elif kind == "docx":
        from ddk.report.word import write_docx
        p = OUT / "thuyet_minh.docx"
        write_docx(res, p)
    elif kind == "dxf":
        p = OUT / "trac_doc.dxf"
        R.write_profile_dxf(res, p)
    elif kind == "md":
        p = OUT / "bao_cao.md"
        p.write_text(R.to_markdown(res), encoding="utf-8")
    elif kind == "json":
        p = OUT / "ket_qua.json"
        p.write_text(json.dumps(R.to_dict(res), ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    elif kind == "dzt":
        from ddk.dzt import export_dzt
        src = STATE.get("dzt_src")
        if not src:
            raise ValueError("Dự án không tạo từ file .dzt.")
        off = float((STATE.get("raw", {}).get("dzt", {}) or {}).get("station_offset", 0.0))
        p = export_dzt(res, src, OUT / (Path(src).stem + "_ddk.dzt"), off)
    elif kind == "zip":
        p = OUT / "du_an_ddk.zip"
        src = STATE.get("dzt_src")
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(PROJ.iterdir()):
                if f.is_file() and not (src and f.name == "project.toml"):
                    z.write(f, "du_an/" + f.name)
            if src:
                z.write(src, "du_an/" + Path(src).name)
                txt = (PROJ / "project.toml").read_text(encoding="utf-8").replace(json.dumps(src), json.dumps(Path(src).name))
                z.writestr("du_an/project.toml", txt)
    elif kind in ("ban_ve", "binh_do", "so_do_cot", "bang_ke", "cang_day"):
        from ddk.report import ban_ve as BV
        scale = float(((STATE.get("raw") or {}).get("cad") or {}).get("scale") or 1.0)
        if kind == "ban_ve":
            extra = [_make("xlsx"), _make("docx")]
            p = BV.zip_drawing_set(res, OUT / "ban_ve.zip", scale, extra)
        else:
            fn, name = {"binh_do": (lambda r, q: BV.write_plan_dxf(r, q, scale), "binh_do_tuyen.dxf"),
                        "so_do_cot": (BV.write_towers_dxf, "so_do_cot.dxf"), "bang_ke": (BV.write_tower_table_dxf, "bang_ke_cot.dxf"),
                        "cang_day": (BV.write_stringing_dxf, "bang_cang_day.dxf")}[kind]
            p = OUT / name
            fn(res, p)
    elif kind == "tat_ca":
        files = [_make(k) for k in ("xlsx", "docx", "dxf", "md", "json")]
        if res.towers:
            from ddk.report import ban_ve as BV
            scale = float(((STATE.get("raw") or {}).get("cad") or {}).get("scale") or 1.0)
            files += BV.write_drawing_set(res, OUT / "ban_ve", scale)
        if STATE.get("dzt_src"):
            files.append(_make("dzt"))
        p = OUT / "ket_qua_ddk.zip"
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
            seen = set()
            for f in files:
                if f.name not in seen:
                    seen.add(f.name)
                    z.write(f, "ket_qua/" + f.name)
    else:
        raise ValueError(kind)
    return Path(p)


def make_file(kind: str) -> str:
    """Ghi file kết quả vào /work/ket_qua, trả đường dẫn và tên file để trang web tải về.

    Trang web chỉ được tải các định dạng thông dụng, nên DXF và DZT được nén .zip."""
    p = _make(kind)
    if p.suffix.lower() in (".dxf", ".dzt"):
        zp = OUT / (p.stem + "_" + p.suffix[1:] + ".zip")
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(p, p.name)
        p = zp
    return _j({"path": str(p), "name": p.name})


# ----------------------------------------------------------------- tính nhanh
def calc_select(js: str) -> str:
    a = json.loads(js)
    load = EL.LoadInput(kv=float(a["kv"]), p_mw=float(a["p"]), cos_phi=float(a["cos"]), circuits=int(a.get("mach", 1)),
                        bundle=int(a.get("phan_pha", 1)), length_km=float(a["L"]), tmax_h=float(a["tmax"]),
                        du_allow_pct=float(a.get("du", 5)), night_peak=bool(a.get("dem", False)))
    r = EL.select_conductor(load, None if a.get("day", "auto") == "auto" else a["day"])
    return _j(_clean({"day": r.conductor, "I": r.current_a, "jkt": r.jkt, "F_kt": r.f_kt_mm2, "r0": r.r0, "x0": r.x0,
                      "dU": r.du_pct, "dP": r.dp_kw, "dA": r.da_mwh_year, "kiem_tra": r.checks, "ung_vien": r.candidates}))


def calc_mech(js: str) -> str:
    a = json.loads(js)
    code = a["day"]
    w = T.get_ground_wire(code) if code in T.ground_wire_catalog() else T.get_conductor(code)
    w0 = float(a["w0"]) if a.get("w0") else T.wind_zone_w0(a.get("vung_gio", "II-B"))
    cl = ME.Climate(w0_dan_m2=w0, t_min=float(a["tmin"]), t_tb=float(a["ttb"]), t_max=float(a["tmax"]),
                    ice_mm=float(a.get("bang", 0) or 0), terrain=a.get("dia_hinh", "B"))
    m = ME.solve_wire(w, float(a["kc"]), float(a.get("h", 15)), cl, float(a["kv"]), bool(a.get("ghi_chu1", False)))
    spans = [float(x) for x in str(a.get("kc_bang") or a["kc"]).replace(";", ",").split(",") if x.strip()]
    tab = ME.stringing_table(w, m, spans, float(a.get("t_tu", 0)), float(a.get("t_den", 45)), float(a.get("t_buoc", 5)))
    v = _mech_view(m)
    v["w0"] = w0
    v["cang_day"] = tab
    return _j(_clean(v))


def calc_insul(js: str) -> str:
    a = json.loads(js)
    r = INS.insulator_count(float(a["kv"]), T.get_insulator(a["bat"]), a.get("o_nhiem", "trung_binh"), float(a.get("do_cao", 0)))
    return _j(_clean({"do": r.n_suspension, "neo": r.n_tension, "lambda": r.string_length_m, "ty_le_ro": r.creepage_ratio,
                      "ghi_chu": r.notes, "khoang_cach": r.clearances}))


def calc_ground(js: str) -> str:
    a = json.loads(js)
    r = GR.design(float(a["rho"]), float(a["kv"]), float(a.get("h", 30)), bool(a.get("dcs", True)), bool(a.get("dan_cu", True)))
    return _j(_clean(r.__dict__))


# ----------------------------------------------------------------- trạm biến áp
def tram_mau() -> str:
    return _j(TR.tram_dict(TR.mau_110kv()))


def tram_tinh(js: str) -> str:
    a = json.loads(js)
    t = TR.tu_dict(a)
    r = TR.tinh(t, float(a.get("_buoc", 1.0)))
    STATE["tram"] = (t, r)
    d = r.to_dict()
    d["tu_dung"] = getattr(r, "muc_tu_dung", [])
    d["kims_rx"] = [{"ten": k.ten, "x": k.x, "y": k.y, "h": k.h, "rx": {f"{hx:g}": round(TR.rx(k.h, hx), 2) for hx in t.do_cao_bao_ve}}
                    for k in t.kims]
    return _j(_clean(d))


def tram_file(kind: str) -> str:
    if "tram" not in STATE:
        raise ValueError("Chưa tính trạm.")
    t, r = STATE["tram"]
    OUT.mkdir(parents=True, exist_ok=True)
    from ddk.report.ooxml import write_docx, write_xlsx
    dat = lambda ok: "Đạt" if ok else "KHÔNG ĐẠT"
    if kind == "xlsx":
        hx = t.do_cao_bao_ve
        p = OUT / "tinh_toan_tram.xlsx"
        write_xlsx(p, [
            {"title": "Tinh toan", "head": ["Nhóm", "Hạng mục", "Giá trị", "Đơn vị"],
             "rows": [[m["nhom"], m["ten"], m["gia_tri"], m["don_vi"]] for m in r.muc], "widths": {1: 34, 2: 60, 3: 22}},
            {"title": "Kiem tra", "head": ["Hạng mục", "Giá trị", "Giới hạn", "Đơn vị", "Kết quả", "Căn cứ"],
             "rows": [[c["hang_muc"], c["gia_tri"], c["gioi_han"], c["don_vi"], dat(c["ok"]), c["can_cu"]] for c in r.kiem_tra],
             "widths": {1: 60, 6: 36}, "bad_col": 5},
            {"title": "Tu dung", "head": ["Phụ tải", "Pđm (kW)", "Số lượng", "Hiệu suất", "cosφ", "Kđt", "Chỉ khi sửa chữa"],
             "rows": [[x.ten, x.p_kw, x.n, x.eta, x.cos, x.kdt, "x" if x.sua_chua else ""] for x in t.phu_tai]},
            {"title": "Kim thu set", "head": ["Kim", "X (m)", "Y (m)", "H (m)"] + [f"rx tại {h:g} m" for h in hx],
             "rows": [[k.ten, k.x, k.y, k.h] + [round(TR.rx(k.h, h), 2) for h in hx] for k in t.kims]},
            {"title": "Gia dinh", "head": ["Giả định, giới hạn"], "rows": [[g] for g in r.gia_dinh], "widths": {1: 120}},
        ])
    elif kind == "docx":
        bad = [c for c in r.kiem_tra if not c["ok"]]
        B = [("title", f"TÍNH TOÁN TRẠM BIẾN ÁP - {t.ten}"),
             ("p", "Lập tự động bằng ddk (phần trạm chuyển từ phần mềm DZTBA110). Kết quả là tính toán sơ bộ, người thiết kế "
                   "phải kiểm tra số liệu đầu vào và chịu trách nhiệm về hồ sơ."),
             ("p", "KẾT LUẬN: " + ("tất cả hạng mục kiểm tra đều đạt." if not bad else f"có {len(bad)} hạng mục KHÔNG ĐẠT."))]
        nhom = None
        for m in r.muc:
            if m["nhom"] != nhom:
                nhom = m["nhom"]
                B.append(("h1", nhom))
            B.append(("li", f"{m['ten']}: {m['gia_tri']} {m['don_vi']}".strip()))
        B.append(("h1", "Tổng hợp kiểm tra"))
        B.append(("table", ["Hạng mục", "Giá trị", "Giới hạn", "Kết quả", "Căn cứ"],
                  [[c["hang_muc"], f"{c['gia_tri']} {c['don_vi']}", f"{c['gioi_han']} {c['don_vi']}", dat(c["ok"]), c["can_cu"]]
                   for c in r.kiem_tra]))
        B.append(("h1", "Giả định, giới hạn"))
        B += [("li", g) for g in r.gia_dinh]
        p = OUT / "thuyet_minh_tram.docx"
        write_docx(p, B)
    elif kind == "json":
        p = OUT / "tram.json"
        p.write_text(json.dumps({"so_lieu": TR.tram_dict(t), "ket_qua": r.to_dict()}, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        raise ValueError(kind)
    return _j({"path": str(p), "name": p.name})
