# TK-DZ – Phần mềm web thiết kế đường dây 22, 35, 110, 220, 500 kV và trạm biến áp

Phần mềm chạy ngay trong trình duyệt, không cần cài đặt, không cần máy chủ. Bộ tính là mô-đun Python **ddk** chạy bằng
Pyodide; số liệu nhập không gửi đi đâu.

**Hướng dẫn sử dụng chi tiết:** [HUONG_DAN_SU_DUNG.md](HUONG_DAN_SU_DUNG.md) (cũng có trong thẻ “Hướng dẫn” của trang).

## Chức năng

| Thẻ | Nội dung |
|---|---|
| Đường dây | Nhập số liệu hoặc mở file `.dzt` (DZTBA110), `.zip` dự án; chọn dây ACSR, cách điện, cơ lý và bảng căng dây, **rải cột tự động** trên trắc dọc, kiểm tra khoảng cách an toàn, giao chéo, cột, dây chống sét, nối đất, khối lượng theo QCVN 26:2025/BCT; trắc dọc có dây võng; tải Excel, Word, DXF, `_ddk.dzt`; **kết nối AutoCAD** (lệnh DZTWEB): gửi trắc dọc sang CAD, sửa cột trong CAD rồi lấy về kiểm tra lại |
| Bình đồ CAD | Mở bình đồ địa hình `.dxf`, chọn tim tuyến (chọn polyline hoặc vẽ), lấy trắc dọc từ đường đồng mức và điểm cao độ, nhận giao chéo theo lớp, rải cột và tạo **bộ bản vẽ DXF**: bình đồ tuyến (chồng khớp bình đồ gốc), trắc dọc, sơ đồ cột, bảng kê cột, bảng căng dây, kèm Excel và thuyết minh Word |
| Tính nhanh | Chọn tiết diện dây, cơ lý một khoảng cột và bảng căng dây, số bát cách điện, nối đất cột |
| Trạm biến áp | Trạm 110/220 kV: dòng điện, ngắn mạch, tự dùng, ắc quy, chống sét van, cáp lộ tổng, thanh cái, nối đất IEEE 80, vùng bảo vệ kim thu sét, bể dầu |

## Cấu trúc kho

| Thư mục | Nội dung |
|---|---|
| `docs/` | Trang web đã đóng gói (GitHub Pages phục vụ thư mục này) |
| `web/` | Mã nguồn trang: `index.html`, `app.js`, `cad.js` (thẻ Bình đồ CAD), `acad.js` (khung Kết nối AutoCAD), `webapp.py`, `webcad.py` (lớp nối JSON với ddk), `build.py` (đóng gói vào `docs/`) |
| `ddk/` | Mô-đun Python tính toán (`ddk/cad.py` đọc DXF, lấy trắc dọc; `ddk/report/ban_ve.py` vẽ bộ bản vẽ), thư viện số liệu `ddk/data/*.csv` (sửa được bằng Excel), mẫu dự án `ddk/templates/` |
| `examples/` | 5 dự án ví dụ **giả lập** 22, 35, 110, 220, 500 kV (không phải số liệu khảo sát) |
| `autocad/` | Plugin AutoCAD **DZTWEB** (cầu nối trang web với AutoCAD 2023, 2024): mã nguồn `src/CauNoiWeb.cs`, bản đã biên dịch `DZTWEB.bundle`, `CaiDat.cmd`. Biên dịch lại: `dotnet build -c Release` trong thư mục này. `web/build.py` gói thư mục này thành `docs/DZTWEB_AutoCAD.zip` |
| `blocks/ThuVienBlock.dwg` | Thư viện block CAD: 24 loại cột 110 kV và 4 loại móng trụ (Tập 4.2), vẽ theo mét, dùng với AutoCAD DZTBA110 |
| `tools/make_examples.py` | Sinh số liệu tuyến giả lập cho ví dụ |
| `tests/` | Kiểm thử (`python -m pytest -q`) |

Kho không chứa hồ sơ dự án thật.

## Cập nhật trang

```bash
python web/build.py                       # đóng gói web/ + ddk/ + examples/ + hướng dẫn vào docs/
python -m http.server -d docs 8000        # thử ở http://localhost:8000
git add docs && git commit -m "Cập nhật trang" && git push
```

## Chạy trên máy tính (dòng lệnh)

```bash
pip install -e ".[bao-cao]"
ddk thiet-ke examples/500kV_2mach/project.toml
ddk tram
ddk --help
```

## Căn cứ và giả định

Căn cứ: QCVN 26:2025/BCT (TT 51/2025/TT-BCT); *Quy định công tác thiết kế dự án lưới điện 110 kV÷500 kV, Tập 4.2* (EVN); TCVN 2737;
IEEE Std 80-2000. Các số liệu **giả định** (E, α của ACSR; dây chống sét, OPGW; bát cách điện; W0 theo vùng gió; tên cột, tầm xà, khoảng
cột cho phép, góc của cột trừ chiều cao lấy từ Tập 4.2; khoảng xà cột 500 kV N522) được ghi rõ trong `ddk/data/*.csv`, trong kết quả và
trong hướng dẫn. Kết quả là tính toán hỗ trợ thiết kế; người thiết kế phải kiểm tra và chịu trách nhiệm về hồ sơ.
