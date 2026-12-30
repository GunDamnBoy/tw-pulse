"""快照：把同一個 as_of 的市場、公司、關係、出處與摘要鎖在一份 JSON。

兩種輸出
  internal  全部來源。只留在本機或內部頁。
  public    只放政府開放資料與可引用的公司揭露。合約檔、人工下載檔與研究主題草稿不外流。
"""
import csv
import hashlib
import json
import re
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path

from . import health
from . import metrics as M
from .db import ROOT, class_of
from .sources import NAMES, OFFICIAL

ALLOW = {'internal': None, 'public': {'open_gov', 'public_cite', 'synthetic'}}
VENUE = {'TWSE': '上市', 'TPEX': '上櫃', 'SYN': '合成市場'}
KIND = {'supplies': '供應', 'manufactures': '製造', 'adopts': '產品採用', 'platform': '平台合作', 'plan': '計畫'}
E8 = D(10) ** 8


def f(v, nd=2):
    return None if v is None else round(float(v), nd)


def yi(v, nd=2):
    if v is None:
        return '—'
    s = f'{abs(v) / E8:,.{nd}f}'
    return ('−' if v < 0 and s.strip('0.,') else '＋' if v > 0 and s.strip('0.,') else '') + s


def _win(w):
    return dict(v=f(w['value']), p=f(w['partial']) if w['value'] is None else None, h=w['have'], e=w['need'], up=w['up'], dn=w['down'], ok=w['valid'], ex=w['expected'],
                top=w['top'], conc=f(w['concentration'], 6), res=f(w['residual']) if w['value'] is not None else None, rd=f(w['residual_daily']),
                pres=f(w['residual']) if w['value'] is None else None, why=w['why'])


def _theme(P, t, scope, full):
    ven = None if scope == 'ALL' else scope
    out = {}
    for inv in M.INVESTORS:
        out[inv] = {}
        for val in ('G', 'F'):
            r = M.theme(P, t, inv, val, venue=ven)
            if not any(w['have'] for w in r['windows'].values()) and not full:
                continue
            out[inv][val] = dict(w={n: _win(w) for n, w in r['windows'].items()}, x=f(r['x']), y=f(r['y']), phase=r['phase'])
    return {k: v for k, v in out.items() if v}


def as_of_of(con, day, allow):
    """快照時點＝實際用到的最新一筆已知時間。同樣的輸入一定得到同一個時點與編號。"""
    q = '''SELECT MAX(k) FROM (SELECT MAX(known_at) k FROM arrival WHERE trade_day<=? UNION SELECT MAX(known_at) FROM fact
           UNION SELECT MAX(known_at) FROM membership UNION SELECT MAX(known_at) FROM relationship UNION SELECT MAX(known_at) FROM corporate_action)'''
    return con.execute(q, (day,)).fetchone()[0]


