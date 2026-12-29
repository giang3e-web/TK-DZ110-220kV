"""Sinh số liệu tuyến GIẢ LẬP cho các ví dụ (không phải số liệu khảo sát thực tế).

Chạy: python tools/make_examples.py
"""
import csv
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "examples"


def write(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("# SO LIEU GIA LAP de minh hoa - khong phai so lieu khao sat\n")
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def route(points):
    return [[n, f"{x:.2f}", f"{y:.2f}"] for n, x, y in points]


def profile(length, base, amp, waves, step, areas, no_tower=()):
    rows = []
    s = 0.0
    while s <= length + 1e-6:
        z = base + sum(a * math.sin(2 * math.pi * s / w + ph) for a, w, ph in amp_waves(amp, waves))
        area = "dat_co_gioi"
        for a0, a1, code in areas:
            if a0 <= s < a1:
                area = code
        nt = 1 if any(a0 <= s < a1 for a0, a1 in no_tower) else 0
        rows.append([f"{s:.1f}", f"{z:.2f}", area, nt])
        s += step
    return rows


def amp_waves(amp, waves):
    return [(a, w, 0.7 * i) for i, (a, w) in enumerate(zip(amp, waves))]


def length_of(pts):
    return sum(math.dist(pts[i][1:], pts[i + 1][1:]) for i in range(len(pts) - 1))


# 110 kV 1 mạch, ~7,9 km
p110 = [("TBA A", 0, 0), ("G1", 900, 120), ("G2", 2100, 650), ("G3", 3300, 700), ("G4", 4500, 1250),
        ("G5", 5600, 1300), ("G6", 6600, 1750), ("TBA B", 7550, 2000)]
L = length_of(p110)
write(ROOT / "110kV_1mach" / "route_points.csv", ["name", "x", "y"], route(p110))
write(ROOT / "110kV_1mach" / "profile.csv", ["station", "elevation", "area", "no_tower"],
      profile(L, 12, (4, 2.5, 1.5), (2600, 900, 310), 20,
              [(0, 400, "ngoai_tang_cuong"), (2400, 2900, "dat_kho_den"), (6900, 9000, "ngoai_tang_cuong")],
              [(3940, 4010)]))
write(ROOT / "110kV_1mach" / "crossings.csv", ["station", "code", "top_elevation", "height", "width", "name"],
      [[1500, "oto_ngoai_tang_cuong", "", 0, 30, "Đường tỉnh"], [3975, "song_co_tau", 14.0, "", 70, "Sông (mực nước 9,5 m + tĩnh không 4,5 m)"],
       [5200, "giao_cheo_ddk", "", 11.0, 20, "ĐZ 22kV hiện có"], [6200, "vien_thong", "", 7.0, 10, "Cáp viễn thông"]])

# 220 kV 2 mạch, ~6 km
p220 = [("TBA C", 0, 0), ("G1", 1500, 300), ("G2", 3200, 200), ("G3", 4600, 900), ("TBA D", 5900, 1000)]
L = length_of(p220)
write(ROOT / "220kV_2mach" / "route_points.csv", ["name", "x", "y"], route(p220))
write(ROOT / "220kV_2mach" / "profile.csv", ["station", "elevation", "area", "no_tower"],
      profile(L, 420, (12, 6, 3), (3000, 1100, 400), 20, [(2800, 3400, "dat_kho_den")]))
write(ROOT / "220kV_2mach" / "crossings.csv", ["station", "code", "top_elevation", "height", "width", "name"],
      [[2000, "oto_khong_dan_cu", "", 0, 30, "Quốc lộ"], [4300, "giao_cheo_ddk", "", 15.0, 30, "ĐZ 110kV hiện có (đỉnh dây 15 m)"]])

# 35 kV, ~3 km
p35 = [("TBA", 0, 0), ("G1", 1100, 200), ("G2", 2000, 150), ("Cuối", 3000, 500)]
L = length_of(p35)
write(ROOT / "35kV" / "route_points.csv", ["name", "x", "y"], route(p35))
write(ROOT / "35kV" / "profile.csv", ["station", "elevation", "area", "no_tower"],
      profile(L, 250, (8, 3), (1500, 400), 10, [(0, 600, "ngoai_tang_cuong")]))
write(ROOT / "35kV" / "crossings.csv", ["station", "code", "top_elevation", "height", "width", "name"],
      [[800, "oto_ngoai_tang_cuong", "", 0, 20, "Đường huyện"]])

# 22 kV, ~1,5 km
p22 = [("Đầu", 0, 0), ("G1", 700, 80), ("Cuối", 1450, 300)]
L = length_of(p22)
write(ROOT / "22kV" / "route_points.csv", ["name", "x", "y"], route(p22))
write(ROOT / "22kV" / "profile.csv", ["station", "elevation", "area", "no_tower"],
      profile(L, 15, (2, 1), (800, 250), 10, [(0, 2000, "ngoai_tang_cuong")]))
write(ROOT / "22kV" / "crossings.csv", ["station", "code", "top_elevation", "height", "width", "name"],
      [[350, "oto_ngoai_tang_cuong", "", 0, 15, "Đường liên xã"]])
# 500 kV 2 mạch, ~9 km, cột Đ52/N521/N522 (Tập 4.2)
p500 = [("TBA 500 E", 0, 0), ("G1", 2200, 400), ("G2", 4800, 300), ("G3", 7000, 1100), ("TBA 500 F", 8800, 1300)]
L = length_of(p500)
write(ROOT / "500kV_2mach" / "route_points.csv", ["name", "x", "y"], route(p500))
write(ROOT / "500kV_2mach" / "profile.csv", ["station", "elevation", "area", "no_tower"],
      profile(L, 180, (15, 8, 3), (3500, 1300, 450), 20, [(3600, 4400, "dat_kho_den")], [(6150, 6260)]))
write(ROOT / "500kV_2mach" / "crossings.csv", ["station", "code", "top_elevation", "height", "width", "name"],
      [[1800, "cao_toc", "", 0, 40, "Đường cao tốc"], [5200, "giao_cheo_ddk", "", 22.0, 40, "ĐZ 220kV hiện có (đỉnh dây 22 m)"],
       [6200, "mat_nuoc", "", 0, 110, "Sông không có tàu thuyền"]])
print("Đã sinh số liệu ví dụ trong", ROOT)
