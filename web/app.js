// DZTBA web: giao diện cho mô-đun Python ddk chạy bằng Pyodide trong trình duyệt.
{
const PYO = "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/";
const $ = (id) => document.getElementById(id);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (v, n = 2) => (typeof v === "number" ? (Number.isInteger(v) ? String(v) : v.toFixed(n)).replace(".", ",") : v === true ? "có" : v === false ? "không" : esc(v ?? ""));
const okTxt = (ok) => (ok ? '<span class="okt">Đạt</span>' : '<span class="badt">KHÔNG ĐẠT</span>');

let py = null, W = null, CAT = null, downloads = null;
let L = { raw: {}, files: {} }, LRES = null, csvTab = "profile.csv", resTab = "kt", zoom = 1;
let TR = null, TRES = null, tramHx = 0;
let tab = "line";

// ---------------------------------------------------------------- lưu tạm
const store = {
  get(k) { try { return JSON.parse(localStorage.getItem(k) || "null"); } catch (e) { return null; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} },
};
function saveState() { store.set("dztba.line", L); if (TR) store.set("dztba.tram", TR); }
const hot = self.claude?.hot;
hot?.snapshot(() => ({ L, TR, tab }));

// ---------------------------------------------------------------- tiện ích giao diện
function busy(msg) { const b = $("busy"); b.textContent = msg || ""; b.classList.toggle("on", !!msg); }
function setBoot(msg) { $("boot").textContent = msg; }
const tick = () => new Promise((r) => setTimeout(r, 30));
function pyErr(e) {
  const s = String(e && e.message || e);
  const lines = s.trim().split("\n").filter(Boolean);
  const last = lines[lines.length - 1] || s;
  return last.replace(/^\w+(Error|Exception): /, "");
}
async function call(fn, arg) {
  if (!W) throw new Error("Bộ tính chưa tải xong.");
  return JSON.parse(arg === undefined ? W[fn]() : W[fn](arg));
}
function showErr(id, e) { $(id).innerHTML = e ? `<div class="err">${esc(e)}</div>` : ""; }
async function save(name, data) {
  if (downloads) {
    try { await downloads.save({ filename: name, data }); }
    catch (e) { if (e && e.code !== "declined") alertBox("Không tải được file: " + (e.message || e.code)); }
    return;
  }
  if (self.claude) { alertBox("Trang này đang mở ở chế độ không tải file được. Mở trang trên claude.ai trong trình duyệt để tải."); return; }
  // trang web thường (GitHub Pages, máy chủ tĩnh): tải bằng liên kết tạm
  const url = URL.createObjectURL(new Blob([data]));
  const a = document.createElement("a");
  a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
function alertBox(msg) { busy(msg); setTimeout(() => busy(""), 5000); }
async function pyDownload(fn, kind) {
  try {
    busy("Đang tạo file…"); await tick();
    const f = await call(fn, kind);
    const data = py.FS.readFile(f.path);
    busy("");
    await save(f.name, data);
  } catch (e) { busy(""); alertBox(pyErr(e)); }
}
function table(head, rows, opts = {}) {
  const num = opts.num || [];
  return `<div class="tbl"><table><thead><tr>${head.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${rows.map((r) =>
    `<tr${r._bad ? ' class="bad"' : ""}>${r.map((c, i) => `<td${num.includes(i) ? ' class="n"' : ""}>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}

// ---------------------------------------------------------------- tab chính
document.querySelectorAll("nav button").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
function showTab(t) {
  tab = t;
  document.querySelectorAll("nav button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === t)));
  document.querySelectorAll("section.tab").forEach((s) => (s.hidden = s.id !== "tab-" + t));
  if (t === "line" && LRES) drawProfile();
  if (t === "tram" && TRES) drawMap();
}

// ---------------------------------------------------------------- biểu mẫu chung
function fieldHtml(f, val, id) {
  const tag = f.tag ? `<span class="tag">${esc(f.tag)}</span>` : "";
  if (f.t === "chk") return `<label class="chk"><input type="checkbox" id="${id}" ${val ? "checked" : ""}>${esc(f.l)}${tag}</label>`;
  let ctl;
  if (f.t === "sel") {
    const opts = (typeof f.o === "function" ? f.o() : f.o).map((o) => (Array.isArray(o) ? o : [o, o]));
    const has = opts.some(([v]) => String(v) === String(val ?? ""));
    const extra = !has && val !== undefined && val !== null && val !== "" ? `<option value="${esc(val)}" selected>${esc(val)}</option>` : "";
    ctl = `<select id="${id}">${extra}${opts.map(([v, t]) => `<option value="${esc(v)}" ${String(v) === String(val ?? "") ? "selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
  } else {
    ctl = `<input id="${id}" ${f.t === "num" ? 'inputmode="decimal"' : ""} value="${esc(val ?? "")}" ${f.ph ? `placeholder="${esc(f.ph)}"` : ""}>`;
  }
  return `<div${f.wide ? ' style="grid-column:1/-1"' : ""}><label for="${id}">${esc(f.l)}${tag}</label>${ctl}</div>`;
}
function readField(f, el) {
  if (f.t === "chk") return el.checked;
  const v = el.value.trim();
  if (v === "") return undefined;
  if (f.t === "num" || f.numsel) { const x = parseFloat(v.replace(",", ".")); return isNaN(x) ? undefined : x; }
  return v;
}

// ---------------------------------------------------------------- đường dây: biểu mẫu
const kvOpts = [22, 35, 110, 220, 500];
const LINE_SCHEMA = [
  { t: "Công trình và dây", open: true, f: [
    { s: "project", k: "name", l: "Tên công trình", t: "txt", wide: true },
    { s: "line", k: "kv", l: "Cấp điện áp (kV)", t: "sel", o: kvOpts, numsel: true },
    { s: "line", k: "circuits", l: "Số mạch", t: "sel", o: [1, 2], numsel: true },
    { s: "line", k: "conductor", l: "Dây dẫn ACSR", t: "sel", o: () => [["auto", "Tự chọn theo Jkt"], ...CAT.acsr.map((w) => [w.code, `ACSR ${w.code}`])] },
    { s: "line", k: "bundle", l: "Số dây phân pha", t: "sel", o: [1, 2, 3, 4], numsel: true },
    { s: "line", k: "ground_wire", l: "Dây chống sét", t: "sel", tag: "thông số giả định", o: () => [["", "Mặc định"], ...CAT.gw.map((w) => [w.code, w.code])] },
    { s: "line", k: "insulator", l: "Bát cách điện", t: "sel", tag: "giả định", o: () => [["", "Mặc định"], ...CAT.insulators] },
    { s: "line", k: "pollution", l: "Mức ô nhiễm", t: "sel", o: [["nhe", "Nhẹ 16 mm/kV"], ["trung_binh", "Trung bình 20 mm/kV"], ["nang", "Nặng 25 mm/kV"], ["rat_nang", "Rất nặng 31 mm/kV"]] },
    { s: "line", k: "string_length_m", l: "Chiều dài chuỗi đỡ (m, 0 = tự tính)", t: "num" },
  ] },
  { t: "Phụ tải", f: [
    { s: "load", k: "p_mw", l: "Công suất P (MW)", t: "num" },
    { s: "load", k: "cos_phi", l: "cosφ", t: "num" },
    { s: "load", k: "tmax_h", l: "Tmax (h/năm)", t: "num" },
    { s: "load", k: "du_allow_pct", l: "ΔU cho phép (%)", t: "num" },
    { s: "load", k: "night_peak", l: "Phụ tải cực đại ban đêm (Jkt +40%)", t: "chk", wide: true },
  ] },
  { t: "Khí hậu", f: [
    { s: "climate", k: "wind_zone", l: "Vùng gió", t: "sel", tag: "W0 giả định", o: () => [["", "Theo W0 nhập"], ...CAT.zones.map((z) => [z.zone, `${z.zone} (${z.w0} daN/m²)`])] },
    { s: "climate", k: "w0_dan_m2", l: "W0 nhập tay (daN/m²)", t: "num", ph: "để trống = theo vùng" },
    { s: "climate", k: "t_min", l: "Tmin (°C)", t: "num" },
    { s: "climate", k: "t_tb", l: "Ttb (°C)", t: "num" },
    { s: "climate", k: "t_max", l: "Tmax (°C)", t: "num" },
    { s: "climate", k: "ice_mm", l: "Chiều dày băng (mm)", t: "num" },
    { s: "climate", k: "terrain", l: "Dạng địa hình", t: "sel", o: ["A", "B", "C"] },
    { s: "climate", k: "altitude_m", l: "Độ cao so mặt biển (m)", t: "num" },
    { s: "climate", k: "high_lightning", l: "Vùng nhiều giông sét", t: "chk", wide: true },
    { s: "climate", k: "wind_reliability", l: "Nhân hệ số tin cậy gió 1,2", t: "chk", wide: true },
  ] },
  { t: "Ngắn mạch và nối đất", f: [
    { s: "short_circuit", k: "ik1_ka", l: "Ik1 (kA)", t: "num", tag: "nhập theo dự án" },
    { s: "short_circuit", k: "t_s", l: "Thời gian cắt (s)", t: "num" },
    { s: "short_circuit", k: "gw_share", l: "Tỉ lệ dòng qua 1 dây chống sét", t: "num" },
    { s: "grounding", k: "rho_ohm_m", l: "Điện trở suất đất ρ (Ω·m)", t: "num" },
    { s: "grounding", k: "populated", l: "Khu vực có dân cư", t: "chk", wide: true },
  ] },
  { t: "Rải cột", f: [
    { s: "design", k: "design_span_m", l: "Khoảng cột thiết kế (m)", t: "num" },
    { s: "design", k: "min_span_m", l: "Khoảng cột nhỏ nhất (m)", t: "num" },
    { s: "design", k: "max_span_m", l: "Khoảng cột lớn nhất (m)", t: "num" },
    { s: "design", k: "step_m", l: "Bước dò vị trí (m)", t: "num" },
    { s: "design", k: "clearance_margin_m", l: "Dự phòng khoảng cách (m)", t: "num", tag: "giả định" },
    { s: "design", k: "max_section_m", l: "Khoảng néo dài nhất (m)", t: "num" },
    { s: "design", k: "cost_exponent", l: "Số mũ chi phí cột H^k", t: "num", tag: "giả định" },
    { s: "design", k: "gw_sag_ratio", l: "Độ võng DCS / dây dẫn", t: "num", tag: "giả định" },
    { s: "route", k: "default_area", l: "Khu vực mặc định của trắc dọc", t: "sel", wide: true, o: () => CAT.areas.filter((a) => a.base === "ground").map((a) => [a.code, `${a.code}: ${a.mo_ta}`]) },
    { s: "design", k: "use_note1_50pct", l: "Ứng suất cho phép theo ghi chú (*1) Bảng 2.17", t: "chk", wide: true },
  ] },
];
const CSV_INFO = {
  "route_points.csv": ["Tuyến", "name,x,y: toạ độ các điểm góc (m). Lý trình và góc lái tự tính."],
  "profile.csv": ["Trắc dọc", "station,elevation,area,no_tower: lý trình, cao độ, mã khu vực (xem Hướng dẫn), 1 = cấm đặt cột."],
  "crossings.csv": ["Giao chéo", "station,code,top_elevation,height,width,name: vật giao chéo; width là vùng cấm đặt cột."],
  "towers.csv": ["Loại cột", "Tuỳ chọn: bảng loại cột riêng của dự án. Để trống thì dùng thư viện (tên cột, tầm xà là giả định)."],
  "ground_wires.csv": ["Dây chống sét", "Tuỳ chọn: thông số dây chống sét, OPGW riêng của dự án."],
};

function renderLineForm() {
  const html = LINE_SCHEMA.map((g, gi) => `<details class="box" ${g.open ? "open" : ""}><summary>${esc(g.t)}</summary><div class="grid2">${g.f.map((f, fi) =>
    fieldHtml(f, (L.raw[f.s] || {})[f.k], `lf_${gi}_${fi}`)).join("")}</div></details>`).join("");
  const dz = L.raw.dzt ? `<p class="note">Dự án tạo từ file .dzt. Lý trình cột đầu trong file gốc: ${fmt(L.raw.dzt.station_offset)} m. Sau khi tính tải được file *_ddk.dzt để mở bằng DZTMO.</p>` : "";
  const tabs = Object.keys(CSV_INFO).map((n) => `<button data-csv="${n}" aria-selected="${n === csvTab}">${esc(CSV_INFO[n][0])}${(L.files[n] || "").trim() ? "" : " ·"}</button>`).join("");
  $("lineForm").innerHTML = html + `<details class="box" open><summary>Số liệu tuyến (CSV)</summary><div>${dz}
    <div class="subtabs" style="margin-top:0">${tabs}</div>
    <p class="note" id="csvInfo"></p>
    <textarea id="csvText" spellcheck="false" aria-label="Nội dung CSV"></textarea>
    <div class="tools" style="margin:8px 0 0"><label class="btn small" style="color:var(--ink);font-size:14px">Nạp file CSV<input id="csvFile" type="file" accept=".csv,.txt" hidden></label>
    <button class="small" id="csvClear">Xoá bảng này</button></div></div></details>`;
  LINE_SCHEMA.forEach((g, gi) => g.f.forEach((f, fi) => {
    const el = $(`lf_${gi}_${fi}`);
    el.addEventListener(f.t === "chk" || f.t === "sel" ? "change" : "input", () => {
      const v = readField(f, el);
      L.raw[f.s] = L.raw[f.s] || {};
      if (v === undefined) delete L.raw[f.s][f.k]; else L.raw[f.s][f.k] = v;
      if (f.k === "wind_zone" && v) delete L.raw.climate.w0_dan_m2;
      saveState();
    });
  }));
  document.querySelectorAll("[data-csv]").forEach((b) => b.addEventListener("click", () => { csvTab = b.dataset.csv; renderLineForm(); }));
  const ta = $("csvText");
  ta.value = L.files[csvTab] || "";
  $("csvInfo").textContent = CSV_INFO[csvTab][1];
  ta.addEventListener("input", () => { L.files[csvTab] = ta.value; saveState(); });
  $("csvFile").addEventListener("change", async (e) => {
    const f = e.target.files[0]; if (!f) return;
    L.files[csvTab] = await f.text(); saveState(); renderLineForm();
  });
  $("csvClear").addEventListener("click", () => { L.files[csvTab] = ""; saveState(); renderLineForm(); });
  $("projName").textContent = L.raw.project?.name ? "Dự án: " + L.raw.project.name : "";
}
function normCsv(t) {
  if (!t) return t;
  return t.split(/\r?\n/).map((l) => (l.includes("\t") && !l.startsWith("#") ? l.split("\t").map((c) => c.trim()).join(",") : l)).join("\n");
}

async function loadProject(fn, arg) {
  showErr("lineErr", "");
  try {
    busy("Đang mở dự án…"); await tick();
    const d = await call(fn, arg);
    L = { raw: d.raw, files: d.files };
    LRES = null; csvTab = "profile.csv";
    saveState(); renderLineForm();
    $("lineOut").innerHTML = '<div class="empty">Đã mở dự án. Kiểm tra số liệu rồi bấm Tính toán.</div>';
  } catch (e) { showErr("lineErr", pyErr(e)); }
  busy("");
}
$("exLoad").addEventListener("click", () => loadProject("load_example", $("exSel").value));
$("fileProj").addEventListener("change", async (e) => {
  const f = e.target.files[0]; if (!f || !py) return;
  const ext = f.name.toLowerCase().split(".").pop();
  py.FS.mkdirTree("/work/upload");
  const path = "/work/upload/" + f.name.replace(/[^\w.\-]+/g, "_");
  py.FS.writeFile(path, new Uint8Array(await f.arrayBuffer()));
  e.target.value = "";
  await loadProject(ext === "zip" ? "import_project_zip" : "import_dzt_path", path);
});
$("runLine").addEventListener("click", () => runLine());
// fixed: danh sách cột {ten, loai, ly_trinh} lấy từ AutoCAD (acad.js) = chỉ kiểm tra, không rải lại
async function runLine(fixed) {
  showErr("lineErr", "");
  if (!L.raw.line?.kv) { showErr("lineErr", "Chưa có cấp điện áp. Hãy mở một dự án mẫu hoặc nhập số liệu."); return; }
  const data = { raw: L.raw, files: Object.fromEntries(Object.entries(L.files).map(([k, v]) => [k, normCsv(v)])) };
  if (Array.isArray(fixed)) data.cot_co_dinh = fixed;
  try {
    busy("Đang tính: chọn dây, cơ lý, rải cột, kiểm tra…"); await tick();
    const t0 = performance.now();
    LRES = await call("run_line", JSON.stringify(data));
    LRES._ms = performance.now() - t0;
    renderLineResult();
  } catch (e) { showErr("lineErr", pyErr(e)); LRES = null; }
  busy("");
  return LRES;
}

// ---------------------------------------------------------------- đường dây: kết quả
function renderLineResult() {
  const r = LRES, d = r.dien, ci = r.cach_dien, q = r.khoi_luong || {};
  const n = r.cot.length, bad = r.so_khong_dat;
  const len = r.ve ? r.ve.dat[r.ve.dat.length - 1][0] : null;
  const find = n ? `${n} cột${bad ? `, ${bad} hạng mục không đạt` : ", tất cả hạng mục kiểm tra đạt"}` : (bad ? `${bad} hạng mục không đạt` : "Tất cả hạng mục kiểm tra đạt");
  const dlBtn = [["xlsx", "Excel tính toán"], ["docx", "Thuyết minh Word"], ["dxf", "Trắc dọc DXF (.zip)"], ["md", "Báo cáo .md"], ["json", "Kết quả .json"]];
  if (r.co_dzt) dlBtn.push(["dzt", "File _ddk.dzt (.zip)"]);
  dlBtn.push(["ban_ve", "Bộ bản vẽ DXF (.zip)"], ["zip", "Dự án .zip"], ["tat_ca", "Tất cả (.zip)"]);
  const sub = [["kt", "Kiểm tra"], ["cot", "Cột"], ["kc", "Khoảng cột"], ["kn", "Khoảng néo, căng dây"], ["dien", "Điện, cách điện"], ["kl", "Khối lượng"], ["gd", "Giả định"]];
  $("lineOut").innerHTML = `
    <p class="find ${bad ? "bad" : ""}">${esc(find)}</p>
    <div class="figs">
      <div><b>${esc("ACSR " + r.day_dan)}${r.phan_pha > 1 ? " ×" + r.phan_pha : ""}</b><span>dây dẫn${r.day_chong_set ? ", DCS " + esc(r.day_chong_set) : ""}</span></div>
      <div><b>${fmt(d.dong_dien_A, 1)} A</b><span>dòng điện tính toán</span></div>
      <div><b>${fmt(d.dU_pct, 2)} %</b><span>tổn thất điện áp</span></div>
      <div><b>${ci.so_bat_do} / ${ci.so_bat_neo}</b><span>bát đỡ / néo ${esc(ci.bat)}</span></div>
      ${len != null ? `<div><b>${fmt(len / 1000, 2)} km</b><span>chiều dài tuyến, ${r.khoang_neo.length} khoảng néo</span></div>` : ""}
    </div>
    ${r.ve ? `<div class="tools" style="margin:8px 0"><span class="note">Trắc dọc</span>${[1, 2, 4, 8].map((z) => `<button class="small" data-zoom="${z}" aria-pressed="${z === zoom}">×${z}</button>`).join("")}</div>
    <div class="chart" id="chart"></div>
    <div class="legend"><span><i style="border-color:var(--ink)"></i>mặt đất</span><span><i style="border-color:var(--req);border-top-style:dashed"></i>khoảng cách an toàn yêu cầu</span><span><i style="border-color:var(--wire)"></i>dây thấp nhất, võng lớn nhất</span><span><i style="border-color:var(--bad);border-top-width:3px"></i>khoảng cột không đạt</span><span><i style="border-color:#b59f00;border-top-width:4px"></i>giao chéo</span></div>` : ""}
    <div class="dl">${dlBtn.map(([k, t]) => `<button class="small" data-dl="${k}">${esc(t)}</button>`).join("")}</div>
    <p class="note">Tính trong ${fmt(r._ms / 1000, 1)} s.</p>
    <div class="subtabs" role="tablist">${sub.map(([k, t]) => `<button data-rt="${k}" aria-selected="${k === resTab}">${esc(t)}</button>`).join("")}</div>
    <div id="resBody"></div>`;
  document.querySelectorAll("[data-zoom]").forEach((b) => b.addEventListener("click", () => { zoom = +b.dataset.zoom; renderLineResult(); }));
  document.querySelectorAll("[data-dl]").forEach((b) => b.addEventListener("click", () => pyDownload("make_file", b.dataset.dl)));
  document.querySelectorAll("[data-rt]").forEach((b) => b.addEventListener("click", () => { resTab = b.dataset.rt; renderLineResult(); }));
  $("resBody").innerHTML = resBody(resTab);
  drawProfile();
  document.dispatchEvent(new CustomEvent("tkdz:ketqua"));
}

function checkRows(list) {
  return list.map((c) => { const row = [esc(c.hang_muc), fmt(c.gia_tri), fmt(c.gioi_han), esc(c.don_vi || ""), okTxt(c.ok), esc(c.can_cu || "")]; row._bad = !c.ok; return row; });
}
function resBody(k) {
  const r = LRES;
  if (k === "kt") return table(["Hạng mục", "Giá trị", "Giới hạn", "Đơn vị", "Kết quả", "Căn cứ"], checkRows(r.kiem_tra), { num: [1, 2] })
    + (r.canh_bao?.length ? `<h3>Cảnh báo</h3><ul>${r.canh_bao.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>` : "");
  if (k === "cot") return table(["Cột", "Lý trình", "Cao độ", "Loại", "Chức năng", "H (m)", "Góc lái", "KC gió", "KC trọng lượng", "Lệch chuỗi (°)", "Số liệu cột", "Ghi chú"],
    r.cot_chi_tiet.map((t) => { const row = [esc(t.ten), fmt(t.ly_trinh, 1), fmt(t.cao_do), esc(t.loai), esc(t.chuc_nang), fmt(t.H, 1), fmt(t.goc) + (t.huong ? " " + esc(t.huong) : ""), fmt(t.kc_gio, 1), fmt(t.kc_tl, 1), t.lech == null ? "" : fmt(t.lech, 1), t.nguon === "giả định" ? '<span class="tag">giả định</span>' : esc(t.nguon), esc(t.ghi_chu)]; row._bad = !t.dat; return row; }),
    { num: [1, 2, 5, 6, 7, 8, 9] });
  if (k === "kc") return table(["Từ cột", "Đến cột", "Khoảng néo", "Lý trình đầu", "Dài (m)", "Chênh cao treo", "f max (m)", "Trạng thái", "Dư khoảng cách (m)", "Tại lý trình", "Khống chế", "Kết quả"],
    r.khoang_cot.map((s) => { const nm = (i) => esc(r.cot[i]?.ten ?? i); const row = [nm(s.tu_cot), nm(s.den_cot), s.khoang_neo, fmt(s.ly_trinh_dau, 1), fmt(s.chieu_dai, 1), fmt(s.chenh_cao_treo), fmt(s.do_vong_max), esc(s.trang_thai), fmt(s.kc_nho_nhat_du), fmt(s.tai_ly_trinh, 1), esc(s.khong_che), okTxt(s.ok)]; row._bad = !s.ok; return row; }),
    { num: [3, 4, 5, 6, 8, 9] })
    + giaoCheo(r);
  if (k === "kn") return r.khoang_neo_chi_tiet.map((s) => {
    const m = s.co_ly;
    const st = m ? table(["Trạng thái", "t (°C)", "γ (N/m·mm²)", "σ (N/mm²)", "[σ] (N/mm²)", "f (m)"], m.trang_thai.map((x) => [esc(x.ten), fmt(x.t, 0), fmt(x.gamma, 6), fmt(x.sigma, 2), x.sigma_cp == null ? "" : fmt(x.sigma_cp, 2), fmt(x.vong, 2)]), { num: [1, 2, 3, 4, 5] }) : "";
    const cd = s.cang_day?.length ? (() => { const ks = Object.keys(s.cang_day[0]); return table(ks, s.cang_day.map((row) => ks.map((x) => fmt(row[x])))); })() : "";
    return `<h3>Khoảng néo ${s.so}: ${esc(r.cot[s.tu]?.ten)} đến ${esc(r.cot[s.den]?.ten)}, khoảng cột đại biểu ${fmt(s.kc_dai_bieu, 1)} m${m ? ", khống chế " + esc(m.khong_che) : ""}</h3>${st}${cd ? "<p class=note>Bảng căng dây</p>" + cd : ""}`;
  }).join("") || '<p class="note">Không có khoảng néo.</p>';
  if (k === "dien") {
    const d = r.dien, c = r.cach_dien_chi_tiet, m = r.co_ly_thiet_ke;
    const kv = (pairs) => `<div class="kv">${pairs.map(([a, b]) => `<div>${esc(a)}</div><div>${b}</div>`).join("")}</div>`;
    let h = `<h3>Chọn dây</h3>` + kv([["Dòng điện tính toán", fmt(d.dong_dien_A, 1) + " A"], ["Jkt", fmt(d.jkt)], ["F kinh tế", fmt(d.F_kt_mm2, 1) + " mm²"], ["r0 / x0", fmt(d.r0_ohm_km, 4) + " / " + fmt(d.x0_ohm_km, 4) + " Ω/km"], ["ΔU", fmt(d.dU_pct, 3) + " %"], ["ΔP", fmt(d.dP_kW, 1) + " kW"], ["ΔA", fmt(d.dA_MWh_nam, 1) + " MWh/năm"]]);
    if (d.ung_vien?.length) { const ks = Object.keys(d.ung_vien[0]); h += `<h3>Các phương án dây đã xét</h3>` + table(ks, d.ung_vien.map((row) => ks.map((x) => fmt(row[x])))); }
    h += `<h3>Cách điện</h3>` + kv([["Bát", esc(r.cach_dien.bat)], ["Chuỗi đỡ / néo", r.cach_dien.so_bat_do + " / " + r.cach_dien.so_bat_neo + " bát"], ["Chiều dài chuỗi", fmt(r.cach_dien.chieu_dai_chuoi_m) + " m"], ...Object.entries(c.khoang_cach || {}).map(([a, b]) => ["Khoảng cách cách điện tại cột: " + a, fmt(b) + " m"])]);
    if (c.ghi_chu?.length) h += `<ul>${c.ghi_chu.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
    if (m) h += `<h3>Cơ lý dây ở khoảng cột thiết kế ${fmt(m.kc_dai_bieu, 0)} m</h3>` + kv([["σ đứt", fmt(m.sigma_dut) + " N/mm²"], ["γ1 / γ max", fmt(m.gamma1, 6) + " / " + fmt(m.gamma_max, 6)], ["Trạng thái khống chế", esc(m.khong_che)], ...Object.entries(m.kc_toi_han || {}).map(([a, b]) => ["Khoảng cột tới hạn " + a, b == null ? "không có" : fmt(b, 1) + " m"])]);
    if (r.noi_dat) { const g = r.noi_dat; h += `<h3>Nối đất cột</h3>` + kv([["ρ", fmt(g.rho) + " Ω·m"], ["R yêu cầu", fmt(g.r_yc) + " Ω"], ["Phương án", `${g.so_tia} tia × ${fmt(g.dai_tia)} m` + (g.so_coc ? `, ${g.so_coc} cọc` : "")], ["R tính", fmt(g.r_tinh) + " Ω"], ["Kết quả", okTxt(g.dat)], ["Căn cứ", esc(g.ghi_chu)]]); }
    return h;
  }
  if (k === "kl") return table(["Hạng mục", "Khối lượng"], Object.entries(r.khoi_luong || {}).map(([a, b]) => [esc(a), typeof b === "object" && b ? Object.entries(b).map(([x, y]) => `${esc(x)}: ${fmt(y)}`).join(", ") : fmt(b)]));
  if (k === "gd") return `<ul>${(r.gia_dinh || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
  return "";
}
function giaoCheo(r) {
  const rows = r.khoang_cot.flatMap((s) => (s.giao_cheo || []));
  if (!rows.length) return "";
  const ks = Object.keys(rows[0]);
  return `<h3>Giao chéo</h3>` + table(ks, rows.map((c) => { const row = ks.map((x) => (typeof c[x] === "boolean" ? okTxt(c[x]) : fmt(c[x]))); if (c.ok === false || c.dat === false) row._bad = true; return row; }));
}

// ---------------------------------------------------------------- trắc dọc SVG
function drawProfile() {
  const box = $("chart");
  if (!box || !LRES?.ve) return;
  const v = LRES.ve;
  const W0 = Math.max(box.clientWidth || 700, 320);
  const Wd = Math.round(W0 * zoom), H = Math.max(300, Math.min(460, Math.round(W0 * 0.5)));
  const padL = 44, padR = 16, padT = 46, padB = 26;
  const xs = v.dat.map((p) => p[0]);
  const s0 = Math.min(...xs), s1 = Math.max(...xs);
  const zs = v.dat.map((p) => p[1]).concat(v.cot.map((t) => t.z + t.h), v.yeu_cau.map((p) => p[1]));
  const z0 = Math.min(...v.dat.map((p) => p[1])) - 3, z1 = Math.max(...zs) + 3;
  const X = (s) => padL + (s - s0) / (s1 - s0 || 1) * (Wd - padL - padR);
  const Y = (z) => padT + (z1 - z) / (z1 - z0 || 1) * (H - padT - padB);
  const path = (pts) => pts.map((p, i) => (i ? "L" : "M") + X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1)).join("");
  let g = "";
  // lưới cao độ
  const step = niceStep((z1 - z0) / 5);
  for (let z = Math.ceil(z0 / step) * step; z <= z1; z += step) g += `<line x1="${padL}" x2="${Wd - padR}" y1="${Y(z)}" y2="${Y(z)}" stroke="var(--line)" stroke-width="1"/><text x="4" y="${Y(z) + 4}">${fmt(z, 0)}</text>`;
  const sstep = niceStep((s1 - s0) / Math.max(4, Wd / 140));
  for (let s = Math.ceil(s0 / sstep) * sstep; s <= s1; s += sstep) g += `<text x="${X(s)}" y="${H - 8}" text-anchor="middle" fill="var(--mut)">${fmt(s / 1000, s1 > 5000 ? 1 : 2)} km</text>`;
  g += `<path d="${path(v.dat)} L${X(s1)} ${H - padB} L${X(s0)} ${H - padB}Z" fill="var(--con)" stroke="none"/>`;
  g += `<path d="${path(v.dat)}" fill="none" stroke="var(--ink)" stroke-width="1.5"/>`;
  g += `<path d="${path(v.yeu_cau)}" fill="none" stroke="var(--req)" stroke-width="1.2" stroke-dasharray="5 4"/>`;
  for (const c of v.giao_cheo) g += `<line x1="${X(c.s)}" x2="${X(c.s)}" y1="${Y(c.z0)}" y2="${Y(c.z)}" stroke="#b59f00" stroke-width="4"><title>${esc(c.ten)}</title></line>`;
  for (const w of v.day) g += `<path d="${path(w.pts)}" fill="none" stroke="${w.ok ? "var(--wire)" : "var(--bad)"}" stroke-width="${w.ok ? 1.6 : 3}"><title>Dư khoảng cách nhỏ nhất ${fmt(w.du)} m tại ${fmt(w.tai, 1)} m</title></path>`;
  const every = Math.max(1, Math.ceil(v.cot.length / ((Wd - padL) / 16)));
  v.cot.forEach((t, i) => {
    const x = X(t.s), yt = Y(t.z + t.h);
    g += `<line data-cot="${esc(t.ten)}" x1="${x}" x2="${x}" y1="${Y(t.z)}" y2="${yt}" stroke="${t.dat ? "var(--ink)" : "var(--bad)"}" stroke-width="${t.neo ? 3 : 1.4}"><title>${esc(t.ten)} ${esc(t.loai)}, lý trình ${fmt(t.s, 1)} m</title></line>`;
    if (i % every === 0 || t.neo) g += `<text transform="translate(${x + 3} ${yt - 4}) rotate(-60)">${esc(t.ten)}</text>`;
  });
  box.innerHTML = `<svg width="${Wd}" height="${H}" viewBox="0 0 ${Wd} ${H}" role="img" aria-label="Trắc dọc tuyến, cột và dây dẫn">${g}</svg>`;
  document.dispatchEvent(new CustomEvent("tkdz:tracdoc"));
}
function niceStep(x) { const p = Math.pow(10, Math.floor(Math.log10(Math.max(x, 1e-9)))); const m = x / p; return (m < 1.5 ? 1 : m < 3.5 ? 2 : m < 7.5 ? 5 : 10) * p; }
const roLine = new ResizeObserver(() => { if (tab === "line") drawProfile(); else if (tab === "tram") drawMap(); });
roLine.observe(document.querySelector("main"));

// ---------------------------------------------------------------- tính nhanh
const Q = {
  sel: { box: "qSel", out: "qSelOut", fn: "calc_select", v: { kv: 110, p: 49, cos: 0.95, L: 7.87, tmax: 1800, du: 5, mach: 1, phan_pha: 1, day: "auto", dem: false },
    f: [{ k: "kv", l: "U (kV)", t: "sel", o: kvOpts, numsel: true }, { k: "p", l: "P (MW)", t: "num" }, { k: "cos", l: "cosφ", t: "num" }, { k: "L", l: "Chiều dài (km)", t: "num" }, { k: "tmax", l: "Tmax (h)", t: "num" }, { k: "du", l: "ΔU cho phép (%)", t: "num" }, { k: "mach", l: "Số mạch", t: "sel", o: [1, 2], numsel: true }, { k: "phan_pha", l: "Phân pha", t: "sel", o: [1, 2, 3, 4], numsel: true }, { k: "day", l: "Dây", t: "sel", o: () => [["auto", "Tự chọn"], ...CAT.acsr.map((w) => [w.code, w.code])] }, { k: "dem", l: "Cực đại ban đêm", t: "chk" }] },
  mech: { box: "qMech", out: "qMechOut", fn: "calc_mech", v: { day: "185/29", kv: 110, kc: 300, vung_gio: "IV-B", tmin: 8, ttb: 24, tmax: 40, bang: 0, dia_hinh: "B", h: 15, kc_bang: "250,300,350", t_tu: 0, t_den: 45, t_buoc: 5, ghi_chu1: false },
    f: [{ k: "day", l: "Dây", t: "sel", o: () => [...CAT.acsr.map((w) => [w.code, "ACSR " + w.code]), ...CAT.gw.map((w) => [w.code, w.code + " (giả định)"])] }, { k: "kv", l: "U (kV)", t: "sel", o: kvOpts, numsel: true }, { k: "kc", l: "Khoảng cột đại biểu (m)", t: "num" }, { k: "vung_gio", l: "Vùng gió (W0 giả định)", t: "sel", o: () => CAT.zones.map((z) => [z.zone, `${z.zone} (${z.w0})`]) }, { k: "w0", l: "W0 nhập tay (daN/m²)", t: "num" }, { k: "tmin", l: "Tmin (°C)", t: "num" }, { k: "ttb", l: "Ttb (°C)", t: "num" }, { k: "tmax", l: "Tmax (°C)", t: "num" }, { k: "bang", l: "Băng (mm)", t: "num" }, { k: "dia_hinh", l: "Địa hình", t: "sel", o: ["A", "B", "C"] }, { k: "h", l: "Độ cao quy đổi (m)", t: "num" }, { k: "kc_bang", l: "Các khoảng cột cho bảng căng dây", t: "txt" }, { k: "t_tu", l: "Nhiệt độ từ (°C)", t: "num" }, { k: "t_den", l: "đến (°C)", t: "num" }, { k: "t_buoc", l: "bước (°C)", t: "num" }, { k: "ghi_chu1", l: "Ghi chú (*1) Bảng 2.17", t: "chk" }] },
  ins: { box: "qIns", out: "qInsOut", fn: "calc_insul", v: { kv: 220, bat: "U120B", o_nhiem: "trung_binh", do_cao: 0 },
    f: [{ k: "kv", l: "U (kV)", t: "sel", o: kvOpts, numsel: true }, { k: "bat", l: "Bát (giả định)", t: "sel", o: () => CAT.insulators }, { k: "o_nhiem", l: "Ô nhiễm", t: "sel", o: [["nhe", "Nhẹ"], ["trung_binh", "Trung bình"], ["nang", "Nặng"], ["rat_nang", "Rất nặng"]] }, { k: "do_cao", l: "Độ cao (m)", t: "num" }] },
  gnd: { box: "qGnd", out: "qGndOut", fn: "calc_ground", v: { rho: 400, kv: 110, h: 30, dcs: true, dan_cu: true },
    f: [{ k: "rho", l: "ρ (Ω·m)", t: "num" }, { k: "kv", l: "U (kV)", t: "sel", o: kvOpts, numsel: true }, { k: "h", l: "Chiều cao cột (m)", t: "num" }, { k: "dcs", l: "Có dây chống sét", t: "chk" }, { k: "dan_cu", l: "Khu dân cư", t: "chk" }] },
};
function renderQuick() {
  for (const [key, q] of Object.entries(Q)) {
    $(q.box).innerHTML = `<div class="grid3">${q.f.map((f, i) => fieldHtml(f, q.v[f.k], `q_${key}_${i}`)).join("")}</div><div style="height:10px"></div>`;
    q.f.forEach((f, i) => { const el = $(`q_${key}_${i}`); el.addEventListener("change", () => { const v = readField(f, el); if (v === undefined) delete q.v[f.k]; else q.v[f.k] = v; }); el.addEventListener("input", () => { const v = readField(f, el); if (v === undefined) delete q.v[f.k]; else q.v[f.k] = v; }); });
  }
}
document.querySelectorAll("[data-q]").forEach((b) => b.addEventListener("click", async () => {
  const q = Q[b.dataset.q];
  try {
    busy("Đang tính…"); await tick();
    const r = await call(q.fn, JSON.stringify(q.v));
    $(q.out).innerHTML = quickOut(b.dataset.q, r);
  } catch (e) { $(q.out).innerHTML = `<div class="err">${esc(pyErr(e))}</div>`; }
  busy("");
}));
function quickOut(k, r) {
  const kv = (pairs) => `<div class="kv">${pairs.map(([a, b]) => `<div>${esc(a)}</div><div>${b}</div>`).join("")}</div>`;
  if (k === "sel") return `<p class="find" style="font-size:24px">ACSR ${esc(r.day)}</p>` + kv([["I", fmt(r.I, 1) + " A"], ["Jkt", fmt(r.jkt)], ["F kinh tế", fmt(r.F_kt, 1) + " mm²"], ["r0 / x0", fmt(r.r0, 4) + " / " + fmt(r.x0, 4) + " Ω/km"], ["ΔU", fmt(r.dU) + " %"], ["ΔP", fmt(r.dP, 1) + " kW"], ["ΔA", fmt(r.dA, 1) + " MWh/năm"]]) + "<h3>Kiểm tra</h3>" + table(["Hạng mục", "Giá trị", "Giới hạn", "Đơn vị", "Kết quả", "Căn cứ"], checkRows(r.kiem_tra), { num: [1, 2] });
  if (k === "mech") {
    const ks = r.cang_day.length ? Object.keys(r.cang_day[0]) : [];
    return `<p class="note">W0 = ${fmt(r.w0)} daN/m², σ đứt ${fmt(r.sigma_dut)} N/mm², khống chế: ${esc(r.khong_che)}</p>`
      + table(["Trạng thái", "t (°C)", "γ", "σ (N/mm²)", "[σ]", "f (m)"], r.trang_thai.map((x) => [esc(x.ten), fmt(x.t, 0), fmt(x.gamma, 6), fmt(x.sigma), x.sigma_cp == null ? "" : fmt(x.sigma_cp), fmt(x.vong)]), { num: [1, 2, 3, 4, 5] })
      + kv(Object.entries(r.kc_toi_han || {}).map(([a, b]) => ["Khoảng cột tới hạn " + a, b == null ? "không có" : fmt(b, 1) + " m"]))
      + `<h3>Bảng căng dây</h3>` + table(ks, r.cang_day.map((row) => ks.map((x) => fmt(row[x]))))
      + (r.kiem_tra?.length ? "<h3>Kiểm tra</h3>" + table(["Hạng mục", "Giá trị", "Giới hạn", "Đơn vị", "Kết quả", "Căn cứ"], checkRows(r.kiem_tra), { num: [1, 2] }) : "");
  }
  if (k === "ins") return `<p class="find" style="font-size:24px">Đỡ ${r.do} bát, néo ${r.neo} bát</p>` + kv([["Chiều dài chuỗi λ", fmt(r.lambda) + " m"], ...Object.entries(r.khoang_cach || {}).map(([a, b]) => ["Khoảng cách tại cột: " + a, fmt(b) + " m"])]) + `<ul>${(r.ghi_chu || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
  if (k === "gnd") return `<p class="find" style="font-size:24px">${r.n_radials} tia × ${fmt(r.radial_length)} m: R ≈ ${fmt(r.r_calc)} Ω</p>` + kv([["R yêu cầu", fmt(r.r_limit) + " Ω"], ["Cọc", r.n_rods ? `${r.n_rods} × ${fmt(r.rod_length)} m` : "không"], ["Kết quả", okTxt(r.ok)], ["Căn cứ", esc(r.note)]]);
  return "";
}

// ---------------------------------------------------------------- trạm biến áp
const TRAM_SCHEMA = [
  { t: "Máy biến áp", open: true, f: [["ten", "Tên trạm", "txt", true], ["s_mva", "Công suất một máy (MVA)"], ["udm_cao", "Điện áp danh định phía cao (kV)"], ["udm_ha", "Điện áp danh định phía hạ (kV)"], ["un_pct", "Un (%)"], ["k_qt", "Hệ số quá tải"], ["g_dau_t", "Khối lượng dầu (tấn)"]] },
  { t: "Thiết bị và ngắn mạch", f: [["idm_cao", "Iđm thiết bị phía cao (A)"], ["icat_cao", "Dòng cắt phía cao (kA)"], ["idm_ha", "Iđm lộ tổng phía hạ (A)"], ["icat_ha", "Dòng cắt phía hạ (kA)"], ["in_cao", "Ngắn mạch 3 pha phía cao (kA)"], ["in_ha", "Ngắn mạch phía hạ (kA, 0 = tính theo Un)"]] },
  { t: "Chống sét van", f: [["um_cao", "Um phía cao (kV)"], ["um_ha", "Um phía hạ (kV)"], ["ur_cao", "Ur chọn phía cao (kV)"], ["ur_ha", "Ur chọn phía hạ (kV)"], ["ha_cach_ly", "Trung tính phía hạ cách ly", "chk", true]] },
  { t: "Cáp lộ tổng phía hạ", f: [["n_cap", "Số sợi mỗi pha"], ["f_cap", "Tiết diện một sợi (mm²)"], ["i_cap", "Dòng cho phép một sợi (A)"], ["f1", "Hệ số nhiệt độ f1"], ["f2", "Hệ số đặt gần nhau f2"], ["t_cap", "Thời gian ngắn mạch (s)"]] },
  { t: "Thanh cái phía cao", f: [["tc_mem", "Thanh cái dây mềm căng trên xà (bỏ chọn = ống cứng)", "chk", true], ["d_ong", "Đường kính ngoài ống / dây (mm)"], ["d_trong", "Đường kính trong ống (mm)"], ["l_ong", "Khoảng gối đỡ ống / nhịp dây mềm (m)"], ["a_pha", "Khoảng cách pha (m)"], ["i_ong", "Dòng cho phép điều kiện chuẩn (A)"], ["ilv_max", "Dòng làm việc lớn nhất ngăn (A, 0 = theo MBA)"], ["f_tc", "Tiết diện dây mềm (mm²)"], ["p_tc", "Khối lượng dây mềm (kg/m)"], ["vong_tc", "Độ võng dây mềm (m)"], ["k_tc", "Hệ số hiệu chỉnh dòng dây mềm"]] },
  { t: "Tự dùng và ắc quy", f: [["s_td", "Máy biến áp tự dùng (kVA)"], ["udc", "Điện áp DC (V)"], ["p1_dc", "Phụ tải DC thường xuyên (W)"], ["p2_dc", "Phụ tải DC ngắn hạn (W)"], ["c_chon", "Dung lượng ắc quy chọn (Ah)"], ["kf1", "Hệ số phóng dài hạn (A/100Ah)"], ["kf2", "Hệ số phóng ngắn hạn (A/100Ah)"]] },
  { t: "Nối đất trạm", f: [["lx", "Chiều dài lưới Lx (m)"], ["ly", "Chiều rộng lưới Ly (m)"], ["buoc_luoi", "Bước lưới (m)"], ["h_luoi", "Độ sâu lưới (m)"], ["d_luoi", "Đường kính dây lưới (mm)"], ["vat_lieu_luoi", "Vật liệu dây lưới", "sel"], ["so_coc", "Số cọc"], ["l_coc", "Chiều dài cọc (m)"], ["rho", "ρ đất (Ω·m)"], ["rho_s", "ρ lớp đá mặt (Ω·m)"], ["hs", "Chiều dày lớp đá (m)"], ["icd", "Dòng chạm đất (kA)"], ["sf", "Hệ số phân dòng Sf"], ["ts", "Thời gian sự cố (s)"], ["r_ngoai", "R lưới ngoài song song (Ω, 0 = không)"], ["r_yeu_cau", "R yêu cầu (Ω, 0 = theo QCVN)"]] },
  { t: "Mặt bằng, chống sét", f: [["dai_tram", "Chiều dài trạm (m)"], ["rong_tram", "Chiều rộng trạm (m)"], ["do_cao_bao_ve", "Các độ cao cần bảo vệ (m), cách nhau bằng ;", "txt", true]] },
].map((g) => ({ ...g, f: g.f.map(([k, l, t = "num", wide = false]) => ({ k, l, t, wide, o: k === "vat_lieu_luoi" ? [["THEP", "Thép"], ["DONG", "Đồng"]] : undefined })) }));

function renderTramForm() {
  if (!TR) { $("tramForm").innerHTML = '<div class="empty">Bấm “Nạp số liệu trạm mẫu” để bắt đầu.</div>'; return; }
  const val = (k) => (k === "do_cao_bao_ve" ? (TR.do_cao_bao_ve || []).join(";") : TR[k]);
  let h = TRAM_SCHEMA.map((g, gi) => `<details class="box" ${g.open ? "open" : ""}><summary>${esc(g.t)}</summary><div class="grid2">${g.f.map((f, fi) => fieldHtml(f, val(f.k), `tf_${gi}_${fi}`)).join("")}</div></details>`).join("");
  h += `<details class="box"><summary>Phụ tải tự dùng</summary><div>${rowsEditor("pt", TR.phu_tai, [["ten", "Tên", "txt"], ["p_kw", "Pđm kW"], ["n", "SL"], ["eta", "η"], ["cos", "cosφ"], ["kdt", "Kđt"], ["sua_chua", "Sửa chữa", "chk"]])}</div></details>`;
  h += `<details class="box" open><summary>Kim thu sét</summary><div>${rowsEditor("km", TR.kims, [["ten", "Tên", "txt"], ["x", "X (m)"], ["y", "Y (m)"], ["h", "H (m)"]])}</div></details>`;
  $("tramForm").innerHTML = h;
  TRAM_SCHEMA.forEach((g, gi) => g.f.forEach((f, fi) => {
    const el = $(`tf_${gi}_${fi}`);
    el.addEventListener(f.t === "chk" || f.t === "sel" ? "change" : "input", () => {
      const v = readField(f, el);
      if (f.k === "do_cao_bao_ve") TR.do_cao_bao_ve = String(v || "").split(/[;,]/).map((x) => parseFloat(x.replace(",", "."))).filter((x) => x > 0);
      else TR[f.k] = v === undefined ? 0 : v;
      saveState();
    });
  }));
  bindRows("pt", TR.phu_tai, () => ({ ten: "Phụ tải mới", p_kw: 1, n: 1, eta: 0.9, cos: 0.85, kdt: 1, sua_chua: false }));
  bindRows("km", TR.kims, () => ({ ten: "K" + (TR.kims.length + 1), x: 0, y: 0, h: 20 }));
}
function rowsEditor(id, list, cols) {
  return `<div class="tbl rows" style="max-height:none"><table><thead><tr>${cols.map((c) => `<th>${esc(c[1])}</th>`).join("")}<th></th></tr></thead><tbody>${list.map((r, i) => `<tr>${cols.map(([k, , t]) =>
    `<td>${t === "chk" ? `<input type="checkbox" data-r="${id}" data-i="${i}" data-k="${k}" ${r[k] ? "checked" : ""} style="width:22px;min-height:22px" aria-label="${esc(k)}">` : `<input data-r="${id}" data-i="${i}" data-k="${k}" data-t="${t || "num"}" value="${esc(r[k])}" aria-label="${esc(k)}" ${t === "txt" ? 'style="min-width:9em"' : 'inputmode="decimal" style="width:5.5em"'}>`}</td>`).join("")}<td><button class="small" data-del="${id}" data-i="${i}" aria-label="Xoá dòng">×</button></td></tr>`).join("")}</tbody></table></div><button class="small" data-add="${id}" style="margin-top:6px">Thêm dòng</button>`;
}
function bindRows(id, list, mk) {
  document.querySelectorAll(`[data-r="${id}"]`).forEach((el) => el.addEventListener(el.type === "checkbox" ? "change" : "input", () => {
    const r = list[+el.dataset.i], k = el.dataset.k;
    r[k] = el.type === "checkbox" ? el.checked : el.dataset.t === "txt" ? el.value : (parseFloat(el.value.replace(",", ".")) || 0);
    saveState();
  }));
  document.querySelectorAll(`[data-del="${id}"]`).forEach((b) => b.addEventListener("click", () => { list.splice(+b.dataset.i, 1); saveState(); renderTramForm(); }));
  document.querySelector(`[data-add="${id}"]`).addEventListener("click", () => { list.push(mk()); saveState(); renderTramForm(); });
}
$("tramMau").addEventListener("click", async () => {
  try { TR = await call("tram_mau"); saveState(); renderTramForm(); } catch (e) { showErr("tramErr", pyErr(e)); }
});
$("runTram").addEventListener("click", async () => {
  showErr("tramErr", "");
  if (!TR) { try { TR = await call("tram_mau"); renderTramForm(); } catch (e) { showErr("tramErr", pyErr(e)); return; } }
  try {
    busy("Đang tính trạm và vùng bảo vệ chống sét…"); await tick();
    TRES = await call("tram_tinh", JSON.stringify(TR));
    tramHx = TRES.bao_ve.length ? 0 : -1;
    renderTramResult();
  } catch (e) { showErr("tramErr", pyErr(e)); }
  busy("");
});
function renderTramResult() {
  const r = TRES;
  const bad = r.kiem_tra.filter((c) => !c.ok).length;
  const groups = [...new Set(r.muc.map((m) => m.nhom))];
  $("tramOut").innerHTML = `<p class="find ${bad ? "bad" : ""}">${bad ? `${bad} hạng mục không đạt` : "Tất cả hạng mục kiểm tra đạt"}</p>
    ${r.bao_ve.length ? `<h3>Vùng bảo vệ chống sét đánh thẳng</h3><div class="tools" style="margin:6px 0">${r.bao_ve.map((b, i) => `<button class="small" data-hx="${i}" aria-pressed="${i === tramHx}">hx = ${fmt(b.hx)} m: ${fmt(b.ty_le, 1)} %</button>`).join("")}</div><div class="chart" id="tmap"></div>
    <div class="legend"><span><i style="border-color:var(--con);border-top-width:8px"></i>được bảo vệ</span><span><i style="border-color:var(--bad);border-top-width:8px"></i>chưa được bảo vệ</span><span><i style="border-color:var(--wire)"></i>bán kính rx của từng kim</span></div>` : ""}
    <div class="dl">${[["xlsx", "Excel tính toán trạm"], ["docx", "Thuyết minh Word"], ["json", "Số liệu và kết quả .json"]].map(([k, t]) => `<button class="small" data-tdl="${k}">${esc(t)}</button>`).join("")}</div>
    <h3>Kiểm tra</h3>${table(["Hạng mục", "Giá trị", "Giới hạn", "Đơn vị", "Kết quả", "Căn cứ"], checkRows(r.kiem_tra), { num: [1, 2] })}
    ${groups.map((g) => `<h3>${esc(g)}</h3><div class="kv">${r.muc.filter((m) => m.nhom === g).map((m) => `<div>${esc(m.ten)}</div><div>${fmt(m.gia_tri)} ${esc(m.don_vi)}</div>`).join("")}</div>`).join("")}
    ${r.tu_dung?.length ? `<h3>Phụ tải tự dùng tính toán</h3>` + table(["Phụ tải", "P (kW)", "Q (kVAr)", "Chỉ khi sửa chữa"], r.tu_dung.map((x) => [esc(x.ten), fmt(x.P_kW), fmt(x.Q_kVAr), x.sua_chua ? "có" : ""]), { num: [1, 2] }) : ""}
    <h3>Giả định, giới hạn</h3><ul>${r.gia_dinh.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
  document.querySelectorAll("[data-hx]").forEach((b) => b.addEventListener("click", () => { tramHx = +b.dataset.hx; renderTramResult(); }));
  document.querySelectorAll("[data-tdl]").forEach((b) => b.addEventListener("click", () => pyDownload("tram_file", b.dataset.tdl)));
  drawMap();
}
function drawMap() {
  const box = $("tmap");
  if (!box || !TRES || tramHx < 0) return;
  const b = TRES.bao_ve[tramHx];
  const Wd = Math.max(box.clientWidth || 600, 300), pad = 28;
  const sc = (Wd - 2 * pad) / (b.nx * b.buoc), H = Math.round(b.ny * b.buoc * sc + 2 * pad);
  const X = (x) => pad + x * sc, Y = (y) => H - pad - y * sc;
  let g = `<rect x="${X(0)}" y="${Y(b.ny * b.buoc)}" width="${b.nx * b.buoc * sc}" height="${b.ny * b.buoc * sc}" fill="var(--con)"/>`;
  b.o.forEach((row, j) => { let i = 0; while (i < row.length) { if (row[i]) { i++; continue; } let k = i; while (k < row.length && !row[k]) k++; g += `<rect x="${X(i * b.buoc)}" y="${Y((j + 1) * b.buoc)}" width="${(k - i) * b.buoc * sc + 0.5}" height="${b.buoc * sc + 0.5}" fill="var(--bad)" opacity=".75"/>`; i = k; } });
  g += `<rect x="${X(0)}" y="${Y(b.ny * b.buoc)}" width="${b.nx * b.buoc * sc}" height="${b.ny * b.buoc * sc}" fill="none" stroke="var(--ink)" stroke-width="1.5"/>`;
  for (const k of TRES.kims_rx) {
    const rx = k.rx[String(b.hx).replace(/\.0$/, "")] ?? k.rx[b.hx] ?? 0;
    g += `<circle cx="${X(k.x)}" cy="${Y(k.y)}" r="${rx * sc}" fill="none" stroke="var(--wire)" stroke-width="1" stroke-dasharray="4 3"/>`;
    g += `<circle cx="${X(k.x)}" cy="${Y(k.y)}" r="4" fill="var(--ink)"/><text x="${X(k.x) + 6}" y="${Y(k.y) - 6}">${esc(k.ten)} ${fmt(k.h)} m</text>`;
  }
  g += `<text x="${pad}" y="16" fill="var(--mut)">Mặt bằng ${fmt(b.nx * b.buoc)} × ${fmt(b.ny * b.buoc)} m, độ cao bảo vệ hx = ${fmt(b.hx)} m, được bảo vệ ${fmt(b.ty_le, 1)} %</text>`;
  box.innerHTML = `<svg width="${Wd}" height="${H}" viewBox="0 0 ${Wd} ${H}" role="img" aria-label="Bản đồ vùng bảo vệ chống sét">${g}</svg>`;
}

// ---------------------------------------------------------------- khởi động
// cầu nối với acad.js (khung Kết nối AutoCAD)
self.TKDZ = { get res() { return LRES; }, get ready() { return !!W; }, callStr: (fn, arg) => (arg === undefined ? W[fn]() : W[fn](arg)), run: runLine, busy, pyErr, esc, fmt };

async function boot() {
  try {
    setBoot("Đang tải bộ tính Python (Pyodide)…");
    py = await loadPyodide({ indexURL: PYO });
    setBoot("Đang tải numpy…");
    await py.loadPackage(["numpy"]);
    setBoot("Đang tải mô-đun ddk…");
    const z = await fetch("ddk.zip");
    if (!z.ok) throw new Error("Không tải được ddk.zip");
    py.unpackArchive(await z.arrayBuffer(), "zip", { extractDir: "/app" });
    py.runPython("import sys; sys.path.insert(0, '/app'); import webapp");
    W = py.pyimport("webapp");
    CAT = JSON.parse(W.catalog());
    $("exSel").innerHTML = CAT.examples.map((e) => `<option value="${esc(e.id)}">${esc(e.ten)}</option>`).join("");
    $("areaTbl").innerHTML = table(["Mã", "Mô tả", "Tính từ"], CAT.areas.map((a) => [esc(a.code), esc(a.mo_ta), a.base === "ground" ? "mặt đất" : "đỉnh vật"]));
    $("towerTbl").innerHTML = table(["Cột", "kV", "Mạch", "Chức năng", "H (m)", "Góc (°)", "Nguồn"], CAT.towers.map((t) => [esc(t.code), fmt(t.kv), t.mach, esc(t.chuc_nang), fmt(t.H, 1), esc(t.goc), t.nguon === "giả định" ? '<span class="tag">giả định</span>' : esc(t.nguon)]), { num: [1, 4] });
    $("runLine").disabled = false; $("runTram").disabled = false;
    setBoot("Sẵn sàng");
    if (!L.raw.line) await loadProject("load_example", CAT.examples.find((e) => e.id === "110kV_1mach")?.id || CAT.examples[0].id);
    else renderLineForm();
    renderQuick();
    renderTramForm();
    // cho thẻ Bình đồ CAD (cad.js) dùng chung bộ tính và dự án đang mở
    self.dztba = {
      py, pyDownload, showTab, get cat() { return CAT; }, getL: () => L, getRes: () => LRES, runLine,
      setProject(d) { L = { raw: d.raw, files: d.files }; LRES = null; csvTab = "profile.csv"; saveState(); renderLineForm(); },
    };
    dispatchEvent(new Event("dztba-ready"));
  } catch (e) {
    setBoot("Không tải được bộ tính");
    showErr("lineErr", "Không tải được bộ tính Python: " + pyErr(e) + "\nKiểm tra kết nối mạng rồi tải lại trang.");
  }
}
function start(d) {
  const s = d && d.L ? d : { L: store.get("dztba.line"), TR: store.get("dztba.tram"), tab: "line" };
  if (s.L && s.L.raw) L = s.L;
  if (s.TR) TR = s.TR;
  if (s.tab) showTab(s.tab);
  claude?.use?.("downloads")?.then((x) => { downloads = x; }).catch(() => {});
  boot();
}
const claude = self.claude;
hot ? hot.ready(start) : start(null);
}
