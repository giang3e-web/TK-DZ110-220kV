using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.Colors;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.EditorInput;
using Autodesk.AutoCAD.Geometry;
using Autodesk.AutoCAD.GraphicsInterface;
using Autodesk.AutoCAD.Runtime;
using AcApp = Autodesk.AutoCAD.ApplicationServices.Core.Application;
using Exception = System.Exception;
using Polyline = Autodesk.AutoCAD.DatabaseServices.Polyline;

[assembly: CommandClass(typeof(DZTBA.Web.LenhWeb))]

// Cau noi giua trang web TK-DZ (https://giang3e-web.github.io/TK-DZ110-220kV/) va AutoCAD.
// Lenh DZTWEB mo mot cong HTTP chi tren may nay (127.0.0.1, cong 47110..47119). Trang web gui trac doc, cot,
// day sang de ve; lay lai vi tri, loai cot nguoi dung da sua trong ban ve de tinh lai va ra soat.
// Mo dun nay khong phu thuoc DZTBA.Core, DZTBA.Cad: dung duoc doc lap. Neu DZTBA.Cad da nap thi file .dzt
// gui tu web duoc mo luon lam du an hien hanh (nhu lenh DZTMO).
namespace DZTBA.Web
{
    public class LenhWeb
    {
        static void Bao(string s) { var d = AcApp.DocumentManager.MdiActiveDocument; if (d != null) d.Editor.WriteMessage("\n" + s); }

        [CommandMethod("DZTWEB")]
        public void Bat()
        {
            try
            {
                if (!CauNoi.DangChay) CauNoi.Bat();
                Bao("Cầu nối web DZTWEB " + CauNoi.PHIEN_BAN + " đang chạy trên máy này (127.0.0.1:" + CauNoi.Cong + ").");
                Bao("MÃ KẾT NỐI: " + CauNoi.Ma.Substring(0, 3) + " " + CauNoi.Ma.Substring(3) + "   (nhập mã này trên trang web, mục Kết nối AutoCAD)");
                Bao("Trang web: " + CauNoi.TRANG + "   Tắt cầu nối: DZTWEBTAT");
            }
            catch (Exception e) { Bao("LỖI: " + e.Message); }
        }

        [CommandMethod("DZTWEBTAT")]
        public void Tat() { CauNoi.Tat(); Bao("Đã tắt cầu nối web."); }
    }

    public class LoiBan : Exception { public LoiBan(string s) : base(s) { } }
    public class LoiYeuCau : Exception { public int Ma; public LoiYeuCau(int ma, string s) : base(s) { Ma = ma; } }

    /// May chu HTTP rat nho tren 127.0.0.1. Moi thao tac voi ban ve duoc dua ve luong chinh cua AutoCAD.
    public static class CauNoi
    {
        public const string APP = "DZTWEB", PHIEN_BAN = Http.CauNoiPhienBan, TRANG = "https://giang3e-web.github.io/TK-DZ110-220kV/";
        public const int CONG_DAU = 47110;
        static TcpListener nghe; static System.Windows.Forms.Control ctl;
        public static int Cong; static readonly MaKetNoi CongVao = new MaKetNoi(KhiDoiMa);
        public static string Ma { get { return CongVao.Ma; } }
        static void KhiDoiMa()
        {
            var c = ctl;
            if (c != null) c.BeginInvoke((Action)(() => { var d = AcApp.DocumentManager.MdiActiveDocument; if (d != null) d.Editor.WriteMessage("\nDZTWEB: nhập sai mã quá 10 lần, đã đổi mã kết nối. Gõ DZTWEB để xem mã mới."); }));
        }
        class Viec { public Action A; public volatile bool Bo; }
        static readonly Queue<Viec> hang = new Queue<Viec>(); static bool choRanh;
        static volatile string[] chon = new string[0]; static volatile string tenBanVe = "";
        static readonly HashSet<Document> moc = new HashSet<Document>();
        public static bool DangChay { get { return nghe != null; } }

        public static void Bat()
        {
            ctl = new System.Windows.Forms.Control(); ctl.CreateControl(); var h = ctl.Handle;
            CongVao.DoiMa();
            for (int p = CONG_DAU; p < CONG_DAU + 10 && nghe == null; p++)
            {
                try { var l = new TcpListener(IPAddress.Loopback, p); l.Start(); nghe = l; Cong = p; } catch (SocketException) { }
            }
            if (nghe == null) throw new Exception("Không mở được cổng " + CONG_DAU + " đến " + (CONG_DAU + 9) + " trên máy này. Hãy đóng bớt phiên AutoCAD khác đang chạy DZTWEB.");
            var t = new Thread(Nghe) { IsBackground = true, Name = "DZTWEB" }; t.Start(nghe);
            MocChon(); AcApp.DocumentManager.DocumentActivated += KhiDoiBanVe;
        }

        public static void Tat()
        {
            var l = nghe; nghe = null; try { if (l != null) l.Stop(); } catch { }
            try { AcApp.DocumentManager.DocumentActivated -= KhiDoiBanVe; } catch { }
            foreach (var d in moc) try { d.ImpliedSelectionChanged -= KhiChon; } catch { }
            moc.Clear(); chon = new string[0];
        }


        // ------------------------------------------------------------ chon doi tuong trong CAD
        static void MocChon() { var d = AcApp.DocumentManager.MdiActiveDocument; if (d == null) return; if (moc.Add(d)) d.ImpliedSelectionChanged += KhiChon; CapNhatChon(d); }
        static void KhiDoiBanVe(object s, DocumentCollectionEventArgs e) { MocChon(); }
        static void KhiChon(object s, EventArgs e) { CapNhatChon(s as Document); }
        static void CapNhatChon(Document d)
        {
            try
            {
                if (d == null) { chon = new string[0]; return; }
                tenBanVe = Path.GetFileName(d.Name);
                var r = d.Editor.SelectImplied();
                chon = r.Status == PromptStatus.OK && r.Value != null ? VeWeb.TenCot(d.Database, r.Value.GetObjectIds()) : new string[0];
            }
            catch { }
        }

