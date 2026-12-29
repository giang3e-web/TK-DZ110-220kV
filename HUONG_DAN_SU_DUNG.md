# Hướng dẫn sử dụng phần mềm web TK-DZ: thiết kế đường dây 22–500 kV và trạm biến áp

Phần mềm chạy hoàn toàn trong trình duyệt. Bộ tính là mô-đun Python **ddk** chạy bằng Pyodide (Python biên dịch sang WebAssembly), nên
không cần cài đặt, không cần máy chủ, và số liệu bạn nhập không gửi đi đâu.

> Kết quả là tính toán hỗ trợ thiết kế. Người thiết kế phải kiểm tra số liệu đầu vào, các giá trị ghi **giả định**, và chịu trách
> nhiệm về hồ sơ.

## 1. Phạm vi

- **Đường dây trên không 22, 35, 110, 220, 500 kV**: chọn dây ACSR, tổn thất điện áp, cách điện, cơ lý dây và bảng căng dây,
  rải cột tự động trên trắc dọc, kiểm tra khoảng cách an toàn và giao chéo, kiểm tra cột (khoảng cột gió, trọng lượng, góc lái,
  khoảng cách pha, góc bảo vệ), dây chống sét, chống rung, nối đất cột, khối lượng.
- **Trạm biến áp 110 kV, 220 kV**: dòng điện, ngắn mạch, tự dùng, ắc quy, chống sét van, cáp lộ tổng, thanh cái ống hoặc dây mềm,
  lưới nối đất theo IEEE Std 80-2000, vùng bảo vệ của kim thu sét, bể dầu sự cố.
- **Thiết kế từ bình đồ CAD**: mở bình đồ địa hình dạng DXF, chọn tim tuyến trên bình đồ, lấy trắc dọc từ đường đồng mức và
  điểm cao độ, nhận vật giao chéo theo lớp, rải cột và tạo bộ bản vẽ DXF (bình đồ tuyến, trắc dọc, sơ đồ cột, bảng kê cột, bảng
  căng dây) kèm Excel và thuyết minh Word.
- **Tính nhanh**: chọn tiết diện dây, cơ lý một khoảng cột kèm bảng căng dây, số bát cách điện, nối đất cột.
- Căn cứ chính: QCVN 26:2025/BCT (Thông tư 51/2025/TT-BCT, hiệu lực 01/6/2026); sơ đồ cột trong *Quy định công tác thiết kế dự án
  lưới điện 110 kV÷500 kV, Tập 4.2* (EVN); TCVN 2737; IEEE Std 80-2000.

## 2. Mở phần mềm

1. Mở trang web bằng Chrome, Edge, Firefox hoặc Safari bản mới, trên máy tính hoặc máy tính bảng. Điện thoại dùng được nhưng màn
   hình nhỏ.
2. Lần đầu mở, trang tải bộ tính Python khoảng 12 MB (ô góc trên bên phải ghi “Đang tải bộ tính Python…”). Khi ô đó ghi
   **“Sẵn sàng”** thì bắt đầu dùng. Các lần sau trình duyệt dùng lại bản đã tải nên nhanh hơn.
3. Trang có năm thẻ: **Đường dây**, **Bình đồ CAD**, **Tính nhanh**, **Trạm biến áp**, **Hướng dẫn**.
4. Số liệu bạn nhập được lưu trong trình duyệt của máy đang dùng (localStorage). Mở lại trang thì thấy số liệu cũ. Máy khác hoặc
   trình duyệt khác không thấy. Muốn mang dự án sang máy khác, bấm **Dự án .zip** để tải về rồi mở lại bằng nút
   **Mở .dzt hoặc .zip**.

## 3. Thiết kế đường dây

### 3.1 Trình tự làm việc

1. **Mở một dự án**: chọn dự án mẫu trong ô chọn rồi bấm **Mở mẫu**, hoặc bấm **Mở .dzt hoặc .zip** để mở file của bạn.
2. **Sửa thông số** ở các mục bên trái (bấm tên mục để mở, đóng).
3. **Nhập số liệu tuyến** ở mục “Số liệu tuyến (CSV)”: tuyến, trắc dọc, giao chéo, và nếu có thì bảng loại cột, dây chống sét riêng.
4. Bấm **Tính toán** (nút vàng). Một lần tính thường mất dưới 1 giây đến vài giây.
5. Đọc kết luận, trắc dọc, các bảng. Sửa số liệu và tính lại cho đến khi đạt.
6. Tải kết quả: Excel, Word, DXF, Markdown, JSON, dự án .zip.

### 3.2 Dự án mẫu

| Mẫu | Nội dung |
|---|---|
| ĐZ 22kV - ví dụ | ~1,5 km, cột BTLT, dây tự chọn |
| ĐZ 35kV - ví dụ | ~3 km, cột BTLT |
| ĐZ 110kV 1 mạch ACSR185 + OPGW | ~7,9 km, có sông, đường, ĐZ 22 kV, cáp viễn thông giao chéo |
| ĐZ 220kV 2 mạch 2xACSR330 | ~6 km, phân pha 2 dây |
| ĐZ 500kV 2 mạch 4xACSR330 | ~9 km, phân pha 4 dây, cột Đ52, N521, N522 |

Tuyến, trắc dọc và giao chéo của các mẫu là **số liệu giả lập** để minh hoạ, không phải số liệu khảo sát.

### 3.3 Mở file của bạn

