"""Bản vẽ DXF: lớp ``DXF`` dùng chung (R12 ASCII, không cần thư viện ngoài) và bản vẽ trắc dọc tuyến.

Chữ tiếng Việt được ghi bằng mã ``\\U+XXXX`` (AutoCAD, BricsCAD đọc được) với kiểu chữ ``VN`` dùng font Arial.
Có ezdxf thì ghi DXF R2010 chữ Unicode trực tiếp.

Trắc dọc: trục ngang = lý trình (m), trục đứng = cao độ × hệ số phóng đại (mặc định 10,
tương đương ngang 1:2000 / đứng 1:200 khi in).
"""
from __future__ import annotations

import unicodedata

from .. import route as RT

LAYERS = {"DIA_HINH": 3, "KHOANG_CACH": 1, "DAY_DAN": 5, "DAY_CHONG_SET": 6, "COT": 7, "GIAO_CHEO": 2,
          "CHU": 7, "BANG": 8}


def _ascii(s: str) -> str:
    """Bỏ dấu tiếng Việt (dùng khi cần chữ không dấu)."""
    s = str(s).replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in s if ord(ch) < 128)


def _uni(s: str) -> str:
    """Chữ Unicode trong DXF R12: ký tự ngoài ASCII ghi thành \\U+XXXX."""
    s = unicodedata.normalize("NFC", str(s)).replace("\n", " ")
    return "".join(ch if ord(ch) < 128 else f"\\U+{ord(ch):04X}" for ch in s)


