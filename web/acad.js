// acad.js - khung Kết nối AutoCAD: trang web nói chuyện với lệnh DZTWEB (plugin DZTBA.Web) chạy trong AutoCAD trên chính máy này,
// qua http://127.0.0.1:47110..47119. Gửi trắc dọc, cột, dây sang CAD; lấy lại vị trí, loại cột đã sửa để tính lại.
{
const PORTS = Array.from({ length: 10 }, (_, i) => 47110 + i);
const C = { port: +sessionStorage.getItem("dztweb.port") || 0, ma: sessionStorage.getItem("dztweb.ma") || "", ok: false, banVe: "", chon: [], timer: null,
  auto: localStorage.getItem("dztweb.auto") !== "0", fixed: null, busy: false };
const T = () => self.TKDZ;
const $ = (id) => document.getElementById(id);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function msg(html, bad) { const m = $("acadMsg"); if (m) m.innerHTML = html ? `<div class="${bad ? "err" : "note"}" style="margin:8px 0 0">${html}</div>` : ""; }

async function req(port, path, body, ms = 8000) {
  const opt = { method: body === undefined ? "GET" : "POST", headers: { "X-DZT-Ma": C.ma }, signal: AbortSignal.timeout(ms) };
  if (body !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = typeof body === "string" ? body : JSON.stringify(body); }
  const r = await fetch(`http://127.0.0.1:${port}${path}`, opt);
  let j = {}; try { j = await r.json(); } catch (e) {}
  if (!r.ok) { const e = new Error(j.loi || `AutoCAD trả lỗi ${r.status}`); e.status = r.status; throw e; }
  return j;
}
async function api(path, body, ms) {
  try { return await req(C.port, path, body, ms); }
  catch (e) {
    if (e.status === 401) { C.ok = false; render(); }
    else if (!e.status) { C.ok = false; stopPoll(); render(); e.message = "Mất kết nối với AutoCAD. Kiểm tra AutoCAD còn mở và lệnh DZTWEB đang chạy, rồi bấm Kết nối."; }
    throw e;
  }
}
async function findPort() {
  const order = C.port ? [C.port, ...PORTS.filter((p) => p !== C.port)] : PORTS;
  for (const p of order) {
    try { const r = await fetch(`http://127.0.0.1:${p}/ping`, { signal: AbortSignal.timeout(1200) }); const j = await r.json(); if (j.ung_dung === "DZTWEB") return p; } catch (e) {}
  }
  return 0;
}

async function connect(quiet) {
  const inp = $("acadMa"); if (inp) C.ma = inp.value.replace(/\D/g, "");
  if (!quiet && C.ma.length !== 6) { msg("Nhập mã kết nối 6 số hiện ở dòng lệnh AutoCAD sau khi gõ lệnh DZTWEB.", true); return; }
  if (!quiet) msg("Đang tìm AutoCAD trên máy này…");
  const p = await findPort();
  if (!p) {
    if (!quiet) msg("Không thấy AutoCAD. Trong AutoCAD đã cài plugin DZTWEB, gõ lệnh <b>DZTWEB</b> rồi bấm Kết nối lại. Nếu trình duyệt hỏi quyền truy cập thiết bị trên mạng cục bộ, hãy chọn Cho phép. Trang phải mở bằng Chrome, Edge hoặc Firefox trên máy tính chạy AutoCAD.", true);
    return;
  }
  C.port = p;
  try {
    const s = await req(p, "/trangthai");
    C.ok = true; C.banVe = s.ban_ve || "";
    sessionStorage.setItem("dztweb.port", String(p)); sessionStorage.setItem("dztweb.ma", C.ma);
    render(); startPoll();
    msg(`Đã kết nối AutoCAD, bản vẽ <b>${esc(C.banVe)}</b>${s.co_trac_doc ? `, đã có trắc dọc "${esc(s.ten)}" (${s.so_cot} cột) gửi từ web` : ""}.`);
  } catch (e) {
    C.ok = false; render();
    if (!quiet) msg(esc(e.status === 401 ? "Sai mã kết nối. Gõ DZTWEB trong AutoCAD để xem mã đang dùng." : e.message), true);
  }
}
function disconnect() { C.ok = false; C.ma = ""; sessionStorage.removeItem("dztweb.ma"); stopPoll(); C.chon = []; render(); mark(); msg(""); }

function startPoll() { stopPoll(); C.timer = setInterval(poll, 1500); }
function stopPoll() { if (C.timer) clearInterval(C.timer); C.timer = null; }
async function poll() {
  if (!C.ok || document.hidden || C.busy) return;
  try {
    const r = await req(C.port, "/chon", undefined, 3000);
    const s = (r.chon || []).join("\n");
    if (s !== C.chon.join("\n") || r.ban_ve !== C.banVe) { C.chon = r.chon || []; C.banVe = r.ban_ve || C.banVe; render(); mark(); }
  } catch (e) { if (!e.status) { C.ok = false; stopPoll(); render(); msg("Mất kết nối với AutoCAD (đã tắt AutoCAD hoặc gõ DZTWEBTAT). Bấm Kết nối để nối lại.", true); } }
}
function mark() {
  const set = new Set(C.chon);
  document.querySelectorAll("#chart [data-cot]").forEach((el) => {
    const on = set.has(el.getAttribute("data-cot"));
    el.classList.toggle("acadsel", on);
    el.style.cursor = C.ok ? "pointer" : "";
  });
}

async function send(silent) {
  if (!T()?.res) { msg("Chưa có kết quả. Bấm Tính toán trước rồi gửi sang CAD.", true); return; }
  C.busy = true;
  try {
    T().busy("Đang gửi trắc dọc sang AutoCAD…");
    const pay = JSON.parse(T().callStr("cad_payload"));
    const dzt = pay.dzt; delete pay.dzt;
    const r = await api("/ve", pay, 130000);
    let extra = "";
    if (dzt) {
      try { const k = await api("/dzt", dzt, 60000); extra = k.da_mo ? " DZTBA đã mở file dự án mới làm dự án hiện hành, dùng DZTMATCAT, DZTXUATBO như bình thường." : ` File dự án đã lưu ở ${esc(k.file)}${k.loi_mo ? ` (DZTBA không mở được: ${esc(k.loi_mo)})` : ", mở bằng lệnh DZTMO"}.`; }
      catch (e) { extra = ` Không gửi được file .dzt: ${esc(e.message)}`; }
    }
    const t = silent ? ` Đã vẽ lại trắc dọc trong CAD theo kết quả mới.${extra}` : `Đã vẽ trắc dọc ${r.so_cot} cột vào bản vẽ <b>${esc(r.ban_ve)}</b>${r.thay_cu ? " (thay bản gửi trước)" : ""}.${extra}`;
    if (silent) { const m = $("acadMsg")?.querySelector("div"); if (m) m.innerHTML += t; else msg(t); } else msg(t);
  } catch (e) { msg(esc(T().pyErr ? T().pyErr(e) : e.message), true); }
  T().busy(""); C.busy = false;
}

async function pull() {
  C.busy = true;
  try {
    T().busy("Đang lấy cột từ AutoCAD…");
    const r = await api("/lay", undefined, 60000);
    const cots = r.cot || [];
    if (cots.length < 2) throw new Error("Bản vẽ còn ít hơn 2 cột gửi từ web, chưa tính được.");
    const now = new Set(cots.map((c) => c.ten));
    const seen = {}; let moved = 0, retyped = 0, added = 0;
    for (const c of cots) {
      if (seen[c.ten_cu]) added++; seen[c.ten_cu] = 1;
      if (Math.abs(c.ly_trinh - c.ly_trinh_cu) > 0.05) moved++;
      if (c.loai !== c.loai_cu) retyped++;
    }
    const before = (T().res?.ve?.cot || []).map((c) => c.ten);
    const removed = before.filter((n) => !now.has(n)).length;
    C.fixed = cots.map((c) => ({ ten: c.ten, loai: c.loai, ly_trinh: c.ly_trinh }));
    T().busy("");
    const ok = await T().run(C.fixed);
    const parts = [moved && `${moved} cột dời vị trí`, retyped && `${retyped} cột đổi loại`, added && `${added} cột thêm`, removed && `${removed} cột bỏ`].filter(Boolean);
    if (!ok) { msg(`Đã lấy ${cots.length} cột từ CAD nhưng chưa tính được, xem lỗi phía dưới.`, true); C.busy = false; return; }
    const bad = T().res.so_khong_dat;
    msg(`Đã lấy ${cots.length} cột từ bản vẽ ${esc(r.ban_ve)}${parts.length ? ": " + parts.join(", ") : ", không có thay đổi"}. Kết quả kiểm tra theo vị trí cột trong CAD: ${bad ? `<b>${bad} hạng mục không đạt</b>` : "tất cả hạng mục đạt"}.`);
    C.busy = false;
    if (C.auto) await send(true);
  } catch (e) { T().busy(""); msg(esc(e.message), true); }
  C.busy = false;
}

async function focusTower(ten) {
  if (!C.ok || C.busy) return;
  try { await api("/tim", { ten }); } catch (e) { msg(esc(e.message), true); }
}

function render() {
  const box = $("acadPanel"); if (!box) return;
  const has = !!T()?.res;
  const st = C.ok ? `<span class="chip" style="border-color:var(--ok);color:var(--ok)">Đã kết nối${C.banVe ? ": " + esc(C.banVe) : ""}</span>` : '<span class="chip">Chưa kết nối</span>';
  const body = C.ok
    ? `<div class="tools" style="margin:8px 0 0">
        <button class="small" id="acadSend" ${has ? "" : "disabled"}>Gửi sang CAD</button>
        <button class="small" id="acadPull">Lấy từ CAD và tính lại</button>
        <button class="small" id="acadOff">Ngắt</button>
        <label class="chk" style="min-height:36px;font-size:14px"><input type="checkbox" id="acadAuto" ${C.auto ? "checked" : ""}>Vẽ lại trong CAD sau khi tính</label></div>
       <p class="note" style="margin:6px 0 0">${C.chon.length ? `Đang chọn trong CAD: <b>${C.chon.map(esc).join(", ")}</b> (tô vàng trên trắc dọc).` : "Chọn block cột trong CAD thì cột đó được tô vàng ở đây. Bấm vào một cột trên trắc dọc để phóng tới cột đó trong CAD."}</p>`
    : `<div class="tools" style="margin:8px 0 0">
        <input id="acadMa" inputmode="numeric" autocomplete="off" maxlength="7" placeholder="Mã 6 số" aria-label="Mã kết nối AutoCAD" value="${esc(C.ma)}" style="width:9em;min-height:36px">
        <button class="small" id="acadOn">Kết nối</button>
        <a class="btn small" style="min-height:36px;font-size:14px;text-decoration:none" href="DZTWEB_AutoCAD.zip" download>Tải plugin AutoCAD</a></div>
       <p class="note" style="margin:6px 0 0">Mở AutoCAD trên máy này, gõ lệnh <b>DZTWEB</b>, nhập mã 6 số hiện ở dòng lệnh. Chưa cài plugin thì tải về, giải nén, chạy CaiDat.cmd (xem Hướng dẫn, mục Kết nối AutoCAD).</p>`;
  const note = T()?.res?.co_dinh ? `<p class="note" style="margin:6px 0 0">Kết quả đang hiện là kiểm tra theo vị trí cột lấy từ CAD. ${C.fixed ? '<button class="small" id="acadRerun">Tính lại theo cột CAD</button> ' : ""}Bấm Tính toán để rải cột tự động lại.</p>` : "";
  const keep = $("acadMsg")?.innerHTML || "";
  box.innerHTML = `<details class="box" ${C.ok || box.dataset.open ? "open" : ""}><summary>Kết nối AutoCAD ${st}</summary><div>${body}${note}<div id="acadMsg">${keep}</div></div></details>`;
  const d = box.querySelector("details"); d.addEventListener("toggle", () => { box.dataset.open = d.open ? "1" : ""; });
  $("acadOn")?.addEventListener("click", () => connect(false));
  $("acadMa")?.addEventListener("keydown", (e) => { if (e.key === "Enter") connect(false); });
  $("acadOff")?.addEventListener("click", disconnect);
  $("acadSend")?.addEventListener("click", () => send(false));
  $("acadPull")?.addEventListener("click", pull);
  $("acadRerun")?.addEventListener("click", async () => { if (await T().run(C.fixed) && C.ok && C.auto) send(true); });
  $("acadAuto")?.addEventListener("change", (e) => { C.auto = e.target.checked; localStorage.setItem("dztweb.auto", C.auto ? "1" : "0"); });
}

document.addEventListener("tkdz:ketqua", () => { render(); mark(); });
document.addEventListener("tkdz:tracdoc", mark);
document.addEventListener("click", (e) => { const el = e.target.closest?.("#chart [data-cot]"); if (el && C.ok) focusTower(el.getAttribute("data-cot")); });
document.addEventListener("visibilitychange", () => { if (!document.hidden && C.ok) poll(); });
render();
if (C.ma) connect(true);
}