def build(con, profile='internal', trade_day=None, as_of=None):
    cls, allow = class_of(con), ALLOW[profile]
    day = trade_day or (con.execute("SELECT MAX(trade_day) FROM arrival WHERE dataset='quote'").fetchone()[0])
    if not day:
        raise RuntimeError('還沒有任何行情到檔，無法產生快照')
    as_of = as_of or as_of_of(con, day, allow)
    P = M.Panel(con, day, as_of, 20, allow)
    rev = M.revenue(con, as_of, P.rights, allow)
    venues = [v for v in ('TWSE', 'TPEX', 'SYN') if v in P.days and any(s['venue'] == v for s in P.sec.values())]
    live = {s: r for s, r in P.sec.items() if P.listed(s, day)}
    has = {v: any(P.arr.get((v, d, 'flow')) == 'complete' for d in P.days[v]) for v in venues}
    scopes = (['ALL'] if len(venues) > 1 else []) + venues
    names = {r['issuer_id']: r['name'] for r in con.execute('SELECT * FROM issuer')}

    # 到檔與狀態
    today = {v: dict(quote=P.arr.get((v, day, 'quote'), 'absent'), flow=P.arr.get((v, day, 'flow'), 'absent'), scope=P.scope.get(v), days=P.days[v]) for v in venues}
    known = [s for s in live if P.cell(s, day)[0] is not None]
    coverage = len(known) / len(live) if live else 0
    complete = all(t['quote'] == 'complete' and t['flow'] == 'complete' for t in today.values())
    status = 'complete' if complete else 'provisional'
    last_complete = None
    for r in con.execute("SELECT DISTINCT trade_day d FROM arrival WHERE trade_day<=? AND known_at<=? ORDER BY d DESC LIMIT 60", (day, as_of)):
        if all(P.arr.get((v, r['d'], k)) == 'complete' for v in venues for k in ('quote', 'flow')):
            last_complete = r['d']
            break

    # 個股
    sec, flows, series = [], {}, {}
    ind = {}
    for t, ms in P.member.items():
        if P.theme[t]['layer'] == 'industry':
            for m in ms:
                if m['valid_from'] <= day and (m['valid_to'] is None or day < m['valid_to']):
                    ind[m['sid']] = t
    one = lambda d: D(1)
    for sid, r in sorted(live.items()):
        px, chg, amt, st = P.quote.get((sid, day), (None, None, None, 'missing'))
        sec.append([sid, r['ticker'], names[r['issuer_id']], r['issuer_id'], r['venue'], ind.get(sid), f(px), f(chg), amt, st])
        rec = {}
        for inv in M.INVESTORS:
            for val in ('G', 'F'):
                vals = []
                for n in M.WINDOWS:
                    a = P.rows([(sid, one)], n, val, inv)[sid][0]
                    vals.append(f(a.value))
                if any(v is not None for v in vals):
                    rec.setdefault(inv, {})[val] = vals
        if rec:
            flows[sid] = rec
            ds = P.days[r['venue']]
            series[sid] = {inv: [f(P.cell(sid, d)[0][inv]) if P.cell(sid, d)[0] else None for d in ds] for inv in M.INVESTORS}

    # 各產業、各市場與反例均採相同月份，不隨子群的公告進度切換。
    period, _, _ = M.revenue_periods(rev, (s[3] for s in sec), day, 'value')
    themes = []
    order = sorted(P.member, key=lambda t: (P.theme[t]['layer'] != 'research', t))
    for t in order:
        th = P.theme[t]
        mem = [s for s, w in P.members(t) if w(day) is not None and P.listed(s, day)]
        if not mem:
            continue
        rec = dict(id=t, name=th['name'], definition=th['definition'], owner=th['owner'], layer=th['layer'], members=mem, r={}, op={}, ratio={}, mkt={})
        for sc in scopes:
            ven = None if sc == 'ALL' else sc
            ms = P.members(t, venue=ven)
            if not any(w(day) is not None and P.listed(s, day) for s, w in ms):
                continue
            rec['r'][sc] = _theme(P, t, sc, False)
            net = {s: a.value for s, (a, _) in P.rows(ms, 1, 'G', 'total').items()}
            op = M.operating(P, ms, rev, period, net)
            rec['op'][sc] = dict(op, median=f(op['median']))
            rec['ratio'][sc] = {n: f(M.turnover_ratio(P, ms, n)[0], 6) for n in M.WINDOWS}
            qs = [P.quote[s, day] for s, w in ms if w(day) is not None and (s, day) in P.quote]
            moved = [q for q in qs if q[1] is not None and q[3] == 'traded']
            rec['mkt'][sc] = dict(amt=sum(q[2] or 0 for q in qs), up=sum(q[1] > 0 for q in moved), dn=sum(q[1] < 0 for q in moved), n=len(moved))
        themes.append(rec)

    # 跨題材去重：只有研究主題會重疊
    rt, pairs = [t['id'] for t in themes if t['layer'] == 'research'], []
    for i, a in enumerate(rt):
        for b in rt[i + 1:]:
            shared = sorted(set(next(x for x in themes if x['id'] == a)['members']) & set(next(x for x in themes if x['id'] == b)['members']))
            r = {}
            for inv in M.INVESTORS:
                for val in ('G', 'F'):
                    r[f'{inv}{val}'] = [dict(gross=f(u['gross']), net=f(u['net']), removed=f(u['removed']), whole=u['whole']) for u in (M.union(P, [a, b], inv, val, n) for n in M.WINDOWS)]
            pairs.append(dict(a=a, b=b, shared=shared, r=r))

    # 籌碼與營收方向相反
    diverge = {}
    for sc in venues:
        for k, n in enumerate(M.WINDOWS[:2]):
            rows, base = [], 0
            for s in sec:
                v = flows.get(s[0], {}).get('total', {}).get('G', [None] * 3)[k]
                per = rev.get(s[3], {})
                y = per.get(period, {}).get('yoy')
                if s[4] == sc and v is not None and y is not None:
                    base += 1
                    if v * float(y) < 0:
                        rows.append([s[0], v, f(y), period])
            if base:
                buy = sorted((r for r in rows if r[1] > 0), key=lambda r: -r[1])
                sell = sorted((r for r in rows if r[1] < 0), key=lambda r: r[1])
                diverge[f'{sc}{n}'] = dict(base=base, buy_n=len(buy), sell_n=len(sell), buy=buy[:12], sell=sell[:12])

    # 關係、出處
    docs, edges = {}, []
    dr = {r['doc_id']: dict(r) for r in con.execute('SELECT * FROM document')}
    ev = defaultdict(list)
    for r in con.execute('SELECT * FROM evidence ORDER BY rel_id,doc_id'):
        if allow is None or P.rights[r['doc_id']] in allow:
            ev[r['rel_id']].append(dict(doc=r['doc_id'], locator=r['locator'], claim=r['claim'], limitation=r['limitation'], reviewer=r['reviewer']))
            docs[r['doc_id']] = 1
    for r in con.execute("""SELECT * FROM relationship WHERE known_at<=? AND (superseded_at IS NULL OR superseded_at>?)
                            AND status<>'withdrawn' AND (valid_from IS NULL OR valid_from<=?)
                            AND (valid_to IS NULL OR valid_to>?) ORDER BY rel_id""", (as_of, as_of, day, day)):
        if ev.get(r['rel_id']):                      # 沒有證據的關係不發布
            edges.append(dict(id=r['rel_id'], src=r['src'], dst=r['dst'], kind=r['kind'], kindName=KIND[r['kind']], product=r['product'], sku=r['sku'], since=r['valid_from'],
                              status=r['status'], reviewed=r['reviewed_at'], ev=ev[r['rel_id']]))
    fac = defaultdict(list)
    for r in con.execute("SELECT * FROM facility WHERE known_at<=? AND site_kind NOT IN ('hq','org') ORDER BY site_id", (as_of,)):
        if allow is not None and P.rights[r['doc_id']] not in allow:
            continue
        fac[r['issuer_id']].append([r['city'], r['site_name'], r['doc_id']])
        docs[r['doc_id']] = 1
    revenue = {}
    for i, per in rev.items():
        periods = sorted(p for p in per if p[:7] <= day[:7])[-13:]
        revenue[i] = {}
        for p in periods:
            x = per[p]
            revenue[i][p] = dict(v=f(x['value']), yoy=f(x['yoy'], 4), why=x['why'], ytd=f(x['ytd_yoy'], 4), doc=x['doc'])
    for per in revenue.values():
        for x in per.values():
            docs[x['doc']] = 1
    arrivals = []
    for r in con.execute('SELECT * FROM arrival WHERE trade_day<=? AND known_at<=? ORDER BY trade_day DESC,venue,dataset,known_at', (day, as_of)):
        if (allow is None or P.rights[r['doc_id']] in allow) and r['trade_day'] >= min(d[0] for d in P.days.values() if d):
            arrivals.append([r['venue'], r['dataset'], r['trade_day'], r['scope'], r['row_count'], r['complete'], r['known_at'], r['doc_id']])
            docs[r['doc_id']] = 1
    docs = {k: dict(source=dr[k]['source_key'], name=NAMES.get(dr[k]['source_key'], dr[k]['source_key']), uri=dr[k]['uri'], published=dr[k]['published_at'], fetched=dr[k]['fetched_at'],
                    rights=dr[k]['rights'], rev=dr[k]['revision']) for k in sorted(k for k in docs if k)}
    issuers = {i: names[i] for e in edges for i in (e['src'], e['dst'])}

    warnings = []
    for v in venues:
        a = today[v]['flow']
        if a != 'complete':
            warnings.append(f'{VENUE[v]}法人檔{"依授權不公開" if a == "withheld" else "不完整" if a == "partial" else "未取得"}，{VENUE[v]}公司的買賣超一律顯示「—」，沒有估計。')
        if len(today[v]['days']) < 20:
            warnings.append(f'{VENUE[v]}歷史累積 {len(today[v]["days"])}／20 個交易日。五日與二十日指標在天數足夠前不計算。')
    if len({P.scope.get(v) for v in venues if P.scope.get(v)}) > 1:
        warnings.append('上市與上櫃的法人統計範圍不同，預設分市場顯示。')
    gaps = [s for s in live if P.gap(s)]
    if gaps:
        warnings.append(f'{len(gaps)} 檔疑似公司行動未登錄，期末收盤口徑已中斷：' + '、'.join(P.sec[s]['ticker'] for s in gaps[:10]))
    iso = [s for s in live if P.cell(s, day)[1] == 'flow_isolated']
    if iso:
        warnings.append('法人資料與官方合計不符，已隔離並視為缺漏：' + '、'.join(P.sec[s]['ticker'] for s in iso[:10]))
    odd = [s for s in live if P.cell(s, day)[1] == 'price_missing']
    if odd:
        warnings.append('有法人買賣超但當日沒有收盤價，未估金額：' + '、'.join(f'{P.sec[s]["ticker"]} {names[P.sec[s]["issuer_id"]]}' for s in odd[:10]))

    snap = dict(cls=cls, profile=profile, trade_day=day, as_of=as_of, formula=M.FORMULA, status=status, last_complete=last_complete, coverage=round(coverage, 6),
                covered=[len(known), len(live)], scopes=scopes, venues=today, has=has, warnings=warnings, sec=sec, flows=flows, series=series, themes=themes, pairs=pairs,
                diverge=diverge, issuers=issuers, revenue=revenue, edges=edges, facility=fac, arrivals=arrivals, docs=docs,
                sources=_sources(con, as_of, allow, P.rights, cls), health=health.load(con))
    snap['default_scope'] = next((s for s in scopes if all(has[v] for v in (venues if s == 'ALL' else [s]))), scopes[0])
    snap['frames'] = frames(con, day, allow)
    snap['brief'] = briefs(snap)
    for b in snap['brief'].values():                 # 負號統一用全形寬度的數學負號；斷行不拆開數字與單位
        b['headline'], b['lines'] = b['headline'].replace(' 億元', '\u00a0億元'), [re.sub(r'(?<![\d\w])-(?=\d)', '−', x) for x in b['lines']]
    body = json.dumps(snap, ensure_ascii=False, sort_keys=True, default=str)
    snap['id'] = f'{"SYN" if cls == "synthetic" else "TWP"}-{day.replace("-", "")}-{profile[0].upper()}-{hashlib.sha256(body.encode()).hexdigest()[:10]}'
    con.execute('INSERT OR IGNORE INTO snapshot VALUES(?,?,?,?,?,?,?,?,?,?)', (snap['id'], as_of, day, json.dumps(P.scope), 'G,F',
                hashlib.sha256(json.dumps([(t['id'], t['members']) for t in themes]).encode()).hexdigest()[:10], M.FORMULA, coverage, status, json.dumps(sorted(docs), ensure_ascii=False)))
    return snap


