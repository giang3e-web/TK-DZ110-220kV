"""Kiểm thử phần trạm biến áp (ddk.tram), bộ ghi xlsx/docx không thư viện ngoài và lớp nối trang web."""
import json
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "web"))

from ddk import tram as TR  # noqa: E402
from ddk.report import ooxml  # noqa: E402


def test_tram_mau_110kv():
    r = TR.tinh(TR.mau_110kv())
    v = {m["ten"]: m["gia_tri"] for m in r.muc}
    assert v["Dòng định mức MBA phía 110kV"] == pytest.approx(330.7, abs=0.1)
    assert v["Ứng suất tĩnh"] == pytest.approx(19.26, abs=0.01)
    assert v["Dòng xung kích ixk = √2·1,8·In"] == pytest.approx(29.53, abs=0.01)
    assert v["Điện trở lưới Rg"] == pytest.approx(0.825, abs=0.001)
    assert v["Số bình ắc quy NiCd (nạp 1,45 V/bình)"] == 83
    assert [b["ty_le"] for b in r.bao_ve] == [100.0, 100.0, 100.0]
    bad = [c["hang_muc"] for c in r.kiem_tra if not c["ok"]]
    assert bad == ["Điện trở nối đất trạm ≤ yêu cầu"]  # 0,825 Ω > 0,5 Ω như phần mềm gốc


def test_tram_mem_220kv_ngan_mach_theo_un():
    t = TR.mau_110kv()
    t.udm_cao, t.udm_ha, t.in_cao, t.in_ha, t.tc_mem = 220, 35, 20, 0, True
    r = TR.tinh(t)
    in_ha = next(m["gia_tri"] for m in r.muc if m["ten"].startswith("Dòng ngắn mạch phía 35kV"))
    assert 0 < in_ha < 20
    assert any("Thanh cái mềm" in c["hang_muc"] for c in r.kiem_tra)


def test_rx_kim():
    assert TR.rx(26, 3) == pytest.approx(1.5 * 26 * (1 - 3 / (0.8 * 26)))
    assert TR.rx(26, 26) == 0
    assert TR.rx(36, 10) < 1.5 * 36 * (1 - 10 / (0.8 * 36))  # p < 1 khi h > 30 m


def test_ooxml(tmp_path):
    x = tmp_path / "a.xlsx"
    ooxml.write_xlsx(x, [{"title": "Kiem tra", "head": ["Hạng mục", "Kết quả"], "rows": [["a <b>", "Đạt"], ["c", "KHÔNG ĐẠT"]], "bad_col": 2}])
    d = tmp_path / "a.docx"
    ooxml.write_docx(d, [("title", "Tiêu đề"), ("p", "đoạn & văn"), ("li", "ý"), ("table", ["A", "B"], [[1, 2]])])
    for f in (x, d):
        with zipfile.ZipFile(f) as z:
            assert z.testzip() is None
    openpyxl = pytest.importorskip("openpyxl")
    ws = openpyxl.load_workbook(x)["Kiem tra"]
    assert ws["A2"].value == "a <b>" and ws["B3"].value == "KHÔNG ĐẠT"
    docx = pytest.importorskip("docx")
    doc = docx.Document(d)
    assert doc.paragraphs[0].text == "Tiêu đề" and len(doc.tables) == 1


def test_webapp(tmp_path, monkeypatch):
    import webapp as W
    monkeypatch.setattr(W, "WORK", tmp_path)
    monkeypatch.setattr(W, "PROJ", tmp_path / "du_an")
    monkeypatch.setattr(W, "OUT", tmp_path / "ket_qua")
    monkeypatch.setattr(W, "EXAMPLES", ROOT / "examples")
    d = json.loads(W.load_example("22kV"))
    r = json.loads(W.run_line(json.dumps(d)))
    assert r["cot"] and r["ve"]["day"]
    for k in ("xlsx", "docx", "dxf", "zip"):
        assert Path(json.loads(W.make_file(k))["path"]).stat().st_size > 1000
    src = ROOT / "autocad-dztba" / "DuAnMau" / "DuAnMau.dzt"
    if src.exists():
        d = json.loads(W.import_dzt_path(str(src)))
        r = json.loads(W.run_line(json.dumps(d)))
        assert r["co_dzt"] and json.loads(W.make_file("dzt"))["name"].endswith("_dzt.zip")
    t = json.loads(W.tram_tinh(W.tram_mau()))
    assert len(t["bao_ve"]) == 3


def test_kiem_tra_cot_tu_cad(tmp_path, monkeypatch):
    """Cột lấy từ AutoCAD (DZTWEB): giữ nguyên vị trí thì kết quả như rải tự động, dời cột thì báo không đạt."""
    import webapp as W
    monkeypatch.setattr(W, "WORK", tmp_path)
    monkeypatch.setattr(W, "PROJ", tmp_path / "du_an")
    monkeypatch.setattr(W, "OUT", tmp_path / "ket_qua")
    monkeypatch.setattr(W, "EXAMPLES", ROOT / "examples")
    d = json.loads(W.load_example("110kV_1mach"))
    r = json.loads(W.run_line(json.dumps(d)))
    pay = json.loads(W.cad_payload())
    assert pay["cot"] and pay["dat"] and pay["day"] and "dzt" not in pay
    cots = [{"ten": c["ten"], "loai": c["loai"], "ly_trinh": c["s"]} for c in pay["cot"]]
    d["cot_co_dinh"] = cots
    r2 = json.loads(W.run_line(json.dumps(d)))
    assert r2["co_dinh"] and len(r2["cot"]) == len(r["cot"]) and r2["so_khong_dat"] == r["so_khong_dat"]
    i = next(k for k, c in enumerate(pay["cot"]) if c["chuc_nang"] == "do")
    cots[i]["ly_trinh"] += 40
    cots[i + 1]["loai"] = "KHONG_CO"
    r3 = json.loads(W.run_line(json.dumps(d | {"cot_co_dinh": cots})))
    hm = [c["hang_muc"] for c in r3["kiem_tra"] if not c["ok"]]
    assert any("loại cột" in h for h in hm) and r3["so_khong_dat"] > r["so_khong_dat"]
