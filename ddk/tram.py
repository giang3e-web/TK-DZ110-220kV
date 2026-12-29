"""Tính toán trạm biến áp 110 kV, 220 kV.

Chuyển từ phần mềm AutoCAD DZTBA110 v2.3 (``autocad-dztba/src/Core/SubCalc.cs`` cho trạm 110 kV và phần
``KqTram220.Tinh`` trong ``Tram220.cs`` cho trạm 220 kV), giữ nguyên công thức:

1. Dòng định mức, dòng quá tải phía cao và phía hạ; kiểm tra dòng định mức, dòng cắt thiết bị.
   Dòng ngắn mạch phía hạ để 0 thì tính qua một máy biến áp với hệ số điện áp 1,1 (như bản 220 kV).
2. Máy biến áp tự dùng: S yêu cầu = max(S thường xuyên, S khi sửa chữa / 1,2).
3. Ắc quy NiCd: số bình, dung lượng yêu cầu theo dòng phóng dài hạn và ngắn hạn.
4. Chống sét van: Uc ≥ max(Um/√3, 1,4·Um/(T·√3)), Ur ≥ 1,25·Uc (T = 1,31 phía cao, 1,28 phía hạ).
5. Cáp trung áp lộ tổng: dòng cho phép n·I·f1·f2, tiết diện ổn định nhiệt In·√t/0,141.
6. Thanh cái ống (ứng suất tĩnh, ứng suất động do lực điện động, dòng cho phép) hoặc thanh cái dây mềm
   (dòng cho phép, ổn định nhiệt C = 79, lực căng theo độ võng).
7. Lưới nối đất theo IEEE Std 80-2000: Rg, điện áp tiếp xúc, điện áp bước, tiết diện ổn định nhiệt;
   điện trở yêu cầu theo QCVN 26:2025/BCT mục 1.7.4 (ρ ≤ 500 Ω·m: 0,5 Ω; lớn hơn: min(5; 0,001ρ)).
8. Chống sét đánh trực tiếp bằng kim: bán kính bảo vệ rx, vùng giữa hai kim bx, phần trong tam giác ba kim,
   tỉ lệ mặt bằng trạm được bảo vệ ở từng độ cao.
9. Bể dầu sự cố: V = G/0,89 (m³).

Phần đơn giản hoá so với phần mềm gốc (ghi trong ``KetQuaTram.gia_dinh``): không kiểm tra khoảng cách an toàn
theo bố trí ngăn lộ, không đếm thiết bị theo ngăn, không kiểm tra CT từng ngăn, không vẽ mặt bằng.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

C3 = math.sqrt(3.0)


@dataclass
class PhuTai:
    ten: str
    p_kw: float
    n: float = 1
    eta: float = 1.0
    cos: float = 0.85
    kdt: float = 1.0
    sua_chua: bool = False


@dataclass
class Kim:
    ten: str
    x: float
    y: float
    h: float


@dataclass
class Tram:
    ten: str = "Trạm biến áp"
    # máy biến áp
    s_mva: float = 63
    udm_cao: float = 110      # điện áp danh định lưới phía cao dùng tính dòng (kV)
    udm_ha: float = 22
    un_pct: float = 10.5
    k_qt: float = 1.2
    g_dau_t: float = 18       # khối lượng dầu (tấn)
    # thiết bị
    idm_cao: float = 1250
    icat_cao: float = 31.5
    idm_ha: float = 2500
    icat_ha: float = 25
    # ngắn mạch
    in_cao: float = 11.6
    in_ha: float = 9.6        # 0 = tính theo Un
    # chống sét van
    um_cao: float = 123
    um_ha: float = 24
    ur_cao: float = 96
    ur_ha: float = 21
    ha_cach_ly: bool = False  # trung tính phía hạ cách ly / nối đất qua tổng trở lớn
    # cáp trung áp lộ tổng
    n_cap: int = 2
    f_cap: float = 630
    i_cap: float = 1150
    f1: float = 0.95
    f2: float = 0.87
    t_cap: float = 1.0
    # thanh cái
    tc_mem: bool = False      # True: dây mềm; False: ống cứng
    d_ong: float = 80         # đường kính ngoài ống / dây (mm)
    d_trong: float = 68       # đường kính trong ống (mm)
    l_ong: float = 10         # khoảng cách gối đỡ ống / chiều dài nhịp dây mềm (m)
    a_pha: float = 2.2        # khoảng cách pha (m)
    i_ong: float = 1900       # dòng cho phép điều kiện chuẩn (A)
    f_tc: float = 630         # tiết diện dây thanh cái mềm (mm²)
    p_tc: float = 1.74        # khối lượng dây mềm (kg/m)
    vong_tc: float = 0.8      # độ võng lớn nhất dây mềm (m)
    k_tc: float = 0.845       # hệ số hiệu chỉnh dòng dây mềm
    ilv_max: float = 0        # dòng làm việc lớn nhất của ngăn (A), 0 = lấy dòng quá tải MBA
    # tự dùng
    s_td: float = 160
    # ắc quy
    udc: float = 110
    p1_dc: float = 2705
    p2_dc: float = 1900
    c_chon: float = 250
    kf1: float = 19
    kf2: float = 29
    # nối đất
    lx: float = 65
    ly: float = 50
    buoc_luoi: float = 5
    h_luoi: float = 0.8
    d_luoi: float = 16
    vat_lieu_luoi: str = "THEP"
    so_coc: int = 60
    l_coc: float = 2.5
    rho: float = 100
    rho_s: float = 2500
    hs: float = 0.1
    icd: float = 9.6
    sf: float = 0.5
    ts: float = 0.5
    r_ngoai: float = 0
    r_yeu_cau: float = 0
    # chống sét đánh thẳng, mặt bằng
    dai_tram: float = 65
    rong_tram: float = 50
    do_cao_bao_ve: list[float] = field(default_factory=lambda: [3.0, 8.0, 11.0])
    phu_tai: list[PhuTai] = field(default_factory=list)
    kims: list[Kim] = field(default_factory=list)


def r_tram_qc(rho: float) -> float:
    """Điện trở nối đất trạm yêu cầu, QCVN 26:2025/BCT mục 1.7.4."""
    return 0.5 if rho <= 500 else min(5.0, 0.001 * rho)


def uc_csv(um: float, T: float) -> float:
    return max(um / C3, 1.4 * um / (T * C3))


# ----------------------------------------------------------------- chống sét đánh thẳng
def _p(h: float) -> float:
    return 5.5 / math.sqrt(h) if h > 30 else 1.0


def rx(h: float, hx: float) -> float:
    """Bán kính bảo vệ của kim cao h ở độ cao hx."""
    if hx >= h:
        return 0.0
    r = 1.5 * h * (1 - hx / (0.8 * h)) if hx <= 2 * h / 3 else 0.75 * h * (1 - hx / h)
    return r * _p(h)


def bx(h1: float, h2: float, a: float, hx: float) -> float:
    """Nửa bề rộng vùng bảo vệ ở giữa hai kim (kim khác độ cao quy về kim giả định)."""
    lo, hi = min(h1, h2), max(h1, h2)
    a1 = a - (rx(hi, lo) if hi > lo else 0)
    if a1 <= 0:
        return rx(lo, hx)
    h0 = lo - a1 / (7 * _p(lo))
    return max(0.0, rx(h0, hx))


def _in_triangles(K: list[Kim], x: float, y: float, hx: float) -> bool:
    n = len(K)
    for i in range(n):
        for j in range(i + 1, n):
            for k in range(j + 1, n):
                A, B, C = K[i], K[j], K[k]
                s = (B.x - A.x) * (C.y - A.y) - (C.x - A.x) * (B.y - A.y)
                if abs(s) < 1e-6:
                    continue
                a, b, c = math.dist((B.x, B.y), (C.x, C.y)), math.dist((A.x, A.y), (C.x, C.y)), math.dist((A.x, A.y), (B.x, B.y))
                D = a * b * c / abs(s)
                h = min(A.h, B.h, C.h)
                if h <= hx or D > 8 * (h - hx) * _p(h):
                    continue
                d1 = (B.x - A.x) * (y - A.y) - (B.y - A.y) * (x - A.x)
                d2 = (C.x - B.x) * (y - B.y) - (C.y - B.y) * (x - B.x)
                d3 = (A.x - C.x) * (y - C.y) - (A.y - C.y) * (x - C.x)
                if (d1 >= 0 and d2 >= 0 and d3 >= 0) or (d1 <= 0 and d2 <= 0 and d3 <= 0):
                    return True
    return False


def duoc_bao_ve(K: list[Kim], x: float, y: float, hx: float) -> bool:
    for k in K:
        r = rx(k.h, hx)
        if (k.x - x) ** 2 + (k.y - y) ** 2 <= r * r:
            return True
    n = len(K)
    for i in range(n):
        for j in range(i + 1, n):
            dx, dy = K[j].x - K[i].x, K[j].y - K[i].y
            a = math.hypot(dx, dy)
            if a < 1e-6:
                continue
            b = bx(K[i].h, K[j].h, a, hx)
            if b <= 0:
                continue
            s = ((x - K[i].x) * dx + (y - K[i].y) * dy) / a
            d = abs((x - K[i].x) * dy - (y - K[i].y) * dx) / a
            if s < 0 or s > a:
                continue
            r1, r2 = rx(K[i].h, hx), rx(K[j].h, hx)
            w = r1 + (b - r1) * s / (a / 2) if s <= a / 2 else r2 + (b - r2) * (a - s) / (a / 2)
            if d <= w:
                return True
    return _in_triangles(K, x, y, hx)


def ban_do_bao_ve(t: Tram, hx: float, buoc: float = 1.0) -> dict:
    """Lưới ô vuông trên mặt bằng trạm: 1 = được bảo vệ ở độ cao hx."""
    nx, ny = max(1, int(t.dai_tram / buoc)), max(1, int(t.rong_tram / buoc))
    rows, m = [], 0
    for j in range(ny):
        y = (j + 0.5) * buoc
        row = []
        for i in range(nx):
            v = 1 if duoc_bao_ve(t.kims, (i + 0.5) * buoc, y, hx) else 0
            m += v
            row.append(v)
        rows.append(row)
    return {"hx": hx, "buoc": buoc, "nx": nx, "ny": ny, "o": rows, "ty_le": 100.0 * m / (nx * ny)}


# ----------------------------------------------------------------- kết quả
@dataclass
class KetQuaTram:
    muc: list[dict] = field(default_factory=list)   # từng hạng mục tính: nhóm, tên, giá trị, đơn vị
    kiem_tra: list[dict] = field(default_factory=list)
    bao_ve: list[dict] = field(default_factory=list)
    gia_dinh: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(c["ok"] for c in self.kiem_tra)

    def to_dict(self) -> dict:
        return {"muc": self.muc, "kiem_tra": self.kiem_tra, "bao_ve": self.bao_ve, "gia_dinh": self.gia_dinh, "ok": self.ok}


def tinh(t: Tram, buoc_bao_ve: float = 1.0) -> KetQuaTram:
    if min(t.s_mva, t.udm_cao, t.udm_ha, t.buoc_luoi, t.lx, t.ly) <= 0:
        raise ValueError("Trạm: công suất, điện áp, kích thước và bước lưới nối đất phải lớn hơn 0.")
    r = KetQuaTram()
    kc = f"{t.udm_cao:g}kV"
    kh = f"{t.udm_ha:g}kV"

    def M(nhom, ten, gt, dv="", nd=2):
        r.muc.append({"nhom": nhom, "ten": ten, "gia_tri": round(gt, nd) if isinstance(gt, float) else gt, "don_vi": dv})

    def K(ten, gt, gh, ok, dv="", cc=""):
        r.kiem_tra.append({"hang_muc": ten, "gia_tri": gt, "gioi_han": gh, "ok": bool(ok), "don_vi": dv, "can_cu": cc})

    # 1. dòng điện, ngắn mạch
    ic = t.s_mva * 1000 / (C3 * t.udm_cao)
    ih = t.s_mva * 1000 / (C3 * t.udm_ha)
    icqt, ihqt = ic * t.k_qt, ih * t.k_qt
    if t.in_ha > 0:
        in_ha = t.in_ha
    else:
        zh = 1.1 * t.udm_cao / (C3 * t.in_cao) * t.udm_ha ** 2 / t.udm_cao ** 2
        zt = t.un_pct / 100 * t.udm_ha ** 2 / t.s_mva
        in_ha = 1.1 * t.udm_ha / (C3 * (zh + zt))
    g = "1. Dòng điện, ngắn mạch"
    M(g, f"Dòng định mức MBA phía {kc}", ic, "A", 1)
    M(g, f"Dòng định mức MBA phía {kh}", ih, "A", 1)
    M(g, f"Dòng quá tải phía {kc} (k = {t.k_qt:g})", icqt, "A", 1)
    M(g, f"Dòng quá tải phía {kh}", ihqt, "A", 1)
    M(g, f"Dòng ngắn mạch phía {kh}" + (" (tính qua MBA, hệ số 1,1)" if t.in_ha <= 0 else " (số liệu nhập)"), in_ha, "kA", 2)
    K(f"Dòng định mức thiết bị {kc} ≥ dòng quá tải", round(t.idm_cao, 0), round(icqt, 0), t.idm_cao >= icqt, "A")
    K(f"Dòng định mức lộ tổng {kh} ≥ dòng quá tải", round(t.idm_ha, 0), round(ihqt, 0), t.idm_ha >= ihqt, "A")
    K(f"Dòng cắt thiết bị {kc} ≥ dòng ngắn mạch", t.icat_cao, t.in_cao, t.icat_cao >= t.in_cao, "kA")
    K(f"Dòng cắt thiết bị {kh} ≥ dòng ngắn mạch", t.icat_ha, round(in_ha, 2), t.icat_ha >= in_ha, "kA")
    if t.udm_cao <= 132:
        K(f"Dòng cắt thiết bị {kc} ≥ 31,5 kA", t.icat_cao, 31.5, t.icat_cao >= 31.5, "kA", "Thông tư 05/2025/TT-BCT Điều 12")
    else:
        K(f"Dòng ngắn mạch {kc} ≤ 50 kA", t.in_cao, 50, t.in_cao <= 50, "kA", "QCVN 26:2025/BCT Bảng 1.15")
    if t.udm_ha <= 24:
        K(f"Dòng cắt thiết bị {kh} ≥ 25 kA", t.icat_ha, 25, t.icat_ha >= 25, "kA", "Thông tư 05/2025/TT-BCT Điều 12")

    # 2. tự dùng
    ptd = qtd = ptd_sc = qtd_sc = 0.0
    bang_td = []
    for x in t.phu_tai:
        p1 = x.p_kw * x.n * x.kdt / x.eta if x.eta > 0 else 0.0
        q1 = p1 * math.tan(math.acos(min(1.0, x.cos))) if x.cos > 0 else 0.0
        if not x.sua_chua:
            ptd += p1
            qtd += q1
        ptd_sc += p1
        qtd_sc += q1
        bang_td.append({"ten": x.ten, "P_kW": round(p1, 2), "Q_kVAr": round(q1, 2), "sua_chua": x.sua_chua})
    std, std_sc = math.hypot(ptd, qtd), math.hypot(ptd_sc, qtd_sc)
    std_yc = max(std, std_sc / 1.2)
    g = "2. Tự dùng"
    M(g, "Công suất tự dùng thường xuyên P / Q", f"{ptd:.1f} kW / {qtd:.1f} kVAr")
    M(g, "S thường xuyên", std, "kVA", 1)
    M(g, "S khi sửa chữa (cho phép quá tải 20%)", std_sc, "kVA", 1)
    M(g, "S máy biến áp tự dùng yêu cầu", std_yc, "kVA", 1)
    K("Máy biến áp tự dùng ≥ yêu cầu", t.s_td, round(std_yc, 1), t.s_td >= std_yc, "kVA")

    # 3. ắc quy
    u_max, u85 = 1.1 * t.udc, 0.85 * t.udc
    n_aq = int(math.floor((u_max + 1) / (1.01 * 1.45)))
    uz_min = (0.8 * t.udc + 2.2) / n_aq if n_aq else 0.0
    i1, i2 = t.p1_dc / u85, t.p2_dc / u85
    t_phong = 18000 * i1 / (i1 + i2) if i1 + i2 > 0 else 0.0
    c1, c2 = 100 * i1 / t.kf1, 100 * i2 / t.kf2
    c_yc = c1 + c2
    i_nap = i1 + 0.2 * t.c_chon
    g = "3. Ắc quy"
    M(g, "Số bình ắc quy NiCd (nạp 1,45 V/bình)", n_aq, "bình")
    M(g, "Điện áp bình nhỏ nhất cuối phóng", uz_min, "V", 3)
    M(g, "Dòng phóng dài hạn I1 / ngắn hạn I2", f"{i1:.2f} A / {i2:.2f} A")
    M(g, "Thời gian phóng tương đương", t_phong, "s", 0)
    M(g, "Dung lượng yêu cầu C1 + C2", c_yc, "Ah", 1)
    M(g, "Dòng tủ nạp", i_nap, "A", 1)
    K("Dung lượng ắc quy ≥ yêu cầu", t.c_chon, round(c_yc, 1), t.c_chon >= c_yc, "Ah")

    # 4. chống sét van
    uc_c = uc_csv(t.um_cao, 1.31)
    uc_h = t.um_ha if t.ha_cach_ly else uc_csv(t.um_ha, 1.28)
    g = "4. Chống sét van"
    M(g, f"Uc yêu cầu phía {kc}", uc_c, "kV", 1)
    M(g, f"Uc yêu cầu phía {kh}", uc_h, "kV", 1)
    K(f"Ur chống sét van {kc} ≥ 1,25·Uc", t.ur_cao, round(1.25 * uc_c, 1), t.ur_cao >= 1.25 * uc_c, "kV")
    K(f"Ur chống sét van {kh} ≥ 1,25·Uc", t.ur_ha, round(1.25 * uc_h, 1), t.ur_ha >= 1.25 * uc_h, "kV")

    # 5. cáp trung áp lộ tổng
    icp_cap = t.n_cap * t.i_cap * t.f1 * t.f2
    f_nhiet = in_ha * math.sqrt(t.t_cap) / 0.141
    g = f"5. Cáp {kh} lộ tổng"
    M(g, "Dòng cho phép n·I·f1·f2", icp_cap, "A", 0)
    M(g, "Tiết diện ổn định nhiệt In·√t/0,141", f_nhiet, "mm²", 1)
    K(f"Cáp {kh}: dòng cho phép ≥ dòng định mức MBA", round(icp_cap, 0), round(ih, 0), icp_cap >= ih, "A")
    K(f"Cáp {kh}: tổng tiết diện ≥ ổn định nhiệt", t.n_cap * t.f_cap, round(f_nhiet, 1), t.n_cap * t.f_cap >= f_nhiet, "mm²")

    # 6. thanh cái
    g = f"6. Thanh cái {kc}"
    ilv = max(icqt, t.ilv_max)
    if t.tc_mem:
        In = max(t.in_cao, t.icd)
        icp = t.i_ong * t.k_tc
        f_min = math.sqrt(In * In * 1e6 * 0.15) / 79
        h_tc = t.p_tc * t.l_ong ** 2 / (8 * t.vong_tc)
        ixk = math.sqrt(2) * 1.8 * t.in_cao
        M(g, "Dòng cho phép dây mềm I·k", icp, "A", 0)
        M(g, "Tiết diện ổn định nhiệt (Bn = I²·0,15 s, C = 79)", f_min, "mm²", 1)
        M(g, "Lực căng ngang theo độ võng p·l²/(8f)", h_tc, "kG", 1)
        M(g, "Dòng xung kích", ixk, "kA", 1)
        K("Thanh cái mềm: dòng cho phép ≥ dòng làm việc", round(icp, 0), round(ilv, 0), icp >= ilv, "A")
        K("Thanh cái mềm: tiết diện ≥ ổn định nhiệt", t.f_tc, round(f_min, 1), t.f_tc >= f_min, "mm²")
        K("Dòng xung kích < 50 kA (lớn hơn phải tính theo IEC 60865)", round(ixk, 1), 50, ixk < 50, "kA")
    else:
        D, d, l = t.d_ong / 10, t.d_trong / 10, t.l_ong * 100  # cm
        J4 = D ** 4 - d ** 4
        J, W = 0.049 * J4, 0.098 * J4 / D
        m = math.pi / 4 * (D * D - d * d) * 2.7e-3 * 100  # kg/m
        q = m * 9.81 / 100  # N/cm
        f_vong = q * l ** 4 / (185 * 7e6 * J)
        sig_t = 0.125 * q * l * l / W / 100
        ixk = math.sqrt(2) * 1.8 * t.in_cao
        f_dien = 1.76e-2 * t.l_ong / t.a_pha * ixk * ixk
        sig_d = 0.125 * f_dien * 9.81 * l / W / 100
        icp = 0.95 * 0.82 * t.i_ong
        in_ong = t.in_cao * math.sqrt((220 - sig_t) / sig_d) if sig_t < 220 and sig_d > 0 else 0.0
        M(g, "Mômen quán tính J / mômen chống uốn W", f"{J:.2f} cm⁴ / {W:.2f} cm³")
        M(g, "Khối lượng ống", m, "kg/m", 3)
        M(g, "Độ võng do trọng lượng", f_vong, "cm", 3)
        M(g, "Ứng suất tĩnh", sig_t, "N/mm²", 2)
        M(g, "Dòng xung kích ixk = √2·1,8·In", ixk, "kA", 2)
        M(g, "Lực điện động", f_dien, "kG", 1)
        M(g, "Ứng suất động", sig_d, "N/mm²", 2)
        M(g, "Dòng cho phép 0,95·0,82·I", icp, "A", 0)
        M(g, "Dòng ngắn mạch lớn nhất ống chịu được (σ tổng ≤ 220)", in_ong, "kA", 1)
        K("Thanh cái ống: ứng suất tĩnh ≤ 160 N/mm²", round(sig_t, 2), 160, sig_t <= 160, "N/mm²")
        K("Thanh cái ống: ứng suất tổng ≤ 220 N/mm²", round(sig_t + sig_d, 2), 220, sig_t + sig_d <= 220, "N/mm²")
        K("Thanh cái ống: dòng cho phép ≥ dòng làm việc", round(icp, 0), round(ilv, 0), icp >= ilv, "A")
        if t.udm_cao <= 132:
            K("Khoảng cách pha - pha thanh cái ≥ 1100 mm", round((t.a_pha - t.d_ong / 1000) * 1000, 0), 1100,
              t.a_pha - t.d_ong / 1000 >= 1.1 - 1e-9, "mm")

    # 7. nối đất IEEE 80
    nx = round(t.lx / t.buoc_luoi) + 1
    ny = round(t.ly / t.buoc_luoi) + 1
    Lc = nx * t.ly + ny * t.lx
    Lr = t.so_coc * t.l_coc
    Lp = 2 * (t.lx + t.ly)
    A = t.lx * t.ly
    N = 2 * Lc / Lp * math.sqrt(Lp / (4 * math.sqrt(A)))
    h, Dg, dg, LT, rho = t.h_luoi, t.buoc_luoi, t.d_luoi / 1000, Lc + Lr, t.rho
    Rg = rho * (1 / LT + 1 / math.sqrt(20 * A) * (1 + 1 / (1 + h * math.sqrt(20 / A))))
    Rtd = Rg * t.r_ngoai / (Rg + t.r_ngoai) if t.r_ngoai > 0 else Rg
    Cs = 1 - 0.09 * (1 - rho / t.rho_s) / (2 * t.hs + 0.09)
    kt = 0.116 / math.sqrt(t.ts)
    Et_cp, Es_cp = (1000 + 1.5 * Cs * t.rho_s) * kt, (1000 + 6 * Cs * t.rho_s) * kt
    kii = 1 if Lr > 0 else 1 / (2 * N) ** (2 / N)
    khh = math.sqrt(1 + h)
    Km = 1 / (2 * math.pi) * (math.log(Dg * Dg / (16 * h * dg) + (Dg + 2 * h) ** 2 / (8 * Dg * dg) - h / (4 * dg))
                              + kii / khh * math.log(8 / (math.pi * (2 * N - 1))))
    Ki = 0.644 + 0.148 * N
    Ks = 1 / math.pi * (1 / (2 * h) + 1 / (Dg + h) + 1 / Dg * (1 - 0.5 ** (N - 2)))
    Ig = t.icd * 1000 * t.sf * (t.r_ngoai / (Rg + t.r_ngoai) if t.r_ngoai > 0 else 1)
    LM = Lc + (1.55 + 1.22 * t.l_coc / math.hypot(t.lx, t.ly)) * Lr if Lr > 0 else Lc
    LS = 0.75 * Lc + 0.85 * Lr
    Em, Es = rho * Km * Ki * Ig / LM, rho * Ks * Ki * Ig / LS
    gpr = Ig * Rg
    cu = (t.vat_lieu_luoi or "").upper().startswith("D")
    ar, k0, rr, tcap, tm = (0.00393, 234, 1.72, 3.42, 1083) if cu else (0.0016, 605, 15.9, 3.28, 400)
    f_min = t.icd / math.sqrt(tcap * 1e-4 / (t.ts * ar * rr) * math.log((k0 + tm) / (k0 + 40)))
    f_day = math.pi * t.d_luoi ** 2 / 4
    r_yc = t.r_yeu_cau if t.r_yeu_cau > 0 else r_tram_qc(rho)
    dat_r = Rtd <= r_yc
    dat_et = Em <= Et_cp or gpr <= Et_cp
    dat_es = Es <= Es_cp or gpr <= Et_cp
    theo_u = False
    if not dat_r and rho > 500 and dat_et and dat_es:
        dat_r, theo_u = True, True
    g = "7. Nối đất trạm (IEEE Std 80-2000)"
    M(g, "Số thanh lưới theo hai phương", f"{nx:g} × {ny:g}")
    M(g, "Tổng chiều dài thanh Lc / cọc Lr", f"{Lc:.0f} m / {Lr:.0f} m")
    M(g, "Hệ số hình dạng n", N, "", 3)
    M(g, "Điện trở lưới Rg", Rg, "Ω", 3)
    if t.r_ngoai > 0:
        M(g, "Điện trở tương đương khi có lưới ngoài song song", Rtd, "Ω", 3)
    M(g, "Hệ số Km / Ks / Ki", f"{Km:.3f} / {Ks:.3f} / {Ki:.3f}")
    M(g, "Dòng vào lưới Ig", Ig, "A", 0)
    M(g, "Điện thế đất GPR", gpr, "V", 0)
    M(g, "Điện áp tiếp xúc lưới Em / cho phép", f"{Em:.0f} V / {Et_cp:.0f} V")
    M(g, "Điện áp bước Es / cho phép", f"{Es:.0f} V / {Es_cp:.0f} V")
    M(g, "Tiết diện dây lưới yêu cầu ổn định nhiệt", f_min, "mm²", 1)
    K("Điện trở nối đất trạm ≤ yêu cầu" + (" (ρ > 500 Ω·m, nghiệm thu theo điện áp tiếp xúc, bước)" if theo_u else ""),
      round(Rtd, 3), round(r_yc, 3), dat_r, "Ω", "QCVN 26:2025/BCT 1.7.4")
    if t.r_yeu_cau > 0:
        K("Điện trở yêu cầu đang nhập ≤ trị số quy chuẩn", t.r_yeu_cau, r_tram_qc(rho), t.r_yeu_cau <= r_tram_qc(rho) + 1e-9, "Ω",
          "QCVN 26:2025/BCT 1.7.4")
    K("Điện áp tiếp xúc ≤ cho phép", round(Em, 0), round(Et_cp, 0), dat_et, "V", "IEEE Std 80-2000")
    K("Điện áp bước ≤ cho phép", round(Es, 0), round(Es_cp, 0), dat_es, "V", "IEEE Std 80-2000")
    K(f"Tiết diện dây lưới D{t.d_luoi:g} ≥ ổn định nhiệt", round(f_day, 1), round(f_min, 1), f_day >= f_min, "mm²", "IEEE Std 80 Bảng 1")

    # 8. chống sét đánh thẳng
    if t.kims:
        for hx in sorted(v for v in t.do_cao_bao_ve if v > 0):
            bd = ban_do_bao_ve(t, hx, buoc_bao_ve)
            r.bao_ve.append(bd)
            K(f"Mặt bằng trạm được kim bảo vệ ở độ cao {hx:g} m", round(bd["ty_le"], 1), 100, bd["ty_le"] >= 99.95, "%")
        g = "8. Kim thu sét"
        for k in t.kims:
            M(g, f"{k.ten} (h = {k.h:g} m): bán kính bảo vệ tại " + ", ".join(f"{hx:g} m" for hx in t.do_cao_bao_ve),
              " / ".join(f"{rx(k.h, hx):.1f}" for hx in t.do_cao_bao_ve), "m")

    # 9. bể dầu
    M("9. Bể dầu sự cố", "Thể tích dầu MBA G/0,89", t.g_dau_t / 0.89, "m³", 2)
    r.muc_tu_dung = bang_td  # type: ignore[attr-defined]
    r.gia_dinh = [
        "Phần trạm chuyển từ phần mềm DZTBA110 v2.3 (SubCalc.cs, Tram220.cs), giữ nguyên công thức; chưa kiểm tra khoảng cách "
        "an toàn theo bố trí ngăn lộ, chưa đếm thiết bị, chưa kiểm tra tỷ số CT từng ngăn, chưa vẽ mặt bằng.",
        "Thanh cái ống: vật liệu nhôm 2,7 g/cm³, E = 7·10⁶ N/cm²; tính ứng suất sơ bộ, khi dòng xung kích lớn phải tính theo IEC 60865.",
        "Ắc quy NiCd: điện áp nạp 1,45 V/bình, hệ số 1,01, thời gian phóng 5 h; hệ số dòng phóng Kf1, Kf2 lấy theo catalogue.",
        "Chống sét van: hệ số chạm đất 1,4; khả năng chịu quá áp tạm thời T = 1,31 (phía cao), 1,28 (phía hạ).",
        "Vùng bảo vệ kim thu sét theo phương pháp của phần mềm gốc (rx = 1,5h(1 − hx/0,8h)·p khi hx ≤ 2h/3), lưới tính "
        f"{buoc_bao_ve:g} m.",
    ]
    return r


def tu_dict(d: dict) -> Tram:
    """Tạo ``Tram`` từ dict (JSON của trang web hoặc TOML)."""
    d = dict(d)
    pt = [PhuTai(**p) for p in d.pop("phu_tai", [])]
    km = [Kim(**k) for k in d.pop("kims", [])]
    dc = d.pop("do_cao_bao_ve", None)
    if isinstance(dc, str):
        dc = [float(x.replace(",", ".")) for x in dc.split(";") if x.strip()]
    known = set(Tram.__dataclass_fields__)
    t = Tram(**{k: v for k, v in d.items() if k in known})
    t.phu_tai, t.kims = pt, km
    if dc is not None:
        t.do_cao_bao_ve = [float(x) for x in dc]
    return t


def mau_110kv() -> Tram:
    """Số liệu trạm 110 kV mẫu của phần mềm DZTBA110 (số liệu tham khảo, không phải dự án thật)."""
    t = Tram(ten="TBA 110kV mẫu", udm_cao=110, udm_ha=22)
    t.phu_tai = [
        PhuTai("Quạt mát và bộ điều áp máy biến áp", 1.5, 8, 0.85, 0.8, 1),
        PhuTai("Tủ nạp ắc quy", 15, 1, 0.9, 0.85, 1),
        PhuTai("Chiếu sáng trong nhà và ngoài trời", 10, 1, 1, 0.9, 0.8),
        PhuTai("Điều hòa, thông gió nhà điều khiển", 2.5, 6, 0.85, 0.85, 0.7),
        PhuTai("Sấy tủ, động cơ truyền động", 6, 1, 0.9, 0.85, 0.6),
        PhuTai("Bơm nước sinh hoạt", 2.2, 1, 0.85, 0.8, 0.5),
        PhuTai("Máy lọc dầu khi sửa chữa", 60, 1, 0.9, 0.85, 1, True),
    ]
    t.kims = [Kim("K1", 5, 5, 26), Kim("K2", 35, 5, 26), Kim("K3", 60, 5, 26),
              Kim("K4", 5, 45, 26), Kim("K5", 35, 45, 26), Kim("K6", 60, 45, 26)]
    return t


def tram_dict(t: Tram) -> dict:
    return asdict(t)
