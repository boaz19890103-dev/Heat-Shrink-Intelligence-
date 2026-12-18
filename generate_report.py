"""热缩管行业研发情报周报 - 采集与生成脚本（仅使用 Python 标准库）。

模式：
- 规则模式（默认）：免费采集公开新闻 RSS，按 7 大类整理、按关键词打星级。
- AI 模式：若配置了 Azure OpenAI 的 Secrets，则把采集结果连同 prompts/weekly_report_prompt.md 发送给模型生成分析版周报；
  调用失败时自动回退到规则模式。
历史回溯由 scripts/backfill.py 调用本文件中的函数完成。
"""
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CST = timezone(timedelta(hours=8))
UA = "Mozilla/5.0 (compatible; HST-Weekly-Report/1.0)"
STARS = {3: "★★★", 2: "★★", 1: "★"}
RULE_LABEL = "规则模式（公开信息自动采集，未经 AI 分析）"


def load_config():
    with open(ROOT / "config" / "sources.json", encoding="utf-8") as f:
        return json.load(f)


def fetch(url, timeout=25, retries=2):
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa
            last = e
            if attempt < retries:
                time.sleep(5 * (attempt + 1))
    raise last


def strip_html(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def feed_urls(query, lang, engines, days, start=None, end=None):
    """start/end 不为空时为历史回溯：只用 Google News 的 after:/before: 日期检索（Bing 不支持按日期检索）。"""
    loc = "hl=zh-CN&gl=CN&ceid=CN:zh-Hans" if lang == "zh" else "hl=en-US&gl=US&ceid=US:en"
    if start and end:
        q = urllib.parse.quote(f"{query} after:{start} before:{end}")
        return [("Google News", f"https://news.google.com/rss/search?q={q}&{loc}")]
    urls = []
    if "google" in engines:
        q = urllib.parse.quote(f"{query} when:{days}d")
        urls.append(("Google News", f"https://news.google.com/rss/search?q={q}&{loc}"))
    if "bing" in engines:
        mkt = "zh-CN" if lang == "zh" else "en-US"
        urls.append(("Bing News", f"https://www.bing.com/news/search?q={urllib.parse.quote(query)}&format=rss&mkt={mkt}"))
    return urls


def parse_rss(data):
    root = ET.fromstring(data)
    out = []
    for it in root.iter("item"):
        def g(tag):
            el = it.find(tag)
            return (el.text or "").strip() if el is not None and el.text else ""
        src_el = it.find("source")
        source = (src_el.text or "").strip() if src_el is not None and src_el.text else ""
        if not source:
            for child in it:
                if child.tag.lower().endswith("source") and child.text:
                    source = child.text.strip()
        out.append({"title": g("title"), "link": g("link"), "pub": g("pubDate"),
                    "desc": g("description"), "source": source})
    return out


def normalize_link(link):
    if "bing.com/news/apiclick" in link:
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(link).query)
        if qs.get("url"):
            return qs["url"][0]
    return link


def clean_title(title, source):
    title = strip_html(title)
    if source and title.endswith(" - " + source):
        title = title[: -len(" - " + source)]
    return title.strip()


def title_key(title):
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", title.lower())[:60]


def has_any(text, terms):
    t = f" {text.lower()} "
    return any(term.lower() in t for term in terms)


def score(text, cfg):
    if has_any(text, cfg["high_terms"]):
        return 3
    if has_any(text, cfg["medium_terms"]):
        return 2
    return 1