class DXF:
    """Gom đối tượng vẽ rồi ghi DXF. Toạ độ tính theo đơn vị bản vẽ."""

    def __init__(self, layers: dict | None = None):
        self.layers = dict(LAYERS if layers is None else layers)
        self.prims: list[tuple] = []

    def _lay(self, layer):
        self.layers.setdefault(layer, 7)
        return layer

    def line(self, x1, y1, x2, y2, layer):
        self.prims.append(("L", x1, y1, x2, y2, self._lay(layer)))

    def poly(self, pts, layer, closed=False):
        pts = list(pts)
        if closed and pts:
            pts = pts + [pts[0]]
        for a, b in zip(pts[:-1], pts[1:]):
            self.line(a[0], a[1], b[0], b[1], layer)

    def circle(self, x, y, r, layer):
        self.prims.append(("C", x, y, r, self._lay(layer)))

    def text(self, x, y, h, s, layer="CHU", rot=0.0, align="L"):
        self.prims.append(("T", x, y, h, str(s), self._lay(layer), rot, align))

    def save(self, path):
        """Ghi DXF R2010 chữ Unicode bằng ezdxf nếu có; nếu không, ghi R12."""
        try:
            import ezdxf
            from ezdxf.enums import TextEntityAlignment
        except ImportError:
            return self.save_r12(path)
        doc = ezdxf.new("R2010", setup=True)
        doc.styles.add("VN", font="arial.ttf")
        for name, color in self.layers.items():
            if name not in doc.layers:
                doc.layers.add(name, color=color)
        msp = doc.modelspace()
        al = {"L": TextEntityAlignment.LEFT, "C": TextEntityAlignment.CENTER, "R": TextEntityAlignment.RIGHT}
        for p in self.prims:
            if p[0] == "L":
                msp.add_line((p[1], p[2]), (p[3], p[4]), dxfattribs={"layer": p[5]})
            elif p[0] == "C":
                msp.add_circle((p[1], p[2]), p[3], dxfattribs={"layer": p[4]})
            else:
                t = msp.add_text(p[4], height=p[3], rotation=p[6], dxfattribs={"layer": p[5], "style": "VN"})
                t.set_placement((p[1], p[2]), align=al[p[7]])
        doc.saveas(path)

    def save_r12(self, path, unicode: bool = True):
        enc = _uni if unicode else _ascii
        out = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$DWGCODEPAGE", "3", "ANSI_1252",
               "0", "ENDSEC", "0", "SECTION", "2", "TABLES",
               "0", "TABLE", "2", "LTYPE", "70", "1", "0", "LTYPE", "2", "CONTINUOUS", "70", "0", "3", "Solid line",
               "72", "65", "73", "0", "40", "0.0", "0", "ENDTAB",
               "0", "TABLE", "2", "LAYER", "70", str(len(self.layers))]
        for name, color in self.layers.items():
            out += ["0", "LAYER", "2", name, "70", "0", "62", str(color), "6", "CONTINUOUS"]
        out += ["0", "ENDTAB", "0", "TABLE", "2", "STYLE", "70", "1",
                "0", "STYLE", "2", "VN", "70", "0", "40", "0.0", "41", "1.0", "50", "0.0", "71", "0", "42", "2.5",
                "3", "arial.ttf", "4", "", "0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]
        for p in self.prims:
            if p[0] == "L":
                out += ["0", "LINE", "8", p[5], "10", f"{p[1]:.3f}", "20", f"{p[2]:.3f}", "30", "0",
                        "11", f"{p[3]:.3f}", "21", f"{p[4]:.3f}", "31", "0"]
            elif p[0] == "C":
                out += ["0", "CIRCLE", "8", p[4], "10", f"{p[1]:.3f}", "20", f"{p[2]:.3f}", "30", "0", "40", f"{p[3]:.3f}"]
            else:
                x, y, h, s, lay, rot, al = p[1:]
                out += ["0", "TEXT", "8", lay, "10", f"{x:.3f}", "20", f"{y:.3f}", "30", "0", "40", f"{h:.3f}",
                        "1", enc(s), "50", f"{rot:.2f}", "7", "VN"]
                if al in ("C", "R"):
                    out += ["72", "1" if al == "C" else "2", "11", f"{x:.3f}", "21", f"{y:.3f}", "31", "0"]
        out += ["0", "ENDSEC", "0", "EOF"]
        with open(path, "w", encoding="ascii", newline="\r\n") as f:
            f.write("\n".join(out) + "\n")


def table(d: DXF, x0: float, y0: float, head: list, rows: list, th: float, layer="BANG", title: str | None = None) -> float:
    """Vẽ bảng có kẻ ô, góc trên trái tại (x0, y0). Trả về cao độ đáy bảng."""
    cells = [[str(h) for h in head]] + [["" if c is None else str(c) for c in r] for r in rows]
    n = len(head)
    widths = [max(len(r[i]) if i < len(r) else 0 for r in cells) * th * 0.75 + th * 1.6 for i in range(n)]
    rh = th * 2.0
    if title:
        d.text(x0, y0 + th * 0.8, th * 1.3, title, layer)
    W = sum(widths)
    y = y0
    for k, r in enumerate(cells):
        d.line(x0, y, x0 + W, y, layer)
        x = x0
        for i in range(n):
            d.text(x + th * 0.6, y - rh * 0.7, th, r[i] if i < len(r) else "", layer)
            x += widths[i]
        y -= rh
    d.line(x0, y, x0 + W, y, layer)
    x = x0
    for w in [0.0] + widths:
        x += w
        d.line(x, y0, x, y, layer)
    return y


def write_profile_dxf(res, path, v_exag: float = 10.0) -> None:
    prof = res.profile
    kv = res.cfg.kv
    datum = min(prof.elev) - 5.0

    def Y(z):
        return (z - datum) * v_exag

    d = DXF()
    th = max(prof.length / 400.0, 2.0)  # chiều cao chữ
    # mặt đất và đường khoảng cách yêu cầu
    d.poly([(s, Y(z)) for s, z in zip(prof.stations, prof.elev)], "DIA_HINH")
    xs, req, _ = prof.required_grid(kv, max(prof.length / 2000.0, 1.0))
    d.poly([(float(x), Y(float(r))) for x, r in zip(xs, req)], "KHOANG_CACH")
    # cột
    for t in res.towers:
        z0 = t.ground
        top = z0 + t.ttype.height_total
        d.line(t.station, Y(z0), t.station, Y(top), "COT")
        d.text(t.station + th * 0.3, Y(top) + th, th, f"{t.name}", "CHU")
        d.text(t.station + th * 0.3, Y(top) + th * 2.3, th * 0.7, t.ttype.code, "CHU")
    # dây dẫn thấp nhất ở trạng thái võng lớn nhất
    for sp in res.spans:
        s1 = sp["ly_trinh_dau"]
        s2 = s1 + sp["chieu_dai"]
        n = max(int(sp["chieu_dai"] / 5), 4)
        pts = []
        for k in range(n + 1):
            s = s1 + (s2 - s1) * k / n
            pts.append((s, Y(RT.conductor_y(s, s1, sp["yA"], s2, sp["yB"], sp["sigma"], sp["gamma"]))))
        d.poly(pts, "DAY_DAN")
        if not sp["ok"]:
            d.text(sp["tai_ly_trinh"], Y(prof.ground(sp["tai_ly_trinh"])) - th * 2, th, "KHÔNG ĐẠT", "KHOANG_CACH")
    # giao chéo
    for c in res.crossings:
        z = c.top(prof)
        d.line(c.station, Y(prof.ground(c.station)), c.station, Y(z), "GIAO_CHEO")
        d.text(c.station + th * 0.3, Y(z) + th * 0.5, th * 0.8, c.name or c.code, "GIAO_CHEO")
    # băng số liệu dưới trắc dọc: 3 hàng, mỗi hàng cao 6·th
    y0 = Y(datum)
    L = prof.length
    rh = th * 6
    labels = ["Cao độ mặt đất tại cột (m)", "Lý trình cột (m)", "Khoảng cột (m)"]
    for k, lab in enumerate(labels):
        d.line(-th * 22, y0 - rh * (k + 1), L, y0 - rh * (k + 1), "BANG")
        d.text(-th * 21, y0 - rh * k - rh * 0.6, th * 0.8, lab, "BANG")
    d.line(-th * 22, y0, L, y0, "BANG")
    for t in res.towers:
        d.text(t.station + th * 0.3, y0 - rh + th * 0.5, th * 0.7, f"{t.ground:.2f}", "BANG", 90)
        d.text(t.station + th * 0.3, y0 - 2 * rh + th * 0.5, th * 0.7, f"{t.station:.1f}", "BANG", 90)
        d.line(t.station, y0, t.station, y0 - 3 * rh, "BANG")
    for sp in res.spans:
        mid = sp["ly_trinh_dau"] + sp["chieu_dai"] / 2
        d.text(mid, y0 - 2 * rh - rh * 0.6, th * 0.8, f"{sp['chieu_dai']:.0f}", "BANG", align="C")
    ytop = Y(max(t.ground + t.ttype.height_total for t in res.towers)) + th * 5
    d.text(0, ytop + th * 2.5, th * 1.5, f"TRẮC DỌC TUYẾN - {res.cfg.name}", "CHU")
    d.text(0, ytop, th * 0.9, f"Tỉ lệ đứng phóng đại x{v_exag:g}. Đường đỏ: khoảng cách an toàn yêu cầu; "
           "đường xanh dương: dây dẫn thấp nhất ở trạng thái võng lớn nhất", "CHU")
    d.save(path)