- **File .dzt** của phần mềm AutoCAD DZTBA110 (đường dây 110/220 kV): trang đọc bảng loại cột, trắc dọc, địa vật, khí hậu, dây dẫn,
  dây chống sét của file, tạo dự án ddk. Sau khi tính, nút **File _ddk.dzt (.zip)** tải về bản sao file .dzt có danh sách cột mới do
  ddk rải. Giải nén rồi mở bằng lệnh `DZTMO` trong AutoCAD để vẽ mặt cắt dọc, tổng kê, xuất hồ sơ.
- **File .zip dự án ddk**: file tải bằng nút **Dự án .zip** (gồm `project.toml` và các file CSV). Dùng để mang dự án sang máy khác,
  lưu lại phương án, hoặc chạy lệnh `ddk thiet-ke` trên máy tính.

### 3.4 Các thông số

**Công trình và dây**

| Ô | Ý nghĩa |
|---|---|
| Tên công trình | Ghi lên thuyết minh, bảng tính, bản vẽ |
| Cấp điện áp | 22, 35, 110, 220, 500 kV |
| Số mạch | 1 hoặc 2; phải có cột cùng cấp điện áp, cùng số mạch trong thư viện hoặc bảng loại cột riêng |
| Dây dẫn ACSR | 33 loại theo QCVN 26:2025 Bảng H.9; “Tự chọn theo Jkt” thì chương trình chọn tiết diện chuẩn gần F = I/Jkt rồi tăng dần đến khi đạt dòng cho phép, tổn thất điện áp, vầng quang, tiết diện tối thiểu |
| Số dây phân pha | 1, 2, 3, 4 (500 kV thường 4) |
| Dây chống sét | TK50, TK70, OPGW-70/90/120 (thông số **giả định**), hoặc nhập bảng riêng ở thẻ “Dây chống sét”. “Mặc định”: OPGW-70 cho 110/220 kV, OPGW-120 cho 500 kV, không có cho 22/35 kV |
| Bát cách điện | U70BL, U120B, U160BS (thông số **giả định**). Mặc định U70BL (≤110 kV), U120B (220 kV), U160BS (500 kV) |
| Mức ô nhiễm | Chiều dài đường rò riêng 16/20/25/31 mm/kV |
| Chiều dài chuỗi đỡ | Để 0 thì tự tính từ số bát và phụ kiện |

**Phụ tải**: công suất P (MW), cosφ, Tmax (giờ/năm, chọn Jkt theo Bảng 2.15), tổn thất điện áp cho phép, phụ tải cực đại ban đêm
(Jkt tăng 40%).

**Khí hậu**: vùng gió (W0 theo vùng là **giả định**, phải đối chiếu QCVN 02:2022/BXD theo địa danh) hoặc nhập W0 tay; Tmin, Ttb, Tmax;
chiều dày băng (0 = không có); dạng địa hình A/B/C; độ cao so mặt biển (trên 1000 m thêm bát cách điện, tăng khoảng cách cách điện);
vùng nhiều giông sét (ảnh hưởng giới hạn góc bảo vệ); hệ số tin cậy gió 1,2.

**Ngắn mạch và nối đất**: dòng ngắn mạch 1 pha Ik1 và thời gian cắt để kiểm tra ổn định nhiệt dây chống sét; tỉ lệ dòng qua một dây
chống sét (0,5 khi có 2 dây); điện trở suất đất ρ; khu vực có dân cư.

**Rải cột**

| Ô | Ý nghĩa |
|---|---|
| Khoảng cột thiết kế | Dùng tính cơ lý sơ bộ (mặc định 100/130/300/380/450 m cho 22/35/110/220/500 kV) |
| Khoảng cột nhỏ nhất, lớn nhất | Giới hạn khi rải; khoảng lớn nhất còn bị giới hạn bởi khoảng cột gió cho phép của cột |
| Bước dò vị trí | Khoảng dịch vị trí cột khi tìm (5–10 m) |
| Dự phòng khoảng cách | Cộng thêm vào khoảng cách an toàn khi rải (sai số khảo sát, dão dây), **giả định** 0,5 m |
| Khoảng néo dài nhất | Dài hơn thì thêm cột néo thẳng |
| Số mũ chi phí cột | Chi phí cột ~ H^k để so sánh phương án, **giả định** 1,5 |
| Độ võng DCS / dây dẫn | Căng dây chống sét sao cho võng bằng tỉ lệ này lần võng dây dẫn ở Ttb, **giả định** 0,9 |
| Khu vực mặc định | Mã khu vực cho các dòng trắc dọc không ghi mã |
| Ghi chú (*1) Bảng 2.17 | Dùng ứng suất cho phép cao hơn cho ACSR từ 120 mm² khi đủ điều kiện ghi chú |

### 3.5 Số liệu tuyến (CSV)

Mỗi bảng là văn bản CSV, dòng đầu là tên cột, dòng bắt đầu bằng `#` là ghi chú. Có thể **dán thẳng từ Excel** (cột cách nhau bằng tab
được tự đổi thành dấu phẩy), hoặc bấm **Nạp file CSV**. Số thập phân dùng dấu chấm.

**Tuyến** (`route_points.csv`): toạ độ các điểm góc, gồm điểm đầu và điểm cuối. Lý trình và góc lái tự tính. Mỗi điểm góc là một cột néo.

```
name,x,y
TBA A,0,0
G1,900,120
TBA B,7550,2000
```

**Trắc dọc** (`profile.csv`): lý trình (m, tính từ điểm đầu), cao độ (m), mã khu vực áp dụng từ điểm đó trở đi, `no_tower` = 1 là cấm
đặt cột tại đoạn đó (ví dụ lòng sông).

