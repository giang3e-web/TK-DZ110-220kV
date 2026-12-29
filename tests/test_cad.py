"""Đọc bình đồ DXF, lấy trắc dọc, giao chéo và tạo bộ bản vẽ (ddk.cad, ddk.report.ban_ve, web/webcad.py)."""
from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "web")]

from ddk import cad as CAD  # noqa: E402

X0, Y0 = 580000.0, 2300000.0


def _terrain(x, y):
    return 50.0 + 0.01 * (x - X0)          # mặt nghiêng đều 1 %: cao độ đúng dễ tính


def _dxf(unit: float = 1.0, insunits: int = 6) -> bytes:
    """Bình đồ giả lập dạng DXF R12 viết tay: đồng mức POLYLINE 3D, số cao độ TEXT, đường LINE, tuyến LWPOLYLINE."""
    e = []
    def g(*kv):
        e.extend(f"{k}\n{v}" for k, v in zip(kv[::2], kv[1::2]))
    for z in range(52, 98, 2):             # đồng mức song song trục Y, cách 200 m
        x = X0 + (z - 50) * 100
        g(0, "POLYLINE", 8, "DUONG_DONG_MUC", 66, 1, 70, 8)
        for y in (Y0 - 500, Y0 + 500):
            g(0, "VERTEX", 8, "DUONG_DONG_MUC", 10, x / unit, 20, y / unit, 30, z, 70, 32)
        g(0, "SEQEND", 8, "DUONG_DONG_MUC")
    for x in (X0 + 50, X0 + 2550, X0 + 4950):
        g(0, "TEXT", 8, "CAO_DO", 10, x / unit, 20, (Y0 + 5) / unit, 30, 0, 40, 2 / unit, 1, f"{_terrain(x, 0):.2f}")
    for dx in (-6, 6):                     # mép đường ô tô cắt ngang tuyến tại x = X0 + 2000
        g(0, "LINE", 8, "DUONG", 10, (X0 + 2000 + dx) / unit, 20, (Y0 - 300) / unit, 30, 0,
          11, (X0 + 2000 + dx) / unit, 21, (Y0 + 300) / unit, 31, 0)
    g(0, "LWPOLYLINE", 8, "TUYEN", 90, 3, 70, 0, 10, X0 / unit, 20, Y0 / unit, 10, (X0 + 2500) / unit, 20, (Y0 + 100) / unit,
      10, (X0 + 5000) / unit, 20, Y0 / unit)
    head = f"0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n{insunits}\n0\nENDSEC\n"
    return (head + "0\nSECTION\n2\nENTITIES\n" + "\n".join(e) + "\n0\nENDSEC\n0\nEOF\n").encode("cp1252")


def test_doc_dxf_va_trac_doc():
    dw = CAD.read_dxf(_dxf())
    st = dw.layers()
    assert st["DUONG_DONG_MUC"]["poly_z"] == 23 and st["CAO_DO"]["text_so"] == 3 and dw.insunits == 6
    route = next(p for p in dw.polys if p.layer == "TUYEN").pts[:, :2]
    simp = CAD.simplify_route(route, 1.0, 30.0)
    assert len(simp) == 3
    prof = CAD.sample_profile(dw, simp, 1.0, ["DUONG_DONG_MUC"], ["CAO_DO"])
    xy = np.array([CAD.point_at(simp, s) for s in prof.stations])
    err = np.abs(np.array(prof.elev) - _terrain(xy[:, 0], xy[:, 1]))
    assert err[1:-1].max() < 0.05 and err.max() <= 0.51  # hai đầu lấy theo điểm gần nhất
    assert prof.length == pytest.approx(5003.99, abs=0.1)
    cr = CAD.find_crossings(dw, simp, 1.0, {"DUONG": {"code": "oto_ngoai_tang_cuong"}})
    assert len(cr) == 1 and cr[0]["width"] == pytest.approx(12.0, abs=0.5)


def test_don_vi_mm_va_dwg():
    dw = CAD.read_dxf(_dxf(unit=0.001, insunits=4))
    assert CAD.UNITS[dw.insunits] == 0.001
    route = next(p for p in dw.polys if p.layer == "TUYEN").pts[:, :2] * 0.001
    prof = CAD.sample_profile(dw, CAD.simplify_route(route), 0.001, ["DUONG_DONG_MUC"], ["CAO_DO"])
    assert prof.length == pytest.approx(5003.99, abs=0.1)
    with pytest.raises(ValueError, match="DXF"):
        CAD.read_dxf(b"AC1032" + b"\0" * 100)


def test_webcad_ban_ve(tmp_path, monkeypatch):
    import webapp as W
    import webcad as WC
    monkeypatch.setattr(W, "WORK", tmp_path)
    monkeypatch.setattr(W, "PROJ", tmp_path / "du_an")
    monkeypatch.setattr(W, "OUT", tmp_path / "ket_qua")
    monkeypatch.setattr(W, "EXAMPLES", ROOT / "examples")
    f = tmp_path / "bd.dxf"
    f.write_bytes(_dxf())
    o = json.loads(WC.open_dxf(str(f)))
    assert o["scale"] == 1.0 and "TUYEN" in o["poly"]
    r = json.loads(WC.route_from_poly(json.dumps({"id": o["poly"]["TUYEN"][0][0]})))
    p = json.loads(WC.prepare(json.dumps({"route": r["route"], "scale": 1.0, "contours": ["DUONG_DONG_MUC"], "spots": ["CAO_DO"],
                                          "crossings": {"DUONG": {"code": "oto_ngoai_tang_cuong"}}})))
    assert p["goc"] == 1 and len(p["giao_cheo"]) == 1
    base = json.loads(W.load_example("110kV_1mach"))
    d = json.loads(WC.make_project(json.dumps({"raw": base["raw"], "files": base["files"], "set": {"line": {"kv": 220, "circuits": 2}}})))
    assert d["raw"]["line"]["kv"] == 220 and d["raw"]["cad"]["scale"] == 1.0
    res = json.loads(W.run_line(json.dumps(d)))
    assert res["cot"] and res["so_khong_dat"] == 0
    xy = json.loads(WC.towers_xy())
    assert xy[0]["x"] == pytest.approx(X0, abs=1) and xy[-1]["x"] == pytest.approx(X0 + 5000, abs=1)
    z = Path(json.loads(W.make_file("ban_ve"))["path"])
    names = zipfile.ZipFile(z).namelist()
    for n in ("binh_do_tuyen.dxf", "trac_doc.dxf", "so_do_cot.dxf", "bang_ke_cot.dxf", "bang_cang_day.dxf"):
        assert any(x.endswith(n) for x in names), n
    recover = pytest.importorskip("ezdxf.recover")
    with zipfile.ZipFile(z) as zz:
        for n in names:
            if n.endswith(".dxf"):
                (tmp_path / "x.dxf").write_bytes(zz.read(n))
                doc, aud = recover.readfile(tmp_path / "x.dxf")
                assert not aud.has_errors and len(doc.modelspace()) > 5, n
