"""每日更新。每個來源各自成一批，互不拖累；異常就停止發布並保留上次版本。

退出碼：0 兩市場到齊　10 已發布但為暫定　20 偵測到異常、未發布　30 必要來源抓不到、未發布
"""
import datetime as dt
import json
import os
from pathlib import Path

from . import atlas, importer, normalize, procurement, publish
from .db import ROOT, connect, now
from .sources import NAMES, OFFICIAL, FetchError, archive, fetch, keep

NEED = ('M01', 'M02', 'P01', 'P02')


def guard(con, venue, day):
    """量級檢查：成交額、檔數、價格相對前一到檔日。單位突變會在這裡被擋下。"""
    q = """SELECT q.sid,q.close_twd p,q.turnover_twd a FROM quote q JOIN security s USING(sid)
           WHERE s.venue=? AND q.trade_day=? AND q.known_at=(SELECT MAX(known_at) FROM quote x WHERE x.sid=q.sid AND x.trade_day=q.trade_day)"""
    prev = con.execute("SELECT MAX(trade_day) FROM arrival WHERE venue=? AND dataset='quote' AND trade_day<?", (venue, day)).fetchone()[0]
    if not prev:
        return []
    A, B = ({r['sid']: r for r in con.execute(q, (venue, d))} for d in (prev, day))
    bad = []
    a, b = (sum(r['a'] or 0 for r in X.values()) for X in (A, B))
    if a and not 0.2 < b / a < 5:
        bad.append(f'{venue} {day} 成交額是前一日的 {b / a:.2f} 倍，疑似單位改變')
    na, nb = (sum(r['p'] is not None for r in X.values()) for X in (A, B))
    if nb < na * .9:
        bad.append(f'{venue} {day} 有收盤價的檔數由 {na} 降到 {nb}')
    j = sum(1 for s, r in B.items() if r['p'] and s in A and A[s]['p'] and abs(r['p'] / A[s]['p'] - 1) > .12)
    if j > max(10, nb * .02):
        bad.append(f'{venue} {day} 有 {j} 檔漲跌超過 12%，超過合理範圍')
    return bad


def seed(con, log=print):
    d = ROOT / 'config' / 'official'
    tables, warn = {}, []
    for p in sorted(d.glob('*.csv')):
        t, rows, w = importer.read_csv(p.name, p.read_bytes())
        tables[t], warn = rows, warn + w
    r = importer.commit(con, tables, '研究主題與關係證據', warn)
    log(f'  種子資料：{"已是最新" if r["already"] else str({k: v.get("new", 0) for k, v in r["tables"].items()})}　隔離 {r["isolated"]}')
    return r


def run(con=None, profiles=('internal', 'public'), fetcher=fetch, raw_root=None, out=None, log=print, only=None):
    con = con or connect('official')
    st = dict(started=now(), sources={}, problems=[], published={})
    for k, (venue, kind, url, page, floor) in OFFICIAL.items():
        if only and k not in only:
            continue
        try:
            raw, rows = fetcher(k, log=log)
            sha, at = archive(k, raw, url, raw_root)
            tables, notes = normalize.HANDLER[kind](con, k, rows, sha, at)
            r = importer.commit(con, tables, f'{k} {NAMES[k]}')
            st['sources'][k] = dict(ok=True, sha=sha, notes=notes, isolated=r['isolated'], samples=r['samples'][:5], already=r['already'])
            for n in notes:
                log(f'     {n}')
            if r['isolated']:
                log(f'     隔離 {r["isolated"]} 列：{r["reasons"]}')
        except Exception as e:                       # 重大訊息的寫法千變萬化，抽取出錯只跳過它，不影響行情
            if not isinstance(e, (FetchError, normalize.FormatError)) and kind != 'news':
                raise
            st['sources'][k] = dict(ok=False, error=f'{type(e).__name__} {e}')
            log(f'  ✗ {e}')
    seed(con, log)
    if fetcher is fetch and not only:
        st['sources'].update(keep(raw_root, log=log))
    if fetcher is fetch and not only:                # 採購決標每月才有新檔；抓不到不影響行情
        try:
            st['sources']['G01'] = procurement.update(con, log)
        except Exception as e:
            st['sources']['G01'] = dict(ok=False, error=f'{type(e).__name__} {e}')
            log(f'  ✗ G01 政府採購決標：{e}')
    lost = [k for k in NEED if k in st['sources'] and not st['sources'][k]['ok']]
    code = 0
    if lost:
        code = 30
        st['problems'].append('必要來源抓不到：' + '、'.join(f'{k} {NAMES[k]}' for k in lost))
    days = {v: con.execute("SELECT MAX(trade_day) FROM arrival WHERE venue=? AND dataset='quote'", (v,)).fetchone()[0] for v in ('TWSE', 'TPEX')}
    day = None
    if not code and days['TWSE'] != days['TPEX']:        # 上櫃通常先到。用兩市場都到齊的那天發布，不混日期，也不擋住其他新資料
        both = f'上市 {days["TWSE"]}、上櫃 {days["TPEX"]}'
        day = con.execute("""SELECT MAX(trade_day) FROM arrival a WHERE dataset='quote' AND venue='TWSE'
                             AND EXISTS(SELECT 1 FROM arrival b WHERE b.dataset='quote' AND b.venue='TPEX' AND b.trade_day=a.trade_day)""").fetchone()[0] if all(days.values()) else None
        if not day or (dt.date.fromisoformat(max(days.values())) - dt.date.fromisoformat(day)).days > 5:
            code = 30
            st['problems'].append(f'兩市場行情日期不同：{both}')
        else:
            log(f'  兩市場行情日期不同：{both}。先用都到齊的 {day}')
    if not code:
        st['problems'] += [b for v, d in days.items() for b in guard(con, v, day or d)]
        code = 20 if st['problems'] else 0
    if not code:
        for p in profiles:
            s = publish.build(con, p, day)
            publish.write(s, out, atlas.build(con, s))
            st['published'][p] = dict(id=s['id'], trade_day=s['trade_day'], status=s['status'], covered=s['covered'])
            log(f'  發布 {p}：{s["id"]}　{s["status"]}　法人涵蓋 {s["covered"][0]}／{s["covered"][1]} 檔')
        code = 0 if st['published'][profiles[0]]['status'] == 'complete' else 10
    for p in st['problems']:
        log(f'  ✗ {p}（未發布，保留上次版本）')
    st.update(finished=now(), exit=code)
    d = Path(out or ROOT / 'site' / 'data') / 'internal'
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / 'status.tmp'
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, d / 'status.json')
    return code