```
station,elevation,area,no_tower
0,15.1,ngoai_tang_cuong,0
400,14.2,dat_co_gioi,0
3940,9.5,dat_co_gioi,1
4010,10.2,dat_co_gioi,0
```

Mã khu vực (tính khoảng cách từ mặt đất): `dat_co_gioi` (không dân cư, xe cơ giới qua được), `dat_kho_den`, `dat_rat_kho_den`,
`ngoai_tang_cuong`, `tang_cuong`, `oto_khong_dan_cu`, `oto_tang_cuong`, `oto_ngoai_tang_cuong`, `cao_toc`. Bảng đầy đủ kèm trị số ở
thẻ **Hướng dẫn** của trang. Với 500 kV, QCVN không quy định trị số cho `ngoai_tang_cuong`, `tang_cuong`, `nha_cong_trinh`, nên phần
mềm báo lỗi nếu dùng các mã này.

**Giao chéo** (`crossings.csv`): lý trình, mã, cao độ đỉnh vật (để trống nếu nhập chiều cao), chiều cao vật so với mặt đất, bề rộng vùng
cấm đặt cột, tên.

```
station,code,top_elevation,height,width,name
1500,oto_ngoai_tang_cuong,,0,30,Đường tỉnh
3975,song_co_tau,14.0,,70,Sông (mực nước + tĩnh không)
5200,giao_cheo_ddk,,11.0,20,ĐZ 22kV hiện có
```

Mã giao chéo (tính khoảng cách từ đỉnh vật): `duong_sat`, `vien_thong`, `song_co_tau`, `mat_nuoc`, `mat_de`, `bo_de`, `dap_tran`,
`nha_cong_trinh`, `cap_treo_ong`, `giao_cheo_ddk`, `cay`; các mã đường ô tô tính từ mặt đất.

**Loại cột** (`towers.csv`, tuỳ chọn): để trống thì dùng thư viện. Nhập bảng riêng khi dự án có danh mục cột thật:

```
code,kv,circuits,chuc_nang,vat_lieu,cach_dien,min_angle_deg,max_angle_deg,max_wind_span_m,max_weight_span_m,height_total_m,phases,gw,nguon
D110-1-22.6,110,1,do,thep,treo,0,2,350,450,22.6,-2.6:14.8;2.6:14.8;-2.0:18.8,0.0:22.6,TL
```

- `chuc_nang`: `do` (đỡ), `neo` (néo góc, néo thẳng), `cuoi` (néo cuối).
- `cach_dien`: `treo` (chuỗi treo, trừ chiều dài chuỗi khi tính độ cao dây) hoặc `dung` (sứ đứng).
- `phases`, `gw`: toạ độ điểm treo `x:y` (m) so với tim cột và mặt đất, cách nhau bằng `;`.
- Cột đỡ được dùng để rải; cột néo được chọn theo góc lái (`min_angle_deg`–`max_angle_deg`).

**Dây chống sét** (`ground_wires.csv`, tuỳ chọn): `code,loai,area_mm2,d_mm,mass_kg_km,rts_N,E_N_mm2,alpha_1e6,k_sc` theo catalogue.

### 3.6 Đọc kết quả

- **Dòng kết luận**: số cột và số hạng mục không đạt (chữ đỏ khi có hạng mục không đạt).
- **Các chỉ số**: dây dẫn, dòng điện, tổn thất điện áp, số bát đỡ / néo, chiều dài tuyến, số khoảng néo.
- **Trắc dọc**: nền xám là mặt đất, đường đỏ nét đứt là cao độ yêu cầu (mặt đất + khoảng cách an toàn), đường xanh là dây dẫn thấp nhất
  ở trạng thái võng lớn nhất, khoảng cột không đạt vẽ đỏ đậm, cột néo nét đậm, vạch vàng là vật giao chéo. Bấm ×2, ×4, ×8 để phóng
  to và kéo ngang. Rê chuột lên dây hoặc cột để xem dư khoảng cách, lý trình.
- **Các thẻ bảng**:
  - *Kiểm tra*: mọi hạng mục, không đạt xếp lên đầu và tô đỏ, có căn cứ điều khoản.
  - *Cột*: lý trình, cao độ, loại, chiều cao, góc lái, khoảng cột gió, khoảng cột trọng lượng (ở Tmin), góc lệch chuỗi sứ, nguồn số liệu
    cột (Tập 4.2 hay giả định), ghi chú.
  - *Khoảng cột*: chiều dài, chênh cao điểm treo, độ võng lớn nhất, dư khoảng cách nhỏ nhất và vị trí, yếu tố khống chế; bảng giao chéo.
  - *Khoảng néo, căng dây*: khoảng cột đại biểu, ứng suất và độ võng ở các trạng thái, trạng thái khống chế, bảng căng dây theo nhiệt độ
    cho từng khoảng cột thực tế.
  - *Điện, cách điện*: chọn dây, các phương án đã xét, cách điện, cơ lý ở khoảng cột thiết kế, khoảng cột tới hạn, nối đất cột.
  - *Khối lượng*: số cột theo loại, chiều dài và khối lượng dây, số chuỗi cách điện, nối đất.
  - *Giả định*: các số liệu giả định cần kiểm tra.

### 3.7 Xử lý hạng mục không đạt thường gặp