def _sources(con, as_of, allow, rights, cls):
    if cls == 'synthetic':
        return []
    out = []
    observed = health.load(con).get('sources', {})
    for k in ('M01', 'M02', 'P01', 'P02', 'F01', 'F02', 'R01', 'R02', 'Q01', 'Q02', 'Q03', 'Q04', 'Q05', 'Q06', 'Q07', 'N01', 'N02'):
        r = con.execute('SELECT * FROM document WHERE source_key=? AND fetched_at<=? ORDER BY fetched_at DESC LIMIT 1', (k, as_of)).fetchone()
        held = r is not None and allow is not None and r['rights'] not in allow
        state = {'failed': '本次更新失敗', 'partial': '資料不完整', 'warning': '需查核'}.get(observed.get(k, {}).get('state'))
        out.append(dict(id=k, name=NAMES[k], state='依授權不公開' if held else state or ('已接通' if r else '未取得'), at=r['fetched_at'] if r and not held else None,
                        page=OFFICIAL[k][3] if k in OFFICIAL else 'https://eshop.twse.com.tw/zh/product/detail/c4c87ac184e44896a05fcab5a9d544ec'))
    for n, p, s in (('現金流量表', 'https://mops.twse.com.tw/', '未接，無開放資料端點'), ('集保股權分散', 'https://www.tdcc.com.tw/portal/zh/smWeb/qryStock', '未接（第二階段）'),
                    ('公司行動（分割、減資）', 'https://mops.twse.com.tw/', '未接，先以價格斷點偵測')):
        out.append(dict(id='', name=n, state=s, at=None, page=p))
    return out