        // ------------------------------------------------------------ dua viec ve luong chinh
        static T Goi<T>(Func<Document, T> f, int ms = 45000)
        {
            T kq = default(T); Exception loi = null; var xong = new ManualResetEventSlim(false);
            var v = new Viec();
            v.A = () =>
            {
                try
                {
                    if (v.Bo) return;
                    var doc = AcApp.DocumentManager.MdiActiveDocument;
                    if (doc == null) throw new LoiYeuCau(409, "AutoCAD chưa mở bản vẽ nào. Hãy mở hoặc tạo một bản vẽ rồi thử lại.");
                    using (doc.LockDocument()) kq = f(doc);
                }
                catch (Exception e) { loi = e; }
                finally { xong.Set(); }
            };
            lock (hang) hang.Enqueue(v);
            var c = ctl; if (c == null) throw new LoiYeuCau(503, "Cầu nối đã tắt.");
            c.BeginInvoke((Action)ChayHang);
            if (!xong.Wait(ms)) { v.Bo = true; throw new LoiBan("AutoCAD đang bận (đang chạy một lệnh hoặc mở hộp thoại). Bấm Esc trong AutoCAD rồi thử lại."); }
            if (loi != null) throw loi;
            return kq;
        }
        static void ChayHang()
        {
            var doc = AcApp.DocumentManager.MdiActiveDocument;
            if (doc != null && !string.IsNullOrEmpty(doc.CommandInProgress)) { if (!choRanh) { choRanh = true; AcApp.Idle += KhiRanh; } return; }
            while (true) { Viec v; lock (hang) { if (hang.Count == 0) break; v = hang.Dequeue(); } if (!v.Bo) v.A(); }
        }
        static void KhiRanh(object s, EventArgs e) { AcApp.Idle -= KhiRanh; choRanh = false; ChayHang(); }

        // ------------------------------------------------------------ HTTP
        static void Nghe(object o)
        {
            var l = (TcpListener)o;
            while (true)
            {
                TcpClient c; try { c = l.AcceptTcpClient(); } catch { return; }
                ThreadPool.QueueUserWorkItem(_ => { try { Http.XuLy(c, Cong, CongVao, Tuyen); } catch { } finally { try { c.Close(); } catch { } } });
            }
        }

        static object Tuyen(string pt, string duong, Dictionary<string, object> d)
        {
            switch (pt + " " + duong)
            {
                case "GET /trangthai": return Goi(doc => VeWeb.TrangThai(doc));
                case "GET /chon": return new Dictionary<string, object> { { "chon", chon }, { "ban_ve", tenBanVe } };
                case "GET /lay": return Goi(doc => VeWeb.Lay(doc));
                case "POST /ve": return Goi(doc => VeWeb.VeTracDoc(doc, d), 120000);
                case "POST /tim": return Goi(doc => VeWeb.Tim(doc, VeWeb.Chu(d, "ten")));
                case "POST /dzt": return Goi(doc => MoDzt(doc, d));
            }
            throw new LoiYeuCau(404, "Không có chức năng " + duong + ".");
        }

        /// Luu file .dzt gui tu web vao thu muc tam; neu DZTBA.Cad da nap thi mo lam du an hien hanh.
        static object MoDzt(Document doc, Dictionary<string, object> d)
        {
            string ten = VeWeb.Chu(d, "ten"), nd = VeWeb.Chu(d, "noi_dung");
            if (string.IsNullOrWhiteSpace(nd)) throw new LoiYeuCau(400, "Không có nội dung file .dzt.");
            ten = new string(Path.GetFileName(ten ?? "").Where(ch => !Path.GetInvalidFileNameChars().Contains(ch)).ToArray());
            if (!ten.EndsWith(".dzt", StringComparison.OrdinalIgnoreCase)) ten += ".dzt"; if (ten == ".dzt") ten = "du_an_web.dzt";
            string dir = Path.Combine(Path.GetTempPath(), "DZTWEB"); Directory.CreateDirectory(dir); string f = Path.Combine(dir, ten);
            File.WriteAllText(f, nd, new UTF8Encoding(true));
            bool mo = false; string loi = null;
            var asm = AppDomain.CurrentDomain.GetAssemblies().FirstOrDefault(a => a.GetName().Name == "DZTBA.Cad");
            var t = asm == null ? null : asm.GetType("DZTBA.Phien"); var m = t == null ? null : t.GetMethod("Mo", BindingFlags.Public | BindingFlags.Static);
            if (m != null) { try { m.Invoke(null, new object[] { f }); mo = true; } catch (TargetInvocationException e) { loi = (e.InnerException ?? e).Message; } }
            doc.Editor.WriteMessage("\nDZTWEB: đã nhận file dự án " + f + (mo ? ", đã mở làm dự án hiện hành (dùng DZT, DZTMATCAT, DZTXUATBO như bình thường)." : loi != null ? ". Không mở được: " + loi : ". Mở bằng lệnh DZTMO của DZTBA."));
            return new Dictionary<string, object> { { "file", f }, { "da_mo", mo }, { "loi_mo", loi } };
        }
    }

    /// Ma ket noi 6 chu so; nhap sai 10 lan lien tiep thi doi ma.
    public sealed class MaKetNoi
    {
        readonly Action khiDoi; int sai; public string Ma { get; private set; }
        public MaKetNoi(Action khiDoi) { this.khiDoi = khiDoi; DoiMa(); }
        public void DoiMa()
        {
            var b = new byte[4]; using (var r = RandomNumberGenerator.Create()) r.GetBytes(b);
            Ma = (BitConverter.ToUInt32(b, 0) % 1000000).ToString("000000"); sai = 0;
        }
        public bool Dung(string m)
        {
            m = (m ?? "").Replace(" ", ""); string a = Ma; int x = m.Length == a.Length ? 0 : 1;
            for (int i = 0; i < Math.Min(m.Length, a.Length); i++) x |= m[i] ^ a[i];
            if (x == 0) { sai = 0; return true; }
            if (Interlocked.Increment(ref sai) >= 10) { DoiMa(); if (khiDoi != null) khiDoi(); }
            return false;
        }
    }