| Hạng mục | Cách xử lý |
|---|---|
| Khoảng cách an toàn khoảng cột | Giảm khoảng cột lớn nhất, thêm cột cao hơn vào bảng loại cột, kiểm tra lại mã khu vực, cao độ vật giao chéo |
| “Không tìm được vị trí đạt khoảng cách” | Đoạn trắc dọc quá trũng hoặc bị cấm đặt cột quá dài; thêm điểm góc, mở rộng vùng được đặt cột, dùng cột cao hơn |
| Khoảng cột trọng lượng (cột bị nhổ) | Cột đỡ đặt ở chỗ trũng; dời cột, thay cột néo, hoặc tăng giới hạn nếu cột thật cho phép |
| Ổn định nhiệt dây chống sét | Tăng tiết diện OPGW/dây chống sét, kiểm tra Ik1, thời gian cắt, tỉ lệ chia dòng |
| Tổn thất điện áp, dòng cho phép | Tăng tiết diện, phân pha, hoặc kiểm tra lại công suất, cosφ |
| Khoảng cách pha trên cột | Dùng cột có xà dài hơn hoặc giảm khoảng cột (độ võng nhỏ hơn) |
| Điện trở nối đất cột | Phương án tia đã thử đến 8 tia × 60 m; cần cọc sâu, hoá chất giảm điện trở hoặc thiết kế riêng |

### 3.8 Tải kết quả

| Nút | File |
|---|---|
| Excel tính toán | `tinh_toan.xlsx`: tổng hợp, kiểm tra (tô đỏ dòng không đạt), chọn dây, cơ lý, bảng căng dây từng khoảng néo, cột, khoảng cột, giao chéo, khối lượng, giả định |
| Thuyết minh Word | `thuyet_minh.docx`: căn cứ, số liệu đầu vào, chọn dây, cách điện, cơ lý, rải cột, khoảng cách, nối đất, khối lượng, tổng hợp kiểm tra, giả định |
| Trắc dọc DXF (.zip) | `trac_doc.dxf` nén zip: lớp DIA_HINH, KHOANG_CACH, DAY_DAN, COT, GIAO_CHEO, CHU, BANG; trục đứng phóng đại 10 lần (in ngang 1:2000, đứng 1:200). Chữ tiếng Việt có dấu, kiểu chữ VN (Arial) |
| Bộ bản vẽ DXF (.zip) | Bình đồ tuyến, trắc dọc, sơ đồ cột, bảng kê cột, bảng căng dây (5 file DXF) cùng Excel và thuyết minh Word; xem mục 4.5 |
| Báo cáo .md, Kết quả .json | Thuyết minh dạng Markdown; toàn bộ kết quả dạng JSON để xử lý tiếp |
| File _ddk.dzt (.zip) | Chỉ có khi dự án mở từ .dzt; mở bằng `DZTMO` trong AutoCAD DZTBA110 (hoặc gửi thẳng sang AutoCAD, mục 3.10) |
| Dự án .zip | `project.toml` + CSV, mở lại trên trang hoặc chạy trên máy |
| Tất cả (.zip) | Gom các file trên |

### 3.9 Chạy trên máy tính (không cần trình duyệt)

```
pip install -e ".[bao-cao]"
ddk thiet-ke examples/110kV_1mach/project.toml
ddk thiet-ke du_an/project.toml          # du_an là thư mục giải nén từ "Dự án .zip"
ddk nhap-dzt du_an.dzt thu_muc_ddk        # tạo dự án từ file .dzt
ddk chon-day --kv 500 --p 1800 --cos 0.95 --L 9 --tmax 4500 --mach 2 --phan-pha 4
ddk co-ly --day 330/43 --kv 500 --khoang-cot 450 --vung-gio II-A --tmin 5 --ttb 25 --tmax 40
ddk cach-dien --kv 500 --bat U160BS --o-nhiem trung_binh
ddk noi-dat --rho 300 --kv 500 --chieu-cao-cot 63
ddk tram                                  # trạm mẫu 110 kV; ddk tram --mau tram.json để lấy file số liệu
ddk danh-muc
```

Kết quả trên máy và trên web giống nhau vì dùng chung mô-đun ddk.

### 3.10 Kết nối AutoCAD (lệnh DZTWEB)

Trang web gửi trắc dọc, cột và dây sang AutoCAD đang mở trên **chính máy tính đó**, và lấy lại vị trí, loại cột bạn sửa trong bản
vẽ để tính lại và kiểm tra. Cần AutoCAD 2023 hoặc 2024 trên Windows, mở trang bằng Chrome, Edge hoặc Firefox trên cùng máy.

**Cài plugin (một lần)**

1. Ở khung **Kết nối AutoCAD** (cột kết quả của thẻ Đường dây) bấm **Tải plugin AutoCAD**, giải nén `DZTWEB_AutoCAD.zip`.
2. Đóng AutoCAD, chạy `DZTWEB\CaiDat.cmd` (chép vào `%APPDATA%\Autodesk\ApplicationPlugins`, không cần quyền quản trị).
3. Mở lại AutoCAD. Lần đầu AutoCAD có thể hỏi có nạp `DZTBA.Web.dll` không, chọn **Luôn nạp**.

Nếu đã cài DZTBA110 bản 2.5 trở lên thì lệnh DZTWEB có sẵn trong DZTBA, không cần cài thêm. Gỡ: chạy `GoCaiDat.cmd`.

**Dùng**

1. Trong AutoCAD mở hoặc tạo một bản vẽ, gõ `DZTWEB`. Dòng lệnh hiện **mã kết nối 6 số**.
2. Trên trang, nhập mã vào khung **Kết nối AutoCAD**, bấm **Kết nối**. Chrome, Edge có thể hỏi quyền truy cập thiết bị trên mạng
   cục bộ: chọn **Cho phép** (trang chỉ nói chuyện với máy của bạn qua địa chỉ 127.0.0.1).
