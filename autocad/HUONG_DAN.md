# Plugin AutoCAD DZTWEB: nối trang web TK-DZ với AutoCAD

Lệnh `DZTWEB` mở cầu nối chỉ trên máy này (127.0.0.1, cổng 47110 đến 47119) để trang
https://giang3e-web.github.io/TK-DZ110-220kV/ vẽ trắc dọc, cột, dây vào bản vẽ đang mở và lấy lại vị trí, loại cột đã sửa.
`DZTWEBTAT` tắt cầu nối. Cách dùng đầy đủ: Hướng dẫn sử dụng trên trang, mục 3.10.

Cài: đóng AutoCAD, chạy `CaiDat.cmd`, mở lại AutoCAD 2023 hoặc 2024, gõ `DZTWEB`. Gỡ: `GoCaiDat.cmd`.

Biên dịch lại (không cần cài AutoCAD, thư viện AutoCAD lấy từ NuGet `AutoCAD.NET` 24.2):

```
dotnet build -c Release        # ra DZTWEB.bundle/Contents/DZTBA.Web.dll
```

Mã nguồn `src/CauNoiWeb.cs` giống hệt mô-đun `DZTBA.Web` trong phần mềm DZTBA110 (từ bản 2.5). Plugin này không chứa số liệu dự án nào.
Nếu đã cài DZTBA110 bản 2.5 trở lên thì không cần cài DZTWEB.bundle.

Giao thức (JSON, tiêu đề `X-DZT-Ma` = mã 6 số): `GET /ping`, `GET /trangthai`, `GET /chon` (tên cột đang chọn),
`POST /ve` (trắc dọc từ `webapp.cad_payload()`), `GET /lay` (cột trong bản vẽ: tên, loại, lý trình hiện tại và lúc gửi),
`POST /tim` (`{"ten": ...}` phóng tới và chọn cột), `POST /dzt` (`{"ten", "noi_dung"}` file dự án DZTBA).