    /// May chu HTTP/1.1 toi gian (moi ket noi mot yeu cau), khong dung kieu du lieu AutoCAD de thu duoc doc lap.
    public static class Http
    {
        public const string CauNoiPhienBan = "1.0.0";
        static readonly string[] NguonCoDinh = { "https://giang3e-web.github.io" };
        public static readonly JavaScriptSerializer Js = new JavaScriptSerializer { MaxJsonLength = int.MaxValue, RecursionLimit = 256 };
        public static bool NguonHopLe(string o)
        {
            if (string.IsNullOrEmpty(o)) return true; // khong phai trinh duyet (vd. curl): van can ma ket noi
            o = o.TrimEnd('/');
            if (NguonCoDinh.Contains(o, StringComparer.OrdinalIgnoreCase)) return true;
            Uri u; if (Uri.TryCreate(o, UriKind.Absolute, out u) && u.Scheme == "http" && (u.Host == "localhost" || u.Host == "127.0.0.1")) return true; // thu tren may: python -m http.server
            var them = Environment.GetEnvironmentVariable("DZTWEB_NGUON"); // them nguon, cach nhau dau phay
            return !string.IsNullOrEmpty(them) && them.Split(',').Select(x => x.Trim().TrimEnd('/')).Contains(o, StringComparer.OrdinalIgnoreCase);
        }

        public static void XuLy(TcpClient c, int Cong, MaKetNoi maKn, Func<string, string, Dictionary<string, object>, object> tuyen)
        {
            c.ReceiveTimeout = 20000; c.SendTimeout = 20000; var s = c.GetStream();
            var buf = new MemoryStream(); var b = new byte[16384]; int hEnd = -1;
            while (hEnd < 0)
            {
                int n = s.Read(b, 0, b.Length); if (n <= 0) return; buf.Write(b, 0, n);
                hEnd = TimCuoiDau(buf.GetBuffer(), (int)buf.Length); if (hEnd < 0 && buf.Length > 65536) return;
            }
            var all = buf.ToArray(); var head = Encoding.UTF8.GetString(all, 0, hEnd).Split(new[] { "\r\n" }, StringSplitOptions.None);
            var dong = head[0].Split(' '); if (dong.Length < 2) return; string pt = dong[0].ToUpperInvariant(), duong = dong[1].Split('?')[0];
            var h = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            foreach (var x in head.Skip(1)) { int k = x.IndexOf(':'); if (k > 0) h[x.Substring(0, k).Trim()] = x.Substring(k + 1).Trim(); }
            string origin; h.TryGetValue("Origin", out origin); string host; h.TryGetValue("Host", out host);
            bool nguonOk = NguonHopLe(origin);
            if (host != "127.0.0.1:" + Cong && host != "localhost:" + Cong) { Gui(s, 403, null, Loi("Sai địa chỉ máy chủ.")); return; }
            if (pt == "OPTIONS") { Gui(s, nguonOk ? 204 : 403, nguonOk ? origin : null, null); return; }
            if (!nguonOk) { Gui(s, 403, null, Loi("Trang web " + origin + " không được phép điều khiển AutoCAD.")); return; }
            int dai = 0; string cl; if (h.TryGetValue("Content-Length", out cl)) int.TryParse(cl, out dai);
            if (dai > 64 * 1024 * 1024) { Gui(s, 413, origin, Loi("Số liệu quá lớn.")); return; }
            var than = new MemoryStream(); than.Write(all, hEnd + 4, all.Length - hEnd - 4);
            while (than.Length < dai) { int n = s.Read(b, 0, b.Length); if (n <= 0) break; than.Write(b, 0, n); }
            string body = Encoding.UTF8.GetString(than.ToArray());
            int ma = 200; object kq;
            try { kq = Tuyen(pt, duong, h, body, maKn, tuyen); }
            catch (LoiYeuCau e) { ma = e.Ma; kq = Loi(e.Message); }
            catch (LoiBan e) { ma = 409; kq = Loi(e.Message); }
            catch (Exception e) { ma = 500; kq = Loi(e.Message); }
            Gui(s, ma, origin, kq);
        }

        /// Xu ly mot yeu cau: kiem tra may chu, nguon, ma ket noi roi goi tuyen(phuong thuc, duong dan, JSON).
        static object Tuyen(string pt, string duong, Dictionary<string, string> h, string body, MaKetNoi ma, Func<string, string, Dictionary<string, object>, object> tuyen)
        {
            if (duong == "/ping") return new Dictionary<string, object> { { "ung_dung", "DZTWEB" }, { "phien_ban", CauNoiPhienBan }, { "can_ma", true } };
            string m; h.TryGetValue("X-DZT-Ma", out m);
            if (!ma.Dung(m)) throw new LoiYeuCau(401, "Sai mã kết nối. Gõ DZTWEB trong AutoCAD để xem mã.");
            Dictionary<string, object> d = null;
            if (pt == "POST")
            {
                try { d = Js.DeserializeObject(string.IsNullOrWhiteSpace(body) ? "{}" : body) as Dictionary<string, object>; } catch (ArgumentException) { }
                if (d == null) throw new LoiYeuCau(400, "Số liệu gửi sang không đúng dạng JSON.");
            }
            return tuyen(pt, duong, d);
        }

        static int TimCuoiDau(byte[] b, int n) { for (int i = 3; i < n; i++) if (b[i - 3] == 13 && b[i - 2] == 10 && b[i - 1] == 13 && b[i] == 10) return i - 3; return -1; }
        static Dictionary<string, object> Loi(string s) { return new Dictionary<string, object> { { "loi", s } }; }