3. Bấm **Tính toán** như thường, rồi **Gửi sang CAD**. AutoCAD vẽ trắc dọc (ngang 1 đơn vị = 1 m, đứng phóng 10 lần, in N 1/5000,
   Đ 1/500): mặt đất, đường khoảng cách an toàn yêu cầu (nét đứt), dây thấp nhất ở độ võng lớn nhất, giao chéo, block cột, bảng tên
   cột, loại cột, lý trình, khoảng cột và danh sách hạng mục không đạt. Khoảng cột và cột không đạt vẽ ở lớp `DZT-WEB-KHONGDAT` màu đỏ.
   Gửi lại thì bản vẽ cũ gửi từ web được xoá và vẽ lại đúng chỗ, phần bạn tự vẽ thêm giữ nguyên.
4. Rà và sửa trong CAD: kéo block cột theo phương ngang (`MOVE` hoặc kéo grip) để dời cột; bấm đúp vào block, sửa thuộc tính `LOAI`
   để đổi loại cột (đúng mã trong danh mục cột, bảng cuối thẻ Hướng dẫn); `COPY` block để thêm cột (đặt tên mới ở thuộc tính `TEN`);
   xoá block để bỏ cột.
5. Bấm **Lấy từ CAD và tính lại**. Trang đọc lý trình từ vị trí các block (so với đường mặt đất), **không rải lại cột** mà kiểm tra
   đúng tuyến cột trong CAD: khoảng cách an toàn, khoảng cột gió và trọng lượng, góc lái, cơ lý từng khoảng néo. Dòng thông báo nói
   số cột đã dời, đổi loại, thêm, bỏ. Nếu tích **Vẽ lại trong CAD sau khi tính** thì bản vẽ được vẽ lại theo kết quả mới (dây võng lại,
   tô đỏ chỗ không đạt).
6. Chọn block cột trong CAD thì cột đó tô vàng trên trắc dọc của trang. Bấm vào một cột trên trắc dọc của trang thì AutoCAD phóng tới và
   chọn cột đó.

Muốn quay về rải cột tự động thì bấm **Tính toán**. Đổi thông số (dây, khí hậu…) rồi bấm **Tính lại theo cột CAD** để kiểm tra lại cùng
tuyến cột. Gõ `DZTWEBTAT` để tắt cầu nối; mỗi lần gõ `DZTWEB` sau khi tắt có mã mới.

Dự án mở từ file .dzt: khi gửi sang CAD trang gửi kèm file `_ddk.dzt`. Nếu DZTBA110 đang chạy thì file được mở làm dự án hiện hành, dùng
tiếp `DZTMATCAT`, `DZTXUATBO`… như sau lệnh `DZTMO`; nếu không thì file lưu ở `%TEMP%\DZTWEB`.

Lưu ý:

- Cầu nối chỉ nghe trên 127.0.0.1 (cổng 47110 đến 47119), máy khác trong mạng không vào được. Chỉ trang
  `https://giang3e-web.github.io` và trang thử trên máy (`http://localhost`) được gửi lệnh, và phải đúng mã kết nối; nhập sai 10 lần
  thì mã tự đổi.
- Không dời đường mặt đất gửi từ web: lý trình cột được đo từ điểm đầu đường này. Dời cả bản vẽ (mặt đất cùng cột) thì không sao.
- Trang mở bên trong claude.ai không kết nối được AutoCAD; mở trang GitHub Pages trong trình duyệt.
- Nếu AutoCAD đang chạy một lệnh hoặc mở hộp thoại, trang báo AutoCAD đang bận: bấm Esc trong AutoCAD rồi thử lại.
## 4. Thiết kế từ bình đồ CAD

Thẻ **Bình đồ CAD** làm thay phần nhập tay tuyến và trắc dọc: mở bình đồ địa hình, chọn tim tuyến, trang tự lấy trắc dọc, vật giao
chéo, rải cột và tạo bộ bản vẽ. File bình đồ chỉ đọc trong trình duyệt, không gửi đi đâu.

### 4.1 Chuẩn bị file bình đồ

- Trang đọc file **DXF** (dạng chữ, ASCII). File **DWG** không đọc được trong trình duyệt: mở bằng AutoCAD, gõ `SAVEAS`, chọn
  kiểu *AutoCAD 2010 DXF* hoặc mới hơn (DXF nhị phân không đọc được), rồi mở file .dxf đó.
- **Đường đồng mức** phải có cao độ: polyline 3D, hoặc LWPOLYLINE, LINE có Elevation (cao độ Z) bằng cao độ đường đồng mức. Đường
  đồng mức vẽ phẳng ở cao độ 0 và chỉ ghi số bằng chữ thì trang không biết cao độ.
- **Điểm cao độ** (điểm mia, cao độ đo) nhận được ở ba dạng: chữ số (TEXT, MTEXT như “125.36”), POINT có Z, block (INSERT) có Z
  khác 0 hoặc có thuộc tính là số. Polyline 3D đặt trong lớp điểm cao độ (ví dụ tuyến đo) cũng được lấy theo từng đỉnh.
