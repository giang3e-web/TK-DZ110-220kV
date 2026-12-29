"""Nội dung báo cáo dạng khối (tiêu đề, đoạn văn, bảng) dùng chung cho Markdown và Word."""
from __future__ import annotations

from datetime import date


def _f(v, n=2):
    if isinstance(v, float):
        return f"{v:.{n}f}".replace(".", ",")
    return "" if v is None else str(v)


def _ok(c):
    return "Đạt" if c["ok"] else "KHÔNG ĐẠT"


def check_rows(checks):
    return [[c["hang_muc"], _f(c["gia_tri"]), _f(c["gioi_han"]), c.get("don_vi", ""), _ok(c), c.get("can_cu", "")]
            for c in checks]


CHECK_HEAD = ["Hạng mục", "Giá trị", "Giới hạn", "Đơn vị", "Kết quả", "Căn cứ"]


def build(res) -> list[tuple]:
    cfg = res.cfg
    cl = cfg.climate
    el = res.electrical
    B: list[tuple] = []
    B.append(("title", f"THUYẾT MINH TÍNH TOÁN - {cfg.name}"))
    B.append(("p", f"Lập tự động bằng ddk-design ngày {date.today():%d/%m/%Y}. Kết quả là tính toán sơ bộ hỗ trợ thiết kế, "
                   "người thiết kế phải kiểm tra, đối chiếu số liệu đầu vào và chịu trách nhiệm về hồ sơ."))
    fails = [c for c in res.all_checks() if not c["ok"]]
    B.append(("p", "KẾT LUẬN: " + ("tất cả hạng mục kiểm tra đều đạt." if not fails else
                                   f"có {len(fails)} hạng mục KHÔNG ĐẠT, xem mục Tổng hợp kiểm tra.")))

    B.append(("h1", "1. Căn cứ và số liệu đầu vào"))
    B.append(("p", "Căn cứ: QCVN 26:2025/BCT - Quy chuẩn kỹ thuật quốc gia về Kỹ thuật điện - Hệ thống lưới điện "
                   "(ban hành kèm Thông tư 51/2025/TT-BCT, hiệu lực 01/6/2026), mục 1.7.3 và 2.3, Phụ lục H; "
                   "Quy định công tác thiết kế dự án lưới điện 110kV÷500kV (EVN) - Tập 4.2 sơ đồ cột; "
                   "QCVN 02:2022/BXD; TCVN 2737:2023."))
    rows = [
        ["Cấp điện áp", f"{cfg.kv:g} kV"], ["Số mạch", cfg.circuits],
        ["Chiều dài tuyến", f"{_f(res.quantities.get('chieu_dai_tuyen_m', 0) / 1000, 3)} km"],
        ["Công suất truyền tải", f"{_f(cfg.p_mw)} MW, cosφ = {_f(cfg.cos_phi)}"],
        ["Số giờ sử dụng công suất lớn nhất Tmax", f"{cfg.tmax_h:g} h"],
        ["Áp lực gió cơ sở W0", f"{cl.w0_dan_m2:g} daN/m²"],
        ["Nhiệt độ Tmin / Ttb / Tmax", f"{cl.t_min:g} / {cl.t_tb:g} / {cl.t_max:g} °C"],
        ["Băng tuyết", f"{cl.ice_mm:g} mm" if cl.ice_mm else "không"],
        ["Dạng địa hình", cl.terrain], ["Độ cao so với mực nước biển", f"{cl.altitude_m:g} m"],
        ["Mức ô nhiễm", cfg.pollution], ["Điện trở suất của đất", f"{cfg.rho_ohm_m:g} Ω·m"],
        ["Dòng ngắn mạch 1 pha / thời gian", f"{cfg.ik1_ka:g} kA / {cfg.t_sc_s:g} s"],
    ]
    B.append(("table", ["Thông số", "Giá trị"], rows))

    B.append(("h1", "2. Lựa chọn dây dẫn"))
    w = res.conductor
    B.append(("p", f"Dòng điện tính toán mỗi mạch I = P/(√3·U·cosφ·n) = {_f(el.current_a, 1)} A. Mật độ dòng điện kinh tế "
                   f"Jkt = {_f(el.jkt)} A/mm² (Bảng 2.15) → F = I/Jkt = {_f(el.f_kt_mm2, 1)} mm². "
                   f"Dây chọn: ACSR {w.code}" + (f", phân pha {cfg.bundle} dây" if cfg.bundle > 1 else "") + "."))
    B.append(("table", ["Thông số dây ACSR " + w.code, "Giá trị"], [
        ["Tiết diện nhôm / thép / tổng (mm²)", f"{_f(w.area_al, 1)} / {_f(w.area_st, 1)} / {_f(w.area, 1)}"],
        ["Đường kính (mm)", _f(w.d_mm)], ["Khối lượng (kg/km)", _f(w.mass_kg_km, 0)],
        ["Điện trở DC 20°C (Ω/km)", _f(w.r20_ohm_km, 4)], ["Lực kéo đứt (N)", _f(w.rts_N, 0)],
        ["Dòng cho phép (A) - Bảng H.9", _f(w.i_cp_A, 0)],
        ["E (N/mm²) / α (1/°C) - giả định", f"{w.E:.0f} / {w.alpha:.2e}"],
    ]))
    B.append(("p", f"Thông số đường dây: r0 = {_f(el.r0, 4)} Ω/km, x0 = {_f(el.x0, 4)} Ω/km. Tổn thất điện áp "
                   f"ΔU = (P·R + Q·X)/(n·U²) = {_f(el.du_pct, 3)}% (Phụ lục H-1). Tổn thất công suất ΔP = {_f(el.dp_kw, 1)} kW; "
                   f"tổn thất điện năng ΔA = {_f(el.da_mwh_year, 1)} MWh/năm ({_f(el.loss_pct, 3)}%)."))
    B.append(("table", CHECK_HEAD, check_rows(el.checks)))

    B.append(("h1", "3. Cách điện"))
    ins = res.insulation
    B.append(("p", f"Bát cách điện {ins.insulator}: chuỗi đỡ {ins.n_suspension} bát, chuỗi néo {ins.n_tension} bát, "
                   f"chiều dài chuỗi đỡ λ ≈ {_f(ins.string_length_m)} m. " + " ".join(ins.notes)))
    B.append(("table", ["Khoảng cách cách điện tại cột (Bảng 2.30, 2.27)", "Giá trị nhỏ nhất (m)"],
              [[k, _f(v)] for k, v in ins.clearances.items()]))

    B.append(("h1", "4. Tính toán cơ lý dây dẫn"))
    B.append(("p", "Phương pháp ứng suất cho phép (2.3.2.1.2). Phương trình trạng thái: σ − γ²l²E/(24σ²) = σ0 − γ0²l²E/(24σ0²) − αE(t − t0). "
                   "Tải trọng gió P = a·Cx·K1·q·F·sin²φ·k(ze) (2.3.2.9.2) ở độ cao quy đổi hqđ = htb − 2f/3."))
    for sec in res.sections:
        m = sec.mech
        B.append(("h2", f"Khoảng néo {sec.index}: khoảng cột đại biểu l_đb = {_f(sec.ruling, 1)} m"))
        L = m.loads
        B.append(("p", f"γ1 = {L.gamma1:.5f}; γ gió = {L.gamma_wind_max:.5f}; γ tổng = {L.gamma_max:.5f} N/(m·mm²). "
                       f"Hệ số gió: {', '.join(f'{k}={v}' for k, v in L.details.items())}. Khoảng cột tới hạn: "
                       f"{', '.join(f'{k} = {v}' for k, v in m.critical_spans.items())}. Trạng thái khống chế: {m.governing}."))
        rows = []
        for s in m.states:
            rows.append([s.name, _f(s.t, 0), f"{s.gamma:.5f}", _f(m.sigma[s.name]), _f(s.sigma_allow) if s.sigma_allow else "-",
                         _f(m.sag[s.name])])
        B.append(("table", ["Trạng thái", "t (°C)", "γ (N/m·mm²)", "σ (N/mm²)", "[σ] (N/mm²)", "f đại biểu (m)"], rows))
        if sec.mech_gw:
            g = sec.mech_gw
            B.append(("p", f"Dây chống sét {g.wire}: trạng thái khống chế {g.governing}; σ Ttb = {_f(g.sigma.get('Ttb', 0))} N/mm², "
                           f"f Ttb = {_f(g.sag.get('Ttb', 0))} m (dây dẫn {_f(m.sag['Ttb'])} m)."))
        if sec.vibration:
            v = sec.vibration
            B.append(("p", f"Chống rung (Bảng 2.25): σ Ttb = {_f(v['gia_tri'])} N/mm², giới hạn {v['gioi_han']} → "
                           + ("cần lắp tạ chống rung." if v.get("can_chong_rung") else "không bắt buộc lắp tạ chống rung.")))
    if res.sections:
        st = res.sections[0].stringing
        if st:
            keys = list(st[0].keys())
            B.append(("h2", "Bảng căng dây lắp dựng - khoảng néo 1 (rút gọn, đầy đủ trong file Excel)"))
            B.append(("table", keys[:min(len(keys), 8)], [[_f(r[k]) for k in keys[:8]] for r in st]))

    if res.towers:
        B.append(("h1", "5. Rải cột và kiểm tra cột"))
        B.append(("p", "Cột néo đặt tại điểm đầu, điểm góc, điểm cuối (và néo thẳng khi khoảng néo quá dài). Cột đỡ được rải tự động: "
                       "mỗi bước chọn vị trí và chiều cao cột có tỉ số chiều dài khoảng cột / chi phí cột lớn nhất, thỏa mãn khoảng "
                       "cách an toàn đến mặt đất, vật giao chéo (có dự phòng), khoảng cột gió và khoảng cột trọng lượng."))
        rows = [[t.name, _f(t.station, 1), _f(t.ground), t.ttype.code, _f(t.angle, 1) + (f" ({t.side})" if t.side else ""),
                 _f(t.wind_span, 1), _f(t.weight_span, 1), _f(t.swing_deg, 1) if t.swing_deg is not None else "-",
                 "; ".join(t.warnings)] for t in res.towers]
        B.append(("table", ["Cột", "Lý trình (m)", "Cao độ (m)", "Loại cột", "Góc lái (°)", "KC gió (m)", "KC trọng lượng (m)",
                            "Lệch chuỗi (°)", "Ghi chú"], rows))
        B.append(("h1", "6. Khoảng cột và khoảng cách an toàn"))
        rows = [[f"{sp['tu_cot']}-{sp['den_cot']}", sp["khoang_neo"], _f(sp["chieu_dai"], 1), _f(sp["chenh_cao_treo"]),
                 _f(sp["do_vong_max"]), _f(sp["kc_nho_nhat_du"]), _f(sp["tai_ly_trinh"], 1), sp["khong_che"],
                 "Đạt" if sp["ok"] else "KHÔNG ĐẠT"] for sp in res.spans]
        B.append(("table", ["Khoảng cột", "Khoảng néo", "Dài (m)", "Chênh cao treo (m)", "f max (m)", "Dư khoảng cách (m)",
                            "Tại lý trình", "Khống chế", "Kết quả"], rows))
        cr = [c for sp in res.spans for c in sp["giao_cheo"]]
        if cr:
            B.append(("h2", "Giao chéo"))
            B.append(("table", ["Đối tượng", "Lý trình", "Cao độ dây (m)", "Cao độ yêu cầu (m)", "Dư (m)", "Căn cứ"],
                      [[c["ten"], _f(c["ly_trinh"], 1), _f(c["cao_do_day"]), _f(c["cao_do_yeu_cau"]), _f(c["du"]), c["can_cu"]]
                       for c in cr]))

    B.append(("h1", "7. Nối đất"))
    g = res.grounding
    if g:
        B.append(("p", f"Điện trở suất ρ = {g.rho:g} Ω·m → điện trở nối đất yêu cầu ≤ {_f(g.r_limit)} Ω ({g.note}). "
                       f"Phương án: {g.n_radials} tia thép tròn chôn sâu 0,8 m, mỗi tia {g.radial_length:g} m → R ≈ {_f(g.r_calc)} Ω "
                       "(tính gần đúng, phải đo kiểm tra khi thi công)."))

    B.append(("h1", "8. Khối lượng chính (sơ bộ)"))
    rows = []
    for k, v in res.quantities.items():
        if isinstance(v, dict):
            v = ", ".join(f"{a}: {b}" for a, b in v.items())
        rows.append([k, _f(v)])
    B.append(("table", ["Hạng mục", "Khối lượng"], rows))

    B.append(("h1", "9. Tổng hợp kiểm tra"))
    allc = sorted(res.all_checks(), key=lambda c: c["ok"])
    B.append(("table", CHECK_HEAD, check_rows(allc)))

    B.append(("h1", "10. Các giả định cần kiểm tra"))
    for a in res.assumptions:
        B.append(("li", a))
    return B
