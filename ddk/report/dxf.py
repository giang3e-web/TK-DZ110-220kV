"""Xuất bản vẽ trắc dọc, vị trí cột và đường dây võng ra DXF (R12 ASCII, không cần thư viện ngoài).

Tỉ lệ: trục ngang = lý trình (m), trục đứng = cao độ × hệ số phóng đại (mặc định 10,
tương đương ngang 1:2000 / đứng 1:200 khi in).
"""
from __future__ import annotations

import unicodedata

from .. import route as RT

LAYERS = {"DIA_HINH": 3, "KHOANG_CACH": 1, "DAY_DAN": 5, "DAY_CHONG_SET": 6, "COT": 7, "GIAO_CHEO": 2,
          "CHU": 7, "BANG": 8}


def _ascii(s: str) -> str:
    """Bỏ dấu tiếng Việt khi không có ezdxf (DXF R12 không hỗ trợ Unicode ổn định)."""
    s = str(s).replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in s if ord(ch) < 128)


class DXF:
    def __init__(self):
        self.ents: list[str] = []
        self.prims: list[tuple] = []

    def line(self, x1, y1, x2, y2, layer):
        self.prims.append(("L", x1, y1, x2, y2, layer))
        self.ents += ["0", "LINE", "8", layer, "10", f"{x1:.3f}", "20", f"{y1:.3f}", "30", "0", "11", f"{x2:.3f}",
                      "21", f"{y2:.3f}", "31", "0"]

    def poly(self, pts, layer):
        for a, b in zip(pts[:-1], pts[1:]):
            self.line(a[0], a[1], b[0], b[1], layer)

    def text(self, x, y, h, s, layer="CHU", rot=0.0):
        self.prims.append(("T", x, y, h, str(s), layer, rot))
        self.ents += ["0", "TEXT", "8", layer, "10", f"{x:.3f}", "20", f"{y:.3f}", "30", "0", "40", f"{h:.3f}",
                      "1", _ascii(s), "50", f"{rot:.2f}"]

    def save(self, path):
        """Ghi DXF R2010 chữ Unicode bằng ezdxf nếu có; nếu không, ghi R12 chữ không dấu."""
        try:
            import ezdxf
        except ImportError:
            return self.save_r12(path)
        doc = ezdxf.new("R2010", setup=True)
        doc.styles.add("VN", font="arial.ttf")
        for name, color in LAYERS.items():
            doc.layers.add(name, color=color)
        msp = doc.modelspace()
        for p in self.prims:
            if p[0] == "L":
                msp.add_line((p[1], p[2]), (p[3], p[4]), dxfattribs={"layer": p[5]})
            else:
                msp.add_text(p[4], height=p[3], rotation=p[6], dxfattribs={"layer": p[5], "style": "VN", "insert": (p[1], p[2])})
        doc.saveas(path)

    def save_r12(self, path):
        out = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "0", "ENDSEC",
               "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LAYER", "70", str(len(LAYERS))]
        for name, color in LAYERS.items():
            out += ["0", "LAYER", "2", name, "70", "0", "62", str(color), "6", "CONTINUOUS"]
        out += ["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"] + self.ents + ["0", "ENDSEC", "0", "EOF"]
        with open(path, "w", encoding="ascii", newline="\r\n") as f:
            f.write("\n".join(out) + "\n")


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
            d.text(sp["tai_ly_trinh"], Y(prof.ground(sp["tai_ly_trinh"])) - th * 2, th, "KHONG DAT", "KHOANG_CACH")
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
        d.text(mid - th, y0 - 2 * rh - rh * 0.6, th * 0.8, f"{sp['chieu_dai']:.0f}", "BANG")
    ytop = Y(max(t.ground + t.ttype.height_total for t in res.towers)) + th * 5
    d.text(0, ytop + th * 2.5, th * 1.5, f"TRẮC DỌC TUYẾN - {res.cfg.name}", "CHU")
    d.text(0, ytop, th * 0.9, f"Tỉ lệ đứng phóng đại x{v_exag:g}. Đường đỏ: khoảng cách an toàn yêu cầu; "
           "đường xanh dương: dây dẫn thấp nhất ở trạng thái võng lớn nhất", "CHU")
    d.save(path)