def frames(con, day, allow, count=20):
    """回放：每一幀只用當日收盤後（台北 23:59）已知的資料。需要完整二十日歷史才成幀。"""
    v = [r[0] for r in con.execute('SELECT DISTINCT venue FROM arrival')]
    out = []
    days = [r[0] for r in con.execute("SELECT DISTINCT trade_day FROM session WHERE open_flag=1 AND trade_day<=? AND venue IN (%s) ORDER BY 1 DESC LIMIT ?" % ','.join('?' * len(v)), (day, *v, count))]
    for d in reversed(days):
        P = M.Panel(con, d, f'{d}T15:59:59Z', 20, allow)
        if not P.days or any(len(x) < 20 for x in P.days.values()):
            continue
        rec = {}
        for t in P.member:
            r = {}
            for inv in M.INVESTORS:
                for val in ('G', 'F'):
                    m = M.theme(P, t, inv, val)
                    r[inv + val] = [f(m['windows'][1]['value']), f(m['x']), f(m['y']), f(m['windows'][20]['value']), m['phase']]
            rec[t] = r
        out.append(dict(day=d, t=rec))
    return out


def briefs(s):
    """晨會文字：一句觀察、一個反例、一個待驗證問題。全部由快照欄位組成。"""
    N = {x[0]: x for x in s['sec']}
    sc = s['default_scope']
    label = '全市場' if sc == 'ALL' else VENUE[sc]
    out, tag = {}, '合成測試資料，不是市場數字。' if s['cls'] == 'synthetic' else ''
    nm = lambda sid: f'{N[sid][1]} {N[sid][2]}'
    layer = 'research' if s['cls'] == 'synthetic' else 'industry'
    ts = []
    for t in s['themes']:
        w = t['r'].get(sc, {}).get('total', {}).get('G', {}).get('w', {}).get(1)
        if t['layer'] == layer and w and w['ok']:
            ts.append((t, w, w['v'] if w['v'] is not None else w['p']))
    if ts:
        ts.sort(key=lambda x: -x[2])
        t, w, v = ts[0]
        lo = ts[-1]
        # 市場合計逐檔加一次。題材之間會重疊，不能拿題材加總當市場
        tot = sum((D(str(s['flows'][x[0]]['total']['G'][0])) for x in s['sec'] if sc in ('ALL', x[4]) and s['flows'].get(x[0], {}).get('total', {}).get('G', [None])[0] is not None), D(0))
        L = [f'{label}法人單日合計 {yi(tot)} 億元。買超最多的是{t["name"]}（{yi(D(str(v)))} 億），賣超最多的是{lo[0]["name"]}（{yi(D(str(lo[2])))} 億）。']
        share = D(str(v)) / tot if tot > 0 else None
        verb = '買超' if tot > 0 else '賣超'
        head = f'{label}法人單日{verb} {abs(tot) / E8:.1f} 億元'
        if share is not None and D('.3') <= share <= 1:
            head += f'，{t["name"]}占 {share * 100:.0f}%'
        else:
            head += f'，{t["name"]}買超最多'
        if w['top']:
            r = w['res'] if w['res'] is not None else w['pres']
            L.append(f'{t["name"]}的買超有 {w["conc"] * 100:.0f}% 來自 {nm(w["top"])}。扣掉這一檔，剩 {yi(D(str(r)))} 億。買超 {w["up"]} 檔，賣超 {w["dn"]} 檔。')
        d = s['diverge'].get(f'{sc}1') or next(iter(s['diverge'].values()), None)
        cand = [x for k in ('buy', 'sell') for x in (d[k][:1] if d else [])]
        if cand:
            b = max(cand, key=lambda x: abs(x[1]))
            buy = b[1] > 0
            L.append(f'反例：{nm(b[0])} 單日{"獲買超" if buy else "遭賣超"} {abs(b[1]) / 1e8:.2f} 億，{int(b[3][5:7])} 月營收年增率卻是 {b[2]:+.1f}%。'
                     f'{"買超但營收衰退" if buy else "賣超但營收成長"}的公司共 {d["buy_n" if buy else "sell_n"]} 檔，占可比對的 {d["base"]} 檔。')
        L.append(f'待驗證：連續五個交易日都扣掉當日最大買超股，{t["name"]}是否仍為淨買超？' + ('' if s['frames'] else f'目前累積 {min(len(v["days"]) for k, v in s["venues"].items() if s["has"][k])} 日，還不能回答。'))
        out['market'] = dict(headline=head, lines=L, tag=tag)
    else:
        out['market'] = dict(headline='法人檔尚未到齊，今天沒有買賣超結論', lines=['行情與營收已更新，可先看產業營收。'], tag=tag)
    for t in s['themes']:
        pref = ['ALL', sc] if t['layer'] == 'research' else [sc, 'ALL']
        best = next((x for x in [*pref, *s['scopes']] if x in t['r']), None)
        where = '' if best in ('ALL', 'SYN', None) else VENUE[best]
        w = t['r'][best].get('total', {}).get('G', {}).get('w', {}).get(1) if best else None
        op, L = t['op'].get('ALL') or t['op'][best], []
        if w and w['ok']:
            v = w['v'] if w['v'] is not None else w['p']
            part = '' if w['v'] is not None else f'（只涵蓋 {w["ok"]}／{w["ex"]} 檔，不是主題總額）'
            L.append(f'{where}單日法人淨額 {yi(D(str(v)))} 億元{part}。買超 {w["up"]} 檔，賣超 {w["dn"]} 檔。')
            if w['top']:
                L.append(f'最大同向股是 {nm(w["top"])}，占同向金額 {w["conc"] * 100:.0f}%。')
        else:
            L.append('成分股的法人檔未取得，沒有買賣超結論。')
        if op['median'] is not None:
            L.append(f'{int(op["period"][5:7])} 月營收年增率中位數 {op["median"]:+.1f}%，{op["up"]}／{op["n"]} 檔正成長（應有 {op["N"]} 檔）。')
        rows = [(m, s['revenue'].get(N[m][3], {})) for m in t['members'] if m in N]
        rows = [(m, r[op['period']]['yoy']) for m, r in rows if r.get(op['period'], {}).get('yoy') is not None]
        if op['median'] is not None and rows:
            far = min(rows, key=lambda x: x[1]) if op['median'] > 0 else max(rows, key=lambda x: x[1])
            if (far[1] > 0) != (op['median'] > 0):
                L.append(f'反例：{nm(far[0])} 年增率 {far[1]:+.1f}%，與主題方向相反。')
        L.append('待驗證：' + ('利差、逾放與信用成本是否支持這個方向？這些指標尚未接入。' if 'BANK' in t['id'] or t['id'] == 'IND17' else '營收成長有沒有反映在毛利率？季報尚未接入。'))
        out[t['id']] = dict(headline=t['name'], lines=L, tag=tag)
    return out