        static void Gui(Stream s, int ma, string origin, object kq)
        {
            byte[] than = kq == null ? new byte[0] : Encoding.UTF8.GetBytes(Js.Serialize(kq));
            string ten = ma == 200 ? "OK" : ma == 204 ? "No Content" : ma == 400 ? "Bad Request" : ma == 401 ? "Unauthorized" : ma == 403 ? "Forbidden" : ma == 404 ? "Not Found" : ma == 409 ? "Conflict" : ma == 413 ? "Payload Too Large" : ma == 503 ? "Service Unavailable" : "Internal Server Error";
            var sb = new StringBuilder();
            sb.Append("HTTP/1.1 ").Append(ma).Append(' ').Append(ten).Append("\r\n");
            sb.Append("Content-Type: application/json; charset=utf-8\r\nCache-Control: no-store\r\nConnection: close\r\nX-Content-Type-Options: nosniff\r\n");
            if (!string.IsNullOrEmpty(origin))
                sb.Append("Access-Control-Allow-Origin: ").Append(origin).Append("\r\nVary: Origin\r\nAccess-Control-Allow-Methods: GET, POST, OPTIONS\r\nAccess-Control-Allow-Headers: Content-Type, X-DZT-Ma\r\nAccess-Control-Allow-Private-Network: true\r\nAccess-Control-Max-Age: 600\r\n");
            sb.Append("Content-Length: ").Append(than.Length).Append("\r\n\r\n");
            var h = Encoding.ASCII.GetBytes(sb.ToString()); s.Write(h, 0, h.Length); if (than.Length > 0) s.Write(than, 0, than.Length); s.Flush();
        }

    }

    /// Ve trac doc gui tu web va doc lai cot nguoi dung da sua.
    /// Toa do theo mm giay nhan ti le S = 5: 1 don vi ban ve = 1 m theo phuong ngang, cao do phong 10 lan
    /// (giay N 1/5000, D 1/500 nhu to mat cat doc cua DZTBA).
    public static class VeWeb
    {
        const string APP = CauNoi.APP;
        const double KX = 0.2, KY = 2, S = 5;
        public const string L_KHUNG = "DZT-KHUNG", L_CHU = "DZT-CHU", L_MANH = "DZT-MANH", L_DAT = "DZT-DATTUNHIEN", L_DAY = "DZT-DAYDAN", L_COT = "DZT-COT", L_DUT = "DZT-NETDUT", L_GC = "DZT-THANHCAI", L_LOI = "DZT-WEB-KHONGDAT", L_CHON = "DZT-WEB-NHAN";
        static readonly Dictionary<string, short[]> Mau = new Dictionary<string, short[]> { { L_KHUNG, new short[] { 7, 50 } }, { L_CHU, new short[] { 7, 18 } }, { L_MANH, new short[] { 8, 9 } }, { L_DAT, new short[] { 32, 40 } }, { L_DAY, new short[] { 1, 30 } }, { L_COT, new short[] { 6, 40 } }, { L_DUT, new short[] { 30, 13 } }, { L_GC, new short[] { 2, 35 } }, { L_LOI, new short[] { 1, 50 } }, { L_CHON, new short[] { 4, 18 } } };
        static readonly CultureInfo IC = CultureInfo.InvariantCulture;

        // ------------------------------------------------------------ doc JSON
        public static double So(object o) { if (o == null) return 0; return Convert.ToDouble(o, IC); }
        public static string Chu(Dictionary<string, object> d, string k) { object v; return d != null && d.TryGetValue(k, out v) && v != null ? Convert.ToString(v, IC) : ""; }
        static bool Co(Dictionary<string, object> d, string k) { object v; return d != null && d.TryGetValue(k, out v) && v is bool && (bool)v; }
        static IEnumerable<object> Mang(Dictionary<string, object> d, string k) { object v; if (d == null || !d.TryGetValue(k, out v) || v == null) return new object[0]; var a = v as IEnumerable; return a == null || v is string ? new object[0] : a.Cast<object>(); }
        static double[] Diem(object o) { var a = ((IEnumerable)o).Cast<object>().ToArray(); return new[] { So(a[0]), So(a[1]) }; }
        static Dictionary<string, object> Doi(object o) { return o as Dictionary<string, object> ?? new Dictionary<string, object>(); }

        // ------------------------------------------------------------ but ve don gian
        class But
        {
            readonly Database db; readonly Transaction tr; readonly BlockTableRecord ms; readonly Point3d o; ObjectId kieu;
            public readonly List<ObjectId> Ids = new List<ObjectId>();
            public But(Database db, Transaction tr, BlockTableRecord ms, Point3d o) { this.db = db; this.tr = tr; this.ms = ms; this.o = o; kieu = KieuChu(db, tr); }
            public Point3d P(double x, double y) { return new Point3d(o.X + x * S, o.Y + y * S, 0); }
            public ObjectId Them(Entity e, string l) { e.SetDatabaseDefaults(db); e.Layer = Lop(db, tr, l); if (l == L_DUT) e.LinetypeScale = S; ms.AppendEntity(e); tr.AddNewlyCreatedDBObject(e, true); Ids.Add(e.ObjectId); return e.ObjectId; }
            public void L(double x1, double y1, double x2, double y2, string l) { if (Math.Abs(x1 - x2) + Math.Abs(y1 - y2) < 1e-9) return; Them(new Line(P(x1, y1), P(x2, y2)), l); }
            public ObjectId PL(IList<double[]> p, string l, double net = 0)
            {
                var pl = new Polyline(); for (int i = 0; i < p.Count; i++) { var q = P(p[i][0], p[i][1]); pl.AddVertexAt(i, new Point2d(q.X, q.Y), 0, net * S, net * S); }
                return Them(pl, l);
            }
            public void T(double x, double y, string s, double h, int can = 0, double goc = 0, string l = L_CHU)
            {
                if (string.IsNullOrEmpty(s)) return;
                var t = new DBText(); t.SetDatabaseDefaults(db); t.TextString = s; t.TextStyleId = kieu; t.Height = h * S; t.WidthFactor = 0.85; t.Rotation = goc * Math.PI / 180;
                t.Position = P(x, y); t.VerticalMode = TextVerticalMode.TextVerticalMid; t.HorizontalMode = can == 0 ? TextHorizontalMode.TextLeft : can == 1 ? TextHorizontalMode.TextCenter : TextHorizontalMode.TextRight; t.AlignmentPoint = P(x, y);
                t.Layer = Lop(db, tr, l); ms.AppendEntity(t); tr.AddNewlyCreatedDBObject(t, true); t.AdjustAlignment(db); Ids.Add(t.ObjectId);
            }
        }

