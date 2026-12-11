"""Public RSS collection; backfill is best effort, not a complete historical database."""
import argparse
import datetime as dt
import json
import re
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo
import feedparser

ROOT=Path(__file__).resolve().parents[1]
NOW=dt.datetime.now(ZoneInfo('Asia/Shanghai'))
TOPICS=json.loads((ROOT/'sources.json').read_text(encoding='utf-8'))['queries']
TERMS=re.compile(r'heat[ -]?shrink|shrinkable tub|热缩|crosslink',re.I)

def clean(s):
    return re.sub(r'\s+',' ',re.sub(r'<[^>]+>','',str(s or ''))).strip()

def week_start(day):
    return day-dt.timedelta(days=day.weekday())

def query_rss(query):
    url='https://news.google.com/rss/search?'+urllib.parse.urlencode({'q':query,'hl':'en-US','gl':'US','ceid':'US:en'})
    req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (compatible; HeatShrinkIntelligence/2.1)'})
    with urllib.request.urlopen(req,timeout=35) as resp:
        return feedparser.parse(resp.read()).entries

def collect(start,end,history=False):
    groups=defaultdict(list); seen=set(); errors=[]; requests=0
    for spec in TOPICS:
        # Query in ~30-day slices for backfill; RSS may still omit older items.
        cursor=start
        while cursor<=end:
            stop=min(end+dt.timedelta(days=1),cursor+dt.timedelta(days=30))
            query=spec['query']
            if history: query+=f' after:{cursor.isoformat()} before:{stop.isoformat()}'
            try:
                entries=query_rss(query); requests+=1
            except Exception as e:
                errors.append(f'{spec["topic"]}: {type(e).__name__}: {e}')
                entries=[]
            for entry in entries:
                stamp=entry.get('published_parsed') or entry.get('updated_parsed')
                if not stamp: continue
                try: day=dt.date(*stamp[:3])
                except (TypeError,ValueError): continue
                title=clean(entry.get('title')); link=entry.get('link','')
                if not(start<=day<=end) or not link.startswith('https://'): continue
                if not TERMS.search(title+' '+clean(entry.get('summary'))): continue
                key=re.sub(r'\W+','',title.lower())[:120]
                if key in seen: continue
                seen.add(key)
                publisher=clean(entry.get('source',{}).get('title',''))
                groups[week_start(day)].append((spec['topic'],title,link,day,publisher))
            if not history: break
            cursor=stop
            time.sleep(0.15)
    if requests==0: raise RuntimeError('All RSS requests failed: '+'; '.join(errors[:3]))
    return groups,errors

def report(week,entries,mode):
    finish=week+dt.timedelta(days=6)
    lines=['# 全球热缩管行业技术与市场情报周报','',f'> 覆盖日期：{week} 至 {finish} | 生成模式：{mode}', '',
           '> **公开新闻线索汇总（非 AI 深度分析）**：聚合来源的日期和标题尚未逐一与原始发布方核验。请以原始链接为准。','',
           '## 本周摘要','',f'- 收集到 {len(entries)} 条匹配关键词、日期的公开新闻线索。','']
    for topic in [s['topic'] for s in TOPICS]:
        lines.extend([f'## {topic}',''])
        matches=[e for e in entries if e[0]==topic]
        if not matches: lines.extend(['本周未检索到符合条件的条目。',''])
        for _,title,url,day,publisher in matches[:15]:
            title=title.replace('[','\\[').replace(']','\\]')
            lines.extend([f'- [{title}]({url})  ',f'  聚合源日期：{day}；来源：{publisher or "Google News RSS"}',''])
    lines.extend(['## 研发核查建议','','- 阅读原始报道并核对实际发布日期、材料体系和关键技术参数。',
                  '- 对照收缩倍率、收缩温度、介电强度、阻燃和长期耐温等指标进行筛选。','',
                  '## 数据限制','','- 历史 RSS 搜索不保证完整覆盖；部分链接可能是聚合跳转。','- 不使用任何 AI API，不推测性能数据或市场结论。',''])
    return '\n'.join(lines)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--history-months',type=int,choices=[12]); p.add_argument('--force',action='store_true'); args=p.parse_args()
    today=NOW.date(); end=today-dt.timedelta(days=today.weekday()+1)
    if args.history_months:
        start=today-dt.timedelta(days=365)
    else: start=end-dt.timedelta(days=6)
    groups,errors=collect(start,end,bool(args.history_months))
    out=ROOT/'reports';out.mkdir(exist_ok=True)
    count=0
    for week,entries in sorted(groups.items()):
        if not entries: continue
        path=out/f'{week.isoformat()}.md'
        if path.exists() and not args.force: continue
        path.write_text(report(week,entries,'历史回填' if args.history_months else '每周更新'),encoding='utf-8');count+=1
    print(f'RSS windows with results: {len(groups)}; files created: {count}; collection errors: {len(errors)}')
    if errors: print('\n'.join(errors[:12]))
    if not groups: print('No eligible dated news found; no fabricated report created.')

if __name__=='__main__':main()
