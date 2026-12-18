"""历史回溯：按周补齐过去 N 周的周报，写入 reports/ 并加入 Archive。

用法：python -u scripts/backfill.py --weeks 52 [--overwrite] [--max-minutes 150]
- 每周的周期为“周一 00:00 至下周一 00:00”（北京时间），报告日期取该周结束的周一。
- 只用 Google News 按日期检索；历史回溯一律用规则模式，不调用 Azure OpenAI。
- 默认跳过已存在的周报；某周请求失败超过一半时不写入，下次运行会自动补上。
- v3.2.1：到达时间上限或连续 3 周失败时主动停止，保证已完成的周能被提交保存。
"""
import argparse
import functools
import json
import time
from datetime import datetime, timedelta

import generate_report as g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weeks", type=int, default=52, help="回溯周数（1–104，默认 52）")
    ap.add_argument("--overwrite", action="store_true", help="覆盖已存在的同日期周报")
    ap.add_argument("--delay", type=float, default=2.0, help="每次请求的间隔秒数，被限流时可调大")
    ap.add_argument("--max-minutes", type=float, default=150, help="运行时间上限（分钟），到时主动停止并保存")
    args = ap.parse_args()
    weeks = max(1, min(args.weeks, 104))
    deadline = time.monotonic() + max(5.0, args.max_minutes) * 60

    # 回溯时缩短超时、减少重试，避免单个请求卡住太久
    g.fetch = functools.partial(g.fetch, timeout=15, retries=1)

    cfg = g.load_config()
    now = datetime.now(g.CST)
    this_monday = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    existing = {p.stem for p in (g.ROOT / "reports").glob("*.md")}

    written, skipped, failed, summary = 0, 0, [], []
    consecutive_fail, stop_reason, remaining = 0, "", []
    for k in range(weeks):
        end = this_monday - timedelta(days=7 * k)
        start = end - timedelta(days=7)
        report_date = end.strftime("%Y-%m-%d")
        start_s = start.strftime("%Y-%m-%d")
        end_s = (end - timedelta(days=1)).strftime("%Y-%m-%d")
        if report_date in existing and not args.overwrite:
            skipped += 1
            print(f"[{k + 1}/{weeks}] {report_date} 已存在，跳过")
            continue
        if stop_reason:
            remaining.append(report_date)
            continue
        if time.monotonic() > deadline:
            stop_reason = f"已达到 {args.max_minutes:g} 分钟时间上限"
            remaining.append(report_date)
            continue

        t0 = time.monotonic()
        items, log, total, bad = g.collect(cfg, start, end, historical=True, delay=args.delay)
        cost = time.monotonic() - t0
        if total == 0 or bad / total > 0.5:
            failed.append(report_date)
            consecutive_fail += 1
            print(f"[{k + 1}/{weeks}] {report_date} 失败（{bad}/{total} 个请求出错，用时 {cost:.0f}s），不写入")
            if consecutive_fail >= 3:
                stop_reason = "连续 3 周请求大量失败，可能已被信息源限流"
            continue
        consecutive_fail = 0
        md = g.build_rule_report(cfg, items, report_date, start_s, end_s, "历史回溯（规则模式，未经 AI 分析）")
        g.save_report(md, report_date, start_s, end_s, items, "历史回溯")
        written += 1
        summary.append({"date": report_date, "items": len(items), "requests": total, "failed": bad})
        print(f"[{k + 1}/{weeks}] {report_date} 完成：{len(items)} 条（请求失败 {bad}/{total}，用时 {cost:.0f}s）")

    (g.ROOT / "data" / "backfill_log.json").write_text(json.dumps({
        "run_at": now.isoformat(), "weeks": weeks, "written": written, "skipped": skipped,
        "failed_weeks": failed, "not_started_weeks": remaining, "stop_reason": stop_reason,
        "detail": summary}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n完成：新写入 {written} 周，跳过 {skipped} 周，失败 {len(failed)} 周，未处理 {len(remaining)} 周")
    if stop_reason:
        print(f"提前停止：{stop_reason}。已完成的周会照常保存，稍后再次运行即可继续。")
    if failed or remaining:
        print("再次运行 Backfill（weeks 保持不变）即可补齐，已完成的周会自动跳过。")


if __name__ == "__main__":
    main()
