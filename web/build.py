"""Đóng gói trang web vào thư mục ``docs`` (GitHub Pages phục vụ thư mục này).

    python web/build.py [--out THU_MUC]

Kết quả: index.html (kèm hướng dẫn sử dụng chuyển từ HUONG_DAN_SU_DUNG.md), app.js, cad.js và ddk.zip (mô-đun ddk + webapp.py, webcad.py
+ dự án ví dụ giả lập). Pyodide 0.27.7 và numpy tải từ cdn.jsdelivr.net/pyodide. Excel, Word trên web ghi bằng
``ddk/report/ooxml.py`` (thư viện chuẩn). Thử trên máy: ``python -m http.server -d docs 8000``.
"""
from __future__ import annotations

import argparse
import html
import re
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
EXAMPLES = ["22kV", "35kV", "110kV_1mach", "220kV_2mach", "500kV_2mach"]


def _inline(s: str) -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)
    return re.sub(r"(?<![\w*])\*([^*]+)\*(?!\w)", r"<i>\1</i>", s)


def md_to_html(md: str) -> str:
    """Chuyển Markdown đơn giản của hướng dẫn (tiêu đề, đoạn, danh sách, bảng, khối mã, trích dẫn) sang HTML."""
    out, para, lst, i = [], [], None, 0
    lines, inside = [], False
    for ln in md.splitlines():  # gộp dòng tiếp nối (thụt đầu dòng) vào mục danh sách phía trên
        if ln.startswith("```"):
            inside = not inside
        if (not inside and lines and re.match(r"\s{2,}\S", ln) and not re.match(r"\s*(- |\d+\. )", ln)
                and re.match(r"\s*(- |\d+\. )", lines[-1])):
            lines[-1] += " " + ln.strip()
        else:
            lines.append(ln)

    def flush():
        nonlocal para, lst
        if para:
            out.append("<p>" + _inline(" ".join(para)) + "</p>")
            para = []
        if lst:
            out.append(f"</{lst}>")
            lst = None

    while i < len(lines):
        ln = lines[i]
        if ln.startswith("```"):
            flush()
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            out.append("<pre><code>" + html.escape("\n".join(lines[i + 1:j])) + "</code></pre>")
            i = j + 1
            continue
        m = re.match(r"(#{1,3}) (.*)", ln)
        if m:
            flush()
            n = len(m.group(1))
            out.append(f"<h{n}>{_inline(m.group(2))}</h{n}>")
        elif ln.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            t = '<div class="tbl" style="max-height:none"><table><thead><tr>' + "".join(f"<th>{_inline(c)}</th>" for c in rows[0]) + "</tr></thead><tbody>"
            t += "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in rows[1:])
            out.append(t + "</tbody></table></div>")
            continue
        elif ln.startswith("> "):
            flush()
            q = []
            while i < len(lines) and lines[i].startswith(">"):
                q.append(lines[i].lstrip("> "))
                i += 1
            out.append("<blockquote>" + _inline(" ".join(q)) + "</blockquote>")
            continue
        elif re.match(r"\s*(- |\d+\. )", ln):
            kind = "ol" if re.match(r"\s*\d+\. ", ln) else "ul"
            if para:
                out.append("<p>" + _inline(" ".join(para)) + "</p>")
                para = []
            if lst != kind:
                if lst:
                    out.append(f"</{lst}>")
                out.append(f"<{kind}>")
                lst = kind
            out.append("<li>" + _inline(re.sub(r"^\s*(- |\d+\. )", "", ln)))
        elif not ln.strip():
            flush()
        else:
            if lst:
                flush()
            para.append(ln.strip())
        i += 1
    flush()
    return "\n".join(out)


def _plugin_zip(path: Path) -> None:
    """Gói plugin AutoCAD DZTWEB (autocad/) để tải từ trang web: bundle đã biên dịch, CaiDat.cmd, hướng dẫn, mã nguồn."""
    src = ROOT / "autocad"
    if not (src / "DZTWEB.bundle" / "Contents" / "DZTBA.Web.dll").exists():
        print("Chưa có autocad/DZTWEB.bundle/Contents/DZTBA.Web.dll, bỏ qua gói plugin")
        return
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(src.rglob("*")):
            if f.is_file() and not any(p in ("bin", "obj") for p in f.relative_to(src).parts):
                z.write(f, "DZTWEB/" + f.relative_to(src).as_posix())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "docs"))
    a = ap.parse_args()
    out = Path(a.out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    guide = md_to_html((ROOT / "HUONG_DAN_SU_DUNG.md").read_text(encoding="utf-8"))
    page = (WEB / "index.html").read_text(encoding="utf-8").replace("<!--HUONG_DAN-->", guide)
    (out / "index.html").write_text(page, encoding="utf-8")
    for js in ("app.js", "cad.js", "acad.js"):
        shutil.copy(WEB / js, out / js)
    _plugin_zip(out / "DZTWEB_AutoCAD.zip")
    (out / ".nojekyll").write_text("")
    with zipfile.ZipFile(out / "ddk.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((ROOT / "ddk").rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                z.write(f, f.relative_to(ROOT).as_posix())
        for py in ("webapp.py", "webcad.py"):
            z.write(WEB / py, py)
        for ex in EXAMPLES:
            for f in sorted((ROOT / "examples" / ex).glob("*")):
                if f.is_file():
                    z.write(f, f"examples/{ex}/{f.name}")
    print("Đã đóng gói vào", out)
    for p in sorted(out.rglob("*")):
        if p.is_file():
            print(f"  {p.relative_to(out)}  {p.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