        static ObjectId KieuChu(Database db, Transaction tr)
        {
            var t = (TextStyleTable)tr.GetObject(db.TextStyleTableId, OpenMode.ForRead); const string n = "DZT-UNICODE"; if (t.Has(n)) return t[n];
            var r = new TextStyleTableRecord { Name = n, XScale = 0.85, Font = new FontDescriptor("Arial", false, false, 0, 34) }; t.UpgradeOpen(); var id = t.Add(r); tr.AddNewlyCreatedDBObject(r, true); return id;
        }
        static string Lop(Database db, Transaction tr, string n)
        {
            var t = (LayerTable)tr.GetObject(db.LayerTableId, OpenMode.ForRead); if (t.Has(n)) return n; short[] m; if (!Mau.TryGetValue(n, out m)) m = new short[] { 7, 18 };
            var r = new LayerTableRecord { Name = n, Color = Color.FromColorIndex(ColorMethod.ByAci, m[0]), LineWeight = (LineWeight)m[1] };
            if (n == L_DUT) r.LinetypeObjectId = NetDut(db, tr);
            t.UpgradeOpen(); t.Add(r); tr.AddNewlyCreatedDBObject(r, true); return n;
        }
        static ObjectId NetDut(Database db, Transaction tr)
        {
            var t = (LinetypeTable)tr.GetObject(db.LinetypeTableId, OpenMode.ForRead); if (t.Has("DZT-DUT")) return t["DZT-DUT"];
            var r = new LinetypeTableRecord { Name = "DZT-DUT", AsciiDescription = "Net dut _ _ _", PatternLength = 4.5, NumDashes = 2 }; r.SetDashLengthAt(0, 3); r.SetDashLengthAt(1, -1.5);
            t.UpgradeOpen(); var id = t.Add(r); tr.AddNewlyCreatedDBObject(r, true); return id;
        }
        static void DangKyApp(Database db, Transaction tr)
        {
            var t = (RegAppTable)tr.GetObject(db.RegAppTableId, OpenMode.ForRead); if (t.Has(APP)) return;
            t.UpgradeOpen(); var a = new RegAppTableRecord { Name = APP }; t.Add(a); tr.AddNewlyCreatedDBObject(a, true);
        }
        static string Xs(string s) { return string.IsNullOrEmpty(s) ? "-" : s; }
        static string Xd(string s) { return s == "-" ? "" : s; }
        static TypedValue[] XD(Entity e) { using (var x = e.GetXDataForApplication(APP)) return x == null ? null : x.AsArray(); }
        static string Loai(TypedValue[] x) { return x != null && x.Length > 2 && x[2].TypeCode == 1000 ? (string)x[2].Value : ""; }
        static Dictionary<string, string> Thuoc(Transaction tr, BlockReference br)
        {
            var d = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            foreach (ObjectId id in br.AttributeCollection) { var a = tr.GetObject(id, OpenMode.ForRead) as AttributeReference; if (a != null) d[a.Tag] = a.TextString.Trim(); }
            return d;
        }
        static BlockTableRecord KhongGianMo(Database db, Transaction tr, OpenMode m) { var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead); return (BlockTableRecord)tr.GetObject(bt[BlockTableRecord.ModelSpace], m); }

        /// Duong mat dat da ve tu web (moc toa do de doc lai ly trinh cot).
        class Moc { public Polyline Pl; public double SDau, Kx, Dx, Dy, Lech; public string Ten; public int SoCot; }
        static Moc TimMoc(Transaction tr, BlockTableRecord ms)
        {
            Moc m = null; int n = 0;
            foreach (ObjectId id in ms)
            {
                if (id.ObjectClass.DxfName != "LWPOLYLINE" && id.ObjectClass.DxfName != "INSERT") continue;
                var e = tr.GetObject(id, OpenMode.ForRead) as Entity; if (e == null || e.IsErased) continue; var x = XD(e); if (x == null) continue; string k = Loai(x);
                if (k == "COT") n++;
                else if (k == "DAT" && e is Polyline && x.Length >= 9) m = new Moc { Pl = (Polyline)e, SDau = (double)x[3].Value, Kx = (double)x[4].Value, Dx = (double)x[5].Value, Dy = (double)x[6].Value, Lech = (double)x[7].Value, Ten = Xd((string)x[8].Value) };
            }
            if (m != null) m.SoCot = n; return m;
        }

        public static object TrangThai(Document doc)
        {
            using (var tr = doc.Database.TransactionManager.StartOpenCloseTransaction())
            {
                var m = TimMoc(tr, KhongGianMo(doc.Database, tr, OpenMode.ForRead));
                return new Dictionary<string, object> { { "ban_ve", Path.GetFileName(doc.Name) }, { "co_trac_doc", m != null }, { "ten", m == null ? "" : m.Ten }, { "so_cot", m == null ? 0 : m.SoCot }, { "phien_ban", CauNoi.PHIEN_BAN } };
            }
        }

        public static string[] TenCot(Database db, ObjectId[] ids)
        {
            var l = new List<string>();
            using (var tr = db.TransactionManager.StartOpenCloseTransaction())
                foreach (var id in ids)
                {
                    var br = tr.GetObject(id, OpenMode.ForRead) as BlockReference; if (br == null) continue; var x = XD(br); if (Loai(x) != "COT") continue;
                    string t; if (Thuoc(tr, br).TryGetValue("TEN", out t)) l.Add(t);
                }
            return l.ToArray();
        }

