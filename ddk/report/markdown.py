"""Xuất báo cáo Markdown."""
from __future__ import annotations

from .content import build


def _cell(v) -> str:
    return str(v).replace("|", "\\|").replace("\n", " ")


def to_markdown(res) -> str:
    out = []
    for b in build(res):
        k = b[0]
        if k == "title":
            out.append(f"# {b[1]}\n")
        elif k == "h1":
            out.append(f"\n## {b[1]}\n")
        elif k == "h2":
            out.append(f"\n### {b[1]}\n")
        elif k == "p":
            out.append(b[1] + "\n")
        elif k == "li":
            out.append(f"- {b[1]}")
        elif k == "table":
            head, rows = b[1], b[2]
            out.append("| " + " | ".join(_cell(h) for h in head) + " |")
            out.append("|" + "---|" * len(head))
            for r in rows:
                out.append("| " + " | ".join(_cell(c) for c in r) + " |")
            out.append("")
    return "\n".join(out) + "\n"