- Vật giao chéo (đường ô tô, đường sắt, sông suối, đường dây, nhà) nên nằm ở lớp riêng để gán mã cho cả lớp.
- Tim tuyến dự kiến có thể vẽ sẵn bằng một polyline (lớp tuỳ ý) hoặc vẽ trực tiếp trên trang.
- **Đơn vị bản vẽ**: trang đọc biến `$INSUNITS` của file (mét, mm, cm…). Nếu file không ghi, chọn ở ô **Đơn vị bản vẽ** cạnh nút mở
  file. Toạ độ VN-2000 theo mét dùng được trực tiếp. Bình đồ vẽ theo tỷ lệ in (ví dụ 1 đơn vị = 1 mm giấy của bản 1:2000) cần đổi
  ra mét trong CAD trước, hoặc chọn đơn vị sao cho chiều dài tuyến trên trang đúng với thực tế.
- File vài chục MB vẫn mở được nhưng chậm; nên xoá bớt lớp không cần (chữ, ký hiệu, khung tên) trước khi lưu DXF.

### 4.2 Mở file và gán lớp

1. Bấm **Mở bình đồ .dxf**, chọn file. Bình đồ hiện ở khung bên phải; dòng chữ trên cùng cho biết số đường, số điểm cao độ, số lớp và
   đơn vị bản vẽ.
2. Ở mục **1. Lớp bản vẽ**, mỗi lớp có ô đánh dấu để ẩn, hiện trên bình đồ và ô **Dùng làm**:
   - *Đường đồng mức (có cao độ)*: trang tự chọn cho lớp có từ 3 polyline có cao độ trở lên.
   - *Điểm cao độ*: trang tự chọn cho lớp có từ 5 số cao độ, POINT hoặc block có cao độ trở lên.
   - *Giao chéo: …*: chọn loại vật (đường ô tô, cao tốc, đường sắt, sông có hoặc không có tàu, đường dây, dây thông tin, nhà, cây,
     đê). Mỗi chỗ tuyến cắt đường của lớp đó là một giao chéo; hai mép đường gần nhau (dưới 40 m) gộp thành một, chiều rộng lấy bằng
     khoảng cách hai mép.
   - Lớp nào gán sai thì đổi lại ô Dùng làm. Kiểm tra kỹ các lớp trang tự chọn, nhất là khi bình đồ có lớp chữ số khác (số hiệu cọc,
     số nhà) dễ bị hiểu là cao độ.
3. Khung bình đồ: kéo chuột để di chuyển, cuộn chuột để phóng to, thu nhỏ; nút **Vừa khung**, **+**, **−**.

### 4.3 Chọn tuyến

- **Chọn polyline tuyến**: bấm nút, đưa chuột tới polyline tim tuyến (đường được tô xanh), bấm chọn. Trang lấy các đỉnh của polyline
  làm điểm đầu, điểm góc, điểm cuối. Lớp đồng mức không chọn được để tránh chọn nhầm.
- **Vẽ tuyến**: bấm nút, bấm lần lượt điểm đầu, các điểm góc, điểm cuối trên bình đồ; phím Backspace xoá điểm vừa thêm; bấm nút
  Vẽ tuyến lần nữa để kết thúc.
- **Đảo chiều** nếu điểm đầu (tam giác đỏ) nằm sai phía. **Xoá tuyến** để làm lại.
- Polyline vẽ tay thường có nhiều đỉnh gần thẳng hàng hoặc sát nhau. Hai ô bên dưới bỏ các đỉnh có góc lái nhỏ hơn giá trị nhập (mặc
  định 1°) và các đỉnh cách đỉnh trước dưới giá trị nhập (mặc định 30 m), để không sinh cột néo thừa. Đặt 0 để giữ mọi đỉnh.

### 4.4 Lấy trắc dọc

1. Nhập **Lấy điểm cao độ cách tuyến tối đa** (mặc định 20 m): điểm cao độ xa tuyến hơn bị bỏ qua. Đường đồng mức luôn lấy tại giao
   điểm với tim tuyến.
2. Chọn **Khu vực trắc dọc** mặc định (ví dụ `dat_co_gioi`, `kho_di_lai`). Muốn chia khu vực theo đoạn thì sửa cột `area` trong bảng
   trắc dọc ở thẻ Đường dây sau khi tính.
3. Bấm **Lấy trắc dọc**. Trang báo chiều dài tuyến, số điểm góc, số điểm trắc dọc theo từng nguồn, vẽ trắc dọc thu nhỏ (vạch vàng là
   giao chéo) và bảng giao chéo.
4. Đọc các dòng cảnh báo màu đỏ:
   - *Đoạn đầu hoặc cuối tuyến không có số liệu cao độ*: cao độ lấy bằng điểm gần nhất; nên kéo dài đồng mức hoặc bổ sung điểm.
   - *Khoảng trống cao độ lớn nhất … m*: giữa hai điểm có số liệu trắc dọc nối thẳng; khoảng trống trên 150 m nên bổ sung điểm cao
     độ, nhất là qua đồi, khe.
5. Chiều cao vật giao chéo lấy theo mặc định (đường sắt 4,5 m, đường dây 12 m, dây thông tin 7 m, nhà 6 m, cây 5 m, đường ô tô và
   mặt nước 0 m). Cần sửa thì sửa ở bảng Giao chéo của thẻ Đường dây rồi tính lại.

### 4.5 Rải cột và tạo bản vẽ

1. Ở mục **4. Rải cột và bản vẽ**, chọn **Cấp điện áp**, **Số mạch**, **Dây dẫn** và đặt **Tên công trình**. Phụ tải, dây chống sét,
   cách điện, khí hậu lấy từ dự án đang mở ở thẻ Đường dây; nếu chọn cấp điện áp khác dự án đó, các thông số này lấy theo dự án mẫu
   cùng cấp. Kiểm tra lại các thông số ở thẻ Đường dây trước khi dùng kết quả.