        // ------------------------------------------------------------ ve
        public static object VeTracDoc(Document doc, Dictionary<string, object> d)
        {
            var db = doc.Database;
            var dat = Mang(d, "dat").Select(Diem).OrderBy(p => p[0]).ToList(); if (dat.Count < 2) throw new LoiYeuCau(400, "Chưa có trắc dọc (mặt đất) trong số liệu gửi sang.");
            var cots = Mang(d, "cot").Select(Doi).OrderBy(c => So(c["s"])).ToList();
            string ten = Chu(d, "ten"); double lech = d.ContainsKey("lech_ly_trinh") ? So(d["lech_ly_trinh"]) : 0;
            double s0 = dat[0][0], s1 = dat[dat.Count - 1][0], zMin = dat.Min(p => p[1]);
            double mss = Math.Floor((zMin - 8) / 10) * 10, zMax = Math.Max(dat.Max(p => p[1]), cots.Select(c => So(c["z"]) + So(c["h"])).DefaultIfEmpty(zMin).Max());
            Func<double, double> X = s => (s - s0) * KX; Func<double, double> Y = z => (z - mss) * KY;
            int xoa = 0, nCot = 0; Point3d goc; bool moi;
            using (var tr = db.TransactionManager.StartTransaction())
            {
                var ms = KhongGianMo(db, tr, OpenMode.ForWrite); DangKyApp(db, tr);
                var cu = TimMoc(tr, ms); moi = cu == null;
                if (cu != null) goc = new Point3d(cu.Pl.StartPoint.X - cu.Dx, cu.Pl.StartPoint.Y - cu.Dy, 0);
                else { var e1 = db.Extmin; var e2 = db.Extmax; goc = e2.X > e1.X && e2.X - e1.X < 1e9 && Math.Abs(e2.X) < 1e9 ? new Point3d(Math.Ceiling((e2.X + 200) / 100) * 100, Math.Floor(e1.Y / 100) * 100, 0) : Point3d.Origin; }
                foreach (ObjectId id in ms) { var e = tr.GetObject(id, OpenMode.ForRead) as Entity; if (e == null || XD(e) == null) continue; e.UpgradeOpen(); e.Erase(); xoa++; }
                var v = new But(db, tr, ms, goc);
                // bang ben duoi
                double[] cao = { 9, 16, 16, 9 }; string[] nhan = { "TÊN CỘT", "LOẠI CỘT", "LÝ TRÌNH (m)", "KHOẢNG CỘT (m)" };
                double xL = X(s0) - 62, xR = X(s1) + 6; var y = new double[cao.Length + 1]; y[0] = -6; for (int i = 0; i < cao.Length; i++) y[i + 1] = y[i] - cao[i];
                for (int i = 0; i <= cao.Length; i++) v.L(xL, y[i], xR, y[i], i == 0 || i == cao.Length ? L_KHUNG : L_MANH);
                foreach (double x in new[] { xL, X(s0) - 6, xR }) v.L(x, y[0], x, y[cao.Length], L_KHUNG);
                for (int i = 0; i < cao.Length; i++) v.T(xL + 2, (y[i] + y[i + 1]) / 2, nhan[i], 2.1);
                // thuoc cao do
                double xt = X(s0) - 10; for (double z = mss; z <= Math.Ceiling(zMax / 10) * 10 + 1e-6; z += 10) { v.L(xt, Y(z), xt + 3, Y(z), L_KHUNG); v.T(xt - 1, Y(z), z.ToString("0", IC), 1.8, 2); }
                v.L(xt + 3, Y(mss), xt + 3, Y(Math.Ceiling(zMax / 10) * 10), L_KHUNG); v.T(xt - 1, Y(mss) - 3.2, "MSS = " + mss.ToString("0", IC) + " m", 1.8, 2);
                // mat dat, khoang cach yeu cau, giao cheo
                var idDat = v.PL(dat.Select(p => new[] { X(p[0]), Y(p[1]) }).ToList(), L_DAT, 0.3);
                var yc = Mang(d, "yeu_cau").Select(Diem).ToList(); if (yc.Count > 1) v.PL(yc.Select(p => new[] { X(p[0]), Y(p[1]) }).ToList(), L_DUT);
                foreach (var g in Mang(d, "giao_cheo").Select(Doi)) { double s = So(g["s"]); v.L(X(s), Y(So(g["z0"])), X(s), Y(So(g["z"])), L_GC); v.T(X(s) + 0.8, Y(So(g["z"])) + 1.2, Chu(g, "ten"), 1.6, 0, 90); }
                // day dan: vong lon nhat, khoang cot khong dat ve mau do
                foreach (var w in Mang(d, "day").Select(Doi))
                {
                    var p = Mang(w, "pts").Select(Diem).ToList(); if (p.Count < 2) continue; bool ok = !w.ContainsKey("ok") || Co(w, "ok");
                    v.PL(p.Select(q => new[] { X(q[0]), Y(q[1]) }).ToList(), ok ? L_DAY : L_LOI, ok ? 0 : 0.5);
                    if (!ok && w.ContainsKey("tai")) { double s = So(w["tai"]); v.T(X(s), Y(p.OrderBy(q => Math.Abs(q[0] - s)).First()[1]) - 3, "thiếu " + Math.Abs(So(w["du"])).ToString("0.00", IC) + " m", 1.8, 1, 0, L_LOI); }
                }
                // cot
                for (int i = 0; i < cots.Count; i++)
                {
                    var c = cots[i]; double s = So(c["s"]), z = So(c["z"]), hc = So(c["h"]); string tc = Chu(c, "ten"), lc = Chu(c, "loai"); bool neo = Co(c, "neo"), dat_ = !c.ContainsKey("dat") || Co(c, "dat");
                    var idK = KhoiCot(db, tr, lc, hc, neo);
                    var br = new BlockReference(v.P(X(s), Y(z)), idK); br.SetDatabaseDefaults(db); br.Layer = Lop(db, tr, dat_ ? L_COT : L_LOI); ms.AppendEntity(br); tr.AddNewlyCreatedDBObject(br, true);
                    var kh = (BlockTableRecord)tr.GetObject(idK, OpenMode.ForRead);
                    foreach (ObjectId aid in kh) { var ad = tr.GetObject(aid, OpenMode.ForRead) as AttributeDefinition; if (ad == null || ad.Constant) continue; var ar = new AttributeReference(); ar.SetAttributeFromBlock(ad, br.BlockTransform); ar.TextString = ad.Tag == "TEN" ? tc : ad.Tag == "LOAI" ? lc : ""; br.AttributeCollection.AppendAttribute(ar); tr.AddNewlyCreatedDBObject(ar, true); try { ar.AdjustAlignment(db); } catch { } }
                    using (var x = new ResultBuffer(new TypedValue(1001, APP), new TypedValue(1070, (short)1), new TypedValue(1000, "COT"), new TypedValue(1000, Xs(tc)), new TypedValue(1000, Xs(lc)), new TypedValue(1040, s))) br.XData = x;
                    v.Ids.Add(br.ObjectId); nCot++;
                    double xx = X(s); v.L(xx, y[0], xx, Y(z), L_MANH);
                    v.T(xx, (y[0] + y[1]) / 2, tc, 2, 1, 0, dat_ ? L_CHU : L_LOI); v.T(xx, (y[1] + y[2]) / 2, lc, 1.5, 1, 90); v.T(xx, (y[2] + y[3]) / 2, (s + lech).ToString("0.0", IC), 1.5, 1, 90); v.L(xx, y[3], xx, y[4], L_MANH);
                    if (i > 0) { double sa = So(cots[i - 1]["s"]), m = (X(sa) + xx) / 2; v.T(m, (y[3] + y[4]) / 2, (s - sa).ToString("0.0", IC), (xx - X(sa)) > 8 ? 1.6 : 1.2, 1, (xx - X(sa)) > 8 ? 0 : 90); }
                    if (!dat_) { var loi = Mang(c, "loi").Select(o => Convert.ToString(o, IC)).Where(q => !string.IsNullOrEmpty(q)).Take(2).ToList(); for (int k = 0; k < loi.Count; k++) v.T(xx + 1.2, Y(z + hc) + 12 + k * 2.6, loi[k], 1.4, 0, 0, L_LOI); }
                }
                // tieu de, ghi chu
                double yTop = Y(zMax) + 30;
                v.T(X(s0), yTop + 12, "TRẮC DỌC GỬI TỪ WEB TK-DZ: " + (ten ?? "").ToUpper(), 4);
                v.T(X(s0), yTop + 5, Chu(d, "kv") + " kV, " + Chu(d, "mach") + " mạch, dây " + Chu(d, "day_dan") + ", " + nCot + " cột" + (Co(d, "co_dinh") ? ", kiểm tra theo vị trí cột lấy từ CAD" : ", rải cột tự động") + ". Gửi lúc " + DateTime.Now.ToString("HH:mm dd/MM/yyyy", IC) + ". N 1/5000, Đ 1/500 (1 đơn vị = 1 m ngang).", 2);
                v.T(X(s0), yTop, "Sửa: kéo block cột theo phương ngang để dời cột, sửa thuộc tính LOAI để đổi loại cột (đúng mã trong danh mục), chép block để thêm cột, xoá block để bỏ cột. Rồi bấm \"Lấy từ CAD\" trên trang web.", 1.8);
                if (lech != 0) v.T(X(s0), yTop - 4.5, "Lý trình trong bảng đã cộng " + lech.ToString("0.##", IC) + " m (lý trình cột đầu trong file .dzt gốc).", 1.8);
                var kd = Mang(d, "khong_dat").Select(o => Convert.ToString(o, IC)).ToList();
                double yy = yTop + 12; v.T(X(s1) + 16, yy, kd.Count == 0 ? "TẤT CẢ HẠNG MỤC KIỂM TRA ĐẠT" : "HẠNG MỤC KHÔNG ĐẠT (" + kd.Count + ")", 2.6, 0, 0, kd.Count == 0 ? L_CHU : L_LOI);
                foreach (var q in kd.Take(30)) { yy -= 3.6; v.T(X(s1) + 16, yy, "- " + q, 1.8, 0, 0, L_LOI); }
                // danh dau toan bo de xoa, ve lai; moc toa do o duong mat dat
                foreach (var id in v.Ids) { if (id == idDat) continue; var e = (Entity)tr.GetObject(id, OpenMode.ForWrite); if (XD(e) != null) continue; using (var x = new ResultBuffer(new TypedValue(1001, APP), new TypedValue(1070, (short)1), new TypedValue(1000, "VE"))) e.XData = x; }
                var pd = (Polyline)tr.GetObject(idDat, OpenMode.ForWrite); var p0 = pd.StartPoint;
                using (var x = new ResultBuffer(new TypedValue(1001, APP), new TypedValue(1070, (short)1), new TypedValue(1000, "DAT"), new TypedValue(1040, s0), new TypedValue(1040, KX * S), new TypedValue(1040, p0.X - goc.X), new TypedValue(1040, p0.Y - goc.Y), new TypedValue(1040, lech), new TypedValue(1000, Xs(ten)))) pd.XData = x;
                tr.Commit();
            }
            if (moi) Zoom(doc.Editor, new Point3d(goc.X + (X(s0) - 70) * S, goc.Y - 70 * S, 0), new Point3d(goc.X + (X(s1) + 120) * S, goc.Y + (Y(zMax) + 50) * S, 0));
            doc.Editor.WriteMessage("\nDZTWEB: đã vẽ trắc dọc \"" + ten + "\", " + nCot + " cột" + (xoa > 0 ? " (thay bản vẽ cũ gửi từ web)" : "") + ".");
            return new Dictionary<string, object> { { "so_cot", nCot }, { "thay_cu", xoa > 0 }, { "ban_ve", Path.GetFileName(doc.Name) } };
        }

