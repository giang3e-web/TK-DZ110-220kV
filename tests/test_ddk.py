"""Kiểm thử ddk. Chạy: python -m pytest -q"""
import math
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from ddk import electrical as EL
from ddk import grounding as GR
from ddk import insulation as INS
from ddk import mechanical as ME
from ddk import tables as T
from ddk.project import run_project

ROOT = Path(__file__).resolve().parents[1]


def test_acsr_table_qcvn():
    w = T.get_conductor("185/29")
    assert w.d_mm == 18.82 and w.rts_N == 62055 and w.i_cp_A == 547  # Bảng H.9
    assert math.isclose(w.area_al, 26 * math.pi * 2.98 ** 2 / 4, rel_tol=1e-9)
    assert len(T.acsr_catalog()) == 33


def test_allowable_stress_table_2_17():
    assert T.allowable_pct(T.get_conductor("70/11")) == (40, 25)
    assert T.allowable_pct(T.get_conductor("185/29")) == (45, 25)
    assert T.allowable_pct(T.get_conductor("185/29"), use_note1=True) == (50, 25)
    assert T.allowable_pct(T.get_conductor("120/19")) == (40, 25)  # A:C ≈ 6,1


def test_clearances():
    assert T.clearance_rule("dat_co_gioi", 110)[0] == 7.5
    assert T.clearance_rule("tang_cuong", 220)[0] == 18
    assert T.clearance_rule("ngoai_tang_cuong", 22)[0] == 6.5
    assert T.clearance_rule("song_co_tau", 220)[0] == 3.0


def test_current_and_voltage_drop():
    i = EL.current_a(49, 110, 0.95)
    assert abs(i - 270.7) < 0.1
    r = EL.select_conductor(EL.LoadInput(kv=110, p_mw=49, cos_phi=0.95, length_km=7.87, tmax_h=1800))
    assert r.conductor.startswith("185")
    assert r.ok


def test_state_equation_roundtrip():
    w = T.get_conductor("240/32")
    s1 = ME.solve_state(100, 0.1, 25, w.gamma1, 40, 300, w.E, w.alpha)
    s0 = ME.solve_state(s1, w.gamma1, 40, 0.1, 25, 300, w.E, w.alpha)
    assert abs(s0 - 100) < 1e-6
    # phương trình thỏa mãn
    lhs = s1 - w.gamma1 ** 2 * 300 ** 2 * w.E / (24 * s1 ** 2)
    rhs = 100 - 0.1 ** 2 * 300 ** 2 * w.E / (24 * 100 ** 2) - w.alpha * w.E * (40 - 25)
    assert abs(lhs - rhs) < 1e-6


def test_mech_never_exceeds_allowable():
    w = T.get_conductor("185/29")
    for span in (80, 150, 250, 400, 600):
        m = ME.solve_wire(w, span, 15, ME.Climate(w0_dan_m2=125), 110)
        assert all(c["ok"] for c in m.checks), span


def test_wind_reduction_22kv():
    cl = ME.Climate(w0_dan_m2=95)
    p22, _ = ME.wind_force_per_m(95, 13.5, 100, 10, cl, 22)
    p35, _ = ME.wind_force_per_m(95, 13.5, 100, 10, cl, 35)
    assert abs(p22 / p35 - 0.85) < 1e-9  # 2.3.2.9.4


def test_insulator_count():
    r = INS.insulator_count(110, T.get_insulator("U70BL"), "trung_binh")
    assert (r.n_suspension, r.n_tension) == (8, 9)  # 20·123/320 = 7,7 → 8
    r = INS.insulator_count(220, T.get_insulator("U120B"), "trung_binh", altitude_m=1500)
    assert r.n_suspension == 17  # 16 + 1 bát độ cao
    r = INS.insulator_count(22, T.get_insulator("U70BL"))
    assert (r.n_suspension, r.n_tension) == (2, 3)


def test_phase_spacing_formula():
    req = INS.phase_spacing_required(110, 9.0, 1.0, "treo")
    assert abs(req["ngang"] - (1 + 0.65 * math.sqrt(10))) < 1e-9
    assert abs(req["dung"] - (1 + 0.42 * 3)) < 1e-9


def test_grounding_limits_table_1_18():
    assert T.grounding_limit(80) == 10
    assert T.grounding_limit(300) == 15
    assert T.grounding_limit(8000) == pytest.approx(48)
    g = GR.design(150, 110, 30, True)
    assert g.ok and g.r_calc <= g.r_limit


def test_ground_wire_thermal():
    c = EL.ground_wire_thermal(T.get_ground_wire("TK50"), 5.0, 0.5)
    assert abs(c["gia_tri"] - 56 * 49.5 / math.sqrt(0.5) / 1000) < 0.01


@pytest.mark.parametrize("ex", ["22kV", "35kV", "110kV_1mach", "220kV_2mach", "500kV_2mach"])
def test_examples_pass(ex):
    res = run_project(ROOT / "examples" / ex / "project.toml")
    bad = [c for c in res.all_checks() if not c["ok"]]
    assert not bad, bad
    assert len(res.towers) >= 3
    for sp in res.spans:
        assert sp["kc_nho_nhat_du"] >= 0


def test_reports(tmp_path):
    from ddk.report import write_all
    res = run_project(ROOT / "examples" / "110kV_1mach" / "project.toml")
    files = write_all(res, tmp_path, ("md", "json", "xlsx", "docx", "dxf"))
    names = {f.name for f in files}
    assert {"bao_cao.md", "ket_qua.json", "trac_doc.dxf"} <= names
    assert "KẾT LUẬN" in (tmp_path / "bao_cao.md").read_text(encoding="utf-8")


def test_dzt_roundtrip(tmp_path):
    from ddk.dzt import export_dzt, import_dzt
    src = ROOT / "autocad-dztba" / "DuAnMau" / "DuAnMau.dzt"
    if not src.exists():
        pytest.skip("không có file .dzt mẫu")
    toml = import_dzt(src, tmp_path / "p")
    res = run_project(toml)
    out = export_dzt(res, src, tmp_path / "out.dzt", 50.0)
    root = ET.parse(out).getroot()
    cots = root.find("Cots").findall("Cot")
    assert len(cots) == len(res.towers)
    assert cots[0].findtext("Loai") == "NC" and cots[-1].findtext("Loai") == "NC"
    assert root.find("LoaiCots") is not None and root.find("DiaHinh") is not None