2. Bấm **Rải cột và tạo bản vẽ**. Trang tạo dự án mới (tuyến, trắc dọc, giao chéo từ bình đồ), chọn dây, tính cơ lý, rải cột, kiểm
   tra như thẻ Đường dây. Kết luận hiện ngay; cột hiện trên bình đồ (tròn là cột đỡ, vuông là cột néo, đỏ là cột có hạng mục không
   đạt).
3. Bấm nút để tải:

| Nút | Nội dung |
|---|---|
| Bộ bản vẽ và thuyết minh (.zip) | Năm bản vẽ DXF dưới đây cùng `tinh_toan.xlsx` và `thuyet_minh.docx` |
| Bình đồ tuyến | `binh_do_tuyen.dxf`: tim tuyến, cột (tên, loại), góc lái dạng độ phút, vạch lý trình 100 m và mốc Km, chiều dài khoảng cột. Toạ độ và đơn vị giữ như bình đồ gốc: chèn bằng `INSERT` hoặc `XREF` tại 0,0 tỷ lệ 1 là chồng khớp |
| Trắc dọc | `trac_doc.dxf`: mặt đất, đường khoảng cách an toàn yêu cầu, dây thấp nhất ở độ võng lớn nhất, cột, giao chéo, bảng số liệu |
| Sơ đồ cột | `so_do_cot.dxf`: sơ đồ từng loại cột dùng trên tuyến (thân, xà, chuỗi cách điện, điểm treo dây chống sét, kích thước chiều cao), ghi nguồn số liệu: Tập 4.2, file .dzt hay giả định |
| Bảng kê cột | `bang_ke_cot.dxf`: tên, loại, lý trình, khoảng cột, cao độ, góc lái, nối đất của từng cột |
| Bảng căng dây | `bang_cang_day.dxf`: ứng suất, độ võng theo nhiệt độ cho từng khoảng néo |

Sau đó bấm **Xem chi tiết ở thẻ Đường dây** để xem đủ kết quả, sửa số liệu (ví dụ chia khu vực trắc dọc, sửa chiều cao giao chéo,
đánh dấu điểm không đặt được cột bằng cột `no_tower` của trắc dọc) rồi bấm **Tính toán** lại. Nút **Bộ bản vẽ DXF (.zip)** ở thẻ
Đường dây tạo lại bộ bản vẽ theo số liệu đã sửa.

Các file DXF ghi theo định dạng R12 (mở được bằng mọi bản AutoCAD, ZWCAD, GstarCAD, BricsCAD, LibreCAD), chữ tiếng Việt có dấu,
kiểu chữ VN dùng font Arial. Mỗi loại nét nằm ở lớp riêng (ví dụ bình đồ: TUYEN, COT_DO, COT_NEO, TEN_COT, GOC_LAI, LY_TRINH, KHOANG_COT; sơ đồ cột: COT, XA, CACH_DIEN, DCS, KICH_THUOC) để đổi màu, nét theo mẫu của đơn vị.

### 4.6 Giới hạn

- Chưa đọc DWG, DXF nhị phân, khối 3D (mesh, TIN). Mặt địa hình dạng lưới tam giác cần xuất ra đường đồng mức hoặc điểm cao độ trước.
- Trắc dọc lấy theo tim tuyến; chưa lấy trắc ngang, chưa tính cao độ lệch pha ở sườn dốc.
- Bộ bản vẽ chưa có bản vẽ móng, tiếp địa chi tiết, khung tên theo mẫu; chưa xuất PDF.
- Bình đồ tuyến là bản vẽ riêng để chồng lên bình đồ gốc, không sửa file gốc.

## 5. Tính nhanh

| Phép tính | Nhập | Kết quả |
|---|---|---|
| Chọn tiết diện dây | U, P, cosφ, chiều dài, Tmax, ΔU cho phép, số mạch, phân pha | Dây chọn, I, Jkt, F kinh tế, r0, x0, ΔU, ΔP, ΔA, bảng kiểm tra |
| Cơ lý dây và bảng căng dây | Dây, U, khoảng cột đại biểu, vùng gió hoặc W0, nhiệt độ, băng, địa hình, độ cao quy đổi, các khoảng cột thực tế, dải nhiệt độ | Ứng suất, độ võng các trạng thái, trạng thái khống chế, khoảng cột tới hạn, bảng căng dây |
| Số bát cách điện | U, loại bát, mức ô nhiễm, độ cao | Số bát đỡ / néo, chiều dài chuỗi, khoảng cách cách điện tại cột |
| Nối đất cột | ρ, U, chiều cao cột, có dây chống sét, khu dân cư | Điện trở yêu cầu (Bảng 1.18), phương án tia, R tính |

## 6. Trạm biến áp

1. Mở thẻ **Trạm biến áp**, bấm **Nạp số liệu trạm mẫu** (trạm 110/22 kV 63 MVA mẫu của phần mềm DZTBA110).
2. Sửa số liệu ở các mục: máy biến áp, thiết bị và ngắn mạch, chống sét van, cáp lộ tổng, thanh cái, tự dùng và ắc quy, nối đất, mặt bằng
   và độ cao cần bảo vệ (các độ cao cách nhau bằng dấu `;`, ví dụ `3;8;11`).
