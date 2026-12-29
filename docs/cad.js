// Thẻ "Bình đồ CAD": mở bình đồ DXF, chọn tuyến, lấy trắc dọc và giao chéo, rải cột, tạo bộ bản vẽ.
// Dùng bộ tính Python mà app.js đã tải (self.dztba, có sau sự kiện "dztba-ready").
{
const $ = (id) => document.getElementById(id);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (v, n = 2) => (typeof v === "number" ? (Number.isInteger(v) ? String(v) : v.toFixed(n)).replace(".", ",") : esc(v ?? ""));
const PAL = ["#7a7a74", "#2f6fdb", "#1e8f4e", "#b5650a", "#8a3ffc", "#c2185b", "#00838f", "#6d4c41", "#5c6bc0", "#9e9d24"];
const CODES = [["", "Không dùng"], ["contour", "Đường đồng mức (có cao độ)"], ["spot", "Điểm cao độ"],
  ["x:oto_ngoai_tang_cuong", "Giao chéo: đường ô tô"], ["x:oto_khong_dan_cu", "Giao chéo: đường ô tô không dân cư"],
  ["x:cao_toc", "Giao chéo: đường cao tốc"], ["x:duong_sat", "Giao chéo: đường sắt"], ["x:mat_nuoc", "Giao chéo: sông, suối, ao (không tàu)"],
  ["x:song_co_tau", "Giao chéo: sông có tàu thuyền"], ["x:giao_cheo_ddk", "Giao chéo: đường dây điện"], ["x:vien_thong", "Giao chéo: dây thông tin"],
  ["x:nha_cong_trinh", "Giao chéo: nhà, công trình"], ["x:cay", "Giao chéo: cây"], ["x:mat_de", "Giao chéo: đê"]];
const H_DEF = { duong_sat: 4.5, giao_cheo_ddk: 12, vien_thong: 7, nha_cong_trinh: 6, cay: 5 };

let D = null;             // dữ liệu bình đồ từ Python
let roles = {}, show = {}, colors = {};
let view = { cx: 0, cy: 0, k: 1 }, mode = "", route = [], towers = [], prep = null, hover = -1;
let cv, ctx;

function api() { return self.dztba; }
async function call(fn, arg) { const W = api().py.pyimport("webcad"); return JSON.parse(arg === undefined ? W[fn]() : W[fn](arg)); }
function busy(m) { const b = $("busy"); b.textContent = m || ""; b.classList.toggle("on", !!m); }
const tick = () => new Promise((r) => setTimeout(r, 30));
function err(e) { const s = String(e && e.message || e).trim().split("\n").filter(Boolean); $("cadErr").innerHTML = e ? `<div class="err">${esc((s[s.length - 1] || "").replace(/^\w+(Error|Exception): /, ""))}</div>` : ""; }

// ---------------------------------------------------------------- mở file
$("cadFile").addEventListener("change", async (e) => {
  const f = e.target.files[0]; e.target.value = "";
  if (!f) return;
  err("");
  if (/\.dwg$/i.test(f.name)) { err(new Error("File DWG không đọc được trong trình duyệt. Trong AutoCAD gõ SAVEAS, chọn kiểu AutoCAD DXF (*.dxf), rồi mở file DXF đó.")); return; }
  if (!api()) { err(new Error("Bộ tính chưa tải xong, đợi ô góc trên ghi Sẵn sàng.")); return; }
  try {
    busy(`Đang đọc ${f.name} (${(f.size / 1e6).toFixed(1)} MB)…`); await tick();
    const py = api().py;
    py.FS.mkdirTree("/work/cad");
    const p = "/work/cad/ban_ve.dxf";
    py.FS.writeFile(p, new Uint8Array(await f.arrayBuffer()));
    D = await call("open_dxf", p);
    route = []; towers = []; prep = null; roles = {}; show = {};
    Object.keys(D.layers).forEach((n, i) => {
      const s = D.layers[n]; colors[n] = PAL[i % PAL.length]; show[n] = true;
      if (s.poly_z >= 3) roles[n] = "contour";
      else if (s.text_so + s.point_z + s.insert_z >= 5) roles[n] = "spot";
    });
    if (D.scale) $("cadUnit").value = String(D.scale);
    fit(); renderSide(); draw();
    $("cadInfo").textContent = `${D.ten}: ${D.n_poly} đường, ${D.n_spot} điểm cao độ, ${Object.keys(D.layers).length} lớp` + (D.scale ? `, đơn vị bản vẽ ${D.scale === 1 ? "mét" : D.scale === 0.001 ? "mm" : D.scale + " m"}` : ", chưa rõ đơn vị (chọn ở ô Đơn vị)");
  } catch (e) { err(e); }
  busy("");
});
$("cadUnit").addEventListener("change", () => { prep = null; renderSide(); });

// ---------------------------------------------------------------- bảng lớp và các bước
function renderSide() {
  if (!D) { $("cadSide").innerHTML = '<div class="empty">Mở một file DXF để bắt đầu.</div>'; return; }
  const L = Object.entries(D.layers).sort((a, b) => a[0].localeCompare(b[0]));
  const lay = L.map(([n, s]) => {
    const info = [s.poly ? `${s.poly} đường${s.poly_z ? ` (${s.poly_z} có cao độ)` : ""}` : "", s.text_so ? `${s.text_so} số cao độ` : "", s.point_z ? `${s.point_z} điểm Z` : "", s.insert_z ? `${s.insert_z} block cao độ` : ""].filter(Boolean).join(", ");
    return `<tr><td><label class="chk" style="min-height:32px"><input type="checkbox" data-show="${esc(n)}" ${show[n] ? "checked" : ""}><span style="display:inline-block;width:10px;height:10px;background:${colors[n]}"></span> ${esc(n)}</label><div class="note">${esc(info)}</div></td>
      <td><select data-role="${esc(n)}" aria-label="Vai trò lớp ${esc(n)}">${CODES.map(([v, t]) => `<option value="${v}" ${(roles[n] || "") === v ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></td></tr>`;
  }).join("");
  const len = routeLen();
  $("cadSide").innerHTML = `
    <details class="box" open><summary>1. Lớp bản vẽ</summary><div>
      <p class="note">Chọn lớp đường đồng mức (polyline có cao độ Z), lớp điểm cao độ (số ghi bằng chữ, POINT hoặc block có cao độ) và các lớp vật giao chéo.</p>
      <div class="tbl rows" style="max-height:340px"><table><thead><tr><th>Lớp</th><th>Dùng làm</th></tr></thead><tbody>${lay}</tbody></table></div></div></details>
    <details class="box" open><summary>2. Tuyến</summary><div>
      <div class="tools" style="margin:0 0 8px">
        <button class="small" id="cadPick" aria-pressed="${mode === "pick"}">Chọn polyline tuyến</button>
        <button class="small" id="cadDraw" aria-pressed="${mode === "draw"}">Vẽ tuyến</button>
        <button class="small" id="cadRev" ${route.length ? "" : "disabled"}>Đảo chiều</button>
        <button class="small" id="cadClr" ${route.length ? "" : "disabled"}>Xoá tuyến</button></div>
      <p class="note">${mode === "pick" ? "Bấm vào polyline tim tuyến trên bình đồ." : mode === "draw" ? "Bấm lần lượt điểm đầu, các điểm góc, điểm cuối. Bấm nút Vẽ tuyến lần nữa để kết thúc; phím Backspace xoá điểm vừa thêm." : route.length ? `Tuyến ${route.length} đỉnh, dài ${fmt(len, 0)} m. Điểm đầu đánh dấu tam giác.` : "Chưa có tuyến."}</p>
      <div class="grid2"><div><label for="cadAng">Bỏ đỉnh có góc lái nhỏ hơn (°)</label><input id="cadAng" inputmode="decimal" value="${esc($("cadAng")?.value ?? "1")}"></div>
      <div><label for="cadSeg">Bỏ đỉnh cách đỉnh trước dưới (m)</label><input id="cadSeg" inputmode="decimal" value="${esc($("cadSeg")?.value ?? "30")}"></div></div></div></details>
    <details class="box" open><summary>3. Trắc dọc và giao chéo</summary><div>
      <div class="grid2"><div><label for="cadBuf">Lấy điểm cao độ cách tuyến tối đa (m)</label><input id="cadBuf" inputmode="decimal" value="${esc($("cadBuf")?.value ?? "20")}"></div>
      <div><label for="cadArea">Khu vực trắc dọc</label><select id="cadArea">${(api()?.cat?.areas || []).filter((a) => a.base === "ground").map((a) => `<option value="${esc(a.code)}" ${a.code === ($("cadArea")?.value || "dat_co_gioi") ? "selected" : ""}>${esc(a.code)}</option>`).join("")}</select></div></div>
      <div class="tools"><button class="small" id="cadProf" ${route.length > 1 ? "" : "disabled"}>Lấy trắc dọc</button></div>
      <div id="cadProfOut">${prep ? profHtml() : ""}</div></div></details>
    <details class="box" open><summary>4. Rải cột và bản vẽ</summary><div>
      <p class="note">Phụ tải, dây, cách điện, khí hậu lấy từ dự án đang mở ở thẻ Đường dây. Chọn cấp điện áp khác thì các thông số này lấy theo dự án mẫu cùng cấp. Sau khi tính có thể sửa tiếp ở thẻ Đường dây.</p>
      <div class="grid3">
        <div><label for="cadKv">Cấp điện áp (kV)</label><select id="cadKv">${[22, 35, 110, 220, 500].map((v) => `<option ${v === (api()?.getL()?.raw?.line?.kv) ? "selected" : ""}>${v}</option>`).join("")}</select></div>
        <div><label for="cadMach">Số mạch</label><select id="cadMach">${[1, 2].map((v) => `<option ${v === (api()?.getL()?.raw?.line?.circuits || 1) ? "selected" : ""}>${v}</option>`).join("")}</select></div>
        <div><label for="cadDay">Dây dẫn</label><select id="cadDay"><option value="">Giữ như thẻ Đường dây</option><option value="auto">Tự chọn theo Jkt</option>${(api()?.cat?.acsr || []).map((w) => `<option value="${esc(w.code)}">ACSR ${esc(w.code)}</option>`).join("")}</select></div>
        <div style="grid-column:1/-1"><label for="cadName">Tên công trình</label><input id="cadName" value="${esc($("cadName")?.value || (D ? "Tuyến " + D.ten : ""))}"></div></div>
      <div class="tools"><button class="go" id="cadRun" ${prep ? "" : "disabled"}>Rải cột và tạo bản vẽ</button></div>
      <div id="cadRes"></div></div></details>`;
  document.querySelectorAll("[data-show]").forEach((el) => el.addEventListener("change", () => { show[el.dataset.show] = el.checked; draw(); }));
  document.querySelectorAll("[data-role]").forEach((el) => el.addEventListener("change", () => { roles[el.dataset.role] = el.value; prep = null; $("cadProfOut").innerHTML = ""; $("cadRun").disabled = true; }));
  $("cadPick").addEventListener("click", () => { mode = mode === "pick" ? "" : "pick"; renderSide(); });
  $("cadDraw").addEventListener("click", () => { if (mode !== "draw") { mode = "draw"; route = []; towers = []; prep = null; } else mode = ""; renderSide(); draw(); });
  $("cadRev").addEventListener("click", () => { route.reverse(); towers = []; prep = null; renderSide(); draw(); });
  $("cadClr").addEventListener("click", () => { route = []; towers = []; prep = null; renderSide(); draw(); });
  $("cadProf").addEventListener("click", getProfile);
  $("cadRun").addEventListener("click", runDesign);
}
function routeLen() { const s = scale(); let L = 0; for (let i = 1; i < route.length; i++) L += Math.hypot(route[i][0] - route[i - 1][0], route[i][1] - route[i - 1][1]) * s; return L; }
function scale() { return parseFloat($("cadUnit").value) || 1; }
const num = (id, d) => { const v = parseFloat(String($(id)?.value ?? "").replace(",", ".")); return isNaN(v) ? d : v; };

// ---------------------------------------------------------------- trắc dọc
async function getProfile() {
  err("");
  const crossings = {};
  for (const [n, r] of Object.entries(roles)) if (r && r.startsWith("x:")) { const code = r.slice(2); crossings[n] = { code, height: H_DEF[code] || 0, width_min: code === "mat_nuoc" || code === "song_co_tau" ? 20 : 0 }; }
  const arg = { route, scale: scale(), min_angle: num("cadAng", 1), min_seg: num("cadSeg", 30), buffer: num("cadBuf", 20), area: $("cadArea").value,
    contours: Object.keys(roles).filter((n) => roles[n] === "contour"), spots: Object.keys(roles).filter((n) => roles[n] === "spot"), crossings };
  if (!arg.contours.length && !arg.spots.length) { err(new Error("Chưa chọn lớp đường đồng mức hoặc lớp điểm cao độ ở bước 1.")); return; }
  try {
    busy("Đang lấy cao độ và giao chéo dọc tuyến…"); await tick();
    prep = await call("prepare", JSON.stringify(arg));
    towers = [];
    renderSide(); draw();
  } catch (e) { err(e); }
  busy("");
}
function profHtml() {
  const p = prep;
  const src = Object.entries(p.so_diem).map(([k, v]) => (k === "ngoại suy" ? `${v} điểm ngoại suy` : `${v} điểm lấy từ ${k}`)).join(", ");
  return `<p class="note">Tuyến dài ${fmt(p.dai / 1000, 3)} km, ${p.goc} điểm góc. Trắc dọc ${p.tram.length} điểm (${esc(src)}).</p>
    ${profSvg(p)}
    ${p.canh_bao.map((w) => `<p class="note" style="color:var(--bad)">${esc(w)}</p>`).join("")}
    ${p.giao_cheo.length ? `<div class="tbl" style="max-height:200px"><table><thead><tr><th>Lý trình</th><th>Mã</th><th>Cao vật (m)</th><th>Rộng (m)</th><th>Lớp</th></tr></thead><tbody>${p.giao_cheo.map((c) => `<tr><td class="n">${fmt(c.station, 1)}</td><td>${esc(c.code)}</td><td class="n">${fmt(c.height, 1)}</td><td class="n">${fmt(c.width, 1)}</td><td>${esc(c.name)}</td></tr>`).join("")}</tbody></table></div>
    <p class="note">Chiều cao vật giao chéo lấy mặc định; sửa ở bảng Giao chéo của thẻ Đường dây nếu cần.</p>` : '<p class="note">Không có vật giao chéo trên các lớp đã gán.</p>'}`;
}
function profSvg(p) {
  const W = 360, H = 120, xs = p.tram, zs = p.cao, z0 = Math.min(...zs), z1 = Math.max(...zs), L = xs[xs.length - 1] || 1;
  const X = (s) => 4 + s / L * (W - 8), Y = (z) => H - 14 - (z - z0) / ((z1 - z0) || 1) * (H - 24);
  const d = xs.map((s, i) => (i ? "L" : "M") + X(s).toFixed(1) + " " + Y(zs[i]).toFixed(1)).join("");
  return `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;background:var(--con2)" role="img" aria-label="Trắc dọc lấy từ bình đồ"><path d="${d}" fill="none" stroke="var(--ink)" stroke-width="1.4"/>
    ${p.giao_cheo.map((c) => `<line x1="${X(c.station)}" x2="${X(c.station)}" y1="8" y2="${H - 14}" stroke="#b59f00" stroke-width="2"/>`).join("")}
    <text x="4" y="${H - 2}" style="font-size:10px;fill:var(--mut)">${fmt(z0, 1)}–${fmt(z1, 1)} m</text></svg>`;
}

// ---------------------------------------------------------------- thiết kế và bản vẽ
async function runDesign() {
  err("");
  const A = api();
  try {
    busy("Đang tạo dự án từ tuyến…"); await tick();
    const L = A.getL();
    const set = { line: { kv: +$("cadKv").value, circuits: +$("cadMach").value } };
    if ($("cadDay").value) set.line.conductor = $("cadDay").value;
    const d = await call("make_project", JSON.stringify({ raw: L.raw, files: L.files, set, name: $("cadName").value }));
    A.setProject(d);
    busy("Đang rải cột, tính toán…"); await tick();
    const r = await A.runLine();
    if (!r) throw new Error(document.getElementById("lineErr")?.textContent || "Tính toán không thành công, xem thẻ Đường dây.");
    towers = await call("towers_xy");
    draw();
    const bad = r.so_khong_dat;
    const files = [["ban_ve", "Bộ bản vẽ và thuyết minh (.zip)"], ["binh_do", "Bình đồ tuyến"], ["dxf", "Trắc dọc"], ["so_do_cot", "Sơ đồ cột"], ["bang_ke", "Bảng kê cột"], ["cang_day", "Bảng căng dây"], ["xlsx", "Excel tính toán"], ["docx", "Thuyết minh Word"]];
    $("cadRes").innerHTML = `<p class="find ${bad ? "bad" : ""}" style="font-size:22px">${r.cot.length} cột${bad ? `, ${bad} hạng mục không đạt` : ", tất cả hạng mục đạt"}</p>
      <p class="note">ACSR ${esc(r.day_dan)}${r.phan_pha > 1 ? " ×" + r.phan_pha : ""}, ${r.khoang_neo.length} khoảng néo. Cột đã đặt lên bình đồ bên phải.</p>
      <div class="dl">${files.map(([k, t]) => `<button class="small" data-cdl="${k}">${esc(t)}</button>`).join("")}</div>
      <p class="note">DXF được nén .zip khi tải. Bình đồ tuyến giữ toạ độ của bình đồ gốc, chèn tại 0,0 là chồng khớp.</p>
      <button class="small" id="cadToLine">Xem chi tiết ở thẻ Đường dây</button>`;
    document.querySelectorAll("[data-cdl]").forEach((b) => b.addEventListener("click", () => A.pyDownload("make_file", b.dataset.cdl)));
    $("cadToLine").addEventListener("click", () => A.showTab("line"));
  } catch (e) { err(e); }
  busy("");
}

// ---------------------------------------------------------------- vẽ bình đồ trên canvas
function fit() {
  if (!D) return;
  const [x0, y0, x1, y1] = D.bbox, W = cv.clientWidth || 600, H = cv.clientHeight || 400;
  view = { cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, k: Math.min(W / ((x1 - x0) || 1), H / ((y1 - y0) || 1)) * 0.92 };
}
const SX = (x) => (x - view.cx) * view.k + cv.clientWidth / 2;
const SY = (y) => cv.clientHeight / 2 - (y - view.cy) * view.k;
const WX = (sx) => (sx - cv.clientWidth / 2) / view.k + view.cx;
const WY = (sy) => (cv.clientHeight / 2 - sy) / view.k + view.cy;
function css(v) { return getComputedStyle(document.documentElement).getPropertyValue(v).trim() || "#888"; }
function draw() {
  if (!cv) return;
  const dpr = devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);
  if (!D) { ctx.fillStyle = css("--mut"); ctx.font = "15px Hanken Grotesk, sans-serif"; ctx.fillText("Bình đồ hiện ở đây sau khi mở file DXF.", 16, 28); return; }
  ctx.lineWidth = 1;
  for (const [n, list] of Object.entries(D.poly)) {
    if (!show[n]) continue;
    ctx.strokeStyle = colors[n]; ctx.globalAlpha = roles[n] === "contour" ? 0.55 : 0.9;
    ctx.beginPath();
    for (const [, c] of list) { ctx.moveTo(SX(c[0]), SY(c[1])); for (let i = 2; i < c.length; i += 2) ctx.lineTo(SX(c[i]), SY(c[i + 1])); }
    ctx.stroke();
  }
  ctx.globalAlpha = 1;
  for (const [n, c] of Object.entries(D.spots)) {
    if (!show[n]) continue;
    ctx.fillStyle = colors[n];
    for (let i = 0; i < c.length; i += 2) ctx.fillRect(SX(c[i]) - 1.5, SY(c[i + 1]) - 1.5, 3, 3);
  }
  if (hover >= 0 && mode === "pick") { const c = polyById(hover); if (c) { ctx.strokeStyle = css("--wire"); ctx.lineWidth = 4; ctx.beginPath(); ctx.moveTo(SX(c[0]), SY(c[1])); for (let i = 2; i < c.length; i += 2) ctx.lineTo(SX(c[i]), SY(c[i + 1])); ctx.stroke(); } }
  if (route.length) {
    ctx.strokeStyle = "#e53935"; ctx.lineWidth = 3; ctx.beginPath();
    route.forEach(([x, y], i) => (i ? ctx.lineTo(SX(x), SY(y)) : ctx.moveTo(SX(x), SY(y)))); ctx.stroke();
    ctx.fillStyle = "#e53935";
    route.forEach(([x, y]) => { ctx.beginPath(); ctx.arc(SX(x), SY(y), 3.5, 0, 7); ctx.fill(); });
    const [x, y] = route[0]; ctx.beginPath(); ctx.moveTo(SX(x), SY(y) - 11); ctx.lineTo(SX(x) - 8, SY(y) + 5); ctx.lineTo(SX(x) + 8, SY(y) + 5); ctx.closePath(); ctx.fill();
  }
  if (prep && !towers.length) {
    ctx.fillStyle = "#b59f00";
    for (const c of prep.giao_cheo) { const p = atStation(c.station); if (p) { ctx.beginPath(); ctx.arc(SX(p[0]), SY(p[1]), 5, 0, 7); ctx.fill(); } }
  }
  if (towers.length) {
    ctx.font = "12px Hanken Grotesk, sans-serif"; ctx.lineWidth = 2;
    const every = Math.max(1, Math.ceil(towers.length / 60));
    towers.forEach((t, i) => {
      const x = SX(t.x), y = SY(t.y);
      ctx.strokeStyle = t.dat ? css("--ink") : "#e53935"; ctx.fillStyle = css("--bg");
      ctx.beginPath(); if (t.neo) ctx.rect(x - 5, y - 5, 10, 10); else ctx.arc(x, y, 4.5, 0, 7); ctx.fill(); ctx.stroke();
      if (t.neo || i % every === 0) { ctx.fillStyle = css("--ink"); ctx.fillText(t.ten, x + 7, y - 7); }
    });
  }
}
function atStation(s) {
  // tuyến đã đơn giản hoá (mét) -> đơn vị bản vẽ
  const r = prep?.tuyen_m; if (!r) return null; const k = scale();
  let acc = 0;
  for (let i = 1; i < r.length; i++) { const L = Math.hypot(r[i][0] - r[i - 1][0], r[i][1] - r[i - 1][1]); if (acc + L >= s) { const t = (s - acc) / (L || 1); return [(r[i - 1][0] + t * (r[i][0] - r[i - 1][0])) / k, (r[i - 1][1] + t * (r[i][1] - r[i - 1][1])) / k]; } acc += L; }
  return null;
}
function polyById(id) { for (const list of Object.values(D.poly)) for (const [i, c] of list) if (i === id) return c; return null; }
function nearest(sx, sy) {
  let best = -1, bd = 12;
  for (const [n, list] of Object.entries(D.poly)) {
    if (!show[n] || roles[n] === "contour") continue;
    for (const [id, c] of list) for (let i = 2; i < c.length; i += 2) {
      const ax = SX(c[i - 2]), ay = SY(c[i - 1]), bx = SX(c[i]), by = SY(c[i + 1]);
      const dx = bx - ax, dy = by - ay, L2 = dx * dx + dy * dy || 1e-9; const t = Math.max(0, Math.min(1, ((sx - ax) * dx + (sy - ay) * dy) / L2));
      const d = Math.hypot(sx - ax - t * dx, sy - ay - t * dy); if (d < bd) { bd = d; best = id; }
    }
  }
  return best;
}

// ---------------------------------------------------------------- chuột, phím
let drag = null;
function bindCanvas() {
  cv = $("cadCanvas"); ctx = cv.getContext("2d");
  new ResizeObserver(draw).observe(cv);
  cv.addEventListener("wheel", (e) => { if (!D) return; e.preventDefault(); const r = cv.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top, wx = WX(mx), wy = WY(my); view.k *= e.deltaY < 0 ? 1.25 : 0.8; view.cx = wx - (mx - cv.clientWidth / 2) / view.k; view.cy = wy + (my - cv.clientHeight / 2) / view.k; draw(); }, { passive: false });
  cv.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY, cx: view.cx, cy: view.cy, moved: false }; cv.setPointerCapture(e.pointerId); });
  cv.addEventListener("pointermove", (e) => {
    if (drag) { const dx = e.clientX - drag.x, dy = e.clientY - drag.y; if (Math.abs(dx) + Math.abs(dy) > 4) drag.moved = true; if (drag.moved) { view.cx = drag.cx - dx / view.k; view.cy = drag.cy + dy / view.k; draw(); } return; }
    if (mode === "pick" && D) { const r = cv.getBoundingClientRect(); const h = nearest(e.clientX - r.left, e.clientY - r.top); if (h !== hover) { hover = h; draw(); } }
  });
  cv.addEventListener("pointerup", async (e) => {
    const d = drag; drag = null; if (!d || d.moved || !D) return;
    const r = cv.getBoundingClientRect(), sx = e.clientX - r.left, sy = e.clientY - r.top;
    if (mode === "draw") { route.push([WX(sx), WY(sy)]); prep = null; towers = []; renderSide(); draw(); }
    else if (mode === "pick") {
      const id = nearest(sx, sy); if (id < 0) return;
      try { const o = await call("route_from_poly", JSON.stringify({ id })); route = o.route; mode = ""; hover = -1; prep = null; towers = []; renderSide(); draw(); } catch (er) { err(er); }
    }
  });
  addEventListener("keydown", (e) => { if (mode === "draw" && e.key === "Backspace" && route.length && document.activeElement === document.body) { route.pop(); renderSide(); draw(); e.preventDefault(); } });
  $("cadFit").addEventListener("click", () => { fit(); draw(); });
  $("cadZin").addEventListener("click", () => { view.k *= 1.5; draw(); });
  $("cadZout").addEventListener("click", () => { view.k /= 1.5; draw(); });
}
bindCanvas();
renderSide(); draw();
addEventListener("dztba-ready", () => renderSide());
}