def write(snap, root=None, atlas=None):
    """寫出網站資料。latest.json 最後才換，讀者不會讀到一半的版本。"""
    base = Path(root or ROOT / 'site' / 'data') / snap['profile'] / snap['cls']
    base.mkdir(parents=True, exist_ok=True)
    for b in snap['brief'].values():                 # 負號統一用全形寬度的數學負號；斷行不拆開數字與單位
        b['headline'], b['lines'] = b['headline'].replace(' 億元', '\u00a0億元'), [re.sub(r'(?<![\d\w])-(?=\d)', '−', x) for x in b['lines']]
    body = json.dumps(snap, ensure_ascii=False, separators=(',', ':'), default=str)
    (base / f'{snap["id"]}.json').write_text(body, encoding='utf-8')
    tmp = base / 'latest.tmp'
    tmp.write_text(json.dumps(dict(id=snap['id'], file=f'{snap["id"]}.json', trade_day=snap['trade_day'], status=snap['status'], as_of=snap['as_of'])), encoding='utf-8')
    tmp.replace(base / 'latest.json')
    # 同一交易日只留最新版，總共留 30 日。舊快照可由資料庫重建
    keep, seen = {f'{snap["id"]}.json'}, {snap['trade_day'].replace('-', '')}
    for p in sorted(base.glob('*-*-*.json'), key=lambda p: (p.name.split('-')[1], p.stat().st_mtime), reverse=True):
        d = p.name.split('-')[1]
        if p.name not in keep and (d in seen or len(seen) >= 30):
            p.unlink()
        seen.add(d)
    if atlas:
        (base / 'atlas.tmp').write_text(json.dumps(atlas, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        (base / 'atlas.tmp').replace(base / 'atlas.json')
    if snap['cls'] == 'official':
        index(snap, base.parent)
    return base / f'{snap["id"]}.json'


def index(s, base):
    """daily-desk 門面讀的索引。只放標題與幾個讀數。"""
    p = base / 'index.json'
    old = json.loads(p.read_text(encoding='utf-8')) if p.exists() else dict(days=[])
    b = s['brief']['market']
    d = dict(date=s['trade_day'], snapshot=s['id'], status=s['status'], headline=b['headline'], summary=b['lines'][0], covered=s['covered'],
             missing=[x['name'] for x in s['sources'] if x['id'] and x['state'] != '已接通'], history=max(len(v['days']) for v in s['venues'].values()))
    days = [d] + [x for x in old['days'] if x['date'] != d['date']]
    days.sort(key=lambda x: x['date'], reverse=True)
    p.write_text(json.dumps(dict(updated=s['as_of'], days=days[:120]), ensure_ascii=False, indent=1), encoding='utf-8')


def safe(v):
    """試算表公式注入防護：文字欄以 = + - @ 或控制字元開頭時加單引號。"""
    return "'" + v if isinstance(v, str) and v[:1] in ('=', '+', '-', '@', '\t', '\r') else v


def export_csv(snap, path):
    with open(path, 'w', encoding='utf-8-sig', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['snapshot_id', 'trade_day', 'sid', 'name', 'net_1d_twd', 'net_5d_twd', 'net_20d_twd', 'revenue_yoy_pct'])
        for s in snap['sec']:
            v = snap['flows'].get(s[0], {}).get('total', {}).get('G', [None] * 3)
            r = snap['revenue'].get(s[3], {})
            w.writerow([snap['id'], snap['trade_day'], safe(s[0]), safe(s[2]), *v, r[max(r)]['yoy'] if r else None])
