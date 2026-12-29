"""Quy trình thiết kế tự động một đường dây trên không.

1. Chọn dây dẫn (điện) -> 2. Cách điện -> 3. Cơ lý dây sơ bộ -> 4. Rải cột tự động trên trắc dọc
-> 5. Tính lại cơ lý theo khoảng cột đại biểu từng khoảng néo, nâng cột nếu thiếu khoảng cách
-> 6. Kiểm tra cột, dây chống sét, khoảng cách pha, nối đất -> 7. Tổng hợp khối lượng.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import electrical as EL
from . import grounding as GR
from . import insulation as INS
from . import mechanical as ME
from . import route as RT
from . import tables as T


# ----------------------------------------------------------------- cấu hình
@dataclass
class DesignConfig:
    name: str = "Đường dây"
    kv: float = 110
    circuits: int = 1
    conductor: str = "auto"
    bundle: int = 1
    bundle_spacing_m: float = 0.4
    ground_wire: str | None = None
    ground_wire_2: str | None = None  # dây chống sét thứ 2 (nếu cột có 2 dây)
    insulator: str | None = None
    insulator_pin: str | None = None
    string_length_m: float = 0.0  # chiều dài chuỗi cách điện đỡ nhập tay (0 = tự tính)
    pollution: str = "trung_binh"
    # phụ tải
    p_mw: float = 10.0
    cos_phi: float = 0.9
    tmax_h: float = 4000.0
    du_allow_pct: float = 5.0
    night_peak: bool = False
    length_km: float | None = None
    # khí hậu
    climate: ME.Climate = field(default_factory=ME.Climate)
    high_lightning: bool = False
    # ngắn mạch
    ik1_ka: float = 10.0
    t_sc_s: float = 0.5
    gw_share: float = 1.0  # tỉ lệ dòng ngắn mạch 1 pha đi qua 1 dây chống sét (GIẢ ĐỊNH người dùng nhập)
    # nối đất
    rho_ohm_m: float = 100.0
    populated: bool = True
    # thiết kế
    design_span_m: float | None = None
    min_span_m: float = 50.0
    max_span_m: float | None = None  # giới hạn khoảng cột khi rải (ngoài giới hạn của từng loại cột)
    step_m: float = 5.0
    clearance_margin_m: float = 0.5  # dự phòng sai số khảo sát, dão dây (GIẢ ĐỊNH)
    max_section_m: float | None = None
    use_note1_50pct: bool = False
    gw_sag_ratio: float = 0.9  # độ võng DCS / độ võng dây dẫn ở Ttb khi căng dây (GIẢ ĐỊNH, ≤ 1 theo 2.3.3.13.1e)
    cost_exponent: float = 1.5  # chi phí cột ~ H^k khi so sánh phương án rải cột (GIẢ ĐỊNH)
    towers_dir: str | None = None
    suspension_types: list[str] | None = None
    tension_types: list[str] | None = None
    t_check_extra: float | None = None  # nhiệt độ dây kiểm tra võng lớn nhất (nếu khác Tmax không khí)


def _defaults(cfg: DesignConfig) -> None:
    if cfg.insulator is None:
        cfg.insulator = "U160BS" if cfg.kv >= 500 else ("U120B" if cfg.kv >= 220 else "U70BL")
    if cfg.insulator_pin is None:
        cfg.insulator_pin = "PIN-24" if cfg.kv <= 22 else "PIN-38"
    if cfg.ground_wire is None and cfg.kv >= 110:
        cfg.ground_wire = "OPGW-120" if cfg.kv >= 500 else "OPGW-70"
    if cfg.design_span_m is None:
        cfg.design_span_m = {22: 100, 35: 130, 110: 300, 220: 380, 500: 450}.get(int(cfg.kv), 300)
    if cfg.max_section_m is None:
        cfg.max_section_m = 2000.0 if cfg.kv <= 35 else 5000.0


# ----------------------------------------------------------------- kết quả
@dataclass
class TowerPos:
    name: str
    station: float
    ground: float
    ttype: T.TowerType
    angle: float = 0.0
    side: str = ""
    route_point: str | None = None
    warnings: list[str] = field(default_factory=list)
    wind_span: float = 0.0
    weight_span: float = 0.0
    swing_deg: float | None = None
    checks: list[dict] = field(default_factory=list)

    @property
    def is_tension(self) -> bool:
        return not self.ttype.is_suspension


@dataclass
class Section:
    index: int
    start: int  # chỉ số cột
    end: int
    spans: list[float]
    ruling: float
    mech: ME.MechResult | None = None
    mech_gw: ME.MechResult | None = None
    stringing: list[dict] = field(default_factory=list)
    vibration: dict | None = None


@dataclass
class DesignResult:
    cfg: DesignConfig
    electrical: EL.ElectricalResult
    insulation: INS.InsulationResult
    conductor: T.Wire
    ground_wire: T.Wire | None
    mech_design: ME.MechResult
    towers: list[TowerPos] = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)
    spans: list[dict] = field(default_factory=list)
    checks: list[dict] = field(default_factory=list)
    grounding: GR.GroundingResult | None = None
    quantities: dict = field(default_factory=dict)
    route_points: list = field(default_factory=list)
    profile: RT.Profile | None = None
    crossings: list = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(c["ok"] for c in self.all_checks())

    def all_checks(self) -> list[dict]:
        out = list(self.electrical.checks) + list(self.checks)
        for t in self.towers:
            out += t.checks
        return out


# ----------------------------------------------------------------- tiện ích cột
class TowerKit:
    def __init__(self, cfg: DesignConfig, lam: float):
        self.cfg = cfg
        self.lam = lam
        cat = [t for t in T.tower_catalog(cfg.towers_dir) if abs(t.kv - cfg.kv) < 0.5 and t.circuits == cfg.circuits]
        if not cat:
            raise ValueError(f"towers.csv không có cột {cfg.kv:g} kV {cfg.circuits} mạch")
        susp = [t for t in cat if t.is_suspension]
        ten = [t for t in cat if not t.is_suspension]
        if cfg.suspension_types:
            susp = [t for t in susp if t.code in cfg.suspension_types]
        if cfg.tension_types:
            ten = [t for t in ten if t.code in cfg.tension_types]
        self.susp = sorted(susp, key=lambda t: t.lowest_phase)
        self.tension = ten
        if not self.susp or not self.tension:
            raise ValueError("Thiếu cột đỡ hoặc cột néo phù hợp trong danh mục")

    def low_off(self, t: T.TowerType) -> float:
        """Độ cao dây dẫn thấp nhất tại điểm treo so với mặt đất."""
        drop = self.lam if (t.is_suspension and t.insulation == "treo") else 0.0
        return t.lowest_phase - drop

    def top_off(self, t: T.TowerType) -> float:
        drop = self.lam if (t.is_suspension and t.insulation == "treo") else 0.0
        return max(y for _, y in t.phases) - drop

    def tension_for(self, angle: float, terminal: bool) -> T.TowerType:
        ok = [t for t in self.tension if t.min_angle - 1e-6 <= angle <= t.max_angle + 1e-6]
        if terminal:
            cu = [t for t in self.tension if t.function == "cuoi"]
            ok = cu or ok
        if not ok:
            ok = sorted(self.tension, key=lambda t: -t.max_angle)[:1]
        return sorted(ok, key=lambda t: (t.max_angle, t.lowest_phase))[0]

    def cost(self, t: T.TowerType) -> float:
        """Chi phí tương đối của cột ~ H^1,5 (GIẢ ĐỊNH để so sánh phương án rải cột)."""
        return t.height_total ** self.cfg.cost_exponent

    @property
    def max_span(self) -> float:
        m = max(t.max_wind_span for t in self.susp)
        return min(m, self.cfg.max_span_m) if self.cfg.max_span_m else m

    def next_higher(self, t: T.TowerType) -> T.TowerType | None:
        if not t.is_suspension:
            return None
        hs = [s for s in self.susp if s.lowest_phase > t.lowest_phase + 1e-6]
        return hs[0] if hs else None


# ----------------------------------------------------------------- rải cột
def _check_state(m: ME.MechResult, cfg: DesignConfig) -> str:
    """Trạng thái võng lớn nhất để kiểm tra khoảng cách (Tmax hoặc băng, hoặc nhiệt độ dây người dùng chọn)."""
    names = ["Tmax"] + (["Băng"] if "Băng" in m.sag else []) + (["Tdây"] if "Tdây" in m.sag else [])
    return max(names, key=lambda n: m.sag[n])


def _gamma_for(m: ME.MechResult, state: str) -> float:
    if state == "Băng":
        return m.loads.gamma1 + m.loads.gamma_ice
    return m.loads.gamma1


def spot_section(sA: float, tA: T.TowerType, sB: float, tB: T.TowerType, prof: RT.Profile, crossings,
                 kit: TowerKit, cfg: DesignConfig, m0: ME.MechResult, state: str) -> list[tuple[float, T.TowerType, str]]:
    """Rải cột đỡ tham lam: mỗi bước chọn vị trí xa nhất và cột thấp nhất thỏa khoảng cách an toàn
    và khoảng cột trọng lượng của cột đỡ phía trước (0 < l_tl ≤ giới hạn của cột, tính ở Tmin)."""
    kv = cfg.kv
    margin = cfg.clearance_margin_m
    sigma, gamma = m0.sigma[state], _gamma_for(m0, state)
    sig_min, g1 = m0.sigma["Tmin"], m0.loads.gamma1
    out = []
    cur_s, cur_t = sA, tA
    prev = None  # (s, y) của cột trước cột hiện tại
    forb = _forbidden_zones(crossings)
    lmax = min(kit.max_span, max(t.max_wind_span for t in [tA, tB]))
    lmin = cfg.min_span_m

    def ok_span(s1, y1, s2, y2):
        return RT.check_span(s1, y1, s2, y2, sigma, gamma, prof, crossings, kv).min_margin >= margin

    def ok_weight(cur_y, s2, y2):
        if prev is None or not cur_t.is_suspension:
            return True
        lp = cur_s - prev[0]
        a_prev = RT.low_point_from_start(lp, cur_y - prev[1], sig_min, g1)
        ln = s2 - cur_s
        a_new = RT.low_point_from_start(ln, y2 - cur_y, sig_min, g1)
        ws = (lp - a_prev) + a_new
        return 0 < ws <= cur_t.max_weight_span and (lp + ln) / 2 <= cur_t.max_wind_span

    banned: set[tuple[float, str]] = set()
    history: list[tuple] = []  # (prev, cur_s, cur_t) để quay lui
    backtracks = 0
    guard = 0
    while guard < 5000:
        guard += 1
        cur_y = prof.ground(cur_s) + kit.low_off(cur_t)
        yB = prof.ground(sB) + kit.low_off(tB)
        if sB - cur_s <= lmax and ok_span(cur_s, cur_y, sB, yB) and ok_weight(cur_y, sB, yB):
            break
        placed = None
        for relax in (False, True):  # lần 2: bỏ ràng buộc khoảng cột trọng lượng
            if relax and out and backtracks < 300:
                break  # thử quay lui trước khi nới ràng buộc
            # với mỗi loại cột: vị trí xa nhất đạt yêu cầu; chọn phương án có (chiều dài khoảng cột / chi phí cột) lớn nhất
            best = None
            for t in kit.susp:
                s = min(cur_s + min(lmax, t.max_wind_span), sB - lmin)
                while s >= cur_s + lmin - 1e-6:
                    if not prof.forbidden(s) and not _in_zones(s, forb) and (round(s, 3), t.code) not in banned:
                        y = prof.ground(s) + kit.low_off(t)
                        if ok_span(cur_s, cur_y, s, y) and (relax or ok_weight(cur_y, s, y)):
                            score = (s - cur_s) / kit.cost(t)
                            if best is None or score > best[0] + 1e-9:
                                best = (score, s, t)
                            break
                    s -= cfg.step_m
            if best:
                placed = (best[1], best[2], "" if not relax else "Khoảng cột trọng lượng vượt giới hạn - kiểm tra lại")
                break
        if not placed and out and backtracks < 300:
            # quay lui: cấm vị trí/cột hiện tại và chọn lại từ cột trước
            backtracks += 1
            banned.add((round(cur_s, 3), cur_t.code))
            out.pop()
            prev, cur_s, cur_t = history.pop()
            continue
        if not placed:
            # không tìm được: đặt cột cao nhất ở giữa đoạn còn lại, ghi cảnh báo
            s = cur_s + max(lmin, min(lmax, (sB - cur_s) / 2))
            if sB - s < lmin:
                break
            placed = (s, kit.susp[-1], "Không tìm được vị trí đạt khoảng cách - cần xử lý thủ công")
        out.append(placed)
        history.append((prev, cur_s, cur_t))
        prev = (cur_s, cur_y)
        cur_s, cur_t = placed[0], placed[1]
    return out


def _forbidden_zones(crossings) -> list[tuple[float, float]]:
    return [(c.station - c.width / 2, c.station + c.width / 2) for c in crossings if c.width > 0]


def _in_zones(s: float, zones) -> bool:
    return any(a <= s <= b for a, b in zones)


# ----------------------------------------------------------------- quy trình chính
def run(cfg: DesignConfig, route_points: list[RT.RoutePoint] | None = None, profile: RT.Profile | None = None,
        crossings: list[RT.Crossing] | None = None, fixed_towers: list[dict] | None = None) -> DesignResult:
    """Thiết kế đường dây. ``fixed_towers`` (danh sách {ten, ly_trinh, loai}) = không rải cột, chỉ kiểm tra
    các vị trí cột cho sẵn, ví dụ lấy từ bản vẽ AutoCAD qua cầu nối DZTWEB."""
    _defaults(cfg)
    crossings = crossings or []
    assumptions = [
        "Mô đun đàn hồi E và hệ số giãn nở α của dây ACSR lấy theo tỉ số nhôm/thép (acsr_elastic.csv) - giả định.",
        "Thông số dây chống sét/OPGW, bát cách điện, danh mục cột (tên, khoảng cột cho phép, góc, cánh xà) "
        "là giả định tham khảo, phải thay bằng số liệu dự án.",
        "Áp lực gió W0 theo vùng gió (wind_zones.csv) và hệ số k(ze) theo công thức TCVN 2737:1995 - phải đối chiếu "
        "QCVN 02:2022/BXD và TCVN 2737:2023.",
        f"Dự phòng khoảng cách an toàn khi rải cột: {cfg.clearance_margin_m} m (sai số khảo sát, dão dây) - giả định.",
    ]
    # 1. điện
    if cfg.length_km is None:
        if route_points:
            cfg.length_km = route_points[-1].station / 1000.0
        elif profile:
            cfg.length_km = profile.length / 1000.0
        else:
            cfg.length_km = 1.0
    load = EL.LoadInput(kv=cfg.kv, p_mw=cfg.p_mw, cos_phi=cfg.cos_phi, circuits=cfg.circuits, bundle=cfg.bundle,
                        length_km=cfg.length_km, tmax_h=cfg.tmax_h, night_peak=cfg.night_peak,
                        du_allow_pct=cfg.du_allow_pct, bundle_spacing_m=cfg.bundle_spacing_m)
    # 2. cách điện (cần λ cho cột) & cột
    ins = T.get_insulator(cfg.insulator)
    insr = INS.insulator_count(cfg.kv, ins, cfg.pollution, cfg.climate.altitude_m)
    if cfg.string_length_m:
        insr.string_length_m = cfg.string_length_m
        insr.notes.append(f"Chiều dài chuỗi λ = {cfg.string_length_m:g} m theo số liệu nhập.")
    kit = TowerKit(cfg, insr.string_length_m)
    load.dtb_m = EL.dtb_from_phases(kit.susp[0].phases) or None
    elec = EL.select_conductor(load, cfg.conductor)
    cond = T.get_conductor(elec.conductor)
    gw = T.get_ground_wire(cfg.ground_wire, cfg.towers_dir) if cfg.ground_wire else None
    # 3. cơ lý sơ bộ
    h_att = sum(y for _, y in kit.susp[0].phases) / len(kit.susp[0].phases) - insr.string_length_m
    extra = [("Tdây", cfg.t_check_extra)] if cfg.t_check_extra is not None else None

    def mech_for(span: float, h_avg: float) -> ME.MechResult:
        m0 = ME.solve_wire(cond, span, max(h_avg, 5.0), cfg.climate, cfg.kv, cfg.use_note1_50pct, extra)
        h_eq = h_avg - 2.0 / 3.0 * m0.sag["Tmax"]  # 2.3.2.9.5
        return ME.solve_wire(cond, span, max(h_eq, 5.0), cfg.climate, cfg.kv, cfg.use_note1_50pct, extra)

    mech0 = mech_for(cfg.design_span_m, h_att)
    res = DesignResult(cfg, elec, insr, cond, gw, mech0, route_points=route_points or [], profile=profile,
                       crossings=crossings, assumptions=assumptions)

    if profile is None:
        _single_span_checks(res, kit)
    elif fixed_towers:
        _fixed_design(res, kit, mech_for, h_att, fixed_towers)
    else:
        _route_design(res, kit, mech_for, h_att)

    # dây chống sét: ổn định nhiệt
    if gw:
        res.checks.append(EL.ground_wire_thermal(gw, cfg.ik1_ka * cfg.gw_share, cfg.t_sc_s))
    elif T.voltage_level(cfg.kv)["gw_required"]:
        res.checks.append({"hang_muc": "Dây chống sét toàn tuyến", "gia_tri": "không có", "gioi_han": "bắt buộc",
                           "don_vi": "", "ok": False, "can_cu": "QCVN 26:2025 2.3.3.13.1a"})
    # nối đất
    h_max = max((t.ttype.height_total for t in res.towers), default=kit.susp[0].height_total)
    res.grounding = GR.design(cfg.rho_ohm_m, cfg.kv, h_max, gw is not None, cfg.populated)
    res.checks.append({"hang_muc": f"Điện trở nối đất cột (ρ={cfg.rho_ohm_m:g} Ω·m, {res.grounding.n_radials} tia × "
                                   f"{res.grounding.radial_length:g} m)", "gia_tri": res.grounding.r_calc,
                       "gioi_han": round(res.grounding.r_limit, 2), "don_vi": "Ω", "ok": res.grounding.ok,
                       "can_cu": "QCVN 26:2025 1.7.3.3.3, " + res.grounding.note})
    _quantities(res, kit)
    return res


def _single_span_checks(res: DesignResult, kit: TowerKit) -> None:
    """Không có trắc dọc: phân tích một khoảng cột thiết kế trên địa hình bằng phẳng."""
    cfg = res.cfg
    m = res.mech_design
    res.checks += m.checks
    st = _check_state(m, cfg)
    sag = m.sag[st]
    for t in kit.susp:
        need, _ = T.clearance_rule("dat_co_gioi", cfg.kv)
        clear = kit.low_off(t) - sag
        res.checks.append({"hang_muc": f"Khoảng cách đất khoảng cột {cfg.design_span_m:g} m - cột {t.code}",
                           "gia_tri": round(clear, 2), "gioi_han": need, "don_vi": "m", "ok": clear >= need,
                           "can_cu": "QCVN 26:2025 Bảng 2.33 (địa hình bằng phẳng)"})
    res.checks += INS.check_tower_geometry(kit.susp[0], cfg.kv, m.sag["Tmax"], res.insulation.string_length_m)
    sec = Section(1, 0, 0, [cfg.design_span_m], cfg.design_span_m, m)
    sec.stringing = ME.stringing_table(res.conductor, m, [cfg.design_span_m], 0, 45, 5)
    res.sections.append(sec)


def _route_design(res: DesignResult, kit: TowerKit, mech_for, h_att: float) -> None:
    cfg = res.cfg
    prof = res.profile
    pts = res.route_points or [RT.RoutePoint("Đầu", 0, 0, 0.0), RT.RoutePoint("Cuối", prof.length, 0, prof.length)]
    # điểm néo: điểm góc + néo thẳng chia khoảng néo quá dài
    anchors = []
    for i, p in enumerate(pts):
        terminal = i in (0, len(pts) - 1)
        anchors.append((p.station, kit.tension_for(p.angle_deg, terminal), p))
    full = []
    for i, a in enumerate(anchors):
        full.append(a)
        if i + 1 < len(anchors):
            L = anchors[i + 1][0] - a[0]
            k = math.ceil(L / cfg.max_section_m - 1e-9)
            for j in range(1, k):
                s = a[0] + L * j / k
                full.append((s, kit.tension_for(0, False), None))
    # rải cột từng khoảng néo với σ theo khoảng cột thiết kế
    m0 = res.mech_design
    st = _check_state(m0, cfg)
    towers: list[TowerPos] = []
    for i, (s, t, p) in enumerate(full):
        tp = TowerPos("", s, prof.ground(s), t, p.angle_deg if p else 0.0, p.side if p else "", p.name if p else None)
        towers.append(tp)
        if i + 1 < len(full):
            sB, tB, _ = full[i + 1]
            for (ss, tt, warn) in spot_section(s, t, sB, tB, prof, res.crossings, kit, cfg, m0, st):
                tw = TowerPos("", ss, prof.ground(ss), tt)
                if warn:
                    tw.warnings.append(warn)
                towers.append(tw)
    # tính lại theo khoảng cột đại biểu và nâng cột nếu cần
    for it in range(12):
        sections = _build_sections(towers, kit, mech_for, h_att, cfg)
        fails = _span_checks(res, towers, sections, kit)
        if not fails:
            break
        raised = False
        for (i1, i2) in fails:
            cand = [i for i in (i1, i2) if towers[i].ttype.is_suspension and kit.next_higher(towers[i].ttype)]
            if cand:
                i = min(cand, key=lambda k: kit.low_off(towers[k].ttype))
                towers[i].ttype = kit.next_higher(towers[i].ttype)
                towers[i].warnings.append("Nâng chiều cao cột khi tính lại theo khoảng cột đại biểu")
                raised = True
        if not raised:
            break
    res.sections = sections
    # đặt tên cột
    k = 0
    for t in towers:
        if t.route_point:
            t.name = t.route_point
        else:
            k += 1
            t.name = f"{k}"
    res.towers = towers
    _tower_checks(res, kit)


def _fixed_design(res: DesignResult, kit: TowerKit, mech_for, h_att: float, rows: list[dict]) -> None:
    """Kiểm tra tuyến cột cho sẵn: giữ nguyên lý trình và loại cột, không nâng cột, không rải lại."""
    cfg = res.cfg
    prof = res.profile
    full = {t.code: t for t in T.tower_catalog(cfg.towers_dir) if abs(t.kv - cfg.kv) < 0.5 and t.circuits == cfg.circuits}
    pts = res.route_points or []
    rows = sorted(rows, key=lambda r: float(r["ly_trinh"]))
    if len(rows) < 2:
        raise ValueError("Cần ít nhất 2 cột để kiểm tra tuyến.")
    s_max = max(prof.length, pts[-1].station if pts else 0.0)
    towers: list[TowerPos] = []
    seen: dict[str, int] = {}
    for i, r in enumerate(rows):
        s = float(r["ly_trinh"])
        if s < -0.5 or s > s_max + 0.5:
            raise ValueError(f"Cột {r.get('ten') or i + 1}: lý trình {s:.1f} m nằm ngoài trắc dọc (0 đến {s_max:.1f} m).")
        s = min(max(s, 0.0), s_max)
        rp = min(pts, key=lambda p: abs(p.station - s)) if pts else None
        if rp is not None and abs(rp.station - s) > 2.0:
            rp = None
        terminal = i in (0, len(rows) - 1)
        angle = rp.angle_deg if rp else 0.0
        code = str(r.get("loai") or "").strip()
        tt = full.get(code)
        warn = None
        if tt is None:
            tt = kit.tension_for(angle, terminal) if (terminal or code.upper().startswith("N") or rp) else kit.susp[0]
            warn = f"Loại cột \"{code or '(trống)'}\" không có trong danh mục {cfg.kv:g} kV {cfg.circuits} mạch, tạm tính theo {tt.code}"
        name = str(r.get("ten") or "").strip() or (rp.name if rp else f"{i + 1}")
        if name in seen:  # cột chép thêm trong CAD mang tên trùng
            seen[name] += 1
            name = f"{name}.{seen[name]}"
        else:
            seen[name] = 0
        tp = TowerPos(name, s, prof.ground(s), tt, angle, rp.side if rp else "", rp.name if rp else None)
        if warn:
            tp.warnings.append(warn)
        if rp and abs(angle) > 1e-6 and tt.is_suspension:
            tp.warnings.append(f"Cột đỡ đặt tại điểm góc {rp.name} (góc lái {angle:.2f}°)")
        if not rp and pts and any(abs(p.station - s) <= 30 and p.angle_deg > 1e-6 for p in pts[1:-1]):
            tp.warnings.append("Cột ở gần điểm góc nhưng không trùng điểm góc (lệch quá 2 m)")
        towers.append(tp)
    for k in (0, len(towers) - 1):
        if towers[k].ttype.is_suspension:
            towers[k].warnings.append("Không tìm được cột néo ở đầu/cuối tuyến: cột đầu và cuối phải là cột néo")
    for p in pts[1:-1]:
        if p.angle_deg > 1e-6 and not any(abs(t.station - p.station) <= 2.0 for t in towers):
            res.warnings.append(f"Điểm góc {p.name} (lý trình {p.station:.1f} m, góc {p.angle_deg:.2f}°) không có cột")
    if not any(t.is_tension for t in towers[1:]) or not towers[0].is_tension:
        raise ValueError("Tuyến cần cột néo ở đầu và cuối để chia khoảng néo.")
    sections = _build_sections(towers, kit, mech_for, h_att, cfg)
    _span_checks(res, towers, sections, kit)
    res.sections = sections
    res.towers = towers
    _tower_checks(res, kit)
    res.assumptions.append("Vị trí và loại cột lấy nguyên từ danh sách cho sẵn (bản vẽ AutoCAD), không rải lại, không nâng cột.")


def _build_sections(towers, kit, mech_for, h_att, cfg) -> list[Section]:
    sections = []
    idx = [i for i, t in enumerate(towers) if t.is_tension]
    for n, (a, b) in enumerate(zip(idx[:-1], idx[1:]), start=1):
        spans = [towers[i + 1].station - towers[i].station for i in range(a, b)]
        lr = ME.ruling_span(spans)
        m = mech_for(lr, h_att)
        sec = Section(n, a, b, spans, lr, m)
        sec.stringing = ME.stringing_table(T.get_conductor(m.wire), m, spans, 0, 45, 5)
        sections.append(sec)
    return sections


def _span_checks(res: DesignResult, towers, sections, kit) -> list[tuple[int, int]]:
    cfg = res.cfg
    prof = res.profile
    res.spans = []
    fails = []
    for sec in sections:
        m = sec.mech
        st = _check_state(m, cfg)
        sigma, gamma = m.sigma[st], _gamma_for(m, st)
        for i in range(sec.start, sec.end):
            A, B = towers[i], towers[i + 1]
            yA = A.ground + kit.low_off(A.ttype)
            yB = B.ground + kit.low_off(B.ttype)
            chk = RT.check_span(A.station, yA, B.station, yB, sigma, gamma, prof, res.crossings, cfg.kv)
            l = B.station - A.station
            ok = chk.min_margin >= 0
            res.spans.append({
                "tu_cot": i, "den_cot": i + 1, "khoang_neo": sec.index, "ly_trinh_dau": round(A.station, 1),
                "chieu_dai": round(l, 1), "chenh_cao_treo": round(yB - yA, 2), "do_vong_max": round(m.sag_at(st, l), 2),
                "trang_thai": st, "kc_nho_nhat_du": round(chk.min_margin, 2), "tai_ly_trinh": round(chk.at_station, 1),
                "khong_che": chk.control, "ok": ok, "giao_cheo": chk.crossings, "yA": yA, "yB": yB,
                "sigma": sigma, "gamma": gamma,
            })
            if chk.min_margin < cfg.clearance_margin_m - 1e-6:
                fails.append((i, i + 1))
    return fails


def _tower_checks(res: DesignResult, kit: TowerKit) -> None:
    cfg = res.cfg
    towers = res.towers
    sec_of = {}
    for sec in res.sections:
        for i in range(sec.start, sec.end):
            sec_of[i] = sec
    # dây chống sét theo từng khoảng néo
    gw = res.ground_wire
    for sec in res.sections:
        res.checks += sec.mech.checks
        vib = ME.vibration_check(res.conductor, sec.mech.sigma["Ttb"], max(sec.spans))
        vib["hang_muc"] += f" - khoảng néo {sec.index}"
        sec.vibration = vib
        if gw:
            h_gw = max((y for _, y in towers[sec.start].ttype.gw), default=20.0)
            # căng DCS sao cho độ võng ở Ttb ≈ gw_sag_ratio × độ võng dây dẫn (không vượt [σ] Bảng 2.17)
            sig_target = gw.gamma1 * sec.ruling ** 2 / (8 * cfg.gw_sag_ratio * sec.mech.sag["Ttb"])
            mg = ME.solve_wire(gw, sec.ruling, h_gw, cfg.climate, cfg.kv, False, [("20C", 20.0)], sigma_cap_tb=sig_target)
            sec.mech_gw = mg
            res.checks += mg.checks
            fc = sec.mech.sag["Ttb"]
            fg = mg.sag["Ttb"] if "Ttb" in mg.sag else mg.sag["Tmax"]
            res.checks.append({"hang_muc": f"Độ võng DCS ≤ độ võng dây dẫn - khoảng néo {sec.index}",
                               "gia_tri": round(fg, 2), "gioi_han": round(fc, 2), "don_vi": "m", "ok": fg <= fc + 1e-6,
                               "can_cu": "QCVN 26:2025 2.3.3.13.1e"})
            # khoảng cách thẳng đứng DCS - dây dẫn giữa khoảng cột ở 20°C (Bảng 2.22 khí quyển)
            mc20 = ME.solve_state(sec.mech.sigma[sec.mech.governing], next(s.gamma for s in sec.mech.states if s.name == sec.mech.governing),
                                  next(s.t for s in sec.mech.states if s.name == sec.mech.governing), sec.mech.loads.gamma1, 20.0,
                                  sec.ruling, res.conductor.E, res.conductor.alpha)
            worst = None
            for i in range(sec.start, sec.end):
                l = towers[i + 1].station - towers[i].station
                t = towers[i].ttype if towers[i].ttype.is_suspension else towers[i + 1].ttype
                if not t.gw:
                    continue
                dh = min(y for _, y in t.gw) - kit.top_off(t)
                fcl = sec.mech.loads.gamma1 * l ** 2 / (8 * mc20)
                fgl = mg.loads.gamma1 * l ** 2 / (8 * mg.sigma["20C"])
                d = dh + fcl - fgl
                need = T.interp_table("shield_spacing.csv", l, "span_m", "dist_m")
                if worst is None or d - need < worst[0]:
                    worst = (d - need, d, need, l)
            if worst:
                res.checks.append({"hang_muc": f"Khoảng cách DCS - dây dẫn giữa khoảng cột (l={worst[3]:.0f} m) - khoảng néo {sec.index}",
                                   "gia_tri": round(worst[1], 2), "gioi_han": round(worst[2], 2), "don_vi": "m",
                                   "ok": worst[0] >= 0, "can_cu": "QCVN 26:2025 2.3.3.13.2 Bảng 2.29"})
    # cột
    for i, tp in enumerate(towers):
        tt = tp.ttype
        ll = towers[i].station - towers[i - 1].station if i > 0 else 0.0
        lr = towers[i + 1].station - towers[i].station if i + 1 < len(towers) else 0.0
        tp.wind_span = (ll + lr) / 2
        ws = 0.0
        y_i = tp.ground + kit.low_off(tt)
        for j, l in ((i - 1, ll), (i, lr)):
            if l <= 0 or j < 0:
                continue
            sec = sec_of[j]
            sig = sec.mech.sigma["Tmin"]
            g = sec.mech.loads.gamma1
            yA = towers[j].ground + kit.low_off(towers[j].ttype)
            yB = towers[j + 1].ground + kit.low_off(towers[j + 1].ttype)
            a = RT.low_point_from_start(l, yB - yA, sig, g)
            ws += (l - a) if j == i - 1 else a
        tp.weight_span = ws
        name = f"Cột {tp.name} ({tt.code})"
        tp.checks.append({"hang_muc": f"{name}: khoảng cột gió", "gia_tri": round(tp.wind_span, 1),
                          "gioi_han": tt.max_wind_span, "don_vi": "m", "ok": tp.wind_span <= tt.max_wind_span + 1e-6,
                          "can_cu": "Danh mục cột (towers.csv)"})
        tp.checks.append({"hang_muc": f"{name}: khoảng cột trọng lượng (Tmin)", "gia_tri": round(tp.weight_span, 1),
                          "gioi_han": tt.max_weight_span, "don_vi": "m",
                          "ok": (tp.weight_span <= tt.max_weight_span) and (tp.weight_span > 0 or not tt.is_suspension),
                          "can_cu": "Danh mục cột; khoảng cột trọng lượng ≤ 0 là cột bị nhổ (cột đỡ)"})
        tp.checks.append({"hang_muc": f"{name}: góc lái", "gia_tri": round(tp.angle, 2),
                          "gioi_han": f"{tt.min_angle:g}-{tt.max_angle:g}", "don_vi": "°",
                          "ok": (tt.min_angle - 1e-6 <= tp.angle or tt.function == "cuoi") and tp.angle <= tt.max_angle + 1e-6,
                          "can_cu": "Danh mục cột"})
        sec = sec_of.get(i if i < len(towers) - 1 else i - 1)
        if tt.is_suspension and tt.insulation == "treo" and sec:
            ins = T.get_insulator(cfg.insulator)
            mass = res.insulation.n_suspension * ins.mass_kg + 5.0
            tp.swing_deg = INS.swing_angle(sec.mech.loads.p_wind_N_m, tp.wind_span, sec.mech.loads.gamma1,
                                           res.conductor.area, max(tp.weight_span, 1.0), mass,
                                           cfg.climate.w0_dan_m2, cfg.bundle)
        # khoảng cách pha theo độ võng lớn nhất của khoảng cột kề
        if sec:
            lmax = max(ll, lr)
            f = sec.mech.sag_at("Tmax", lmax)
            for c in INS.check_tower_geometry(tt, cfg.kv, f, res.insulation.string_length_m if tt.insulation == "treo" else 0.0):
                c["hang_muc"] = f"{name}: " + c["hang_muc"].split(" - ")[0]
                tp.checks.append(c)
        ang = INS.shielding_angle(tt) if tt.source != "DZT" else None  # cột nhập từ .dzt: không có toạ độ DCS chính xác
        if ang is not None:
            lim = INS.shielding_limit(tt, cfg.high_lightning)
            tp.checks.append({"hang_muc": f"{name}: góc bảo vệ dây chống sét", "gia_tri": round(ang, 1),
                              "gioi_han": lim, "don_vi": "°", "ok": ang <= lim + 1e-6, "can_cu": "QCVN 26:2025 2.3.3.13.1"})
        for w in tp.warnings:
            if w.startswith("Không tìm được") or w.startswith("Loại cột") or w.startswith("Cột đỡ đặt tại điểm góc"):
                muc = "loại cột" if w.startswith("Loại cột") else "vị trí cột" if w.startswith("Cột đỡ") else "rải cột"
                tp.checks.append({"hang_muc": f"{name}: {muc}", "gia_tri": w, "gioi_han": "", "don_vi": "",
                                  "ok": False, "can_cu": ""})
    for sp in res.spans:
        sp["tu_cot"] = towers[sp["tu_cot"]].name
        sp["den_cot"] = towers[sp["den_cot"]].name
        res.checks.append({"hang_muc": f"Khoảng cách an toàn khoảng cột {sp['tu_cot']}-{sp['den_cot']} ({sp['khong_che']})",
                           "gia_tri": sp["kc_nho_nhat_du"], "gioi_han": 0.0, "don_vi": "m (dư)", "ok": sp["ok"],
                           "can_cu": "QCVN 26:2025 mục 2.3.5 - 2.3.10"})


def _quantities(res: DesignResult, kit: TowerKit) -> None:
    cfg = res.cfg
    L = res.towers[-1].station if res.towers else cfg.length_km * 1000
    q = {"chieu_dai_tuyen_m": round(L, 1)}
    by = {}
    for t in res.towers:
        by[t.ttype.code] = by.get(t.ttype.code, 0) + 1
    q["so_cot_theo_loai"] = by
    q["tong_so_cot"] = len(res.towers)
    n_ph = 3 * cfg.circuits * cfg.bundle
    q["day_dan"] = f"ACSR {res.conductor.code}"
    q["chieu_dai_day_dan_m"] = round(L * n_ph * 1.02, 0)  # +2% võng, lèo (giả định)
    q["khoi_luong_day_dan_tan"] = round(q["chieu_dai_day_dan_m"] * res.conductor.mass_kg_km / 1e6, 2)
    if res.ground_wire:
        n_gw = max((len(t.ttype.gw) for t in res.towers), default=1) or 1
        q["day_chong_set"] = res.ground_wire.code
        q["chieu_dai_day_chong_set_m"] = round(L * n_gw * 1.02, 0)
    n_s = sum(1 for t in res.towers if t.ttype.is_suspension) * 3 * cfg.circuits
    n_t = sum(2 if 0 < i < len(res.towers) - 1 else 1 for i, t in enumerate(res.towers) if t.is_tension) * 3 * cfg.circuits
    ins = res.insulation
    pin = cfg.kv <= 35 and any(t.ttype.insulation == "dung" for t in res.towers)
    q["chuoi_do"] = f"{n_s} {'cách điện đứng ' + cfg.insulator_pin if pin else 'chuỗi ' + str(ins.n_suspension) + ' bát ' + ins.insulator}"
    q["chuoi_neo"] = f"{n_t} chuỗi {ins.n_tension} bát {ins.insulator}"
    if res.grounding:
        q["noi_dat_moi_cot"] = f"{res.grounding.n_radials} tia × {res.grounding.radial_length:g} m"
    res.quantities = q