def collect(cfg, start, end, historical=False, delay=1.0):
    """采集 [start, end] 区间的信息。historical=True 时按日期检索，且不读取 extra_rss（RSS 源通常只保留近期内容）。"""
    days = cfg.get("lookback_days", 7)
    engines = cfg.get("engines", ["google"])
    hist = (start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")) if historical else (None, None)
    seen_keys, seen_links = set(), set()
    items, log = [], []
    total_req = failed_req = 0

    jobs = []
    for cat in cfg["categories"]:
        for q in cat["queries"]:
            for engine, url in feed_urls(q["q"], q.get("lang", "en"), engines, days, *hist):
                jobs.append((cat, q, engine, url))
    for extra in ([] if historical else cfg.get("extra_rss", [])):
        cat = next((c for c in cfg["categories"] if c["id"] == extra.get("category")), cfg["categories"][0])
        jobs.append((cat, {"q": extra.get("name", "RSS"), "require_core": extra.get("require_core", True)},
                     extra.get("name", "RSS"), extra["url"]))

    upper = end if historical else end + timedelta(days=1)
    for cat, q, engine, url in jobs:
        total_req += 1
        entry = {"category": cat["name"], "query": q["q"], "engine": engine, "fetched": 0, "kept": 0, "error": ""}
        try:
            raw = parse_rss(fetch(url))
            entry["fetched"] = len(raw)
        except Exception as e:  # noqa
            failed_req += 1
            entry["error"] = f"{type(e).__name__}: {e}"[:200]
            log.append(entry)
            time.sleep(delay)
            continue
        for r in raw:
            try:
                pub = parsedate_to_datetime(r["pub"]).astimezone(CST)
            except Exception:
                continue
            if pub < start or pub >= upper:
                continue
            source = r["source"] or engine
            title = clean_title(r["title"], r["source"])
            summary = strip_html(r["desc"])
            if summary.startswith(title) or len(summary) < 15:
                summary = ""
            text = f"{title} {summary}"
            if has_any(text, cfg["exclude_terms"]):
                continue
            if q.get("require_core", True) and not has_any(text, cfg["core_terms"]):
                continue
            link = normalize_link(r["link"])
            key = title_key(title)
            if not key or key in seen_keys or link in seen_links:
                continue
            seen_keys.add(key)
            seen_links.add(link)
            items.append({"title": title, "link": link, "source": source, "date": pub.strftime("%Y-%m-%d"),
                          "summary": summary[:300], "category": cat["id"], "stars": score(text, cfg)})
            entry["kept"] += 1
        log.append(entry)
        time.sleep(delay)

    capped = []
    cap = cfg.get("max_items_per_category", 12)
    for cat in cfg["categories"]:
        group = sorted([i for i in items if i["category"] == cat["id"]],
                       key=lambda i: (i["stars"], i["date"]), reverse=True)
        capped.extend(group[:cap])
    return capped, log, total_req, failed_req


def md_escape(text):
    return text.replace("|", "／").replace("[", "【").replace("]", "】")


def build_rule_report(cfg, items, report_date, start_s, end_s, mode_label=RULE_LABEL):
    cats = cfg["categories"]
    high = [i for i in items if i["stars"] == 3]
    L = [f"# 热缩管行业研发情报周报｜{report_date}", "",
         f"> 覆盖周期：{start_s} – {end_s}｜有效信息：{len(items)} 条（★★★ {len(high)} 条）｜生成方式：{mode_label}", ""]

    L += ["## 本周要点", ""]
    top = sorted(items, key=lambda i: (i["stars"], i["date"]), reverse=True)[:5]
    if top:
        for i in top:
            cname = next(c["name"] for c in cats if c["id"] == i["category"])
            L.append(f"- {STARS[i['stars']]}【{cname}】{md_escape(i['title'])}")
    else:
        L.append("- 本周无重要更新")
    L.append("")

    for n, cat in enumerate(cats, 1):
        L += [f"## {n}. {cat['name']}", ""]
        group = [i for i in items if i["category"] == cat["id"]]
        if not group:
            L += ["本周无重要更新", ""]
            continue
        for i in group:
            L.append(f"### {md_escape(i['title'])}")
            L.append("")
            L.append(f"- 重要性：{STARS[i['stars']]}")
            if i["summary"]:
                L.append(f"- 要点：{md_escape(i['summary'])}")
            L.append(f"- 研发关注提示（规则模板，非 AI 分析）：{cat['hint']}")
            L.append(f"- 来源：[{md_escape(i['source'])}]({i['link']})，{i['date']}")
            L.append("")

    L += ["## 趋势研判", "", "本周各类信息数量如下（规则模式仅提供统计，趋势结论需人工研判）：", "",
          "| 类别 | 信息数 | ★★★ |", "|---|---|---|"]
    for cat in cats:
        g = [i for i in items if i["category"] == cat["id"]]
        L.append(f"| {cat['name']} | {len(g)} | {sum(1 for i in g if i['stars'] == 3)} |")
    L.append("")

    L += ["## 研发行动建议", ""]
    if high:
        L += ["| 序号 | 建议事项 | 关联信息 | 优先级 | 类型 |", "|---|---|---|---|---|"]
        for n, i in enumerate(high[:5], 1):
            cat = next(c for c in cats if c["id"] == i["category"])
            L.append(f"| {n} | 人工阅读原文并评估影响 | [{md_escape(i['title'][:40])}]({i['link']}) | 高 | {cat.get('action_type', '文献调研')} |")
    else:
        L.append("本周无 ★★★ 信息，暂无需优先跟进的事项。")
    L.append("")

    L += ["## 下周关注清单", ""]
    busy = sorted(cats, key=lambda c: sum(1 for i in items if i["category"] == c["id"]), reverse=True)
    watched = [c for c in busy if any(i["category"] == c["id"] for i in items)][:3]
    if watched:
        for c in watched:
            L.append(f"- 持续跟踪「{c['name']}」相关动态")
    else:
        L.append("- 检查 config/sources.json 中的关键词是否需要调整")
    L += ["", "---", "", "*本报告基于公开信息自动采集整理，星级由关键词规则判定，仅供研发参考；关键数据请以原始来源为准。*", ""]
    return "\n".join(L)


def build_ai_report(cfg, items, report_date, start_s, end_s):
    endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT", "").strip()
    key = os.environ.get("AZURE_OPENAI_API_KEY", "").strip()
    deployment = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "").strip()
    version = os.environ.get("AZURE_OPENAI_API_VERSION", "").strip() or "2024-06-01"
    if not (endpoint and key and deployment):
        return None
    names = {c["id"]: c["name"] for c in cfg["categories"]}
    lines = []
    for n, i in enumerate(items, 1):
        lines.append(f"[{n}] 预分类：{names[i['category']]}｜标题：{i['title']}｜来源：{i['source']}｜日期：{i['date']}｜链接：{i['link']}"
                     + (f"｜摘要：{i['summary']}" if i["summary"] else ""))
    prompt = (ROOT / "prompts" / "weekly_report_prompt.md").read_text(encoding="utf-8")
    prompt = (prompt.replace("{{REPORT_DATE}}", report_date).replace("{{START_DATE}}", start_s)
              .replace("{{END_DATE}}", end_s).replace("{{COLLECTED_ITEMS}}", "\n".join(lines) or "（本周无采集结果）"))
    url = f"{endpoint.rstrip('/')}/openai/deployments/{deployment}/chat/completions?api-version={version}"
    body = json.dumps({"messages": [
        {"role": "system", "content": "你是严谨的热缩管行业研发情报分析师，只依据用户提供的资料写作。"},
        {"role": "user", "content": prompt}], "temperature": 0.3, "max_tokens": 6000}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            content = json.loads(r.read())["choices"][0]["message"]["content"].strip()
    except Exception as e:  # noqa
        print(f"[WARN] Azure OpenAI 调用失败，回退到规则模式：{type(e).__name__}: {e}")
        return None
    content = re.sub(r"^```(?:markdown|md)?\s*|\s*```$", "", content).strip()
    if not content.startswith("#"):
        print("[WARN] AI 输出格式异常，回退到规则模式")
        return None
    return content + "\n\n---\n\n*本报告由公开信息自动采集，并经 Azure OpenAI 辅助分析生成，仅供研发参考；关键数据请以原始来源为准。*\n"


def save_report(md, report_date, start_s, end_s, items, mode):
    """写入 reports/<日期>.md 并更新 data/reports.json 目录。"""
    reports_dir = ROOT / "reports"
    reports_dir.mkdir(exist_ok=True)
    (reports_dir / f"{report_date}.md").write_text(md, encoding="utf-8")
    index_path = ROOT / "data" / "reports.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else []
    index = [r for r in index if r.get("date") != report_date]
    index.append({"date": report_date, "file": f"reports/{report_date}.md", "period": f"{start_s} – {end_s}",
                  "items": len(items), "high": sum(1 for i in items if i["stars"] == 3), "mode": mode})
    index.sort(key=lambda r: r["date"], reverse=True)
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    cfg = load_config()
    now = datetime.now(CST)
    days = cfg.get("lookback_days", 7)
    start = (now - timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)
    report_date, start_s, end_s = now.strftime("%Y-%m-%d"), start.strftime("%Y-%m-%d"), now.strftime("%Y-%m-%d")

    items, log, total_req, failed_req = collect(cfg, start, now)
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data" / "last_run.json").write_text(json.dumps({
        "run_at": now.isoformat(), "requests": total_req, "failed": failed_req,
        "items": len(items), "detail": log}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"请求 {total_req} 个，失败 {failed_req} 个，有效信息 {len(items)} 条")
    if total_req and failed_req == total_req:
        print("[ERROR] 所有信息源均请求失败，本次不生成周报。请查看 data/last_run.json 或稍后重试。")
        sys.exit(1)

    md = build_ai_report(cfg, items, report_date, start_s, end_s)
    mode = "AI 分析" if md else "规则模式"
    if not md:
        md = build_rule_report(cfg, items, report_date, start_s, end_s)
    save_report(md, report_date, start_s, end_s, items, mode)
    print(f"已生成 reports/{report_date}.md（{mode}）")


if __name__ == "__main__":
    main()