3. Sửa bảng **Phụ tải tự dùng** (đánh dấu “Sửa chữa” cho phụ tải chỉ dùng khi sửa chữa) và bảng **Kim thu sét** (toạ độ X, Y trên mặt bằng
   trạm, gốc ở góc dưới bên trái, và độ cao đỉnh kim). Bấm **Thêm dòng** hoặc **×** để thêm, xoá.
4. Bấm **Tính trạm**.

Kết quả gồm:

- Dòng kết luận, bảng kiểm tra (không đạt tô đỏ).
- **Bản đồ vùng bảo vệ chống sét**: mặt bằng trạm chia ô 1 m, ô đỏ là chưa được bảo vệ ở độ cao đang chọn, vòng nét đứt là bán kính bảo
  vệ rx của từng kim. Bấm các nút “hx = … m” để đổi độ cao.
- Các nhóm tính toán: dòng điện và ngắn mạch (dòng ngắn mạch phía hạ để 0 thì tính qua máy biến áp theo Un với hệ số 1,1), tự dùng,
  ắc quy NiCd, chống sét van (Uc, Ur), cáp lộ tổng, thanh cái (ống: ứng suất tĩnh ≤ 160, tổng ≤ 220 N/mm²; dây mềm: dòng cho phép,
  ổn định nhiệt, lực căng), nối đất IEEE 80 (Rg, Em, Es, GPR, tiết diện dây lưới), bán kính bảo vệ từng kim, bể dầu.
- Tải **Excel**, **Word**, **JSON**.

Đã lược so với phần mềm AutoCAD DZTBA110: chưa kiểm tra khoảng cách theo bố trí ngăn lộ, chưa đếm thiết bị theo ngăn, chưa kiểm tra tỷ số
CT từng ngăn, chưa vẽ mặt bằng, chưa tính chiếu sáng, biến dòng, biến điện áp.

## 7. Đường dây 500 kV

- Thư viện có cột 2 mạch theo sơ đồ cột Tập 4.2 mục I.1: cột đỡ **Đ52-63, Đ52-67**, cột néo 1 thân **N521-58A/B, N521-62A/B**, cột néo
  2 thân **N522-51, 57, 60 (C/D/E)**. Trong bảng mã viết `D52-…` (không dấu).
- Chiều cao cột và cao độ xà dưới suy từ kích thước sơ đồ (Đ52-63: xà dưới 37,5 m, khoảng xà 10,5 m; N521: khoảng xà 11,4 m, dây chống
  sét cao hơn xà trên 5,5 m). **Tầm xà, khoảng cột gió và trọng lượng cho phép, góc lái của từng cột là giả định**; N522 lấy khoảng xà
  như N521 (giả định). Nên nhập bảng loại cột thật của dự án.
- Bát mặc định U160BS, dây chống sét mặc định OPGW-120 (thông số giả định), khoảng cột thiết kế mặc định 450 m.

## 8. Thư viện block CAD

`blocks/ThuVienBlock.dwg` (trong kho mã) có sẵn 24 loại cột 110 kV và 4 loại móng trụ theo Tập 4.2, vẽ theo mét. Dùng với phần mềm
AutoCAD DZTBA110 (lệnh `DZTGANKHOI` gán block cho loại cột, loại móng; `DZTVETUDONG` đặt cột, móng và treo dây), hoặc chèn bằng
`INSERT` trong AutoCAD. Block cột vẽ mặt chính, không kèm móng; block móng vẽ mặt đứng cả móng.

## 9. Giả định và giới hạn

- Giả định cần đối chiếu: E, α của dây ACSR; thông số dây chống sét, OPGW, bát cách điện; W0 theo vùng gió và hệ số k(ze) theo
  TCVN 2737:1995; tên cột, tầm xà, khoảng cột cho phép, góc của cột (trừ chiều cao cột 110/220/500 kV lấy từ Tập 4.2); dự phòng khoảng
  cách 0,5 m; Umax và khoảng cách trung bình hình học mặc định.
- Chưa tính kết cấu cột, móng, lực đầu cột.
- Khoảng cách giao chéo ĐDK lấy trị số nhỏ nhất của Bảng 2.38, chưa nội suy theo khoảng cách đến cột.
- Góc lệch chuỗi sứ chỉ báo giá trị, chưa so với khoảng trống cửa sổ cột.
- Rải cột tối ưu cục bộ (tham lam có quay lui), chưa tối ưu toàn tuyến.
- Trắc dọc lấy từ bình đồ CAD phụ thuộc mật độ đồng mức và điểm cao độ; xem giới hạn ở mục 4.6.

## 10. Câu hỏi thường gặp

**Trang đứng ở “Đang tải bộ tính Python…”?** Trang cần tải Pyodide từ cdn.jsdelivr.net. Kiểm tra mạng, tường lửa công ty, rồi tải lại trang.

**Bấm tải mà không thấy file?** Trình duyệt có thể chặn tải nhiều file liên tiếp; cho phép tải trong thanh địa chỉ, hoặc dùng nút “Tất cả (.zip)”.

**Mở file DXF thế nào?** Giải nén file `.zip` rồi mở `trac_doc.dxf` bằng AutoCAD, BricsCAD, LibreCAD hoặc chèn vào bản vẽ bằng `INSERT`.

**Sao kết quả khác phần mềm cũ?** Kiểm tra cùng số liệu đầu vào (W0, nhiệt độ, dây, bảng loại cột, khoảng cách yêu cầu) và các giả định ở thẻ “Giả định”.

**Số liệu có bị gửi đi không?** Không. Mọi phép tính chạy trong trình duyệt; trang chỉ tải bộ tính từ CDN và file của trang.