        /// Block cot theo loai va chieu cao: than cot, chan cot (diem chen = mat dat), thuoc tinh TEN, LOAI.
        static ObjectId KhoiCot(Database db, Transaction tr, string loai, double h, bool neo)
        {
            string ma = new string((loai ?? "").Select(ch => ch < 128 && (char.IsLetterOrDigit(ch) || ch == '-' || ch == '_') ? ch : ch == 'Đ' || ch == 'đ' ? 'D' : '_').ToArray());
            string ten = "DZTWEB_COT_" + (ma == "" ? "X" : ma) + "_" + ((int)Math.Round(h * 10)).ToString(IC) + (neo ? "_N" : "");
            var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead); if (bt.Has(ten)) return bt[ten];
            var b = new BlockTableRecord { Name = ten, Origin = Point3d.Origin, Comments = "Cột " + loai + " vẽ từ web TK-DZ (DZTWEB)" };
            bt.UpgradeOpen(); var id = bt.Add(b); tr.AddNewlyCreatedDBObject(b, true);
            double H = h * KY * S, k = S; Action<Entity> them = e => { e.SetDatabaseDefaults(db); e.Layer = "0"; e.ColorIndex = 0; b.AppendEntity(e); tr.AddNewlyCreatedDBObject(e, true); };
            them(new Line(Point3d.Origin, new Point3d(0, H, 0)));
            var ch2 = new Polyline(); ch2.AddVertexAt(0, new Point2d(-1.2 * k, -1.8 * k), 0, 0, 0); ch2.AddVertexAt(1, new Point2d(1.2 * k, -1.8 * k), 0, 0, 0); ch2.AddVertexAt(2, new Point2d(0, 0), 0, 0, 0); ch2.Closed = true; them(ch2);
            if (neo) { var r = new Polyline(); r.AddVertexAt(0, new Point2d(-0.9 * k, H - 1.8 * k), 0, 0, 0); r.AddVertexAt(1, new Point2d(0.9 * k, H - 1.8 * k), 0, 0, 0); r.AddVertexAt(2, new Point2d(0.9 * k, H), 0, 0, 0); r.AddVertexAt(3, new Point2d(-0.9 * k, H), 0, 0, 0); r.Closed = true; them(r); }
            else them(new Line(new Point3d(-1.2 * k, H, 0), new Point3d(1.2 * k, H, 0)));
            var kieu = KieuChu(db, tr);
            foreach (var a in new[] { new { Tag = "TEN", Y = H + 6 * k, Hc = 2.0 }, new { Tag = "LOAI", Y = H + 2.6 * k, Hc = 1.4 } })
            {
                var ad = new AttributeDefinition(); ad.SetDatabaseDefaults(db); ad.Tag = a.Tag; ad.Prompt = a.Tag == "TEN" ? "Tên cột" : "Loại cột (mã trong danh mục)"; ad.TextString = ""; ad.TextStyleId = kieu; ad.Height = a.Hc * k; ad.WidthFactor = 0.85;
                ad.HorizontalMode = TextHorizontalMode.TextCenter; ad.VerticalMode = TextVerticalMode.TextVerticalMid; ad.Position = new Point3d(0, a.Y, 0); ad.AlignmentPoint = new Point3d(0, a.Y, 0); ad.Layer = "0"; ad.ColorIndex = 0;
                b.AppendEntity(ad); tr.AddNewlyCreatedDBObject(ad, true);
            }
            return id;
        }

        // ------------------------------------------------------------ doc lai
        public static object Lay(Document doc)
        {
            var db = doc.Database; var l = new List<Dictionary<string, object>>(); Moc m;
            using (var tr = db.TransactionManager.StartOpenCloseTransaction())
            {
                var ms = KhongGianMo(db, tr, OpenMode.ForRead); m = TimMoc(tr, ms);
                if (m == null) throw new LoiYeuCau(409, "Bản vẽ " + Path.GetFileName(doc.Name) + " chưa có trắc dọc gửi từ web (hoặc đường mặt đất đã bị xoá). Bấm \"Gửi sang CAD\" trước.");
                var p0 = m.Pl.StartPoint;
                foreach (ObjectId id in ms)
                {
                    if (id.ObjectClass.DxfName != "INSERT") continue; var br = tr.GetObject(id, OpenMode.ForRead) as BlockReference; if (br == null || br.IsErased) continue;
                    var x = XD(br); if (Loai(x) != "COT" || x.Length < 6) continue; var a = Thuoc(tr, br); string t, lo; a.TryGetValue("TEN", out t); a.TryGetValue("LOAI", out lo);
                    double s = m.SDau + (br.Position.X - p0.X) / m.Kx;
                    l.Add(new Dictionary<string, object> { { "ten", t ?? "" }, { "loai", lo ?? "" }, { "ly_trinh", Math.Round(s, 2) }, { "ten_cu", Xd((string)x[3].Value) }, { "loai_cu", Xd((string)x[4].Value) }, { "ly_trinh_cu", Math.Round((double)x[5].Value, 2) } });
                }
            }
            l = l.OrderBy(q => (double)q["ly_trinh"]).ToList();
            doc.Editor.WriteMessage("\nDZTWEB: trang web đã lấy " + l.Count + " cột từ bản vẽ.");
            return new Dictionary<string, object> { { "ban_ve", Path.GetFileName(doc.Name) }, { "ten", m.Ten }, { "lech_ly_trinh", m.Lech }, { "cot", l } };
        }

        /// Chon va phong to cot theo ten (bam vao cot tren trang web).
        public static object Tim(Document doc, string ten)
        {
            var db = doc.Database; ObjectId tim = ObjectId.Null; Point3d p = Point3d.Origin; double h = 0;
            using (var tr = db.TransactionManager.StartOpenCloseTransaction())
                foreach (ObjectId id in KhongGianMo(db, tr, OpenMode.ForRead))
                {
                    if (id.ObjectClass.DxfName != "INSERT") continue; var br = tr.GetObject(id, OpenMode.ForRead) as BlockReference; if (br == null || Loai(XD(br)) != "COT") continue;
                    string t; if (Thuoc(tr, br).TryGetValue("TEN", out t) && t == ten) { tim = id; p = br.Position; var e = br.GeometricExtents; h = e.MaxPoint.Y - e.MinPoint.Y; break; }
                }
            if (tim.IsNull) throw new LoiYeuCau(404, "Không thấy cột " + ten + " trong bản vẽ đang mở.");
            double r = Math.Max(h, 150); Zoom(doc.Editor, new Point3d(p.X - r * 1.2, p.Y - r * 0.4, 0), new Point3d(p.X + r * 1.2, p.Y + r * 1.1, 0));
            doc.Editor.SetImpliedSelection(new[] { tim });
            return new Dictionary<string, object> { { "ten", ten }, { "da_chon", true } };
        }

        static void Zoom(Editor ed, Point3d a, Point3d b)
        {
            using (var v = ed.GetCurrentView())
            {
                double w = Math.Max(b.X - a.X, 1), h = Math.Max(b.Y - a.Y, 1), k = v.Width / Math.Max(v.Height, 1e-9);
                if (w / h > k) h = w / k; else w = h * k;
                var t = v.Target; v.CenterPoint = new Point2d((a.X + b.X) / 2 - t.X, (a.Y + b.Y) / 2 - t.Y); v.Width = w; v.Height = h; ed.SetCurrentView(v);
            }
        }
    }
}
