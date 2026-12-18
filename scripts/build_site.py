"""把 reports/*.md 构建为静态网站（site/），包含 Weekly Report 与 Archive 两个页面。无外部依赖。"""
import html
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
TITLE = "热缩管行业研发情报"


def inline(text):
    t = html.escape(text, quote=False)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)",
               lambda m: f'<a href="{m.group(2).replace(chr(34), "%22")}" target="_blank" rel="noopener">{m.group(1)}</a>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<em>\1</em>", t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    return t


def md_to_html(md):
    lines = md.splitlines()
    out, i = [], 0
    while i < len(lines):
        s = lines[i].strip()
        if not s:
            i += 1
            continue
        m = re.match(r"^(#{1,4})\s+(.*)", s)
        if m:
            n = len(m.group(1))
            out.append(f"<h{n}>{inline(m.group(2))}</h{n}>")
            i += 1
            continue
        if re.match(r"^(-{3,}|\*{3,})$", s):
            out.append("<hr>")
            i += 1
            continue
        if s.startswith(">"):
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(inline(lines[i].strip().lstrip(">").strip()))
                i += 1
            out.append("<blockquote>" + "<br>".join(buf) + "</blockquote>")
            continue
        if s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i].strip())
                i += 1
            cells = [[c.strip() for c in r.strip("|").split("|")] for r in rows]
            body = [c for c in cells if not all(re.match(r"^:?-{2,}:?$", x) for x in c if x)]
            if body:
                h = "".join(f"<th>{inline(x)}</th>" for x in body[0])
                b = "".join("<tr>" + "".join(f"<td>{inline(x)}</td>" for x in r) + "</tr>" for r in body[1:])
                out.append(f'<div class="table-wrap"><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>')
            continue
        if re.match(r"^([-*+]|\d+[.)])\s+", s):
            tag = "ol" if re.match(r"^\d+[.)]\s+", s) else "ul"
            buf = []
            while i < len(lines) and re.match(r"^\s*([-*+]|\d+[.)])\s+", lines[i]):
                item = re.sub(r"^\s*([-*+]|\d+[.)])\s+", "", lines[i])
                cls = ' class="sub"' if re.match(r"^\s{2,}", lines[i]) else ""
                buf.append(f"<li{cls}>{inline(item)}</li>")
                i += 1
            out.append(f"<{tag}>" + "".join(buf) + f"</{tag}>")
            continue
        buf = []
        while i < len(lines) and lines[i].strip() and not re.match(r"^(#{1,4}\s|>|\||[-*+]\s|\d+[.)]\s|-{3,})", lines[i].strip()):
            buf.append(inline(lines[i].strip()))
            i += 1
        if buf:
            out.append("<p>" + "<br>".join(buf) + "</p>")
        else:
            out.append(f"<p>{inline(s)}</p>")
            i += 1
    return "\n".join(out)


def page(title, body, active, prefix=""):
    nav = (f'<a href="{prefix}index.html" class="{"on" if active == "weekly" else ""}">Weekly Report</a>'
           f'<a href="{prefix}archive.html" class="{"on" if active == "archive" else ""}">Archive</a>')
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title><link rel="stylesheet" href="{prefix}assets/style.css"></head>
<body><header><div class="wrap"><div class="brand">{TITLE}</div><nav>{nav}</nav></div></header>
<main class="wrap">{body}</main>
<footer class="wrap">基于公开信息自动采集整理，仅供研发参考</footer></body></html>"""


def load_index():
    p = ROOT / "data" / "reports.json"
    index = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    known = {r["date"] for r in index}
    for f in (ROOT / "reports").glob("*.md"):
        if re.match(r"^\d{4}-\d{2}-\d{2}$", f.stem) and f.stem not in known:
            index.append({"date": f.stem, "file": f"reports/{f.name}", "period": "", "items": "", "high": "", "mode": "手动添加"})
    index = [r for r in index if (ROOT / r["file"]).exists()]
    return sorted(index, key=lambda r: r["date"], reverse=True)


def num(v):
    return v if isinstance(v, int) else 0


def main():
    if SITE.exists():
        shutil.rmtree(SITE)
    (SITE / "reports").mkdir(parents=True)
    shutil.copytree(ROOT / "assets", SITE / "assets")
    (SITE / ".nojekyll").write_text("", encoding="utf-8")
    index = load_index()

    for r in index:
        body = md_to_html((ROOT / r["file"]).read_text(encoding="utf-8"))
        nav = '<p class="back"><a href="../archive.html">← 返回 Archive</a></p>'
        (SITE / "reports" / f"{r['date']}.html").write_text(
            page(f"{TITLE}｜{r['date']}", f'<article>{nav}{body}</article>', "archive", "../"), encoding="utf-8")

    if index:
        weekly = f'<article>{md_to_html((ROOT / index[0]["file"]).read_text(encoding="utf-8"))}</article>'
    else:
        weekly = ('<article><h1>暂无周报</h1><p>第一期周报尚未生成。请在仓库的 <strong>Actions</strong> 页面选择 '
                  '<strong>Weekly HST R&amp;D Report</strong>，点击 <strong>Run workflow</strong> 手动运行一次。</p></article>')
    (SITE / "index.html").write_text(page(TITLE, weekly, "weekly"), encoding="utf-8")

    if index:
        total = sum(num(r.get("items")) for r in index)
        high = sum(num(r.get("high")) for r in index)
        parts = [f'<article><h1>往期周报 Archive</h1><p class="stat">共 {len(index)} 期｜累计信息 {total} 条｜★★★ {high} 条</p>']
        years = sorted({r["date"][:4] for r in index}, reverse=True)
        for y in years:
            rows = "".join(
                f'<tr><td><a href="reports/{r["date"]}.html">{r["date"]}</a></td><td>{html.escape(str(r.get("period", "")))}</td>'
                f'<td>{r.get("items", "")}</td><td>{r.get("high", "")}</td><td>{html.escape(str(r.get("mode", "")))}</td></tr>'
                for r in index if r["date"].startswith(y))
            parts.append(f'<h2>{y} 年</h2><div class="table-wrap"><table><thead><tr><th>报告日期</th><th>覆盖周期</th>'
                         f'<th>信息数</th><th>★★★</th><th>生成方式</th></tr></thead><tbody>{rows}</tbody></table></div>')
        archive = "".join(parts) + "</article>"
    else:
        archive = "<article><h1>往期周报 Archive</h1><p>暂无往期周报。</p></article>"
    (SITE / "archive.html").write_text(page(f"{TITLE}｜Archive", archive, "archive"), encoding="utf-8")
    print(f"网站已构建：{len(index)} 期周报")


if __name__ == "__main__":
    main()
